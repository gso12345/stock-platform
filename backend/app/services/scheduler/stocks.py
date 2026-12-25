"""인기 종목 시세와 미국 순위표 갱신."""
import asyncio
import logging

from app.core import health, memory
from app.core.cache import cache
from app.core.config import settings
from app.services.market.price_fetcher import fetch_naver_stocks, fetch_yf_quotes

log = logging.getLogger(__name__)


POPULAR_US = [
    "AAPL","NVDA","MSFT","AMZN","TSLA","META","GOOGL","AVGO","JPM","V",
    "MA","UNH","AMD","NFLX","COST","HD","BAC","CRM","ORCL","QCOM",
]
POPULAR_KR_CODES = [
    "005930","000660","035420","005380","000270",
    "051910","066570","055550","068270","035720",
]


async def refresh_us_stocks():
    """YF 배치 fetch(volume/market_cap 포함) → Finnhub으로 인기종목 실시간 보강"""
    from app.core.config import settings
    from app.services.market.finnhub_service import finnhub_service
    from app.services.market.yf_service.symbols import SP500_SYMBOLS

    all_syms = list(dict.fromkeys(POPULAR_US + SP500_SYMBOLS))
    BATCH = 100  # YF 요청당 최대 종목 수

    # 표에 쌓기 전에 DB 에 남긴 마지막 해외 순위부터 깐다(프로세스당 한 번 —
    # ranking_service.refresh_us_rows 참고)
    try:
        from app.services.market.ranking_service import 나스닥_챙기기, 해외_전종목_깔기, 해외순위_사진_불러오기
        await asyncio.to_thread(해외순위_사진_불러오기)
        await asyncio.to_thread(해외_전종목_깔기)
        await asyncio.to_thread(나스닥_챙기기)
    except Exception as e:
        log.debug("해외 순위 사진 깔기 실패: %s", type(e).__name__)

    # YF 배치 fetch: 전체 종목 volume + market_cap + name
    ok_yf = 0
    for i in range(0, len(all_syms), BATCH):
        batch = all_syms[i:i + BATCH]
        try:
            yf_data = await fetch_yf_quotes(batch)
            for sym in batch:
                q = yf_data.get(sym)
                if q and q.get("price"):
                    q["symbol"] = sym
                    # 야후 일괄 시세가 막혀 spark 로 받으면 시가총액이 안 온다 —
                    # 알던 값을 남긴다(ranking_service._시세_담기 와 같은 까닭)
                    if not q.get("market_cap"):
                        q["market_cap"] = (cache.get_stale(f"price:{sym}") or {}).get("market_cap") or 0
                    # 이 갱신은 5분마다 도는데 수명이 120초였다. 즉 5분 중
                    # 3분은 캐시가 비어 있었고, 지난 값 보관함은 400칸뿐이라
                    # 미국 종목 335개가 금방 밀려났다 — 순위가 비던 원인이다
                    cache.set(f"price:{sym}", q, 330)
                    ok_yf += 1
        except Exception as e:
            log.debug(f"YF 배치 fetch 실패: {e}")
        await asyncio.sleep(0.5)  # 배치 간 간격
    log.info(f"미국 종목(YF) {ok_yf}/{len(all_syms)}개 갱신")

    # market_cap=0인 인기종목은 배치 재조회 (sequential fast_info보다 훨씬 빠름)
    needs_mc = [s for s in POPULAR_US
                if not (cache.get(f"price:{s}") or {}).get("market_cap")]
    if needs_mc:
        try:
            retry_data = await fetch_yf_quotes(needs_mc)
            for sym, q in retry_data.items():
                existing = cache.get(f"price:{sym}") or cache.get_stale(f"price:{sym}") or {}
                if q.get("market_cap") or q.get("volume"):
                    merged = {**existing, **{k: v for k, v in q.items() if v}}
                    cache.set(f"price:{sym}", merged, 120)
            log.info(f"미국 인기종목 market_cap 배치 재조회 {len(retry_data)}개")
        except Exception:
            pass

    # Finnhub: POPULAR_US 병렬 보강 (직렬 0.5초×20 → 병렬 1회)
    if settings.FINNHUB_API_KEY:
        loop = asyncio.get_running_loop()

        async def _fh_one(sym: str):
            try:
                q = await asyncio.wait_for(loop.run_in_executor(None, finnhub_service.get_quote, sym), timeout=8)
                if q and q.get("price"):
                    existing = cache.get(f"price:{sym}") or {}
                    merged = {**existing, **q, "symbol": sym}
                    for field in ("volume", "market_cap", "name"):
                        if existing.get(field):
                            merged[field] = existing[field]
                    cache.set(f"price:{sym}", merged, 360)
                    return True
            except Exception:
                pass
            return False
        results = await asyncio.gather(*[_fh_one(s) for s in POPULAR_US], return_exceptions=True)
        ok_fh = sum(1 for r in results if r is True)
        log.info(f"미국 종목(Finnhub 병렬 보강) {ok_fh}/{len(POPULAR_US)}개")

    # 방금 받은 값을 순위표에 바로 쌓는다. 장중에는 이 갱신(5분)이 인기·
    # S&P500 의 가장 새 값인데, 예전에는 표가 만료될 때(15분)까지 순위에
    # 안 들어갔다. 워커 스레드에서 — 1만 줄을 쌓고 줄 세우는 2초 동안 이벤트 루프가
    # 멈춰 그사이 들어온 모든 요청이 기다렸다
    try:
        from app.services.market.ranking_service import 미국표_다시쌓기
        await asyncio.to_thread(미국표_다시쌓기)
    except Exception as e:
        log.debug("미국 순위표 쌓기 실패: %s", type(e).__name__)

    return ok_yf


