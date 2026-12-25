"""루프들을 띄우는 곳 — main.py 의 lifespan 이 부른다."""
import logging

from .alert_prices import 가격알림_루프
from .periodic import periodic_refresh
from .startup import run_startup_prefetch
from .tasks import _spawn, _tasks
from .watched_prices import refresh_watched_loop

log = logging.getLogger(__name__)


def start_background_tasks(app=None):
    """백그라운드 루프를 띄운다. lifespan 안에서 호출된다.

    예전에는 여기서 `@app.on_event("startup")` 으로 핸들러를 '등록'했는데,
    이 함수 자체가 이미 lifespan 시작 단계에서 호출되기 때문에 그 시점엔
    startup 이벤트가 이미 진행 중이라 등록된 핸들러가 영영 실행되지 않았다.
    그래서 지수·환율을 제외한 모든 주기 갱신(종목 시세 포함)이 한 번도
    돌지 않았고, 시세는 처음 조회된 값에 그대로 멈춰 있었다.
    오류 없이 조용히 죽는 종류라 겉보기에는 정상으로 보였다."""
    # 답을 먼저 보내고 뒤에서 할 일(알림 쌓기 · 피드 첫 쪽 미리 만들기)의 일꾼
    from app.api.routes.community.feed import 첫쪽_데우기
    from app.core import after_answer, community_cache
    after_answer.켜기()
    community_cache.데우기_정하기(첫쪽_데우기)
    _spawn(run_startup_prefetch(), "startup-prefetch")
    _spawn(periodic_refresh(), "periodic-refresh")
    _spawn(refresh_watched_loop(), "watched-prices")
    _spawn(가격알림_루프(), "price-alerts")
    # 무료 서버가 잠들지 않게 — Render 에서만(services/keep_awake)
    from app.services import keep_awake as 깨어있기
    if 깨어있기.주소():
        _spawn(깨어있기.깨어있기_루프(깨어있기.주소()), "keep-awake")
    log.info("스케줄러 시작됨 — 백그라운드 루프 %d개", len(_tasks))
