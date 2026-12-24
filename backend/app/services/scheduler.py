"""
백그라운드 데이터 갱신 스케줄러
- 한국: 네이버 금융 Polling API
- 미국: Yahoo Finance v7 멀티쿼트
"""
import asyncio
import logging
import os
import re
import time
from datetime import datetime
from app.core.cache import cache
from app.services.market.price_fetcher import (
    fetch_naver_indices, fetch_naver_stocks, fetch_naver_prices_light,
    fetch_yf_quotes, fetch_yf_quotes_with_fallback, fetch_yf_index_quotes, fetch_pykrx_index,
)
from app.services.market import market_hours, watched
from app.core import memory, activity, health
from app.core.config import settings

log = logging.getLogger(__name__)

# 큰 인스턴스에서만 켜는 선제 캐싱 (기본 끔 — 무료 플랜 메모리 한도 때문)
HEAVY_PREFETCH = os.getenv("ENABLE_HEAVY_PREFETCH", "").lower() in ("1", "true", "yes")

# 마지막 요청이 이 시간을 넘으면 주기 갱신을 멈춘다.
# 값을 미리 받아둬 봐야 아무도 안 보고, 그 사이 CPU만 쓴다.
IDLE_PAUSE_SEC = int(os.getenv("IDLE_PAUSE_SEC", 600))

# 코스닥150 을 뺐다.
#
# 네 원천(네이버·야후·pykrx·KIS)이 전부 실패했다. 네이버 모바일 API 는
# 코드 후보 다섯을 다 걸어도 HTTP 409 를 주고, 야후 ^KQ150 도 값을 안 준다.
# 화면에는 몇 달 동안 0 또는 빈 카드로 떠 있었다.
#
# 안 되는 것을 목록에 남겨 두는 건 그냥 낭비가 아니다 — 지수 갱신은
# gather 로 묶여 있어서, 안 되는 하나가 매 회차 네 원천을 순서대로
# 두드리는 동안 나머지 셋도 함께 기다린다.
# 뒤의 둘은 후보다 — 되는지 확인 못 했다. 안 되면 price_fetcher 의
# 백오프가 다섯 회차 안에 물러나게 하고, 관리자 화면에 이유가 남는다.
KR_INDICES = ["KOSPI","KOSDAQ","KOSPI200","KOSPI100"]
US_INDICES = ["SP500","NASDAQ","DOW","SOX","RUSSELL"]

KR_INDEX_DISPLAY = {
    "KOSPI":"코스피","KOSDAQ":"코스닥","KOSPI200":"코스피 200",
    "KOSPI100":"코스피 100",
}
US_INDEX_YF = {
    "SP500":"^GSPC","NASDAQ":"^IXIC","DOW":"^DJI","SOX":"^SOX","RUSSELL":"^RUT",
}
US_INDEX_DISPLAY = {
    "SP500":"S&P 500","NASDAQ":"나스닥 종합","DOW":"다우 산업","SOX":"필라델피아 반도체","RUSSELL":"러셀 2000",
}

POPULAR_US = [
    "AAPL","NVDA","MSFT","AMZN","TSLA","META","GOOGL","AVGO","JPM","V",
    "MA","UNH","AMD","NFLX","COST","HD","BAC","CRM","ORCL","QCOM",
]
POPULAR_KR_CODES = [
    "005930","000660","035420","005380","000270",
    "051910","066570","055550","068270","035720",
]



def _한번에_하나(함수):
    """같은 갱신이 이미 돌고 있으면 새로 시작하지 않고 그것을 같이 기다린다.

    지수 갱신을 부르는 곳이 넷이다 — 시작 프리페치, 주기 갱신, 그리고
    대시보드가 캐시가 비었을 때 배경에서 부르는 것(국내·해외 따로).
    서버가 깨어난 직후에는 이들이 거의 같은 순간에 불러, 같은 지수를
    네이버·야후에 두세 번씩 동시에 물었다.

    shield 로 감싼다 — 기다리던 쪽이 시한에 걸려 취소돼도, 먼저 시작한
    갱신까지 같이 죽으면 안 된다(다른 사람이 그 결과를 기다리고 있다).
    검사는 asyncio.run 을 여러 번 돌리므로, 다른 루프에서 시작된 것은
    같이 기다리지 않는다."""
    진행중: dict = {}

    async def 감싼(*a, **k):
        t = 진행중.get("일")
        if t is None or t.done() or t.get_loop() is not asyncio.get_running_loop():
            t = asyncio.ensure_future(함수(*a, **k))
            진행중["일"] = t
        return await asyncio.shield(t)

    감싼.__name__ = 함수.__name__
    감싼.__doc__ = 함수.__doc__
    감싼.__wrapped__ = 함수
    return 감싼


@_한번에_하나
async def refresh_kr_indices():
    """네이버 금융으로 국내 지수 갱신"""
    from app.services.market.yf_service import yf_service
    naver_data = await fetch_naver_indices()
    ok = 0
    resolved = set()
    # 지수마다 '어느 원천이 됐는지' 를 들고 간다.
    #
    # 코스닥150 이 화면에 0 으로 떠 있었는데(그래서 결국 뺐다),
    # 기록이 "3/4개" 한 줄뿐이라
    # 어느 지수가 왜 안 되는지 알 수가 없었다. 뉴스 때와 똑같은 상황이다 —
    # 조회 경로가 넷이나 되니(네이버·야후·pykrx·KIS) 어디까지 갔다가
    # 무엇 때문에 멈췄는지가 있어야 고칠 수 있다.
    원천: dict[str, str] = {}
    for name in KR_INDICES:
        if name in naver_data:
            cache.set(f"idx:{name}", naver_data[name], 30)
            ok += 1
            resolved.add(name)
            원천[name] = "네이버"

    # Naver에서 가져오지 못한 지수는 Yahoo Finance async로 보완 (빠름)
    failed = [n for n in KR_INDICES if n not in resolved]
    if failed:
        from app.services.market.yf_service.symbols import INDEX_SYMBOLS, INDEX_NAMES
        yf_syms = [INDEX_SYMBOLS.get(n, n) for n in failed]
        try:
            yf_data = await asyncio.wait_for(fetch_yf_quotes(yf_syms), timeout=8)
            for name in list(failed):
                sym = INDEX_SYMBOLS.get(name, name)
                if q := yf_data.get(sym):
                    entry = {
                        "index": name,
                        "name":  INDEX_NAMES.get(name, name),
                        "value": q["price"],
                        "change": q["change"],
                        "change_rate": q["change_rate"],
                    }
                    cache.set(f"idx:{name}", entry, 60)
                    ok += 1
                    resolved.add(name)
                    원천[name] = "야후"
                    failed.remove(name)
        except Exception:
            pass

    # 그래도 안 된 지수는 yfinance 동기 함수로 보완
    for name in [n for n in KR_INDICES if n not in resolved]:
        try:
            loop = asyncio.get_running_loop()
            result = await asyncio.wait_for(
                loop.run_in_executor(None, yf_service.get_market_index, name),
                timeout=8,
            )
            if result and result.get("value", 0) > 0:
                cache.set(f"idx:{name}", result, 60)
                ok += 1
                resolved.add(name)
                원천[name] = "야후(동기)"
        except Exception:
            pass

    # Naver/yfinance 모두 실패한 지수는 pykrx(KRX 공식 데이터)로 보완
    # (네이버 내부 코드 추정이나 야후 심볼이 실제와 다를 때)
    still_failed = [n for n in KR_INDICES if n not in resolved]
    for name in still_failed:
        try:
            loop = asyncio.get_running_loop()
            result = await asyncio.wait_for(
                loop.run_in_executor(None, fetch_pykrx_index, name),
                timeout=25,
            )
            if result and result.get("value", 0) > 0:
                cache.set(f"idx:{name}", result, 60)
                ok += 1
                resolved.add(name)
                원천[name] = "KRX(pykrx)"
        except Exception:
            pass

    # KIS API 보강
    if settings.KIS_APP_KEY:
        from app.services.market.kis_service import kis_service
        KIS_MAP = {"KOSPI":"0001","KOSDAQ":"1001","KOSPI200":"2001"}
        for name, code in KIS_MAP.items():
            if name in resolved:
                continue  # 이미 다른 소스로 갱신됨
            try:
                r = await asyncio.wait_for(
                    kis_service.get_index(code, name, KR_INDEX_DISPLAY[name]), timeout=8
                )
                if r and r.get("value", 0) > 0:
                    cache.set(f"idx:{name}", r, 30)
                    ok += 1
                    resolved.add(name)
                    원천[name] = "KIS"
            except Exception:
                pass

    # 지수마다 따로 남긴다. 묶음 한 줄("3/4개")로는 어느 것이 왜 안 되는지
    # 알 수 없어서 그때 코스닥150 이 0 으로 떠 있는 걸 한참 못 찾았다.
    from app.services.market.price_fetcher import _네이버_지수_실패이유
    for name in KR_INDICES:
        if name in resolved:
            health.record_ok(f"지수:{name}", None, 원천.get(name, ""))
        else:
            이유 = _네이버_지수_실패이유.get(name) or "원인 미상"
            health.record_fail(f"지수:{name}", f"네 곳 모두 실패 — 네이버: {이유}")

    # 받아온 값 자체가 이상한지도 본다.
    #
    # '조회 성공' 과 '값이 맞다' 는 다른 이야기다. 코스닥150 은 0 을 받아
    # 들고도 성공으로 세어졌고, 그래서 화면에 0 이 떴다.
    try:
        from app.core import sanity
        받은값 = [cache.get(f"idx:{n}") or cache.get_stale(f"idx:{n}") for n in KR_INDICES]
        sanity.지수_확인([x for x in 받은값 if x])
        for x in 받은값:
            if x:
                sanity.움직이는지_확인(f"지수:{x.get('index')}", x.get("value"))
    except Exception as e:
        log.debug("지수 이상값 확인 건너뜀: %s", type(e).__name__)

    if ok:
        안된것 = [n for n in KR_INDICES if n not in resolved]
        상세 = f"{ok}/{len(KR_INDICES)}개"
        if 안된것:
            상세 += f" · 실패 {', '.join(안된것)}"
        health.record_ok("국내 지수", None, 상세)
    else:
        health.record_fail("국내 지수", "전부 실패")
    log.info(f"국내 지수 {ok}/{len(KR_INDICES)}개 갱신")
    return ok


