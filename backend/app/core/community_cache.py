"""커뮤니티가 서버에 잠깐 들고 있는 것 — 글 목록, 댓글, 글 사진.

DB 가 멀리 있어(한 번 오가는 데 0.1초쯤) 목록 하나를 새로 만드는 데 1초 가까이 걸린다. 누가 보든 같은 부분은 여기 두고
바뀌면 바로 버린다.

  feed:…             피드·종목 토론·인기 글 목록(글쓴이 이름과 사진 주소까지 들어 있다)
  comments:{글}:     글 하나의 댓글
  글 사진            바이트 그대로 여기 따로 둔다 — 한 장이 수백 KB 라, 공용 캐시에 넣으면 차트·재무의 지난 값을 밀어낸다

── 만드는 사이에 글이 바뀌면 ──────────────────────────────

목록을 읽어 담는 사이에 누가 글을 지워 칸을 비웠는데, 읽고 있던 쪽이 옛 목록을 뒤늦게 담으면 지운 글이 한참 더 나온다.
그래서 비울 때마다 판 번호를 올리고, **만들기 시작한 때의 판과 같을 때만** 담는다(지금판 → 만들기 → 담기)."""
import logging
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Optional

from app.core import after_answer
from app.core.cache import cache

log = logging.getLogger(__name__)

목록, 댓글, 사진 = "feed", "comments", "photo"

_자물쇠 = threading.Lock()
_판: dict[str, int] = {}

#: 목록을 비운 뒤 피드 첫 쪽을 미리 만들어 두는 일. 서버가 뜰 때 정한다(scheduler/start) — 다음에 들어온 사람이 기다리지 않게
_데우기: Optional[Callable[[], None]] = None
_데우는중 = False


def 지금판(갈래: str) -> int:
    with _자물쇠:
        return _판.get(갈래, 0)


def 담기(갈래: str, 열쇠: str, 값: Any, 초: int, 시작판: int) -> bool:
    """만들기 시작한 뒤로 비운 적이 없으면 담는다."""
    with _자물쇠:
        if _판.get(갈래, 0) != 시작판:
            return False
        cache.set(열쇠, 값, 초)
        return True


# ── 글 사진 ──
#: 사진에 쓰는 메모리의 상한(바이트)과 들고 있는 시간(초)
사진_상한 = 8 * 1024 * 1024
사진_들고있기 = 600
#: (글, 이름) → (형식, 바이트, 담은 때)
_사진들: "OrderedDict[tuple[int, str], tuple[str, bytes, float]]" = OrderedDict()


def 사진_꺼내기(글: int, 이름: str) -> Optional[tuple[str, bytes]]:
    with _자물쇠:
        칸 = _사진들.get((글, 이름))
        if 칸 is None or time.monotonic() - 칸[2] > 사진_들고있기:
            return None
        _사진들.move_to_end((글, 이름))
        return 칸[0], 칸[1]


def 사진_담기(글: int, 이름: str, 형식: str, 바이트: bytes, 시작판: int) -> None:
    with _자물쇠:
        if _판.get(사진, 0) != 시작판:
            return
        _사진들[(글, 이름)] = (형식, 바이트, time.monotonic())
        _사진들.move_to_end((글, 이름))
        while len(_사진들) > 1 and sum(len(c[1]) for c in _사진들.values()) > 사진_상한:
            _사진들.popitem(last=False)


def 사진_비우기(글: int) -> None:
    with _자물쇠:
        _판[사진] = _판.get(사진, 0) + 1
        for 열쇠 in [k for k in _사진들 if k[0] == 글]:
            _사진들.pop(열쇠, None)


# ── 비우기 ──
def _비우기(갈래: str, 머리: str) -> None:
    """실패해도 부른 쪽(글쓰기·지우기)은 멈추지 않는다."""
    try:
        with _자물쇠:
            _판[갈래] = _판.get(갈래, 0) + 1
            cache.delete_pattern(머리)
    except Exception:
        log.exception("커뮤니티 캐시 비우기 실패: %s", 머리)


def 목록_비우기() -> None:
    """글이 바뀌었다. 쪽·정렬·시장·검색어마다 칸이 따로라 어느 칸에 그 글이 들었는지 알 수 없다 — 모두 버린다."""
    _비우기(목록, "feed:")
    _데우기_맡기기()


def 댓글_비우기(글: Optional[int] = None) -> None:
    _비우기(댓글, "comments:" if 글 is None else f"comments:{글}:")


def 글_비우기(글: int) -> None:
    """글 하나가 지워졌거나 가려졌거나 다시 보이게 됐다."""
    사진_비우기(글)
    댓글_비우기(글)
    목록_비우기()


def 사람_비우기(번호: int) -> None:
    """이름·사진·색이 바뀌었거나 탈퇴했다 — 그 사람이 쓴 글과 댓글이 어디에 들었는지 알 수 없어 모두 버린다."""
    cache.delete(f"avatar:{번호}")
    댓글_비우기()
    목록_비우기()


def 데우기_정하기(일: Optional[Callable[[], None]]) -> None:
    global _데우기
    _데우기 = 일


def _데우기_맡기기() -> None:
    """미리 만들기를 뒤로 넘긴다 — 이미 줄 서 있으면 또 넘기지 않는다."""
    global _데우는중
    with _자물쇠:
        if _데우기 is None or _데우는중 or not after_answer.켜졌나():
            return
        _데우는중 = True
    after_answer.뒤에서(_데우기_하기)


def _데우기_하기() -> None:
    global _데우는중
    with _자물쇠:
        _데우는중 = False           # 만드는 사이에 또 바뀌면 한 번 더 만들 수 있게, 시작할 때 내린다
        일 = _데우기
    if 일 is not None:
        일()


def 비우기() -> None:
    """시험에서 처음 상태로."""
    global _데우기, _데우는중
    with _자물쇠:
        _데우기, _데우는중 = None, False
        _사진들.clear()
        for 머리 in ("feed:", "comments:"):
            cache.delete_pattern(머리)