async def _미국순위표_돌리기() -> None:
    """미국 순위표 한 회차(주기 갱신). 메모리 여유가 없어 건너뛰면 그것도
    관리자 화면 '해외 순위표' 줄에 남긴다 — 여유가 늘 모자라면 해외 순위가
    영영 안 서는데, 건너뛴 기록이 로그에만 있어 화면에서는 알 수 없었다."""
    if not memory.has_headroom("미국 순위표(주기 갱신)", 더쓸mb=20):
        health.record_fail("해외 순위표", f"메모리 여유가 없어 건너뜀 "
                           f"({memory.rss_mb() or 0:.0f}MB / {memory.MEMORY_LIMIT_MB}MB)")
        return
    try:
        from app.services.market.ranking_service import refresh_us_rows
        await refresh_us_rows()
    except Exception as e:
        log.warning("미국 순위표 갱신 실패: %s", type(e).__name__)


async def refresh_kr_stocks():
    """네이버 금융으로 국내 종목 갱신"""
    # KIS API 우선
    if settings.KIS_APP_KEY:
        from app.services.market.kis_service import kis_service
        ok_kis = 0
        for code6 in POPULAR_KR_CODES:
            try:
                r = await asyncio.wait_for(kis_service.get_price(code6), timeout=8)
                if r and r.get("price"):
                    sym_ks = f"{code6}.KS"
                    cache.set(f"price:{sym_ks}", {**r, "symbol": sym_ks}, 30)
                    cache.set(f"price:{code6}", {**r, "symbol": code6}, 30)
                    ok_kis += 1
            except Exception:
                pass
            await asyncio.sleep(0.3)
        log.info(f"국내 종목(KIS) {ok_kis}/{len(POPULAR_KR_CODES)}개 갱신")
        if ok_kis > 5:
            return ok_kis

    # 네이버 금융 폴백
    naver_data = await fetch_naver_stocks(POPULAR_KR_CODES)
    ok = 0
    for code6, q in naver_data.items():
        sym_ks = f"{code6}.KS"
        cache.set(f"price:{sym_ks}", q, 360)
        cache.set(f"price:{code6}", q, 360)
        ok += 1
    log.info(f"국내 종목(네이버) {ok}/{len(POPULAR_KR_CODES)}개 갱신")
    return ok
