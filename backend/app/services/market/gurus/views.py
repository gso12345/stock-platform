"""화면에 보낼 값 — 대가 목록, 한 사람 상세. (여럿이 고른 종목·이 종목을 가진 대가는 consensus)

지은 값은 눌러 둔 글(core/ready_json)로만 담아 둔다 — 요청은 그 바이트를 그대로 내보낸다. 자료·종목 DB·한글 이름이 바뀌면
다시 짓는데, 사람이 기다리지 않게 뒤에서 미리 지어 둔다(화면_데우기)."""
from __future__ import annotations

import logging
import re
import threading
import time
from typing import Callable

from app.core.ready_json import 누르기, 눌린글

from . import store
from .consensus import _고르기, _멈춘, _색인
from .people import _대가, 대가들
from .refresh import _받는중, 읽었나, 자료, 흐름분기수
from .returns import _수익률보기
from .rows import _메타, _보낼줄, _붙이기, _화면판, 기준분기, 다음마감
from .sec import ARCHIVE_URL
from .store import _상태, _화면캐시, _흐름
from .tickers import _미국표, 이름열쇠, 티커풀기

log = logging.getLogger(__name__)

#: 화면에 보내는 종목 수의 상한 — 저장한 것은 다 보낸다(피셔 1,054 · 브리지워터 974 · 국민연금 553). 예전엔 위 300개만
#  보내, 카드(전체로 센 신규·추가·축소)와 상세 탭의 숫자가 달랐다(국민연금 카드 '추가 282' · 상세 탭 '늘린 148').
#  큰 것만 남기는 곳(people 의 keep)은 카드도 상세도 남긴 종목으로 센다
보낼종목수 = 3000
보낼매도수 = 3000
#: 분기별 흐름에 그리는 종목 수(지금 비중 큰 것부터)
흐름줄수 = 10


def _흐름보기(gid: str, 보유: list[dict], 보낼: list[dict]) -> "dict | None":
    """분기별 흐름 — 오래된 분기부터 평가액·종목 수, 지금 비중 큰 흐름줄수 종목의 분기마다 비중(%).
    그 분기 상위 흐름종목수 안에 없었으면 None(안 가졌거나 아주 작았다). 두 분기가 안 되면 None.
    번호가 바뀐 종목(본사를 옮겼다 따위)은 옛 번호로도 찾는다(적어 둔 alias — 몇 번 바뀌었어도 따라간다)"""
    분기들 = (_흐름.get(gid) or {}).get("periods") or {}
    ps = sorted(분기들)[-흐름분기수:]
    if len(ps) < 2:
        return None
    별명 = store._티커표.get("alias") or {}
    줄들 = []
    for h, 화면 in zip(보유[:흐름줄수], 보낼[:흐름줄수]):
        번호들 = [h["cusip"]]
        옛 = h.get("from_cusip") or 별명.get(h["cusip"])
        while 옛 and 옛 not in 번호들:
            번호들.append(옛)
            옛 = 별명.get(옛)
        비중들 = []
        for p in ps:
            w = 분기들[p].get("w") or {}
            비중들.append(next((w[c] for c in 번호들 if c in w), None))
        줄들.append({"symbol": 화면.get("symbol"), "market": 화면.get("market"),
                    "display": 화면.get("display"), "weights": 비중들})
    return {"periods": ps, "totals": [분기들[p].get("total") for p in ps],
            "counts": [분기들[p].get("count") for p in ps], "rows": 줄들}


def _보유업종(h: dict, sym: str, 분류: dict, 미국: dict) -> str | None:
    """보유 줄의 업종(나스닥 영문 이름) — 모르면 None. 사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아".
      1) 화면 티커와 결제 불이행 자료의 티커(우리 종목 DB 에 없는 우선주 BRKRP 도 여기엔 있다) — 꼴만 다른 것까지
      2) 같은 발행사의 다른 종목(13F 발행사 이름이 같은 것 — 버크셔 A·B, 브루커 우선주 → 브루커 보통주). 같은 회사라
         업종이 같다
      3) 나스닥이 업종을 비워 둔 해외 회사의 보충표(CNI·FERG·KSPI …) — sector_fill"""
    from app.services.market.sector_fill import 보충업종, 분류업종
    원 = ((store._티커표.get("ftd") or {}).get(h.get("cusip")) or [""])[0]
    기호들 = [s for s in dict.fromkeys((sym, 원)) if s]
    for s in 기호들:
        if 업종 := 분류업종(s, 분류):
            return 업종
    for s in 미국.get("names", {}).get(이름열쇠(h.get("name"))) or []:
        if 업종 := 분류업종(s, 분류):
            return 업종
    for s in 기호들:
        if 업종 := 보충업종(s):
            return 업종
    return None


