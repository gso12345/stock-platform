"""spark — 열쇠(crumb) 없이 되는 여러 종목 시세와 1년 종가.

_spark_막힌때·_spark_판 은 바뀐다 — 들여오지 말고 yahoo_spark._spark_판 처럼 거쳐 읽는다."""
import logging
import os
import time

import httpx

from app.core.http import SSL
from app.core.utils import safe_float as _safe

from .yahoo_base import YF_HEADERS, _yf_base

log = logging.getLogger(__name__)


# ── spark — crumb 없이 되는 여러 종목 시세 ─────────────────────
#: 한 번에 묻는 종목 수. spark 는 v7/quote 보다 한 번에 받는 수가 작다
SPARK_BATCH = int(os.getenv("YF_SPARK_BATCH", 20))
#: spark 도 막혔으면 이만큼 쉬었다가 다시 묻는다(초). 안 그러면 막힌 동안
#: 순위표 훑기 한 번에 헛요청이 일흔 개씩 나간다
SPARK_REST_SEC = int(os.getenv("YF_SPARK_REST_SEC", 300))
_spark_막힌때 = 0.0
#: 지금 쓰는 spark 주소(v7 · v8). 어느 쪽이 될지 여기서는 확인할 수 없어서,
#: 첫 묶음이 빈손이면 다른 쪽을 한 번 찔러 보고 된 쪽을 기억한다
_spark_판 = "v7"


async def _spark_묻기(cl, 판: str, 묶음: list[str]) -> tuple[dict, bool]:
    """spark 한 번 → (받은 시세, 막혔나). 막힘은 거절·한도 초과·서버 오류·
    연결 실패다. 200 인데 비었거나 404 면 없는 종목일 수 있어 막힘이 아니다."""
    try:
        r = await cl.get(
            f"https://{_yf_base()}.finance.yahoo.com/{판}/finance/spark",
            params={"symbols": ",".join(묶음), "range": "1d", "interval": "1d"})
    except Exception as e:
        log.debug("YF spark(%s) 실패: %s", 판, type(e).__name__)
        return {}, True
    if r.status_code != 200:
        return {}, r.status_code in (401, 403, 429) or r.status_code >= 500
    try:
        return _parse_yf_spark(r.json()), False
    except Exception:
        return {}, False


async def _fetch_yf_spark(symbols: list[str]) -> dict[str, dict]:
    global _spark_막힌때, _spark_판
    if time.time() - _spark_막힌때 < SPARK_REST_SEC:
        return {}
    out: dict[str, dict] = {}
    try:
        async with httpx.AsyncClient(timeout=12, headers=YF_HEADERS, verify=SSL) as cl:
            for i in range(0, len(symbols), SPARK_BATCH):
                묶음 = symbols[i:i + SPARK_BATCH]
                받음, 막힘 = await _spark_묻기(cl, _spark_판, 묶음)
                if not 받음 and i == 0:
                    다른판 = "v8" if _spark_판 == "v7" else "v7"
                    받음, 막힘2 = await _spark_묻기(cl, 다른판, 묶음)
                    if 받음:
                        _spark_판 = 다른판
                    else:
                        # 첫 묶음이 두 주소 모두 빈손이면 이번 회차는 그만 —
                        # 나머지도 같다. 막혔거나 여러 종목을 물었는데 하나도
                        # 안 왔으면 한동안 쉰다(한두 종목이면 없는 종목일 수 있다)
                        if 막힘 or 막힘2 or len(묶음) >= 5:
                            _spark_막힌때 = time.time()
                        return {}
                out.update(받음)
    except Exception as e:
        log.debug("YF spark 연결 실패: %s", type(e).__name__)
    return out


def _parse_yf_spark(j) -> dict[str, dict]:
    """spark 응답 → 우리 시세 모양. 두 가지 모양을 다 읽는다.

    v7: {"spark": {"result": [{"symbol", "response": [{"meta": {...}, "indicators"}]}]}}
    v8: {"AAPL": {"symbol", "close": [...], "timestamp": [...], "previousClose"}}
    시가총액은 어느 쪽에도 없어서 아예 안 싣는다 — 0 으로 실으면 다른 데서
    알던 값을 덮어쓴다."""
    out: dict[str, dict] = {}
    if not isinstance(j, dict):
        return out
    줄들 = []
    if isinstance(j.get("spark"), dict):
        for item in j["spark"].get("result") or []:
            if not isinstance(item, dict):
                continue
            resp = (item.get("response") or [{}])[0] or {}
            meta = resp.get("meta") or {}
            # 현재가가 meta 에 없으면 마지막 종가로
            종가들 = [c for c in ((((resp.get("indicators") or {}).get("quote") or [{}])[0] or {})
                                 .get("close") or []) if c is not None]
            줄들.append({
                "symbol": meta.get("symbol") or item.get("symbol"),
                "price": _safe(meta.get("regularMarketPrice")) or (_safe(종가들[-1]) if 종가들 else None),
                "prev": _safe(meta.get("chartPreviousClose")) or _safe(meta.get("previousClose")),
                "time": meta.get("regularMarketTime"),
                "volume": meta.get("regularMarketVolume"),
                "name": meta.get("longName") or meta.get("shortName"),
                "currency": meta.get("currency"),
            })
    else:
        for sym, v in j.items():
            if not isinstance(v, dict):
                continue
            종가들 = [c for c in (v.get("close") or []) if c is not None]
            시각들 = [t for t in (v.get("timestamp") or []) if t is not None]
            줄들.append({
                "symbol": v.get("symbol") or sym,
                "price": _safe(종가들[-1]) if 종가들 else None,
                "prev": _safe(v.get("previousClose")) or _safe(v.get("chartPreviousClose")),
                "time": 시각들[-1] if 시각들 else None,
                "volume": None, "name": None, "currency": None,
            })
    for z in 줄들:
        sym, price, prev = z["symbol"], z["price"], z["prev"]
        if not sym or not price:
            continue
        변동 = round(price - prev, 4) if prev else 0.0
        q = {
            "symbol": sym,
            "name": z["name"] or sym,
            "price": price,
            "prev_close": prev,
            "change": 변동,
            "change_rate": round(변동 / prev * 100, 4) if prev else 0.0,
            "currency": z["currency"] or "USD",
            "regular_time": int(_safe(z["time"]) or 0),
        }
        if z["volume"]:
            q["volume"] = int(z["volume"])
        out[sym] = q
    return out


