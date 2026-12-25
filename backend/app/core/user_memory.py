"""로그인한 사람을 잠깐 들고 있기 — **읽기만 하는 길에서만** 쓴다(db/database.읽기만).

요청마다 토큰의 주인이 아직 있나·정지됐나·비밀번호를 바꿨나를 DB 에 묻는다. 화면 하나가 요청을 대여섯 개 보내니 같은
것을 대여섯 번 묻고, 그때마다 DB 까지 오가는 0.1초가 붙는다. 그래서 1분 동안 들고 있는다.

  · users 표가 바뀌면(정지·비밀번호·탈퇴 …) 그 자리에서 모두 버린다 — 어느 코드가 바꿨든 엔진에서 문장을 보고 안다
  · 막 바뀐 뒤 몇 초는 담지 않는다. 바꾼 쪽이 확정하기 직전에 읽은 옛 줄이 담기지 않게
  · 쓰는 길(글쓰기·좋아요·관리자 …)은 늘 DB 에 묻는다
  · 토큰의 판(token_version)과 정지 여부는 꺼낸 것으로도 똑같이 확인한다(core/deps)"""
import re
import threading
import time

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.core.bounded_dict import 상한사전

들고있기 = 60.0
_바뀐뒤쉼 = 3.0
_바꾸는문장 = re.compile(r'^\s*(?:update|insert\s+into|delete\s+from)\s+"?users\b', re.I)

_자물쇠 = threading.Lock()
_사람: 상한사전 = 상한사전(500)          # 번호 → (User, 읽은 때)
_바뀐때 = float("-inf")


def 꺼내기(번호: int):
    칸 = _사람.get(번호)
    if 칸 is None or time.monotonic() - 칸[1] > 들고있기:
        return None
    return 칸[0]


def 담기(사람, 읽기시작: float) -> None:
    with _자물쇠:
        if 읽기시작 - _바뀐때 > _바뀐뒤쉼:
            _사람[사람.id] = (사람, 읽기시작)


def 비우기() -> None:
    global _바뀐때
    with _자물쇠:
        _바뀐때 = time.monotonic()
        _사람.clear()


def 잊기() -> None:
    """시험에서 처음 상태로."""
    global _바뀐때
    with _자물쇠:
        _바뀐때 = float("-inf")
        _사람.clear()


@event.listens_for(Engine, "after_cursor_execute")
def _문장뒤(conn, cursor, statement, parameters, context, executemany) -> None:
    if _바꾸는문장.match(statement):
        conn.info["회원표_바뀜"] = True
        비우기()


@event.listens_for(Engine, "commit")
def _확정(conn) -> None:
    if conn.info.pop("회원표_바뀜", None):
        비우기()