@_한번에_하나
async def refresh_us_indices():
    """미국 지수 갱신 — YF v7 → yfinance fast_info 폴백"""
    from app.core.lazy_modules import yf

    yf_symbols = list(US_INDEX_YF.values())
    data = await fetch_yf_index_quotes(yf_symbols)
    ok = 0

    for name, yf_sym in US_INDEX_YF.items():
        q = data.get(yf_sym)
        if q and q.get("price", 0) > 0:
            entry = {
                "index": name,
                "name":  US_INDEX_DISPLAY.get(name, name),
                "value": round(q["price"], 2),
                "change": round(q["change"], 2),
                "change_rate": round(q["change_rate"], 2),
            }
            cache.set(f"idx:{name}", entry, 60)
            ok += 1
            continue

        # YF v7 실패 시 fast_info → history 순으로 시도
        try:
            loop = asyncio.get_running_loop()
            def _fast(sym):
                # 1차: fast_info
                try:
                    fi = yf.Ticker(sym).fast_info
                    price = float(getattr(fi, "last_price", 0) or 0)
                    prev  = float(getattr(fi, "previous_close", 0) or 0)
                    if price > 0:
                        chg = round(price - prev, 2)
                        chgr = round(chg / prev * 100, 2) if prev else 0
                        return price, chg, chgr
                except Exception:
                    pass
                # 2차: history (fast_info 실패 시)
                try:
                    hist = yf.Ticker(sym).history(period="2d", interval="1d")
                    if not hist.empty and len(hist) >= 1:
                        price = float(hist["Close"].iloc[-1])
                        prev  = float(hist["Close"].iloc[-2]) if len(hist) >= 2 else price
                        chg   = round(price - prev, 2)
                        chgr  = round(chg / prev * 100, 2) if prev else 0
                        return price, chg, chgr
                except Exception:
                    pass
                return None, None, None

            price, chg, chgr = await asyncio.wait_for(
                loop.run_in_executor(None, _fast, yf_sym), timeout=12
            )
            if price:
                entry = {
                    "index": name,
                    "name":  US_INDEX_DISPLAY.get(name, name),
                    "value": round(price, 2),
                    "change": chg,
                    "change_rate": chgr,
                }
                cache.set(f"idx:{name}", entry, 60)
                ok += 1
        except Exception:
            pass

    if ok:
        health.record_ok("미국 지수", None, f"{ok}/{len(US_INDICES)}개")
    else:
        health.record_fail("미국 지수", "전부 실패")
    log.info(f"미국 지수 {ok}/{len(US_INDICES)}개 갱신")
    return ok


async def refresh_us_stocks():
    """YF 배치 fetch(volume/market_cap 포함) → Finnhub으로 인기종목 실시간 보강"""
    from app.services.market.finnhub_service import finnhub_service
    from app.services.market.yf_service.symbols import SP500_SYMBOLS
    from app.core.config import settings

    all_syms = list(dict.fromkeys(POPULAR_US + SP500_SYMBOLS))
    BATCH = 100  # YF 요청당 최대 종목 수

    # 표에 쌓기 전에 DB 에 남긴 마지막 해외 순위부터 깐다(프로세스당 한 번 —
    # ranking_service.refresh_us_rows 참고)
    try:
        from app.services.market.ranking_service import 해외_전종목_깔기, 해외순위_사진_불러오기, 나스닥_챙기기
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
    if not memory.has_headroom("미국 순위표"):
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


#: 배당 미리 채우기 — 한 회차에 몇 종목까지.
#
#  0.15 CPU 서버다. 전 사용자 보유 종목이 수백 개일 수 있는데 한 번에
#  다 돌면 그 시간 내내 사람이 보낸 요청이 밀린다. 조금씩 나눠 채우고
#  다음 회차가 이어받는다 — 배당은 하루 단위로 바뀌는 값이라 급할 것이 없다.
배당_한회차 = 20

#: 배당 미리 채우기 동시 개수. 바깥을 기다리는 일이라 겹쳐도 CPU 를
#  거의 안 쓰지만, 스레드마다 메모리가 붙으므로 낮게 잡는다(512MB 다).
배당_동시 = 4


