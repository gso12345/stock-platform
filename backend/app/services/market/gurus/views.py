"""화면에 보낼 값 — 대가 목록, 한 사람 상세, 이 종목을 가진 대가."""
from __future__ import annotations

import re
from datetime import date

from . import store
from .people import _대가, 대가들
from .refresh import _받는중, 자료, 흐름분기수
from .returns import _수익률보기
from .sec import ARCHIVE_URL
from .store import _상태, _판, _화면캐시, _흐름
from .tickers import _ftd티커, _미국꼴, _미국표, _영문다듬기, 다른종류의_본티커, 보일이름, 이름열쇠, 티커풀기

#: 화면에 보내는 종목 수의 상한 — 브리지워터(974)·국민연금(553)도 다 보낸다. 예전엔 위 300개만 보내, 카드(전체로
#  센 신규·추가·축소)와 상세 탭의 숫자가 달랐다(국민연금 카드 '추가 282' · 상세 탭 '늘린 148')
보낼종목수 = 3000
보낼매도수 = 3000
#: 분기별 흐름에 그리는 종목 수(지금 비중 큰 것부터)
흐름줄수 = 10


# ── 화면 값 ───────────────────────────────────────────────
def 기준분기(오늘: "date | None" = None) -> str:
    """지금 다 나왔어야 할 가장 최근 분기 말 — 분기 끝나고 45일(마감)이 지난 것. 마감이 주말이면 다음 영업일에
    내도 되어 닷새를 더 둔다"""
    오늘 = 오늘 or date.today()
    끝들 = []
    for y in (오늘.year - 1, 오늘.year):
        for m, d in ((3, 31), (6, 30), (9, 30), (12, 31)):
            끝 = date(y, m, d)
            if (오늘 - 끝).days > 50:
                끝들.append(끝)
    return max(끝들).isoformat()


def _붙이기(h: dict, 미국: dict) -> dict:
    """저장한 보유 줄 → 화면 줄. 화면이 쓰는 칸만 보낸다(주식 수·종류는 안 쓴다 — 천 종목 가까운 곳도 다 보내니까).
    symbol: 우리 화면의 티커, 그게 없으면 결제 불이행 자료의 티커(글로만). market: 누를 수 있을 때만 'US'·'ETF'"""
    sym = 티커풀기(h, store._티커표, 미국)
    잇기 = bool(sym) and (sym in 미국["syms"] or (not 미국["full"] and bool(_미국꼴.match(sym))))
    글티커 = sym or _ftd티커(h)
    설명 = ((store._티커표.get("ftd") or {}).get(h.get("cusip")) or ["", ""])
    보일 = 보일이름(글티커, h, 미국, 설명[1] if len(설명) > 1 else "")
    if not 글티커 and (본 := 다른종류의_본티커(h, store._티커표, 미국)):
        보일 = f"{보일이름(본, h, 미국)} (다른 종류)"     # 같은 회사의 워런트·우선주 — 보통주 화면으로 잇지 않는다
    out = {"cusip": h["cusip"], "issuer": h.get("name"), "value": h.get("value"),
           "symbol": 글티커 or None,
           "market": ("ETF" if sym in 미국["etf"] else "US") if 잇기 else None,
           "display": 보일}
    for k in ("weight", "prev_weight", "change", "change_pct", "split"):
        if k in h:
            out[k] = h[k]
    if h.get("from_name"):
        out["from_name"] = _영문다듬기(str(h["from_name"]))
    return out


def _메타(대가: dict) -> dict:
    return {k: 대가[k] for k in ("id", "name", "en", "firm", "style")}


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


