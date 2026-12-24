"""무거운 선제 캐싱 — 큰 서버에서만 켠다(ENABLE_HEAVY_PREFETCH)."""
import asyncio
import logging
import os

from app.core.cache import cache

from .stocks import POPULAR_KR_CODES, POPULAR_US

log = logging.getLogger(__name__)


# 큰 인스턴스에서만 켜는 선제 캐싱 (기본 끔 — 무료 플랜 메모리 한도 때문)
HEAVY_PREFETCH = os.getenv("ENABLE_HEAVY_PREFETCH", "").lower() in ("1", "true", "yes")


PREFETCH_INDEX_OHLCV = ["SP500", "NASDAQ", "DOW", "KOSPI", "KOSDAQ"]


async def _prefetch_ohlcv_popular():
    """인기 지수 + 종목 OHLCV 선제 캐싱 (startup 후 백그라운드)"""
    from app.services.market.yf_service import yf_service
    loop = asyncio.get_running_loop()
    ok = 0

    # 1) 인기 지수 OHLCV (max 기간)
    for name in PREFETCH_INDEX_OHLCV:
        for period in ("max", "5y"):
            ck = f"idx_ohlcv:{name}:{period}:1d"
            if cache.get(ck):
                continue
            try:
                result = await asyncio.wait_for(
                    loop.run_in_executor(None, yf_service.get_index_ohlcv, name, period, "1d"),
                    timeout=30
                )
                if result:
                    ok += 1
            except Exception:
                pass
            await asyncio.sleep(0.5)

    # 2) 인기 미국 종목 OHLCV (5년)
    for sym in POPULAR_US[:8]:
        ck = f"ohlcv:US:{sym}:max:1d"
        if cache.get(ck) or cache.get(f"ohlcv:US:{sym}:5y:1d"):
            continue
        try:
            result = await asyncio.wait_for(
                loop.run_in_executor(None, yf_service.get_ohlcv, sym, "max", "1d", "US"),
                timeout=20
            )
            if result:
                ok += 1
        except Exception:
            pass
        await asyncio.sleep(0.3)

    # 3) 인기 국내 종목 OHLCV
    for code6 in POPULAR_KR_CODES[:5]:
        sym = f"{code6}.KS"
        ck = f"ohlcv:KR:{sym}:max:1d"
        if cache.get(ck) or cache.get(f"ohlcv:KR:{sym}:5y:1d"):
            continue
        try:
            result = await asyncio.wait_for(
                loop.run_in_executor(None, yf_service.get_ohlcv, sym, "max", "1d", "KR"),
                timeout=20
            )
            if result:
                ok += 1
        except Exception:
            pass
        await asyncio.sleep(0.3)

    log.info(f"OHLCV 선제 캐싱 {ok}개")


async def _prefetch_fundamentals_popular():
    """서버 시작 시 인기 종목 펀더멘털·재무제표 DB 선제 갱신 (DB에 없는 종목만)"""
    from app.services.fundamentals.fundamentals_service import batch_refresh, get_all_fund_symbols
    popular = [(sym, "US") for sym in POPULAR_US] + [(f"{code}.KS", "KR") for code in POPULAR_KR_CODES]
    cached = set(get_all_fund_symbols())
    missing = [(s, m) for s, m in popular if (s, m) not in cached]
    if missing:
        log.info(f"인기 종목 초기 펀더멘털 갱신: {len(missing)}개")
        await batch_refresh(missing)

    # 서버 재시작 직후에도 퀀트 점수 상대평가가 바로 동작하도록 초기 분포 구축
    from app.services.quant.quant_percentile_service import rebuild_all_distributions
    try:
        await rebuild_all_distributions()
    except Exception as e:
        log.warning(f"퀀트 percentile 초기 분포 구축 실패: {e}")


async def refresh_fundamentals_daily():
    """포트폴리오·관심종목·인기종목 펀더멘털 & 재무제표 일괄 갱신"""
    from app.db.database import SessionLocal
    from app.models.stock import PortfolioItem, WatchlistItem
    from app.services.fundamentals.fundamentals_service import batch_refresh, get_all_fund_symbols

    symbols_set: set[tuple[str, str]] = set()

    # 1) 이미 DB에 캐시된 종목 (이전에 조회됐던 모든 종목)
    for sym, mkt in get_all_fund_symbols():
        symbols_set.add((sym, mkt))

    # 2) 포트폴리오·관심종목 (로그인 사용자 데이터)
    db = SessionLocal()
    try:
        for sym, mkt in db.query(PortfolioItem.symbol, PortfolioItem.market).all():
            symbols_set.add((sym, mkt))
        for sym, mkt in db.query(WatchlistItem.symbol, WatchlistItem.market).all():
            symbols_set.add((sym, mkt))
    except Exception:
        pass
    finally:
        db.close()

    # 3) 인기 종목 (항상 최신 유지)
    for sym in POPULAR_US:
        symbols_set.add((sym, "US"))
    for code in POPULAR_KR_CODES:
        symbols_set.add((f"{code}.KS", "KR"))

    log.info(f"일일 펀더멘털·재무제표 갱신 시작 — {len(symbols_set)}개 종목")
    await batch_refresh(list(symbols_set))

    # 펀더멘털이 최신화된 직후 — 퀀트 점수 상대평가용 시장별 백분위 분포도 함께 재계산
    from app.services.quant.quant_percentile_service import rebuild_all_distributions
    try:
        await rebuild_all_distributions()
    except Exception as e:
        log.warning(f"퀀트 percentile 분포 갱신 실패: {e}")
