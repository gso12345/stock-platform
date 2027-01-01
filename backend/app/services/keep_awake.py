"""서버가 잠들지 않게 — 스스로 바깥 주소를 두드린다.

Render 무료 서버는 15분 동안 바깥에서 아무도 안 들어오면 잠든다. 그다음 들어온 사람은 서버가 다시 뜰 때까지
기다리는데, 재 보니 75초에서 90초가 넘었다(사용자: "정보 불러오는 속도 너무 느려(콜드스타트가 있는 거 같아)").

예전에는 GitHub Actions 가 밖에서 4분마다 두드렸다. 예약 실행은 약속이 아니라 몇 시간씩 빠졌고(한 달을 세어 보니 깨어
있던 시간이 64%, 빈틈은 길면 11시간), 시험과 배포에 쓰라고 빌려주는 기계를 내내 붙잡아 두는 것도 맞지 않았다. 그래서
서버가 떠 있는 동안은 스스로 제 바깥 주소를 두드린다. 바깥을 돌아 들어오므로 '들어온 요청' 으로 세어진다. 이미 잠든
서버는 이것으로 못 깨운다 — 그건 밖(.github/workflows/server-check.yml 이나 사람)의 몫이다.

  · 사람이든 밖의 신호든 요청이 있었으면 안 두드린다 — 마지막 요청에서 8분이 지났을 때만
  · /health 가 아니라 자료 주소를 두드린다. /health 는 '사람이 쓰는 중' 으로 안 세어(main.ActivityMiddleware) 지수·환율·
    뉴스 갱신이 10분 뒤에 쉬고(scheduler.periodic 의 IDLE_PAUSE_SEC), 그다음 처음 온 사람은 몇 시간 전 값을 본다.
    us/rates 는 캐시에 있는 것을 돌려주고 끝나 값이 싸다. 이름표(User-Agent)가 브라우저가 아니라 방문자로는 안 센다
  · 무료 서버는 한 달 750시간을 쓸 수 있고, 하나를 한 달 내내 켜 두면 744시간이다. 무료 서버를 둘 이상 켜 두면
    모자라 다음 달까지 멈춘다 — 그때는 환경변수 SELF_PING_SEC=0 으로 끈다

Render 가 주소를 RENDER_EXTERNAL_URL 로 알려 준다. 그 값이 없는 곳(내 컴퓨터·시험)에서는 돌지 않는다."""
from __future__ import annotations

import asyncio
import logging
import os
import time

from app.core import activity

log = logging.getLogger(__name__)

#: 마지막 요청에서 이만큼 지나면 두드린다. 잠드는 기준(15분)과 주기 갱신이 쉬는 기준(10분)보다 짧아야 한다
간격 = float(os.getenv("SELF_PING_SEC", 480))
#: 못 닿았으면 이만큼 뒤에 다시
_다시 = 60
#: 두드릴 곳
길 = "/api/v1/dashboard/us/rates"


def 주소() -> "str | None":
    바깥 = (os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    return f"{바깥}{길}" if 바깥.startswith("https://") and 간격 > 0 else None


async def 두드리기(url: str) -> bool:
    from app.core.http import 빌린_비동기
    try:
        async with 빌린_비동기("깨어있기", timeout=30, headers={"User-Agent": "stockplatform-keepawake"}) as cl:
            return (await cl.get(url)).status_code == 200
    except Exception as e:
        log.warning("스스로 두드리기 실패: %s", type(e).__name__)
        return False


async def 깨어있기_루프(url: str) -> None:
    """마지막으로 바깥에서 들어온 때(사람의 요청이든 내가 두드린 것이든)를 보며 8분이 비지 않게 한다."""
    두드린때 = time.monotonic()                      # 뜬 것 자체가 누군가 들어왔다는 뜻이다
    while True:
        지난 = min(time.monotonic() - 두드린때, activity.seconds_since_last_request())
        if 지난 < 간격:
            await asyncio.sleep(max(1.0, 간격 - 지난))
            continue
        if await 두드리기(url):
            두드린때 = time.monotonic()
        else:
            await asyncio.sleep(_다시)