def 종가들_읽기(j) -> dict[str, list[float]]:
    """spark 응답 → {종목: 종가들(오래된 날부터)}. _parse_yf_spark 와 같은 두 모양(v7·v8)을 읽는다"""
    out: dict[str, list[float]] = {}
    if not isinstance(j, dict):
        return out
    if isinstance(j.get("spark"), dict):
        for item in j["spark"].get("result") or []:
            if not isinstance(item, dict):
                continue
            resp = (item.get("response") or [{}])[0] or {}
            sym = (resp.get("meta") or {}).get("symbol") or item.get("symbol")
            닫힘 = ((((resp.get("indicators") or {}).get("quote") or [{}])[0] or {}).get("close") or [])
            값들 = [float(c) for c in 닫힘 if isinstance(c, (int, float)) and c > 0]
            if sym and 값들:
                out[str(sym)] = 값들
    else:
        for sym, v in j.items():
            if isinstance(v, dict):
                값들 = [float(c) for c in (v.get("close") or []) if isinstance(c, (int, float)) and c > 0]
                if 값들:
                    out[str(v.get("symbol") or sym)] = 값들
    return out


def 날짜종가들_읽기(j) -> dict[str, list[tuple[int, float]]]:
    """spark 응답 → {종목: [(유닉스 초, 종가)](오래된 날부터)}. 종가들_읽기 와 같되 날을 남긴다(투자 대가 공시 뒤
    수익률 — 공시한 날의 종가를 찾아야 한다). 종가가 빈 날은 뺀다"""
    out: dict[str, list[tuple[int, float]]] = {}
    if not isinstance(j, dict):
        return out

    def 짝(시각들, 닫힘) -> list[tuple[int, float]]:
        return [(int(t), float(c)) for t, c in zip(시각들 or [], 닫힘 or [])
                if isinstance(t, (int, float)) and isinstance(c, (int, float)) and c > 0]
    if isinstance(j.get("spark"), dict):
        for item in j["spark"].get("result") or []:
            if not isinstance(item, dict):
                continue
            resp = (item.get("response") or [{}])[0] or {}
            sym = (resp.get("meta") or {}).get("symbol") or item.get("symbol")
            닫힘 = ((((resp.get("indicators") or {}).get("quote") or [{}])[0] or {}).get("close") or [])
            값들 = 짝(resp.get("timestamp"), 닫힘)
            if sym and 값들:
                out[str(sym)] = 값들
    else:
        for sym, v in j.items():
            if isinstance(v, dict):
                값들 = 짝(v.get("timestamp"), v.get("close"))
                if 값들:
                    out[str(v.get("symbol") or sym)] = 값들
    return out


async def fetch_yf_closes(symbols: list[str], 기간: str = "1y", 읽기=종가들_읽기, 간격: str = "1d") -> dict:
    """여러 종목의 종가(spark — crumb 없이 되는 길). 스크리닝이 주요 종목 밖의 전 종목에 52주 고저·
    기간 수익률·RSI(1년 일별)와 베타(다섯 해 월별)를 내려고 부른다. spark 가 막혀 쉬는 중이면(_spark_막힌때) 묻지 않는다.
    읽기: 응답을 읽는 함수 — 날까지 남기려면 날짜종가들_읽기. 간격: "1d" 는 일별, "1mo" 는 월별"""
    global _spark_막힌때, _spark_판
    if not symbols or time.time() - _spark_막힌때 < SPARK_REST_SEC:
        return {}
    out: dict[str, list[float]] = {}
    async with httpx.AsyncClient(timeout=20, headers=YF_HEADERS, verify=SSL) as cl:
        for i in range(0, len(symbols), SPARK_BATCH):
            묶음 = symbols[i:i + SPARK_BATCH]
            for 판 in (_spark_판, "v8" if _spark_판 == "v7" else "v7"):
                try:
                    r = await cl.get(f"https://{_yf_base()}.finance.yahoo.com/{판}/finance/spark",
                                     params={"symbols": ",".join(묶음), "range": 기간, "interval": 간격})
                except Exception as e:
                    log.debug("YF spark 종가(%s) 실패: %s", 판, type(e).__name__)
                    continue
                if r.status_code in (401, 403, 429):
                    _spark_막힌때 = time.time()
                    return out
                try:
                    받음 = 읽기(r.json()) if r.status_code == 200 else {}
                except ValueError:
                    받음 = {}
                if 받음:
                    _spark_판 = 판
                    out.update(받음)
                    break
    return out