def _모두의선택(d: dict[str, dict], 기준: str, 미국: dict) -> dict:
    """최근 분기 공시를 낸 대가들이 많이 담은·많이 산·많이 판 종목"""
    담은: dict[str, dict] = {}
    산: dict[str, dict] = {}
    판: dict[str, dict] = {}

    def 넣기(곳: dict, h: dict, 누구: str, 비중: float) -> None:
        # 같은 회사의 여러 종류(구글 GOOGL·GOOG)는 하나로 센다 — 발행사 번호(CUSIP 앞 여섯 자리)와 보일 이름이 같으면.
        # ETF 는 운용사(아이셰어즈) 하나가 같은 발행사 번호로 여러 펀드를 내서 티커로만 가른다
        sym = h.get("symbol")
        if sym and sym not in 미국["etf"] and 미국["full"]:
            열쇠 = "i:" + h["cusip"][:6] + ":" + str(h.get("display") or "")
        else:
            열쇠 = sym or ("cusip:" + h["cusip"])
        x = 곳.get(열쇠)
        if x is None:
            x = 곳[열쇠] = {"symbol": h.get("symbol"), "market": h.get("market"), "display": h.get("display"),
                           "count": 0, "weight_sum": 0.0, "who": []}
        if 누구 not in x["who"]:
            x["count"] += 1
            x["who"].append(누구)
        x["weight_sum"] += 비중

    for 대가 in 대가들:
        v = d.get(대가["id"])
        if not v or v["period"] < 기준:
            continue
        for h in v.get("holdings") or []:
            h2 = _붙이기(h, 미국)
            넣기(담은, h2, 대가["id"], h.get("weight") or 0.0)
            if h.get("change") in ("new", "add"):
                넣기(산, h2, 대가["id"], h.get("weight") or 0.0)
            elif h.get("change") == "reduce":
                넣기(판, h2, 대가["id"], 0.0)
        for h in v.get("sold") or []:
            넣기(판, _붙이기(h, 미국), 대가["id"], 0.0)

    def 위(곳: dict, n: int = 10) -> list[dict]:
        줄 = [x for x in 곳.values() if x["count"] >= 2]
        줄.sort(key=lambda x: (-x["count"], -x["weight_sum"]))
        return [{**x, "weight_sum": round(x["weight_sum"], 2)} for x in 줄[:n]]
    return {"held": 위(담은), "bought": 위(산), "sold": 위(판)}


def _한글판() -> int:
    try:
        from app.services.listings.ticker_service import ko_version
        return ko_version()
    except Exception:
        return 0


def 목록() -> dict:
    """대가 목록(요약) + 모두의 선택. 읽기만 한다 — 받기는 스케줄러가 맡긴다(주기_확인)"""
    갱신 = _받는중()
    d = 자료()
    미국 = _미국표()
    기준 = 기준분기()
    열쇠 = ("list", _판[0], id(미국), 기준, _한글판())
    if _화면캐시.get("list", (None,))[0] != 열쇠:
        값 = {"gurus": [_요약(x, d.get(x["id"]), 기준, 미국) for x in 대가들],
             "consensus": _모두의선택(d, 기준, 미국), "basis_period": 기준}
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
    열쇠 = (_판[0], id(미국), 기준, _한글판(), id(분류), len(분류))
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


#: 종목 기호 꼴 — 프론트(utils/stockPath)·서버(routes/stocks/_common 의 _SYMBOL_PATTERN)와 같다
_종목꼴 = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,19}$")


def 가진대가(symbol: str) -> "dict | None":
    """종목 상세의 '이 종목을 가진 투자 대가' — 최근 13F 에 이 종목을 담은 대가(비중 큰 순)와 이번 분기에 다 판 대가.
    같은 회사의 다른 종류(구글 GOOGL·GOOG)는 따로다 — 종목 화면이 종류마다 따로라서. 기호 꼴이 아니면 None"""
    sym = str(symbol or "").strip().upper()
    if not _종목꼴.match(sym):
        return None
    d = 자료()
    미국 = _미국표()
    기준 = 기준분기()
    열쇠 = (_판[0], id(미국), 기준)
    if _화면캐시.get("holders", (None,))[0] != 열쇠:
        가진: dict[str, list[dict]] = {}
        판: dict[str, list[dict]] = {}
        for 대가 in 대가들:
            v = d.get(대가["id"])
            if not v:
                continue
            공통 = {**_메타(대가), "period": v["period"], "stale": v["period"] < 기준}
            for h in v.get("holdings") or []:
                s = 티커풀기(h, store._티커표, 미국)
                if s:
                    가진.setdefault(s, []).append({
                        **공통, "weight": h.get("weight"), "value": h.get("value"), "change": h.get("change"),
                        "change_pct": h.get("change_pct"), "split": h.get("split")})
            for h in v.get("sold") or []:
                s = 티커풀기(h, store._티커표, 미국)
                if s:
                    판.setdefault(s, []).append({**공통, "prev_weight": h.get("prev_weight"), "value": h.get("value")})
        for 줄들 in 가진.values():
            줄들.sort(key=lambda x: (x["stale"], -(x["weight"] or 0)))
        for 줄들 in 판.values():
            줄들.sort(key=lambda x: -(x["prev_weight"] or 0))
        _화면캐시["holders"] = (열쇠, {"held": 가진, "sold": 판})
    색인 = _화면캐시["holders"][1]
    # 주소가 'BRK.B'·'BRK/B' 여도 우리 DB 의 'BRK-B' 로 — 예전엔 점 꼴이면 아무도 안 가진 것으로 나왔다
    if sym not in 색인["held"] and sym not in 색인["sold"]:
        sym = sym.replace(".", "-")
    return {"symbol": sym, "holders": 색인["held"].get(sym, []), "sold": 색인["sold"].get(sym, []),
            "basis_period": 기준, "loaded": any(d.get(x["id"]) for x in 대가들)}
