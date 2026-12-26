"""공시 뒤 수익률 — 공시한 날 그대로 따라 샀다면 지금까지 얼마나 됐나."""
from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime, timezone

from . import store
from .people import _대가, 대가들
from .refresh import 자료
from .store import _db_쓰기, _판
from .tickers import _미국꼴, _미국표, 티커풀기

log = logging.getLogger(__name__)


# ── 공시 뒤 수익률 ─────────────────────────────────────────
#: 다시 재는 간격(초) — 하루 두 번. 새 분기 공시가 들어오면 기다리지 않는다
수익률간격 = 12 * 3600
#: 못 쟀으면(야후가 막혔다) 이만큼 뒤에 다시
수익률재시도 = 3600
#: 비중 큰 종목부터 합이 이만큼(%) 될 때까지, 많아야 수익률종목수 개 — 천 종목 넘는 곳도 앞쪽이 거의 다다
수익률덮개 = 80.0
수익률종목수 = 60
#: 이보다 오래된 공시(일)는 재지 않는다 — 공시를 멈춘 대가 하나 때문에 모두의 종가를 몇 해치 받지 않게
수익률최대날수 = 365
#: 견줄 지수 — S&P 500 ETF
견줄지수 = "SPY"
_수익률중 = [False]
_수익률시도 = [0.0]


def _수익률_대상(d: dict, 미국: dict, 오늘: "date | None" = None) -> dict[str, list[tuple[str, float]]]:
    """대가마다 [(티커, 비중)] — 비중 큰 종목부터. 우리 화면에 잇는 꼴의 티커만(티커를 모르는 것은 빼고, 덮은
    비중은 따로 센다). 공시가 수익률최대날수 보다 오래된 대가는 뺀다"""
    오늘 = 오늘 or date.today()
    out: dict[str, list[tuple[str, float]]] = {}
    for 대가 in 대가들:
        v = d.get(대가["id"])
        try:
            if not v or (오늘 - date.fromisoformat(str(v.get("filed")))).days > 수익률최대날수:
                continue
        except ValueError:
            continue
        줄들: list[tuple[str, float]] = []
        합 = 0.0
        for h in v.get("holdings") or []:
            if 합 >= 수익률덮개 or len(줄들) >= 수익률종목수:
                break
            w = float(h.get("weight") or 0.0)
            합 += w
            sym = 티커풀기(h, store._티커표, 미국)
            if sym and w > 0 and _미국꼴.match(sym):
                줄들.append((sym, w))
        if 줄들:
            out[대가["id"]] = 줄들
    return out


def _그날종가(종가: list[tuple[int, float]], 날: str) -> "float | None":
    """그날(포함)까지의 마지막 종가 — 그날 전 자료가 없으면 None"""
    끝 = None
    for t, c in 종가:
        if datetime.fromtimestamp(t, timezone.utc).date().isoformat() > 날:
            break
        끝 = c
    return 끝


def 수익률_계산(대상: dict, 종가: dict, d: dict) -> dict:
    """공시한 날 종가에 그 비중대로 샀다면 지금까지 몇 % — 덮은 종목의 비중으로 나눈다(주가만, 배당 빼고).
    같은 날 S&P 500(SPY)도. 대가 id → {period, since, asof, ret, cover, spy}"""
    지수 = 종가.get(견줄지수) or []
    out: dict = {}
    for gid, 줄들 in 대상.items():
        v = d.get(gid) or {}
        날 = str(v.get("filed") or "")
        덮음 = 번 = 0.0
        끝날 = 0
        for sym, w in 줄들:
            c = 종가.get(sym)
            p0 = _그날종가(c, 날) if c else None
            if not p0:
                continue
            덮음 += w
            번 += w * (c[-1][1] / p0 - 1)
            끝날 = max(끝날, c[-1][0])
        if 덮음 <= 0:
            continue
        s0 = _그날종가(지수, 날) if 지수 else None
        out[gid] = {"period": v.get("period"), "since": 날,
                    "asof": datetime.fromtimestamp(끝날, timezone.utc).date().isoformat(),
                    "ret": round(번 / 덮음 * 100, 2), "cover": round(덮음, 1),
                    "spy": round((지수[-1][1] / s0 - 1) * 100, 2) if s0 else None}
    return out


def 수익률_재기() -> bool:
    """대가마다 최근 13F 공시일 뒤 수익률을 잰다(야후 spark 일별 종가). 잰 게 있으면 True"""
    import asyncio

    from app.services.market.price_fetcher import fetch_yf_closes, 날짜종가들_읽기
    d = 자료()
    대상 = _수익률_대상(d, _미국표())
    본것 = {gid: (d.get(gid) or {}).get("filed") for gid in _대가 if d.get(gid)}
    if not 대상:
        return False
    가장앞 = min(date.fromisoformat(str(d[g]["filed"])) for g in 대상)
    날수 = (date.today() - 가장앞).days
    기간 = "3mo" if 날수 < 80 else "6mo" if 날수 < 170 else "1y" if 날수 < 350 else "2y"
    종목들 = sorted({s for 줄 in 대상.values() for s, _ in 줄} | {견줄지수})
    종가 = asyncio.run(fetch_yf_closes(종목들, 기간, 읽기=날짜종가들_읽기))
    값 = 수익률_계산(대상, 종가, d) if 종가 else {}
    if not 값:
        log.info("공시 뒤 수익률 못 잼 — 종가 %d/%d", len(종가), len(종목들))
        return False
    store._수익률 = {"at": time.time(), "seen": 본것, "gurus": 값}
    _db_쓰기("returns", store._수익률)
    _판[0] += 1
    return True


def 수익률_확인() -> bool:
    """스케줄러가 5분마다 — 잴 때가 됐으면(수익률간격이 지났거나 공시일이 바뀐 대가가 있다) 뒤에서 잰다.
    시작했으면 True. 못 쟀으면 수익률재시도 뒤에 다시"""
    지금 = time.time()
    if _수익률중[0] or 지금 - _수익률시도[0] < 수익률재시도:
        return False
    d = 자료()
    if not any(d.get(x["id"]) for x in 대가들):
        return False
    본것 = store._수익률.get("seen") or {}
    바뀜 = any(d.get(g) and d[g].get("filed") != 본것.get(g) for g in _대가)
    if not 바뀜 and 지금 - float(store._수익률.get("at") or 0) < 수익률간격:
        return False
    try:
        from app.core import memory
        if not memory.has_headroom("투자 대가 수익률", 더쓸mb=20):
            return False
    except Exception:
        pass
    _수익률중[0], _수익률시도[0] = True, 지금

    def 일():
        from app.core.cpu import 낮은_우선순위
        낮은_우선순위()
        try:
            수익률_재기()
        except Exception as e:
            log.warning("공시 뒤 수익률 재기 실패: %s", type(e).__name__)
        finally:
            _수익률중[0] = False
        from .views import 데우기_시작
        데우기_시작()
    threading.Thread(target=일, daemon=True, name="guru-returns").start()
    return True


def _수익률보기(gid: str, v: dict) -> "dict | None":
    """지금 공시(공시일이 같은 것)로 잰 수익률만 — 새 분기가 들어온 뒤 옛 공시로 잰 값을 보이지 않게"""
    r = (store._수익률.get("gurus") or {}).get(gid)
    if not r or r.get("since") != v.get("filed"):
        return None
    return {k: r.get(k) for k in ("since", "asof", "ret", "cover", "spy")}