#: 이름이 ETF 인 것 — 우리 종목 DB 의 ETF 목록에 없는 상장지수상품(현물 비트코인 ETF 따위)
_ETF이름 = re.compile(r"\b(?:ETF|ETFS|ETP|ETN)\b")


def _ETF같음(h: dict) -> bool:
    """우리 종목 DB 에 없는 ETF — 13F 이름이나 결제 불이행 자료의 설명에 ETF 가 들었다(우드의 'ARK 21Shares Bitcoin
    ETF' 가 업종 원에서 '기타' 였다)"""
    설명 = (store._티커표.get("ftd") or {}).get(h.get("cusip")) or []
    return bool(_ETF이름.search(f"{h.get('name') or ''} {설명[1] if len(설명) > 1 else ''}".upper()))


def _섹터비중(보유: list[dict], 미국: dict, 분류: dict) -> list[dict]:
    """업종별 비중(%) — 나스닥 분류(우리 종목 DB 가 쓰는 것)로 묶는다. ETF 는 'ETF', 모르는 것은 '기타'.
    나스닥이 비워 둔 것은 같은 회사의 다른 종목·보충표로 채운다(_보유업종). 업종을 끝내 모르는데 이름이 ETF 면 'ETF'.
    분류를 아직 못 받았으면(서버가 막 떴다) 빈 목록 — 다 '기타' 로 보이지 않게"""
    from app.services.screening.table import 업종_한글
    if not 분류:
        return []
    합: dict[str, float] = {}
    for h in 보유:
        sym = 티커풀기(h, store._티커표, 미국)
        if sym and sym in 미국["etf"]:
            이름 = "ETF"
        else:
            이름 = 업종_한글(_보유업종(h, sym, 분류, 미국)) or ("ETF" if _ETF같음(h) else "기타")
        합[이름] = 합.get(이름, 0.0) + float(h.get("weight") or 0.0)
    줄 = sorted(합.items(), key=lambda x: (x[0] == "기타", -x[1]))
    return [{"name": k, "weight": round(w, 2)} for k, w in 줄 if w > 0]


def _나스닥분류() -> dict:
    """{심볼: (업종, 산업, 국가)}"""
    try:
        from app.services.market.ranking_service import 나스닥_분류
        return 나스닥_분류() or {}
    except Exception:
        return {}


_본분류: dict = {"판": 0, "값": {}}


def _분류판(분류: dict) -> int:
    """업종 분류의 판 — 나스닥 목록은 자주 새로 받지만 업종은 거의 그대로다. 새 dict 라도 내용이 같으면 판을 올리지
    않는다(판이 오르면 모두의 상세를 다 다시 짓는다)"""
    if 분류 is not _본분류["값"]:
        if 분류 != _본분류["값"]:
            _본분류["판"] += 1
        _본분류["값"] = 분류
    return _본분류["판"]


def _큰것만(v: dict) -> dict:
    """{"keep": 500} — 공시의 종목이 너무 많아 평가액이 큰 것만 남긴 곳(people 의 keep). 다 남았으면 빈 것"""
    return {"keep": v["keep"]} if v.get("keep") and v["count"] > len(v.get("holdings") or ()) else {}


def _요약(대가: dict, v: "dict | None", 기준: str, 미국: dict) -> dict:
    out = {**_메타(대가), "loaded": v is not None}
    if not v:
        return out
    보유 = v.get("holdings") or []
    세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce")}
    out.update({
        "period": v["period"], "filed": v["filed"], "prev_period": v.get("prev_period"),
        "total": v["total"], "count": v["count"], **_큰것만(v), "stale": v["period"] < 기준,
        "new": 세기["new"], "add": 세기["add"], "reduce": 세기["reduce"], "sold": len(v.get("sold") or []),
        "top": [_짧게(_붙이기(h, 미국)) for h in 보유[:5]],
        "returns": _수익률보기(대가["id"], v),
    })
    return out


