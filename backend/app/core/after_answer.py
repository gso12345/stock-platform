"""답을 먼저 보내고 뒤에서 할 일 — 알림 쌓기, 피드 첫 쪽 미리 만들기.

DB 가 멀리 있어 한 번 오가는 데 0.1초쯤 든다. 댓글 하나에 알림을 쌓느라 네댓 번을 더 오가면 누른 사람이 그만큼 더
기다린다. 결과를 기다릴 까닭이 없는 일은 여기로 넘긴다. 일꾼은 하나다 — 넘긴 차례대로 하고, 약한 서버에서 여럿이
한꺼번에 돌지 않는다.

서버가 뜰 때 켠다(scheduler/start). 켜지 않은 곳(시험·스크립트)에서는 넘기지 않고 그 자리에서 한다."""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)

_자물쇠 = threading.Lock()
_일꾼: Optional[ThreadPoolExecutor] = None


def 켜기() -> None:
    global _일꾼
    with _자물쇠:
        if _일꾼 is None:
            _일꾼 = ThreadPoolExecutor(max_workers=1, thread_name_prefix="after-answer")


def 끄기() -> None:
    """넘겨받은 일을 마저 하고 닫는다. 그 뒤로 넘기는 일은 그 자리에서 한다."""
    global _일꾼
    with _자물쇠:
        일꾼, _일꾼 = _일꾼, None
    if 일꾼 is not None:
        일꾼.shutdown(wait=True)


def 켜졌나() -> bool:
    return _일꾼 is not None


def 뒤에서(일: Callable[..., Any], *인자, **이름붙은) -> None:
    일꾼 = _일꾼
    if 일꾼 is not None:
        try:
            일꾼.submit(_하기, 일, 인자, 이름붙은)
            return
        except RuntimeError:            # 막 닫혔다(서버가 꺼지는 중) — 그 자리에서 한다
            pass
    _하기(일, 인자, 이름붙은)


def _하기(일, 인자, 이름붙은) -> None:
    try:
        일(*인자, **이름붙은)
    except Exception:
        log.exception("뒤에서 하던 일이 실패했습니다: %s", getattr(일, "__name__", 일))
