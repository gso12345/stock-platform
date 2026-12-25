"""조회수 — 같은 사람이 새로고침해도 한 번만 센다.

누가 봤는지는 서버 메모리에만 몇 시간 두고 DB 에 적지 않는다. 센 수도 모아 두었다가 1분마다, 그리고 서버가 꺼질 때 한
문장으로 넣는다(scheduler/periodic · main) — 글을 열 때마다 DB 에 쓰느라 여는 사람이 기다리지 않는다."""
import logging
import threading
import time
from collections import Counter
from typing import Optional

from fastapi import Depends, Request
from sqlalchemy import text

from app.core.activity import 사람의_브라우저인가
from app.core.bounded_dict import 상한사전
from app.core.deps import get_current_user
from app.core.rate_limit_key import 제한열쇠

log = logging.getLogger(__name__)

#: 같은 사람이 이만큼 지나 다시 열면 한 번 더 센다(초)
다시셀때 = 6 * 3600

_자물쇠 = threading.Lock()
#: (글, 보는 이) → 본 때
_본때: 상한사전 = 상한사전(20_000)
_모은수: Counter = Counter()


def 보는이(request: Request, current_user=Depends(get_current_user)) -> Optional[int]:
    """조회수를 셀 때 쓰는 '누구' — 로그인했으면 번호, 아니면 접속한 곳. 로봇이면 None(안 센다).

    접속한 곳은 그대로 두지 않고 서버가 뜰 때마다 달라지는 숫자로 바꿔 든다(파이썬의 hash)."""
    if current_user is not None:
        return hash(("회원", current_user.id))
    if not 사람의_브라우저인가(request.headers.get("user-agent") or ""):
        return None
    return hash(("손님", 제한열쇠(request)))


def 세기(글: int, 누구: Optional[int]) -> int:
    """이번에 봤다고 적고, DB 에 아직 안 넣은 이 글의 조회수를 돌려준다."""
    with _자물쇠:
        if 누구 is not None:
            이제 = time.monotonic()
            마지막 = _본때.get((글, 누구))
            if 마지막 is None or 이제 - 마지막 > 다시셀때:
                _본때[(글, 누구)] = 이제
                _모은수[글] += 1
        return _모은수.get(글, 0)


def 조회수_넣기() -> int:
    """모은 수를 DB 에 더한다. 넣은 글 수를 돌려준다. 실패하면 다음에 다시 넣게 되돌려 둔다."""
    with _자물쇠:
        넣을것 = dict(_모은수)
        _모은수.clear()
    if not 넣을것:
        return 0
    from app.db.database import engine
    번호들 = sorted(넣을것)
    try:
        with engine.begin() as conn:
            for i in range(0, len(번호들), 200):
                묶음 = 번호들[i:i + 200]
                값 = {f"p{k}": 글 for k, 글 in enumerate(묶음)} | {f"n{k}": 넣을것[글] for k, 글 in enumerate(묶음)}
                경우 = " ".join(f"WHEN :p{k} THEN :n{k}" for k in range(len(묶음)))
                자리 = ", ".join(f":p{k}" for k in range(len(묶음)))
                conn.execute(text(f"UPDATE stock_posts SET view_count = COALESCE(view_count, 0) + CASE id {경우} ELSE 0 END "
                                  f"WHERE id IN ({자리})"), 값)
        return len(번호들)
    except Exception as e:
        with _자물쇠:
            _모은수.update(넣을것)
        log.warning("조회수를 못 넣었습니다(다음에 다시): %s", type(e).__name__)
        return 0


def 비우기() -> None:
    """시험에서 처음 상태로."""
    with _자물쇠:
        _본때.clear()
        _모은수.clear()