async def 배당_미리채우기() -> int:
    """보유·관심 종목의 배당을 **사람이 열기 전에** 받아 둔다.

    ── 왜 ──────────────────────────────────────────────────

    배당 달력은 캐시가 비어 있으면 그 자리에서 종목마다 야후에 물어본다.
    한 요청에 12종목까지 묶고 6개씩 겹쳐 받는데도 **첫 조회가 2.4초**다
    (실측). 그리고 그건 첫 사람 한 명이 아니라, 캐시가 24시간마다 비므로
    **날마다 처음 여는 사람**이 문다.

    시세도 한때 이렇게 미리 받았다(refresh_held_symbols — 지금은 보는 종목·알림 종목만
    받는다). 배당은 하루 단위로 바뀌는 값이라 미리 받아 두기에 딱 맞는
    종류다 — 미리 받아도 낡지 않는다.

    ── 조심한 것 ───────────────────────────────────────────

    · **이미 있는 것은 건드리지 않는다.** 캐시에 있든 '빈손' 표시가
      있든 넘어간다. 안 그러면 무배당 종목(성장주가 대부분이다)을
      회차마다 다시 물어보게 된다.
    · **쉬는 종목도 건너뛴다.** 계속 실패하는 심볼 하나가 회차마다
      칸을 다 먹으면 나머지가 영영 안 채워진다.
    · **조금씩 나눠서** 한다(배당_한회차). 한 번에 다 돌면 그 시간 내내
      사람 요청이 밀린다.

    돌려주는 값은 이번 회차에 새로 채운 종목 수다.
    """
    from app.db.database import SessionLocal
    from app.models.stock import PortfolioItem, WatchlistItem
    from app.services.portfolio import dividend_service as DV
    from app.core.fetchcache import 빈손인가

    db = SessionLocal()
    try:
        rows = set(db.query(PortfolioItem.symbol, PortfolioItem.market).all())
        rows |= set(db.query(WatchlistItem.symbol, WatchlistItem.market).all())
    finally:
        db.close()

    받을것 = []
    for sym, mkt in rows:
        if not sym or not mkt:
            continue
        ck = f"div:{mkt}:{sym}"
        if cache.get(ck) is not None or cache.get_stale(ck) is not None:
            continue                      # 이미 있다
        if 빈손인가(ck) or DV.쉼.쉬는가(ck):
            continue                      # 답이 이미 나왔거나 쉬는 중
        받을것.append((sym, mkt))
        if len(받을것) >= 배당_한회차:
            break

    if not 받을것:
        return 0

    loop = asyncio.get_running_loop()
    받은수 = 0
    for i in range(0, len(받을것), 배당_동시):
        묶음 = 받을것[i:i + 배당_동시]
        결과 = await asyncio.gather(
            *[loop.run_in_executor(None, DV.한종목, s, m, True) for s, m in 묶음],
            return_exceptions=True,
        )
        받은수 += sum(1 for r in 결과 if isinstance(r, dict) and r)
        await asyncio.sleep(0.3)          # 바깥에 몰아치지 않는다
    log.info("배당 미리 채우기: %d/%d개", 받은수, len(받을것))
    return 받은수


# ── 지금 보고 있는 종목만 빠르게 갱신 ──────────────────────
#
# 예전에는 모든 사용자의 보유·관심종목을 5분마다 통째로 갱신했다. 그래서
# WebSocket이 30초마다 값을 밀어도 실제 숫자는 5분에 한 번만 바뀌었다
# (같은 값이 10~14번 반복 전송됐다).
#
# 지금은 WebSocket이 열려 있는 종목 = 누군가 화면에서 보고 있는 종목만
# 갱신한다. 대상이 수십 개로 줄어드는 대신 주기를 장중 15초까지 당길 수 있다.
# 아무도 안 보고 있으면 아무것도 하지 않는다.

_WATCH_TTL_MULTIPLIER = 3   # TTL = 주기 × 3 (한두 번 실패해도 만료되지 않게)


def _국내시세_담기(code6: str, q: dict, ttl: int) -> None:
    """가격만 새로 받았으므로 기존 값(시가총액·PER 등) 위에 덮어쓴다 — 꼬리 없는 것·.KS·.KQ 셋 다"""
    for key in (code6, f"{code6}.KS", f"{code6}.KQ"):
        prev = cache.get_stale(f"price:{key}") or {}
        cache.set(f"price:{key}", {**prev, **q, "symbol": prev.get("symbol") or q["symbol"]}, ttl)


def _해외시세_담기(sym: str, q: dict, ttl: int) -> bool:
    """빈 칸(None)으로 알던 값을 지우지 않는다. 가격이 없으면 안 담고 False"""
    if not q.get("price"):
        return False
    prev = cache.get_stale(f"price:{sym}") or {}
    cache.set(f"price:{sym}", {**prev, **{k: v for k, v in q.items() if v is not None}}, ttl)
    return True


async def _refresh_watched_once() -> tuple[int, int]:
    """보고 있는 종목을 한 번 갱신하고 (성공, 시도) 를 돌려준다"""
    pairs = watched.snapshot()
    if not pairs:
        return 0, 0

    kr_codes = sorted({s.replace(".KS", "").replace(".KQ", "") for s, m in pairs if m == "KR"})
    us_syms  = sorted({s for s, m in pairs if m != "KR"})

    # 국내는 종목당 1요청, 미국은 배치 1회로 끝나므로 국내 종목 수가 비용을 좌우한다
    interval = market_hours.refresh_interval(
        ([market_hours.kr_session()] if kr_codes else []) +
        ([market_hours.us_session()] if us_syms else []),
        symbol_count=len(kr_codes),
    )
    ttl = max(60, interval * _WATCH_TTL_MULTIPLIER)
    ok = 0

    if kr_codes:
        try:
            _t = time.monotonic()
            data = await fetch_naver_prices_light(kr_codes)
            if data:
                health.record_ok("네이버 시세", (time.monotonic() - _t) * 1000, f"{len(data)}/{len(kr_codes)}종목")
            else:
                health.record_fail("네이버 시세", f"{len(kr_codes)}종목 모두 실패")
            for code6, q in data.items():
                _국내시세_담기(code6, q, ttl)
                ok += 1
            if len(data) < len(kr_codes):
                log.warning(f"실시간 국내 시세 일부 실패: {len(data)}/{len(kr_codes)}")
        except Exception as e:
            health.record_fail("네이버 시세", f"{type(e).__name__}: {e}")
            log.warning(f"실시간 국내 시세 갱신 실패: {type(e).__name__}: {e}")

    if us_syms:
        try:
            _t = time.monotonic()
            # 배치가 막혀도 단건 폴백으로 메운다.
            #
            # 예전에는 여기서 배치만 썼다. 배치가 야후 인증 때문에 100% 실패하는
            # 동안, 화면(REST)은 폴백 덕에 멀쩡했지만 이 루프는 해외 종목 캐시를
            # 못 채웠다. 그래서 해외는 실시간(15초) 갱신 없이 60초 REST 에만
            # 의존했다 — 국내보다 눈에 띄게 느렸고, 아무도 그 이유를 몰랐다.
            data, filled = await fetch_yf_quotes_with_fallback(us_syms)
            _ms = (time.monotonic() - _t) * 1000
            if data and not filled:
                health.record_ok("야후 시세", _ms, f"{len(data)}/{len(us_syms)}종목")
            elif data:
                # 폴백이 받쳐준 상태 — 사용자에게는 영향이 없으므로 실패로 세지
                # 않는다. 붉은 경고가 계속 떠 있으면 진짜 문제가 묻힌다
                health.record_ok("야후 시세", _ms,
                                 f"{len(data)}/{len(us_syms)}종목 · 배치 막혀 단건 폴백 {filled}개")
            else:
                health.record_fail("야후 시세", f"{len(us_syms)}종목 응답 없음 — 배치·단건 모두 실패")
            if not data:
                # 예전에는 여기서 조용히 넘어가 몇 시간 된 값이 계속 나갔다
                log.warning(f"실시간 해외 시세 응답 없음 ({len(us_syms)}종목) — 배치·단건 모두 실패")
            for sym, q in data.items():
                if _해외시세_담기(sym, q, ttl):
                    ok += 1
        except Exception as e:
            health.record_fail("야후 시세", f"{type(e).__name__}: {e}")
            log.warning(f"실시간 해외 시세 갱신 실패: {type(e).__name__}: {e}")

    return ok, len(kr_codes) + len(us_syms)


