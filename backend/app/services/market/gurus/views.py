"""화면에 보낼 값 — 대가 목록, 한 사람 상세. (여럿이 고른 종목·이 종목을 가진 대가는 consensus)"""
from __future__ import annotations

import re

from . import store
from .consensus import _고르기, _멈춘, _색인
from .people import _대가, 대가들
from .refresh import _받는중, 자료, 흐름분기수
from .returns import _수익률보기
from .rows import _메타, _붙이기, _화면판, 기준분기
from .sec import ARCHIVE_URL
from .store import _상태, _화면캐시, _흐름
from .tickers import _미국표, 이름열쇠, 티커풀기

#: 화면에 보내는 종목 수의 상한 — 브리지워터(974)·국민연금(553)도 다 보낸다. 예전엔 위 300개만 보내, 카드(전체로
#  센 신규·추가·축소)와 상세 탭의 숫자가 달랐다(국민연금 카드 '추가 282' · 상세 탭 '늘린 148')
보낼종목수 = 3000
보낼매도수 = 3000
#: 분기별 흐름에 그리는 종목 수(지금 비중 큰 것부터)
흐름줄수 = 10


def _흐름보기(gid: str, 보유: list[dict], 보낼: list[dict]) -> "dict | None":
    """분기별 흐름 — 오래된 분기부터 평가액·종목 수, 지금 비중 큰 흐름줄수 종목의 분기마다 비중(%).
    그 분기 상위 흐름종목수 안에 없었으면 None(안 가졌거나 아주 작았다). 두 분기가 안 되면 None"""
    분기들 = (_흐름.get(gid) or {}).get("periods") or {}
    ps = sorted(분기들)[-흐름분기수:]
    if len(ps) < 2:
        return None
    줄들 = []
    for h, 화면 in zip(보유[:흐름줄수], 보낼[:흐름줄수]):
        옛 = h.get("from_cusip")      # 번호가 바뀐 종목(본사를 옮겼다 따위)은 옛 번호로도 찾는다
        비중들 = []
        for p in ps:
            w = 분기들[p].get("w") or {}
            비중들.append(w.get(h["cusip"], w.get(옛) if 옛 else None))
        줄들.append({"cusip": h["cusip"], "symbol": 화면.get("symbol"), "market": 화면.get("market"),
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


_빈분류: dict = {}


def _나스닥분류() -> dict:
    """{심볼: (업종, 산업, 국가)}. 상세의 캐시 열쇠가 이것의 id 를 쓰므로, 비었을 때도 늘 같은 빈 dict 를
    돌려준다(부를 때마다 새 {} 면 열쇠가 매번 달라 지어 둔 상세를 못 쓴다)"""
    try:
        from app.services.market.ranking_service import 나스닥_분류
        return 나스닥_분류() or _빈분류
    except Exception:
        return _빈분류


def _요약(대가: dict, v: "dict | None", 기준: str, 미국: dict) -> dict:
    out = {**_메타(대가), "loaded": v is not None}
    if not v:
        return out
    보유 = v.get("holdings") or []
    세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce")}
    out.update({
        "period": v["period"], "filed": v["filed"], "prev_period": v.get("prev_period"),
        "total": v["total"], "count": v["count"], "stale": v["period"] < 기준,
        "new": 세기["new"], "add": 세기["add"], "reduce": 세기["reduce"], "sold": len(v.get("sold") or []),
        "top": [_짧게(_붙이기(h, 미국)) for h in 보유[:5]],
        "returns": _수익률보기(대가["id"], v),
    })
    return out


def _짧게(h: dict) -> dict:
    return {k: h.get(k) for k in ("symbol", "market", "display", "weight", "change")}


def 목록() -> dict:
    """대가 목록(요약) + 모두의 선택. 읽기만 한다 — 받기는 스케줄러가 맡긴다(주기_확인)"""
    갱신 = _받는중()
    d = 자료()
    미국 = _미국표()
    기준 = 기준분기()
    열쇠 = _화면판(미국, 기준)
    if _화면캐시.get("list", (None,))[0] != 열쇠:
        값 = {"gurus": [_요약(x, d.get(x["id"]), 기준, 미국) for x in 대가들],
             "consensus": _고르기(_색인()[0], _멈춘(d, 기준), 미국), "basis_period": 기준}
        _화면캐시["list"] = (열쇠, 값)
    값 = _화면캐시["list"][1]
    return {**값, "refreshing": 갱신, "failed": bool(_상태["failed"]) and not d,
            "needs_contact": bool(_상태.get("needs_contact")) and not d}


def 상세(대가id: str) -> "dict | None":
    """대가 한 명의 보유 종목 전부(평가액 큰 것부터) · 다 판 종목 · 거르기 탭의 수(counts — 전부로 센다).
    모르는 id 면 None. 같은 판(자료·종목 DB·한글 이름)이면 지어 둔 것을 쓴다"""
    대가 = _대가.get(대가id)
    if not 대가:
        return None
    갱신 = _받는중()
    v = 자료().get(대가id)
    if not v:
        return {**_메타(대가), "loaded": False, "refreshing": 갱신,
                "failed": bool(_상태["failed"]) and not 갱신,
                "needs_contact": bool(_상태.get("needs_contact")) and not 갱신}
    미국 = _미국표()
    기준 = 기준분기()
    분류 = _나스닥분류()
    열쇠 = (*_화면판(미국, 기준), id(분류), len(분류))
    캐시 = _화면캐시.get("detail:" + 대가id)
    if not 캐시 or 캐시[0] != 열쇠:
        보유 = v.get("holdings") or []
        판것 = v.get("sold") or []
        보낼 = [_붙이기(h, 미국) for h in 보유[:보낼종목수]]
        나머지 = 보유[보낼종목수:]
        세기 = {k: sum(1 for h in 보유 if h.get("change") == k) for k in ("new", "add", "reduce", "same")}
        값 = {
            **_메타(대가), "loaded": True,
            "filer": v.get("filer"), "cik": v.get("cik"),
            "period": v["period"], "filed": v["filed"], "amended": v.get("amended", False),
            "prev_period": v.get("prev_period"), "prev_total": v.get("prev_total"),
            "total": v["total"], "count": v["count"], "stale": v["period"] < 기준, "basis_period": 기준,
            "holdings": 보낼,
            # 예전 화면(배포가 엇갈린 몇 분)이 읽는 칸 — 이제 다 보내 늘 0 이다
            "rest": {"count": len(나머지), "value": sum(h["value"] for h in 나머지),
                     "weight": round(sum(h.get("weight") or 0 for h in 나머지), 4)},
            "sold": [_붙이기(h, 미국) for h in 판것[:보낼매도수]],
            "sold_count": len(판것),
            "counts": {"all": len(보유), **세기, "sold": len(판것)},
            "options": v.get("options") or {"count": 0, "value": 0},
            "bonds": v.get("bonds") or {"count": 0, "value": 0},
            "source_url": ARCHIVE_URL.format(cik=v.get("cik"), acc=str(v.get("accession") or "").replace("-", "")),
            "flow": _흐름보기(대가id, 보유, 보낼),
            "sectors": _섹터비중(보유, 미국, 분류),
            "returns": _수익률보기(대가id, v),
        }
        캐시 = _화면캐시["detail:" + 대가id] = (열쇠, 값)
    return {**캐시[1], "refreshing": 갱신}
