"""KOSPI200 선물 — KIS API, 안 되면 yfinance 로 근사."""
from app.core.cache import cache
from app.core.config import settings
from app.core.http import SSL
from app.core.lazy_modules import yf


# ── 국내 선물 (KIS API 또는 yfinance 근사) ─────────────────
async def get_kr_futures() -> list:
    ck = "extra:kr_futures"
    # 빈 목록도 '없다' 는 답이다(아래에서 5분 담는다). 예전엔 `if c := cache.get(ck)` 라 빈 목록을 못 찾은 것으로 보고
    # 대시보드를 부를 때마다(사람마다 1분에 한 번) 다시 받았다 — KIS 키가 있으면 그때마다 KIS 를 불렀다(점검)
    if (c := cache.get(ck)) is not None:
        return c

    futures = []

    # KIS API로 선물 조회 시도
    if settings.KIS_APP_KEY:
        try:
            from app.services.market.kis_service import kis_service
            token = await kis_service._get_token()
            if token:
                import httpx as _httpx
                async with _httpx.AsyncClient(timeout=8, verify=SSL) as cl:
                    # KOSPI200 선물 근월물
                    r = await cl.get(
                        f"{kis_service.base}/uapi/domestic-futureoption/v1/quotations/inquire-futureoption-daily",
                        headers=kis_service._headers(token, "FHKIF03020100"),
                        params={"FID_COND_MRKT_DIV_CODE":"F","FID_INPUT_ISCD":"101V3000"},
                    )
                    o = r.json().get("output1", {})
                    if o.get("stck_prpr"):
                        futures.append({
                            "name":   "KOSPI200 선물",
                            "symbol": "101V3000",
                            "price":  float(o.get("stck_prpr", 0)),
                            "change": float(o.get("prdy_vrss", 0)),
                            "change_rate": float(o.get("prdy_ctrt", 0)),
                        })
        except Exception:
            pass

    # KIS 실패 또는 키 없으면 yfinance 근사 (코스피200 ETF 기반)
    if not futures:
        try:
            import asyncio as _asyncio
            loop = _asyncio.get_running_loop()
            r = await loop.run_in_executor(None, _fetch_futures_yf)
            futures = r
        except Exception:
            pass

    # 아무 데서도 못 받았으면 빈 목록으로 둔다.
    #
    # 예전에는 여기서 만들어 둔 숫자(373.85)를 돌려줬다. _demo 표시가
    # 붙긴 하지만, 화면에 뜨는 순간 사람은 그 숫자를 본다. 금융 화면에서
    # 지어낸 값은 없는 것보다 나쁘다 — 없으면 다른 데서 찾아보지만
    # 있으면 그대로 믿는다. 카드를 안 그리는 편이 옳다.
    #
    # (yfinance 폴백은 사실상 비어 있다. _fetch_futures_yf 의 specs 가
    #  빈 목록이다 — ETF 값을 선물이라고 보여 주는 것이 맞지 않아
    #  일부러 걷어낸 자리다. 즉 선물은 KIS 키가 있어야 나온다.)
    if not futures:
        cache.set(ck, [], 300)      # 없다는 사실도 잠깐 담아 둔다
        return []

    cache.set(ck, futures, 30)
    return futures


def _fetch_futures_yf() -> list:
    """yfinance로 선물 근사 (ETF 사용)"""
    results = []
    specs: list = []  # KOSPI200 ETF, KODEX 레버리지 제거
    for sym, name, unit in specs:
        try:
            t = yf.Ticker(sym)
            h = t.history(period="5d")
            c = h["Close"].dropna()
            if len(c) < 1:
                continue
            curr = float(c.iloc[-1])
            prev = float(c.iloc[-2]) if len(c) >= 2 else curr
            results.append({
                "name":   name,
                "symbol": sym,
                "price":  round(curr, 2),
                "change": round(curr - prev, 2),
                "change_rate": round((curr - prev) / prev * 100, 2) if prev else 0,
                "unit":   unit,
            })
        except Exception:
            continue
    return results