# ── 가격 알림 종목 ─────────────────────────────────────────
#
# 알림 확인(alert_checker.확인하기)은 이미 받아 둔 price 캐시만 읽는다. 그런데 시세를 새로
# 받는 종목은 국내 인기 10종목·미국 S&P500·지금 누가 화면에 띄운 종목뿐이었다(보유·관심
# 종목을 돌며 받던 refresh_held_symbols 는 진작 뺐다). 그래서 에코프로에 알림을 걸고 앱을
# 닫으면, 아무도 그 종목을 안 보는 동안 값이 멈춰 알림이 영영 안 울렸다.
#
# 켜진 알림이 걸린 종목만 1분마다 받는다. 다른 루프가 그사이 받은 종목은 건너뛰고,
# 장이 닫힌 시장은 값이 안 변하므로 받지 않는다.

#: 알림 확인 간격(초). 주기 갱신 루프 안에 있을 때는 그 루프가 작업을 차례로 기다려 한 바퀴가
#  몇 분까지 늘어, '30초' 가 이름뿐이었다 — 따로 돈다.
알림_확인_간격 = 30
#: 알림 종목 시세를 다시 받는 간격(초). 이보다 최근에 누가(보는 종목 루프 등) 받은 값이면 그대로 쓴다.
알림시세_간격 = 60
#: 한 차례에 받는 최대 종목 수(시장마다). 국내는 종목당 1요청이다 — 초당 상한(MAX_REQ_PER_SEC=8)이면
#  60초에 480건인데 보는 종목 루프와 나눠 쓰므로 절반 아래로. 넘치면 가장 오래 묵은 것부터 받는다.
알림시세_한번에 = 200
#: 받으려 했는데 값이 안 온 종목(상장 폐지·잘못 건 기호 등)은 이만큼(초) 쉰다. 묵은 순으로 고르면 '한 번도 못
#  받은' 것이 늘 맨 앞이라, 그런 종목이 한 차례 상한(알림시세_한번에)을 채워 멀쩡한 종목이 밀렸다(점검)
알림시세_쉼초 = 600
#: (국내|해외, 종목) → 값이 안 온 때. 크기를 묶는다(core/bounded_dict)
from app.core.bounded_dict import 상한사전 as _상한사전  # noqa: E402
_알림시세_쉼: "_상한사전" = _상한사전(4096)


def _쉬는중(칸: str, 이름: str) -> bool:
    때 = _알림시세_쉼.get((칸, 이름))
    return bool(때) and time.time() - 때 < 알림시세_쉼초

#: 국내 종목 코드 — 6자리(새 코드는 영문이 섞인다: 0091C0 등), 꼬리(.KS·.KQ)는 있어도 없어도
_국내코드 = re.compile(r"^[0-9][0-9A-Z]{5}(\.K[SQ])?$")


def _알림_받을종목(쌍, 국내장: bool, 미국장: bool, 나이=None) -> tuple[list[str], list[str]]:
    """켜진 알림의 (종목, 시장) 중 지금 받을 것 — (국내 6자리 코드들, 해외 기호들).

    국내 상장 ETF 는 시장이 'ETF' 로 와도 코드가 6자리라 국내로 받는다(야후에 물으면 없는 기호다)."""
    나이 = 나이 or cache.age
    국내: dict[str, float] = {}
    해외: dict[str, float] = {}
    for sym, mkt in 쌍:
        sym = (sym or "").strip().upper()
        if not sym:
            continue
        if mkt == "KR" or _국내코드.match(sym):
            if not 국내장:
                continue
            code6 = sym.split(".")[0]
            if _쉬는중("국내", code6):
                continue                      # 10분 안에 받으려다 값이 안 왔다
            나이들 = [나이(f"price:{k}") for k in (code6, f"{code6}.KS", f"{code6}.KQ")]
            묵음 = min((n for n in 나이들 if n is not None), default=None)
            칸, 이름 = 국내, code6
        else:
            if not 미국장 or _쉬는중("해외", sym):
                continue
            묵음 = 나이(f"price:{sym}")
            칸, 이름 = 해외, sym
        if 묵음 is not None and 묵음 < 알림시세_간격 - 5:
            continue                      # 1분 안에 누가 받았다 — 그 값으로 확인한다
        칸[이름] = float("inf") if 묵음 is None else 묵음

    def 오래된것부터(칸: dict[str, float]) -> list[str]:
        # 같은 나이면 들어온 순서(켜진_알림종목 이 사람마다 고르게 늘어놓은 순서)를 지킨다 — sorted 는 안정 정렬이다
        return [k for k, _ in sorted(칸.items(), key=lambda kv: -kv[1])][:알림시세_한번에]
    return 오래된것부터(국내), 오래된것부터(해외)


async def 알림종목_시세_받기() -> tuple[int, int]:
    """켜진 알림이 걸린 종목 중 시세가 묵은 것을 받는다. (받은 수, 받으려던 수) 를 돌려준다."""
    국내장 = market_hours.kr_session() != "closed"
    미국장 = market_hours.us_session() != "closed"
    if not (국내장 or 미국장):
        return 0, 0
    from app.services.alert_checker import 켜진_알림종목
    쌍 = await asyncio.to_thread(켜진_알림종목)
    if not 쌍:
        return 0, 0
    kr_codes, us_syms = _알림_받을종목(쌍, 국내장, 미국장)
    if not (kr_codes or us_syms):
        return 0, 0

    ttl = 알림시세_간격 * _WATCH_TTL_MULTIPLIER
    ok = 0
    _t = time.monotonic()
    받은것: set = set()
    try:
        if kr_codes:
            for code6, q in (await fetch_naver_prices_light(kr_codes)).items():
                _국내시세_담기(code6, q, ttl)
                받은것.add(("국내", code6))
                ok += 1
        if us_syms:
            data, _ = await fetch_yf_quotes_with_fallback(us_syms)
            for sym, q in data.items():
                if _해외시세_담기(sym, q, ttl):
                    받은것.add(("해외", sym))
                    ok += 1
        # 값이 안 온 종목은 10분 쉰다(알림시세_쉼초). 통째로 터진 때(아래 except)는 원천이 막힌 것이라 쉬게 하지 않는다
        if ok:
            지금 = time.time()
            for 칸, 이름 in [("국내", c) for c in kr_codes] + [("해외", s) for s in us_syms]:
                if (칸, 이름) not in 받은것:
                    _알림시세_쉼[(칸, 이름)] = 지금
    except Exception as e:
        health.record_fail("가격 알림 시세", f"{type(e).__name__}: {e}")
        log.warning("가격 알림 종목 시세 실패: %s", type(e).__name__)
        return ok, len(kr_codes) + len(us_syms)

    받으려던 = len(kr_codes) + len(us_syms)
    if ok:
        health.record_ok("가격 알림 시세", (time.monotonic() - _t) * 1000, f"{ok}/{받으려던}종목")
    else:
        health.record_fail("가격 알림 시세", f"{받으려던}종목 모두 실패")
    return ok, 받으려던


async def 가격알림_루프():
    """알림 종목 시세를 받고 → 걸어 둔 알림을 확인하고 → 공모주 청약 아침 알림 때인지 본다.
    벽시계로 간격을 맞춘다(작업 시간이 쌓이지 않게).

    서버가 막 떴을 때는 한 간격 쉬고 시작한다 — 깨운 사람의 첫 화면과 부딪치지 않게.

    공모주 아침 알림(평일 8:30~9:00 에 한 번)이 여기 있는 까닭 — 예전에는 주기 갱신(periodic_refresh)
    안에 있었는데, 그 루프는 사람이 10분 동안 안 쓰면 통째로 쉰다. 아무도 앱을 안 여는 이른 아침에는
    서버가 깨어 있어도 알림이 안 나갔다. 이 루프는 쉬지 않는다(앱을 닫고 기다리는 알림이 할 일이다)."""
    log.info("가격 알림 루프 시작")
    await asyncio.sleep(알림_확인_간격)
    while True:
        시작 = time.monotonic()
        try:
            await 알림종목_시세_받기()
        except Exception as e:
            log.warning("가격 알림 종목 시세 건너뜀: %s", type(e).__name__)
        try:
            from app.services.alert_checker import 확인하기
            await asyncio.get_running_loop().run_in_executor(None, 확인하기)
        except Exception as e:
            log.debug("가격 알림 확인 건너뜀: %s", type(e).__name__)
        try:
            from app.services import push_service
            await asyncio.get_running_loop().run_in_executor(None, push_service.아침_챙기기)
        except Exception as e:
            log.debug("공모주 아침 알림 건너뜀: %s", type(e).__name__)
        await asyncio.sleep(max(1.0, 알림_확인_간격 - (time.monotonic() - 시작)))


