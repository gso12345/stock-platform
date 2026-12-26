"""주기 갱신 — 10초마다 돌며 무엇을 할 차례인지 본다. 아무도 안 쓰면 쉰다."""
import asyncio
import logging
import os
from datetime import datetime

from app.core import activity, memory
from app.services.market import market_hours

from .dividends import 배당_미리채우기
from .indices import refresh_exchange, refresh_kr_indices, refresh_us_indices
from .prefetch import HEAVY_PREFETCH, refresh_fundamentals_daily
from .stocks import _미국순위표_돌리기, refresh_kr_stocks, refresh_us_stocks
from .tasks import _spawn

log = logging.getLogger(__name__)


# 마지막 요청이 이 시간을 넘으면 주기 갱신을 멈춘다.
# 값을 미리 받아둬 봐야 아무도 안 보고, 그 사이 CPU만 쓴다.
IDLE_PAUSE_SEC = int(os.getenv("IDLE_PAUSE_SEC", 600))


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


async def _피드_챙기기() -> None:
    """모아 둔 조회수를 DB 에 더하고, 피드 첫 쪽이 곧 끝나면 미리 새로 만든다. 값이 싸서(질의 한두 번) 아무도 안 쓰는
    동안에도 한다 — 그래야 다음에 처음 들어온 사람이 기다리지 않는다."""
    try:
        from app.api.routes.community.feed import 첫쪽_챙기기
        from app.api.routes.community.views import 조회수_넣기
        await asyncio.get_running_loop().run_in_executor(None, 조회수_넣기)
        첫쪽_챙기기()
    except Exception as e:
        log.debug("피드 챙기기 건너뜀: %s", type(e).__name__)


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
            await _피드_챙기기()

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
                # 한글 이름이나 종목 DB 가 바뀌어 지어 둔 화면이 옛것이 됐으면 사람이 열기 전에 다시 짓는다(뒤에서)
                await asyncio.get_running_loop().run_in_executor(None, 대가.데우기_시작)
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
            if market_hours.us_session() != "closed" and memory.has_headroom("미국 S&P500 시세", 더쓸mb=25):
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
                    refresh_kr_tickers_if_stale,
                    refresh_us_tickers_if_stale,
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
        if counter % 30 == 0 and memory.has_headroom("배당 미리 채우기", 더쓸mb=20):
            _spawn(배당_미리채우기(), "dividend-prefill")

        # 펀더멘털·재무제표 DB 갱신 (24시간 주기, 백그라운드)
        now = datetime.utcnow()
        if (now - _last_fund_refresh).total_seconds() >= 86400:
            _last_fund_refresh = now
            if HEAVY_PREFETCH and memory.has_headroom("일일 펀더멘털 갱신"):
                _spawn(refresh_fundamentals_daily(), "fundamentals-daily")
                log.info("일일 펀더멘털·재무제표 DB 갱신 작업 시작")