def _짧게(h: dict) -> dict:
    return {k: h.get(k) for k in ("symbol", "market", "display", "weight", "change")}


#: 한 번에 하나만 짓는다 — 자료가 바뀐 순간 여럿이 함께 열어도 같은 것을 저마다 짓지 않고, 먼저 지은 것을 쓴다
_짓는자물쇠 = threading.Lock()


def _지어두기(이름: str, 열쇠: tuple, 짓기: "Callable[[], dict]") -> 눌린글:
    캐시 = _화면캐시.get(이름)
    if not 캐시 or 캐시[0] != 열쇠:
        with _짓는자물쇠:
            캐시 = _화면캐시.get(이름)
            if not 캐시 or 캐시[0] != 열쇠:
                캐시 = _화면캐시[이름] = (열쇠, 누르기(짓기()))
    return 캐시[1]


def 보낼목록() -> 눌린글:
    """대가 목록(요약) + 여럿이 고른 종목 + 다음 공시 마감일. 읽기만 한다 — 받기는 스케줄러가 맡긴다(주기_확인)"""
    d = 자료()                  # 열쇠를 보기 전에 — 처음 읽으면 판이 오른다
    미국, 기준 = _미국표(), 기준분기()
    # 받는 중·실패는 아직 못 받은 사람이 있을 때만 알린다. 다 있으면 뒤에서 새 공시를 확인하는 동안에도 보일 것은 그대로다
    # (예전엔 여섯 시간마다 받는 몇 분 동안, 열어 둔 화면이 몇 초마다 목록을 다시 받았다)
    if any(not d.get(x["id"]) for x in 대가들):
        형편 = (_받는중(), bool(_상태["failed"]) and not d, bool(_상태.get("needs_contact")) and not d)
    else:
        형편 = (False, False, False)

    def 짓기() -> dict:
        다음 = 다음마감(기준)
        return {"gurus": [_요약(x, d.get(x["id"]), 기준, 미국) for x in 대가들],
                "consensus": _고르기(_색인()[0], _멈춘(d, 기준), 미국), "basis_period": 기준,
                # 다음 분기 공시 마감일과, 벌써 낸 사람 수
                "next": {**다음, "filed": sum(1 for v in d.values() if v and v["period"] >= 다음["period"])},
                "refreshing": 형편[0], "failed": 형편[1], "needs_contact": 형편[2]}
    return _지어두기("list", (*_화면판(미국, 기준), 형편), 짓기)


def 보낼상세(대가id: str) -> "눌린글 | None":
    """대가 한 명의 보유 종목(평가액 큰 것부터) · 다 판 종목 · 거르기 탭의 수(counts) · 남기지 않은 작은 종목들(rest).
    모르는 id 면 None"""
    대가 = _대가.get(대가id)
    if not 대가:
        return None
    v = 자료().get(대가id)
    if not v:
        갱신 = _받는중()
        return 누르기({**_메타(대가), "loaded": False, "refreshing": 갱신,
                     "failed": bool(_상태["failed"]) and not 갱신,
                     "needs_contact": bool(_상태.get("needs_contact")) and not 갱신})
    미국, 기준 = _미국표(), 기준분기()
    분류 = _나스닥분류()
    return _지어두기("detail:" + 대가id, (*_화면판(미국, 기준), _분류판(분류)),
                 lambda: _상세값(대가, v, 미국, 기준, 분류))


def _나머지(v: dict, 보낸: list[dict]) -> dict:
    """공시에는 있지만 보내지 않은 작은 종목들 — 수천 종목인 곳은 큰 것만 남긴다(people 의 keep). 다 보냈으면 0"""
    수 = v["count"] - len(보낸)
    if 수 <= 0:
        return {"count": 0, "value": 0, "weight": 0}
    return {"count": 수, "value": max(0, round(v["total"] - sum(h["value"] for h in 보낸))),
            "weight": round(max(0.0, 100 - sum(h.get("weight") or 0 for h in 보낸)), 4)}