async def refresh_watched_loop():
    """보고 있는 종목 전용 루프.

    periodic_refresh 안에 두지 않는 이유: 그 루프는 작업을 순서대로 await 해서
    한 사이클이 5.5~7분까지 늘어난다. 여기 얹으면 '15초 주기'가 이름뿐이 된다.
    벽시계 기준으로 다음 틱을 맞춰 작업 시간이 주기에 누적되지 않게 한다."""
    log.info("실시간 시세 루프 시작")
    while True:
        started = time.monotonic()
        pairs = watched.snapshot()
        kr_n = sum(1 for _, m in pairs if m == "KR")
        interval = market_hours.refresh_interval(
            [market_hours.kr_session(), market_hours.us_session()], symbol_count=kr_n
        )
        try:
            t0 = time.monotonic()
            ok, total = await _refresh_watched_once()
            if total:
                health.record_ok("실시간 시세", (time.monotonic() - t0) * 1000, f"{ok}/{total}종목")
        except Exception as e:
            health.record_fail("실시간 시세", f"{type(e).__name__}: {e}")
            log.warning(f"실시간 시세 루프 오류: {type(e).__name__}: {e}")
        elapsed = time.monotonic() - started
        await asyncio.sleep(max(1.0, interval - elapsed))


async def refresh_exchange():
    """환율 갱신 — 원달러·원유로·원엔 모두 us_rates 배치(yfinance history)로 통일"""
    try:
        loop = asyncio.get_running_loop()
        from app.services.market.market_extras.us_rates import _do_fetch_us_rates
        await loop.run_in_executor(None, _do_fetch_us_rates)
        from app.core.cache import cache as _cache
        for ck, sym in [("extra:usdkrw", "USD"), ("extra:eurkrw", "EUR"), ("extra:jpykrw", "JPY")]:
            v = _cache.get(ck)
            if v and v.get("value", 0) > 0:
                log.info(f"{sym}/KRW: {v['value']} ({v.get('change', 0):+.2f})")
    except Exception as e:
        log.debug(f"환율 갱신 실패: {e}")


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
    from app.services.fundamentals.fundamentals_service import batch_refresh, get_all_fund_symbols
    from app.db.database import SessionLocal
    from app.models.stock import PortfolioItem, WatchlistItem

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


#: 포트가 열리기를 기다리는 시간(초). uvicorn 은 lifespan 이 끝난 뒤에
#: 포트를 연다 — 그 사이에 아래 무거운 일이 먼저 돌기 시작하면 0.15 CPU 를
#: 나눠 쓰느라 포트가 30초 넘게 늦게 열렸다(재 보니 lifespan 이 끝나고
#: 포트가 열리기까지 33초). 한가한 루프에서는 0.1초면 열린다.
STARTUP_WARM_DELAY = float(os.getenv("STARTUP_WARM_DELAY", 2))
#: 첫 화면(대시보드)용 갱신을 이만큼만 기다리고 다음 차례로 넘어간다.
#: 끝나지 않은 것은 계속 돈다 — 기다리지 않을 뿐이다.
STARTUP_FIRST_WAIT = float(os.getenv("STARTUP_FIRST_WAIT", 20))


async def run_startup_prefetch():
    # 포트부터 열리게 한다 (STARTUP_WARM_DELAY 참고)
    await asyncio.sleep(STARTUP_WARM_DELAY)
    log.info("=== 초기 프리페치 시작 ===")

    loop = asyncio.get_running_loop()
    from app.services.news_service import get_kr_news, get_us_news
    from app.services.market.ranking_service import refresh_kr_rankings_from_naver
    from app.services.market.market_extras.kr_rates import get_kr_rates
    from app.services.listings.ticker_service import init_ticker_db

    # 차례를 둔다. 예전에는 지수·환율·순위·금리·뉴스 여덟 가지를 한꺼번에
    # 돌렸는데, 0.15 CPU 에서 한꺼번에 돌리면 빨라지는 게 아니라 모두가 같이
    # 늦게 끝난다. 그중 뉴스(피드 수십 개를 읽고 걸러 내는 일)가 CPU 를 가장
    # 많이 먹어, 깨어난 서버에 처음 들어온 사람의 대시보드가 뉴스를 기다렸다.
    #
    # 1) 대시보드 첫 화면이 기다리는 것 — 지수·환율(미국 금리 배치에 같이
    #    실린다)·국내 순위.
    #    미국 금리(get_us_rates)는 따로 부르지 않는다. refresh_exchange 가 같은
    #    배치를 돌려 extra:us_rates 까지 채운다 — 예전에는 같은 여덟 종목을
    #    두 번 동시에 받았다.
    첫화면 = [asyncio.ensure_future(c) for c in (
        refresh_kr_indices(),
        refresh_us_indices(),
        refresh_exchange(),
        refresh_kr_rankings_from_naver(),
    )]
    await asyncio.wait(첫화면, timeout=STARTUP_FIRST_WAIT)

    # 2) 종목 목록(검색용). 국내는 대개 DB 한 번 읽기지만 그래도 무겁다 —
    #    예전에는 포트가 열리기도 전에 이것부터 돌았다
    init_ticker_db()

    # 3) 금리·뉴스
    await asyncio.gather(
        *첫화면,
        loop.run_in_executor(None, get_kr_news),
        loop.run_in_executor(None, get_us_news),
        loop.run_in_executor(None, get_kr_rates),
        return_exceptions=True,
    )
    # 여기까지 오면 큰 라이브러리도 다 읽었다(core/lazy_modules) — 이제부터 쓰레기 청소가 그것들을 다시 훑지 않게 얼린다
    얼린수 = await loop.run_in_executor(None, memory.얼리기)
    log.info(f"뜰 때 읽은 객체 {얼린수:,}개를 청소 대상에서 뺐습니다")

    # 종목 갱신 (후순위) — 장이 열려 있을 때만.
    # 전 사용자 보유종목 선제 캐싱(refresh_held_symbols)은 뺐다. 시작 시점엔
    # 아무도 보고 있지 않고, 누군가 화면을 열면 refresh_watched_loop 가
    # 15초 안에 그 종목을 가져온다.
    startup_jobs = []
    if market_hours.us_session() != "closed":
        startup_jobs.append(refresh_us_stocks())
    else:
        # 미국장이 닫혀 있어도 순위표는 채운다. 안 그러면 재시작 직후
        # 한국 낮에 들어온 사람은 다섯 종목짜리 순위를 본다 —
        # Render 무료 플랜은 재시작이 잦아 드문 일이 아니다.
        #
        # 여유 검사를 붙였다. 주기 갱신 쪽에는 처음부터 has_headroom 이
        # 있었는데 이 시작 경로에만 없었고, 그래서 프로덕션이 시작 3분
        # 만에 96%(493/512MB)까지 올라가 강제 재시작을 반복했다.
        # 바로 아래 주석이 같은 말을 하고 있었다 — 시작 시점의 선제 캐싱은
        # 이 서버에서 프로세스를 죽이는 가장 흔한 원인이다.
        #
        # 훑는 양도 줄인다. 시작 직후는 라이브러리를 막 올려 메모리가 가장
        # 높은 때다. 여기서 1500개를 훑을 이유가 없다 — 화면이 비지 않을
        # 만큼만 채우고 나머지는 주기 갱신이 이어서 돈다.
        from app.services.market.ranking_service import refresh_us_rows, US_STARTUP_SWEEP
        if memory.has_headroom("시작 시 미국 순위표"):
            startup_jobs.append(refresh_us_rows(sweep=US_STARTUP_SWEEP))
    if market_hours.kr_session() != "closed":
        startup_jobs.append(refresh_kr_stocks())
    if startup_jobs:
        await asyncio.gather(*startup_jobs, return_exceptions=True)
    # OHLCV·펀더멘털 선제 캐싱은 '미리 받아두면 빠르다'는 최적화일 뿐인데
    # 메모리를 가장 많이 먹는다. 지수·종목 23개 시계열이 약 200MB이고,
    # Render 무료 플랜(512MB)에서는 이것만으로 프로세스가 강제 재시작된다.
    # 사용자가 차트를 열 때 받아도 되므로 기본값은 끔. 큰 인스턴스에서만 켠다.
    if HEAVY_PREFETCH:
        _spawn(_prefetch_ohlcv_popular(), "prefetch-ohlcv")
        _spawn(_prefetch_fundamentals_popular(), "prefetch-fundamentals")
    else:
        log.info("무거운 선제 캐싱(OHLCV·펀더멘털) 비활성 — ENABLE_HEAVY_PREFETCH=1 로 켤 수 있음")
    log.info("=== 초기 프리페치 완료 ===")


