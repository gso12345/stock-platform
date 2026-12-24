"""같은 것을 동시에 두 번 받지 않는다 — 먼저 시작한 쪽의 결과를 나눠 쓴다.

종목 상세는 탭 예닐곱 개가 한꺼번에 열리는 화면이고, 같은 종목을 여러 사람이 동시에 연다. 캐시가 비어 있는
그 순간에는 들어온 요청마다 같은 것을 바깥에 따로 물었다 — 국내 상세는 요청마다 네이버 두 건, 같은 일봉은
기간만 다르게 서너 번. 0.15 CPU 서버에서는 겹치는 것 자체가 비용이다.

  · 한번만(열쇠, 만들기)         — async. 같은 열쇠의 일이 이미 돌고 있으면 그 일을 같이 기다린다.
  · 한번만_스레드(열쇠, 만들기)  — 스레드풀 위의 동기 함수용. 같은 열쇠를 다른 스레드가 받고 있으면 끝나기를
                                   기다렸다 그 결과를 쓴다.

결과는 여기서 담아 두지 않는다 — 담는 것은 부른 쪽의 캐시가 한다. 여기는 '지금 도는 것' 만 안다.
"""
from __future__ import annotations

import asyncio
import threading
from typing import Any, Awaitable, Callable

#: (이벤트 루프, 열쇠) → 도는 작업. 작업은 만든 루프에서만 기다릴 수 있다(시험은 루프를 여럿 쓴다)
_도는것: dict[tuple[int, Any], "asyncio.Future"] = {}


async def 한번만(열쇠, 만들기: Callable[[], Awaitable[Any]]):
    """같은 열쇠로 이미 돌고 있으면 그것을, 아니면 새로 돌려 기다린다.

    shield 로 감싼다 — 기다리던 요청 하나가 끊겨도(시한·연결 끊김) 일은 계속 돌아 다른 사람이 받는다.
    만들기가 예외를 내면 같이 기다리던 쪽도 같은 예외를 받는다(부른 쪽이 늘 하던 대로 처리한다)."""
    루프 = asyncio.get_running_loop()
    k = (id(루프), 열쇠)
    작업 = _도는것.get(k)
    if 작업 is None or 작업.done() or 작업.get_loop() is not 루프:
        작업 = asyncio.ensure_future(만들기())
        _도는것[k] = 작업

        def _치우기(t, k=k):
            if _도는것.get(k) is t:
                _도는것.pop(k, None)
        작업.add_done_callback(_치우기)
    return await asyncio.shield(작업)


def 도는중인가(열쇠) -> bool:
    """지금 이 루프에서 그 열쇠의 일이 돌고 있나(받는 중 표시를 응답에 실을 때)."""
    try:
        루프 = asyncio.get_running_loop()
    except RuntimeError:
        return 열쇠 in _스레드_도는것
    작업 = _도는것.get((id(루프), 열쇠))
    return bool(작업 is not None and not 작업.done()) or 열쇠 in _스레드_도는것


# ── 스레드용 ─────────────────────────────────────────────────
class _한판:
    __slots__ = ("끝남", "값", "오류")

    def __init__(self):
        self.끝남 = threading.Event()
        self.값 = None
        self.오류: BaseException | None = None


_스레드_자물쇠 = threading.Lock()
_스레드_도는것: dict[Any, _한판] = {}

#: 남이 받는 것을 기다려 주는 상한(초). 넘으면 스스로 받는다 — 앞사람이 영영 안 끝나도(야후가 답을 미룬다)
#: 뒷사람까지 같이 묶이지 않게. 야후 요청마다 시한(yf_service.YF_요청시한)이 있어 보통은 그 전에 끝난다
스레드_기다림 = 60.0


def 한번만_스레드(열쇠, 만들기: Callable[[], Any], 기다림: float | None = None):
    with _스레드_자물쇠:
        판 = _스레드_도는것.get(열쇠)
        내가 = 판 is None
        if 내가:
            판 = _한판()
            _스레드_도는것[열쇠] = 판
    if not 내가:
        if 판.끝남.wait(스레드_기다림 if 기다림 is None else 기다림):
            if 판.오류 is not None:
                raise 판.오류
            return 판.값
        return 만들기()                       # 앞사람이 너무 오래 걸린다 — 기다리지 않고 직접
    try:
        판.값 = 만들기()
        return 판.값
    except BaseException as e:
        판.오류 = e
        raise
    finally:
        with _스레드_자물쇠:
            if _스레드_도는것.get(열쇠) is 판:
                _스레드_도는것.pop(열쇠, None)
        판.끝남.set()


def 잊기() -> None:
    """시험에서 상태를 되돌릴 때."""
    _도는것.clear()
    with _스레드_자물쇠:
        _스레드_도는것.clear()