def _상세값(대가: dict, v: dict, 미국: dict, 기준: str, 분류: dict) -> dict:
    보유, 판것 = v.get("holdings") or [], v.get("sold") or []
    보낼 = [_붙이기(h, 미국) for h in 보유[:보낼종목수]]
    세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce", "same")}
    return {
        **_메타(대가), "loaded": True, "refreshing": False,
        "filer": v.get("filer"), "cik": v.get("cik"),
        "period": v["period"], "filed": v["filed"], "amended": v.get("amended", False),
        "prev_period": v.get("prev_period"), "prev_total": v.get("prev_total"),
        "total": v["total"], "count": v["count"], **_큰것만(v), "stale": v["period"] < 기준, "basis_period": 기준,
        "holdings": [_보낼줄(x) for x in 보낼],
        "rest": _나머지(v, 보유[:보낼종목수]),
        "sold": [_보낼줄(_붙이기(h, 미국)) for h in 판것[:보낼매도수]],
        "sold_count": len(판것),
        "counts": {"all": len(보유), **세기, "sold": len(판것)},
        "options": v.get("options") or {"count": 0, "value": 0},
        "bonds": v.get("bonds") or {"count": 0, "value": 0},
        "source_url": ARCHIVE_URL.format(cik=v.get("cik"), acc=str(v.get("accession") or "").replace("-", "")),
        "flow": _흐름보기(대가["id"], 보유, 보낼),
        "sectors": _섹터비중(보유, 미국, 분류),
        "returns": _수익률보기(대가["id"], v),
    }


def 목록() -> dict:
    """보낼목록 을 풀어 읽은 것"""
    return 보낼목록().값()


def 상세(대가id: str) -> "dict | None":
    """보낼상세 를 풀어 읽은 것"""
    글 = 보낼상세(대가id)
    return 글.값() if 글 else None


# ── 미리 지어 두기 ─────────────────────────────────────────
#: 한 화면을 짓고 이만큼 쉰다(초) — 0.15 CPU 를 나눠 쓰는 화면 요청이 끼어들 틈
데우기쉼 = 0.2
_데우는중 = [False]


def _덜지었나() -> bool:
    """목록이나 누군가의 상세가 아직 없거나 옛것인가. 목록만 보지 않는다 — 자료가 바뀐 직후 누가 목록을 열면 목록은 새것인데
    상세는 옛것이라, 그 뒤로 아무도 데우지 않았다"""
    d, 판 = 자료(), _화면판(_미국표(), 기준분기())

    def 옛것(이름: str, 열쇠: tuple) -> bool:
        캐시 = _화면캐시.get(이름)
        return not 캐시 or 캐시[0][:len(열쇠)] != 열쇠
    if 옛것("list", 판):
        return True
    상세판 = (*판, _분류판(_나스닥분류()))
    return any(옛것("detail:" + x["id"], 상세판) for x in 대가들 if d.get(x["id"]))


def 화면_데우기() -> int:
    """목록과 대가 모두의 상세를 미리 지어 눌러 둔다 → 본 화면 수. 다 지어져 있으면 금방이다. 우리 종목 DB 를 다 못 읽었으면
    (서버가 막 떴다) 짓지 않는다 — 티커를 못 이은 화면을 담아 두게 된다"""
    if not 읽었나() or not _미국표()["full"]:
        return 0
    보낼목록()
    n = 1
    for x in 대가들:
        if 자료().get(x["id"]):
            보낼상세(x["id"])
            n += 1
            time.sleep(데우기쉼)
    return n


def 데우기_시작() -> bool:
    """지어 둔 화면이 없거나 옛것이면 뒤에서(낮은 우선순위로) 새로 짓기 시작한다. 시작했으면 True.
    서버가 뜬 뒤 한 번, 그 뒤로는 스케줄러가 5분마다 부른다 — 한글 이름이나 종목 DB 가 바뀌면 여기서 다시 지어진다"""
    if _데우는중[0] or not 읽었나() or not _미국표()["full"] or not _덜지었나():
        return False
    _데우는중[0] = True

    def 일():
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        try:
            화면_데우기()
        except Exception as e:
            log.warning("투자 대가 화면 데우기 실패: %s", type(e).__name__)
        finally:
            _데우는중[0] = False
    threading.Thread(target=일, daemon=True, name="guru-warm").start()
    return True