#: 국내 금리 갱신을 기다리는 상한(초)
국내금리_상한 = float(os.getenv("KR_RATES_REFRESH_WAIT_SEC", 90))
_국내금리일: "asyncio.Future | None" = None


async def 국내금리_갱신() -> None:
    """국내 금리 목록을 다시 받는다 — 상한까지만 기다리고, 앞선 갱신이 아직 돌고 있으면
    새로 띄우지 않는다.

    예전에는 이 루프가 끝나기를 그냥 기다렸다. 원천 하나(pykrx → KRX)가 답을 안 주면
    그 자리에서 끝없이 기다렸고, 루프 전체가 거기 멈춰 뒤의 미국 금리·종목·뉴스
    갱신까지 서 버렸다. 3분마다 새로 띄우기만 했다면 멈춘 스레드가 쌓였을 것이다."""
    global _국내금리일
    if _국내금리일 is not None and not _국내금리일.done():
        log.warning("국내 금리 갱신이 아직 안 끝나 이번 차례는 건너뜀")
        return
    from app.services.market.market_extras.kr_rates import _do_fetch_kr_rates
    _국내금리일 = asyncio.get_running_loop().run_in_executor(None, _do_fetch_kr_rates)
    try:
        await asyncio.wait_for(asyncio.shield(_국내금리일), timeout=국내금리_상한)
    except asyncio.TimeoutError:
        log.warning("국내 금리 갱신이 %d초를 넘겨 기다리지 않고 넘어감", 국내금리_상한)
    except Exception as e:
        log.debug("국내 금리 갱신 실패: %s", type(e).__name__)


_채우기일: "asyncio.Task | None" = None


async def _쉬는동안_채우기(counter: int) -> None:
    """아무도 안 쓰는 동안 — 시세 갱신은 쉬어도 **덜 찬 표**(해외 전 종목 · 스크리닝 원천)는 마저 채운다.

    예전엔 이것까지 같이 쉬어, 배포로 다시 뜬 서버는 아무도 안 오는 동안 한 종목도 더 못 채웠다. 서버는 어차피 깨어
    있고(깨어있기), 기다리는 사람이 없는 때가 채우기에 가장 좋다. 다 차면 할 일이 없다 — 있는 값을 새로 받는 것은
    사람이 쓸 때 한다.

    훑기는 띄워만 놓고 기다리지 않는다 — 1,500종목에 1분 남짓이라, 그 사이 사람이 오면 지수·환율 갱신이 그만큼 늦는다"""
    global _채우기일
    from app.services.market.ranking_service import 전종목_채움
    if counter % 60 == 30 and not 전종목_채움() and (_채우기일 is None or _채우기일.done()):
        _채우기일 = asyncio.create_task(_미국순위표_돌리기())
    # 서버가 막 뜬 뒤 5분은 비켜 둔다(아래 원천_돌리기 와 같은 까닭)
    if counter % 6 == 3 and counter >= 30:
        try:
            from app.services.screening import service as 스크리닝
            await asyncio.get_running_loop().run_in_executor(None, 스크리닝.원천_돌리기, True)
        except Exception as e:
            log.debug("쉬는 동안 스크리닝 채우기 건너뜀: %s", type(e).__name__)


