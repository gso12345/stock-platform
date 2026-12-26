"""서버가 뜬 직후 한 번 — 첫 화면이 기다리는 것부터 차례로 받는다."""
import asyncio
import logging
import os

from app.core import memory
from app.services.market import market_hours

from .indices import refresh_exchange, refresh_kr_indices, refresh_us_indices
from .prefetch import HEAVY_PREFETCH, _prefetch_fundamentals_popular, _prefetch_ohlcv_popular
from .stocks import refresh_kr_stocks, refresh_us_stocks
from .tasks import _spawn

log = logging.getLogger(__name__)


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
    from app.api.routes.community.feed import 첫쪽_데우기
    from app.core import after_answer, community_cache
    from app.services.listings.ticker_service import init_ticker_db
    from app.services.market import gurus as 투자대가
    from app.services.market.market_extras.kr_rates import get_kr_rates
    from app.services.market.ranking_service import refresh_kr_rankings_from_naver
    from app.services.news_service import get_kr_news, get_us_news

    # 피드 첫 쪽 — DB 를 한두 번 읽는 일이라 가장 먼저 해 둔다
    after_answer.뒤에서(첫쪽_데우기)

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
    # 이제 종목 이름을 다 안다 — 그 전에 만든 목록에는 이름 자리에 코드가 있을 수 있어 버리고 다시 만든다
    community_cache.목록_비우기()
    # 투자 대가 목록과 상세 — 처음 여는 사람이 스물일곱 명의 자료 읽기와 화면 짓기를 기다리지 않게(DB 를 읽으니 스레드에서)
    after_answer.뒤에서(투자대가.데우기_시작)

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
        from app.services.market.ranking_service import US_STARTUP_SWEEP, refresh_us_rows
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
