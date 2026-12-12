"""백그라운드 캐시 갱신용 공유 스레드 풀.

동시에 여러 캐시 미스가 발생해도 무한정 스레드를 생성하지 않도록
크기가 제한된 풀을 공유한다.
"""
from concurrent.futures import ThreadPoolExecutor
from app.core.cpu import io_worker_count

background_executor = ThreadPoolExecutor(max_workers=io_worker_count(default=8), thread_name_prefix="bg-refresh")

# ── 종목상세의 '요청 안에서 부채살처럼 퍼지는' 조회 ──────────
#
# 재무·추정치·투자의견 세 화면은 야후에 4~6가지를 한꺼번에 물어보고,
# 12초 안에 온 것만 쓰고 응답한다. 예전에는 요청마다 새 풀을 만들고
# shutdown(wait=False) 로 끝냈다. 그런데 그 호출은 '지금 하던 일은 끝까지
# 하고 그 다음에 정리하라'는 뜻이지 '멈춰라'가 아니다. yfinance 는 요청
# 시한이 없어서 야후가 응답을 미루면 그 스레드는 영영 살아 있는다.
#
# 실제로 이 패턴은 요청 10번에 스레드 61개를 남겼다. 스레드마다 스택과
# 붙들고 있던 pandas 표가 함께 남으므로, 종목상세를 10분쯤 돌아다니면
# 512MB 한도를 넘겨 프로세스가 강제 재시작됐다.
#
# 풀을 하나로 공유하면 시한을 넘긴 작업이 있어도 스레드 수는 이 상한을
# 넘지 않는다. 늦게 끝난 작업의 스레드는 사라지는 대신 풀로 돌아와
# 다음 요청이 재사용한다.
#
# 일반 요청용 공용 풀(app.core.cpu 가 잡는 asyncio 기본 풀)과 일부러
# 나눠 둔다. 야후가 통째로 느려졌을 때 대시보드까지 같이 멈추면 안 된다.
detail_executor = ThreadPoolExecutor(
    max_workers=io_worker_count(default=12), thread_name_prefix="detail",
)

# ── DB 캐시 읽기·쓰기 전용 ────────────────────────────────────
#
# 종목 상세의 DB 캐시(재무·투자의견·컨센서스·퀀트 가중치…) 읽기가 asyncio 기본 풀에 얹혀, 야후 호출·파싱과 같은
# 줄에 섰다. 야후가 느린 날에는 기본 풀이 야후를 기다리는 스레드로 차서, 몇 ms 면 끝날 DB 읽기가 그 뒤에서
# 수 초를 기다렸다 — 캐시가 있는데도 느린 화면이 됐다.
#
# DB 는 연결 풀(sqlalchemy)이 어차피 동시 수를 정하므로 스레드를 많이 둘 이유가 없다. 따로 두기만 하면 된다.
db_executor = ThreadPoolExecutor(
    max_workers=io_worker_count(default=8, minimum=4), thread_name_prefix="db",
)

# ── 바깥 API 의 부채살(Finnhub·DART·FMP) ──────────────────────
#
# 셋 다 호출마다 ThreadPoolExecutor 를 새로 지었다(국내 재무 한 번에 8개, 미국 상세 한 번에 3개). 지었다 부수는
# 값도 들고, 동시에 여러 사람이 부르면 스레드가 그만큼 곱으로 늘었다. 하나를 같이 쓴다.
#
# 이 풀 위의 일은 이 풀에 다시 일을 넣고 기다리지 않는다(풀이 꽉 차면 서로 기다리다 멈춘다) — 부르는 쪽은
# 늘 asyncio 기본 풀이나 detail 풀 위에 있다.
api_executor = ThreadPoolExecutor(
    max_workers=io_worker_count(default=12), thread_name_prefix="api",
)


def api로_한꺼번에(일들: list) -> list:
    """[(함수, 인자, …), …] 를 api_executor 에서 같이 돌려 결과를 순서대로 돌려준다(터진 것은 그 예외를 다시 낸다).

    이미 api 풀 스레드 안에서 불렸으면 그 자리에서 차례로 한다 — 풀 안에서 같은 풀의 일을 기다리면, 풀이 꽉 찼을
    때 서로를 기다리며 멈춘다(위 주석). 각 일은 바깥 요청 하나라 저마다 시한(httpx timeout)이 있다."""
    import threading
    if threading.current_thread().name.startswith("api"):
        return [일[0](*일[1:]) for 일 in 일들]
    futs = [api_executor.submit(일[0], *일[1:]) for 일 in 일들]
    return [f.result() for f in futs]