async def periodic_refresh():
    """30초마다 국내 지수, 60초마다 미국 지수 + 환율 + 순위, 5분마다 종목 + 뉴스, 24시간마다 펀더멘털 DB 갱신"""
    from app.services.market.ranking_service import refresh_kr_rankings_from_naver
    counter = 0
    _last_fund_refresh = datetime.utcnow()
    # 지난 회차에 쉬고 있었나. 첫 회차는 시작 직후라 이미 프리페치가
    # 돌고 있으므로 '쉬는 중이었다' 로 안 본다
    쉬는중 = False

    while True:
        await asyncio.sleep(10)
        counter += 1

        # RSS 표본 (5분) — 순간값만으로는 '오르는 중'과 '평탄'을 구분할 수 없다.
        #
        # 아래 idle 가드보다 위에, 무거운 작업보다 앞에 둔다. 아래에 두면
        # 두 가지가 어긋난다 — 사람이 안 들어오는 동안에는 표본이 아예
        # 안 남고(누수는 오히려 그때 봐야 한다), 뉴스·전종목 갱신이 오래
        # 걸리면 '5분마다'가 실제로는 10분도 15분도 된다.
        # 비용은 /proc 한 줄 읽기이고 5분에 한 번뿐이라 사실상 공짜다.
        if counter % 30 == 0:
            memory.record_sample()

        # 검색·기능별 사용 통계를 DB 에 더한다 (1분).
        #
        # 아래 idle 가드보다 앞에 둔다. 뒤에 두면, 사람이 쓰고 나간 뒤 서버가
        # 쉬는 동안에는 저장이 안 돌고 — 그대로 잠들면(무료 플랜은 15분 뒤에
        # 재운다) 마지막 몇 분의 기록이 사라진다. 저장할 것이 없으면 DB 를
        # 안 건드리므로 쉬는 동안 도는 비용은 없다.
        if counter % 6 == 0:
            try:
                from app.core.trends import flush_to_db
                await asyncio.get_running_loop().run_in_executor(None, flush_to_db)
            except Exception:
                pass

        # 아무도 안 쓰는 동안에는 갱신할 이유가 없다. Render 무료 플랜은
        # CPU가 0.1개뿐이라, 백그라운드가 계속 도는 것만으로 사용자가 실제로
        # 요청했을 때 응답이 밀린다. 마지막 요청이 오래됐으면 통째로 쉰다.
        # (다시 접속하면 첫 요청이 touch_request 로 깨운다)
        # 덜 찬 표를 채우는 일만 이때도 한다(_쉬는동안_채우기).
        if activity.seconds_since_last_request() > IDLE_PAUSE_SEC:
            쉬는중 = True
            await _쉬는동안_채우기(counter)
            continue

        # 방금 쉬다 깼는가 —
        #
        # 여기가 구멍이었다. 쉬는 동안에는 아무것도 안 받으므로 캐시가
        # 통째로 묵는다. 그런데 깨어난 뒤 실제로 갱신이 도는 시점은
        # counter 가 배수에 걸릴 때다. 휴장 중이면 지수는 counter % 60,
        # 곧 **최대 10분 뒤**다. 그동안 처음 들어온 사람은 열 시간 전
        # 값을 본다 — 서버는 멀쩡히 깨어 있는데도 그렇다.
        #
        # 그래서 깬 회차에는 배수를 안 따지고 한 번 돌린다. 값이 싼
        # 것들(지수·환율)만 골랐다 — 뉴스·순위표까지 여기서 같이
        # 돌리면 사람이 기다리는 첫 요청과 정면으로 부딪친다.
        방금깼나 = 쉬는중
        쉬는중 = False

        # 국내 지수 (장중 30초 / 휴장 10분)
        if 방금깼나 or counter % (3 if market_hours.kr_session() != "closed" else 60) == 0:
            await refresh_kr_indices()

        # 미국 지수 (장중 60초 / 휴장 10분)
        if 방금깼나 or counter % (6 if market_hours.us_session() != "closed" else 60) == 0:
            await refresh_us_indices()

        # 환율 (60초)
        if 방금깼나 or counter % 6 == 0:
            await refresh_exchange()

        # 걸어 둔 가격 알림은 가격알림_루프 가 따로 30초마다 본다 — 이 루프는 작업을 차례로
        # 기다려 한 바퀴가 몇 분까지 늘어난다. "8만원 되면 알려줘" 를 5분 뒤에 알려 주면 이미 지나간 뒤다.
        # 공모주 청약 아침 알림도 거기서 본다 — 이 루프는 위의 가드에서 쉬므로, 아무도 앱을 안 여는
        # 이른 아침(8:30~9:00)에는 여기 두면 안 나간다.

        # 내 자산 하루치 기록 (15분)
        #
        # 자주 할 필요가 없다 — 하루에 한 줄이면 되고, 이미 적은 사람은
        # 곧장 넘어간다. 그래도 15분마다 보는 이유는 서버가 잠들었다
        # 깨는 시간이 일정하지 않아서다. '새벽 3시에 한 번' 으로 잡으면
        # 그 시각에 서버가 자고 있던 날은 통째로 빈다.
        if counter % 90 == 0:
            try:
                from app.services.portfolio.portfolio_snapshot import 찍기
                await asyncio.get_running_loop().run_in_executor(None, 찍기)
            except Exception as e:
                log.debug("자산 기록 건너뜀: %s", type(e).__name__)

        # 빈 날 메우기 (2시간)
        #
        # 위 찍기() 는 서버가 **깨어 있는 동안** 만 돈다. 하루 종일
        # 아무도 안 들어온 날은 그날 줄이 통째로 없다(Render 무료
        # 인스턴스는 놀면 잠든다). 사용자 눈에는 '앱을 안 연 날' 과
        # 정확히 겹쳐 보인다.
        #
        # 그 구멍을 그날의 **실제 종가**로 메운다. 값을 지어내지 않고,
        # 그 사이에 매매가 있었을 것 같으면 아예 안 메운다
        # (portfolio_snapshot.메우기 의 주석 참조).
        #
        # 찍기와 달리 바깥에서 값을 받아 오므로 자주 돌 일이 아니다.
        # 2시간이면 서버가 깨어 있는 어느 날이든 몇 번은 돈다.
        if 방금깼나 or counter % 720 == 0:
            try:
                from app.services.portfolio.portfolio_snapshot import 메우기
                await asyncio.get_running_loop().run_in_executor(None, 메우기)
            except Exception as e:
                log.debug("빈 날 메우기 건너뜀: %s", type(e).__name__)

        # 한국 금리 — 기준금리·CD금리·국고채 (3분)
        if counter % 18 == 0:
            await 국내금리_갱신()

        # 스크리닝 원천 (1분, 환율과 반 박자 비켜) — 사람이 스크리닝을 안 열어도 국내 연간 실적·1년 시세·SEC 가
        # 돌아가며 찬다. 맡기기만 하고 받기는 낮은 우선순위 일꾼이 한다(screening.service). 원천마다 쉬는 때(네이버
        # 3분 …)는 맡기는 쪽이 따로 본다 — 3분마다 부르면 몇 초만 어긋나도 한 차례를 건너뛰어 6분이 된다.
        # 서버가 막 뜬 뒤 5분은 비켜 둔다 — 서버를 깨운 사람의 첫 화면과 표 짓기(0.15 CPU 로 몇 초)가 부딪치지 않게
        if counter % 6 == 3 and counter >= 30:
            try:
                from app.services.screening import service as 스크리닝
                await asyncio.get_running_loop().run_in_executor(None, 스크리닝.원천_돌리기)
            except Exception as e:
                log.debug("스크리닝 원천 맡기기 건너뜀: %s", type(e).__name__)

        # 투자 대가(SEC 13F) — 5분마다 받을 사람이 있나 본다(사람마다 6시간 · 실패면 15분·한 시간 쉰다). 예전엔 목록·
        # 상세를 여는 요청이 받기를 깨워, 로그인 안 한 요청도 SEC 받기를 시작하게 했다. 서버가 막 뜬 뒤 2분은 비켜 둔다
        if counter % 30 == 12 and counter >= 12:
            try:
                from app.services.market import gurus as 대가
                await asyncio.get_running_loop().run_in_executor(None, 대가.주기_확인)
                # 공시 뒤 수익률(야후 일별 종가) — 12시간에 한 번, 새 분기가 들어오면 바로. 뒤에서 잰다
                await asyncio.get_running_loop().run_in_executor(None, 대가.수익률_확인)
            except Exception as e:
                log.debug("투자 대가 받기 맡기기 건너뜀: %s", type(e).__name__)

        # 미국 환율·금리·국채 (5분)
        if counter % 30 == 0:
            from app.services.market.market_extras.us_rates import get_us_rates
            loop2 = asyncio.get_running_loop()
            await loop2.run_in_executor(None, get_us_rates)

        # 종목 + 뉴스 (5분)
        if counter % 30 == 0:
            from app.services.news_service import refresh_kr_news, refresh_us_news
            loop = asyncio.get_running_loop()
            # SP500 전 종목 갱신은 응답 파싱 중 메모리가 크게 튄다.
            # 여유가 없으면 이번 사이클은 건너뛴다 — 캐시가 조금 묵는 것과
            # 프로세스가 강제 재시작되는 것은 비교할 문제가 아니다.
            # refresh_held_symbols 는 여기서 뺐다 — refresh_watched_loop 가
            # '지금 화면에서 보고 있는 종목'을 15초마다 이미 갱신한다. 전 사용자의
            # 보유·관심종목을 5분마다 또 긁는 것은 순수한 중복이고, Render 무료
            # 플랜(CPU 0.1개)에서는 그 낭비가 곧바로 응답 지연으로 나타난다.
            # 캐시를 먼저 보는 get_*_news 가 아니라 늘 새로 받는 쪽 — 앞 갱신이 끝난 때부터 5분이 안 지나 이번 차례가
            # 그냥 지나가, 뉴스가 10분마다만 새로 왔다(점검)
            jobs = [loop.run_in_executor(None, refresh_kr_news),
                    loop.run_in_executor(None, refresh_us_news)]
            if market_hours.kr_session() != "closed":
                jobs.append(refresh_kr_stocks())
            if market_hours.us_session() != "closed" and memory.has_headroom("미국 전종목 갱신"):
                jobs.append(refresh_us_stocks())
            await asyncio.gather(*jobs, return_exceptions=True)

        # 미국 순위표 — 장이 닫혀 있을 때도 채운다.
        #
        # 위 갱신은 미국장이 열렸을 때만 돈다. 한국 낮에는 미국장이 닫혀
        # 있으니 아무것도 안 받고, price 캐시(120초)는 진작 비어서 순위에
        # 다섯 종목만 남았다. 닫혀 있으면 종가라 값이 안 변하므로 자주
        # 받을 필요는 없다 — 30분에 한 번이면 충분하다.
        #
        # 장이 열려 있는 동안(장전·정규·장후)에도 10분마다 나머지 종목을 이어
        # 훑는다. 예전에는 닫혀 있을 때만 돌아서, 장중 순위에는 인기·S&P500
        # 을 뺀 모든 종목이 **전날 마감 값** 으로 들어 있었다 — 상승률 순위에
        # 어제 오른 종목이 오늘 것과 섞였다. (5분마다 도는 인기·S&P500 갱신과
        # 겹치지 않게 반 박자 비켜 둔다)
        #
        # 순위표가 아직 전종목을 담지 못했으면(나스닥 목록을 못 받았고 훑기도 한 바퀴를
        # 못 돌았다) 장이 닫혀 있어도 10분마다 이어 훑는다. 30분마다 1,500개씩이면
        # 재시작 뒤 전종목이 차기까지 두 시간이 넘었다.
        미국닫힘 = market_hours.us_session() == "closed"
        from app.services.market.ranking_service import 전종목_채움
        덜참 = not 전종목_채움()
        if (미국닫힘 and not 덜참 and counter % 180 == 0) or ((not 미국닫힘 or 덜참) and counter % 60 == 30):
            await _미국순위표_돌리기()

        # 국내 종목 목록 (1시간마다 확인 — 실제 갱신은 DB가 묵었을 때만)
        #
        # 예전에는 서버가 시작할 때 딱 한 번만 확인했다. Render 무료 플랜은
        # 재시작이 잦아 실질적으로는 하루에 몇 번씩 갱신됐지만, 서버가 오래
        # 떠 있으면 신규 상장이 안 들어오고 상장폐지된 종목이 계속 남는다.
        #
        # 확인은 싸다 — DB 행의 갱신 시각만 보고, 12시간이 안 지났으면 아무
        # 것도 하지 않는다. 실제로 받아올 때도 httpx 요청 두 번뿐이다.
        if counter % 360 == 0:
            try:
                from app.services.listings.ticker_service import (
                    refresh_kr_tickers_if_stale, refresh_us_tickers_if_stale,
                )
                loop4 = asyncio.get_running_loop()
                await loop4.run_in_executor(None, refresh_kr_tickers_if_stale)
                # 미국 목록도 같은 방식이다 — 묵었을 때만 실제로 받아온다.
                # 하루에 한 번꼴이고, 받아올 때도 평문 파일 두 개뿐이다.
                await loop4.run_in_executor(None, refresh_us_tickers_if_stale)
            except Exception as e:
                log.warning(f"종목 목록 주기 갱신 실패: {type(e).__name__}: {e}")

        # 순위 (장중 60초 / 휴장 10분) - Naver 실시간
        #
        # 이 주기는 순위 캐시 수명(RANK_TTL)보다 짧아야 한다. 예전에는
        # 갱신 10분 / 캐시 60초라, 휴장 중 9분 동안 캐시가 비어 있었고 그
        # 사이 들어온 요청은 전부 전일 종가로 순위를 새로 만들었다.
        # 지금은 캐시가 15분이라 구멍이 없다 — 주기를 줄이는 대신 캐시를
        # 늘렸다. 0.15 CPU 에서 휴장 중에까지 자주 긁을 이유가 없다.
        if counter % (6 if market_hours.kr_session() != "closed" else 60) == 0:
            await refresh_kr_rankings_from_naver()

        # 배당 미리 채우기 (5분마다 조금씩)
        #
        # 배당 달력은 캐시가 비면 그 자리에서 종목마다 야후에 물어본다 —
        # 첫 조회 2.4초(실측). 캐시가 24시간이라 **날마다 처음 여는
        # 사람**이 그 값을 문다. 시세는 이미 미리 받고 있으니 배당도 같게.
        #
        # 한 회차에 스무 종목씩만 한다. 이미 있는 것과 쉬는 종목은
        # 건너뛰므로, 다 채워진 뒤에는 DB 조회 한 번으로 끝난다.
        #
        # 메모리 여유를 본다. 0.15 CPU · 512MB 서버에서 '미리 받아두면
        # 빠르다' 는 최적화가 프로세스를 죽인 적이 있다(위 시작 프리페치
        # 주석 참고) — 급하지 않은 일에 그 위험을 질 이유가 없다.
        if counter % 30 == 0 and memory.has_headroom("배당 미리 채우기"):
            _spawn(배당_미리채우기(), "dividend-prefill")

        # 펀더멘털·재무제표 DB 갱신 (24시간 주기, 백그라운드)
        now = datetime.utcnow()
        if (now - _last_fund_refresh).total_seconds() >= 86400:
            _last_fund_refresh = now
            if HEAVY_PREFETCH and memory.has_headroom("일일 펀더멘털 갱신"):
                _spawn(refresh_fundamentals_daily(), "fundamentals-daily")
                log.info("일일 펀더멘털·재무제표 DB 갱신 작업 시작")


# 실행 중인 백그라운드 태스크 참조.
# create_task 가 돌려준 Task 를 아무도 잡고 있지 않으면 가비지 컬렉션 대상이
# 되어 도중에 조용히 사라질 수 있다(파이썬 공식 문서의 경고). 실제로 시세
# 갱신 루프가 그렇게 사라져 실시간이 동작하지 않았다.
_tasks: set = set()


def _spawn(coro, name: str):
    task = asyncio.get_running_loop().create_task(coro, name=name)
    _tasks.add(task)
    task.add_done_callback(lambda t: (_tasks.discard(t), _on_task_done(t, name)))
    return task


def _on_task_done(task, name: str):
    """백그라운드 루프가 끝나면 반드시 흔적을 남긴다.

    예전에는 태스크가 예외로 죽어도 아무 로그가 없어, 시세가 갱신되지 않는데도
    서버는 정상으로 보였다."""
    if task.cancelled():
        log.warning(f"백그라운드 작업 취소됨: {name}")
        return
    exc = task.exception()
    if exc:
        log.error(f"백그라운드 작업 중단: {name}: {type(exc).__name__}: {exc}", exc_info=exc)
    else:
        log.warning(f"백그라운드 작업 종료: {name}")


def start_background_tasks(app=None):
    """백그라운드 루프를 띄운다. lifespan 안에서 호출된다.

    예전에는 여기서 `@app.on_event("startup")` 으로 핸들러를 '등록'했는데,
    이 함수 자체가 이미 lifespan 시작 단계에서 호출되기 때문에 그 시점엔
    startup 이벤트가 이미 진행 중이라 등록된 핸들러가 영영 실행되지 않았다.
    그래서 지수·환율을 제외한 모든 주기 갱신(종목 시세 포함)이 한 번도
    돌지 않았고, 시세는 처음 조회된 값에 그대로 멈춰 있었다.
    오류 없이 조용히 죽는 종류라 겉보기에는 정상으로 보였다."""
    _spawn(run_startup_prefetch(), "startup-prefetch")
    _spawn(periodic_refresh(), "periodic-refresh")
    _spawn(refresh_watched_loop(), "watched-prices")
    _spawn(가격알림_루프(), "price-alerts")
    # 무료 서버가 잠들지 않게 — Render 에서만(services/keep_awake)
    from app.services import keep_awake as 깨어있기
    if 깨어있기.주소():
        _spawn(깨어있기.깨어있기_루프(깨어있기.주소()), "keep-awake")
    log.info("스케줄러 시작됨 — 백그라운드 루프 %d개", len(_tasks))
