"""차단 — 막은 사람의 글·댓글은 내 화면에 안 나오고, 둘 사이에는 댓글·답글·팔로우·대화가 오가지 않는다.

막힌 사람에게 '차단당했다' 고 알리지 않는다. 알리면 다른 계정으로 다시 찾아오게 만든다. 막는 버튼은 프로필과 대화방에
있다(routes/dm.py)."""
from sqlalchemy import and_, exists, or_, text
from sqlalchemy.orm import Session

from app.models.community import UserBlock


def 막혔나(db: Session, 가: int, 나: int) -> bool:
    """어느 쪽이든 막았나 — 막힌 사이에는 양쪽 모두 못 보낸다."""
    return db.query(UserBlock.id).filter(막힌사이(가, 나)).first() is not None


def 막힌사이(가, 나):
    """어느 쪽이든 막은 줄 — 질의의 조건. 번호 대신 칸(StockPost.user_id 등)을 넣어도 된다."""
    return or_(and_(UserBlock.blocker_id == 가, UserBlock.blocked_id == 나),
               and_(UserBlock.blocker_id == 나, UserBlock.blocked_id == 가))


def 내가막은칸(나: int, 상대칸):
    """'내가 이 사람을 막았나' 를 목록 질의에 붙이는 칸(EXISTS) — 따로 묻지 않으려고."""
    return exists().where(UserBlock.blocker_id == 나, UserBlock.blocked_id == 상대칸)


def 사이_정리(db: Session, 나: int, 상대: int) -> None:
    """막는 순간 서로의 팔로우를 끊고, 그 사람이 나에게 남긴 알림을 치운다. commit 은 부르는 쪽이 한다."""
    db.execute(text("DELETE FROM user_follows WHERE (follower_id = :me AND following_id = :you) "
                    "OR (follower_id = :you AND following_id = :me)"), {"me": 나, "you": 상대})
    db.execute(text("DELETE FROM notifications WHERE user_id = :me AND actor_id = :you"), {"me": 나, "you": 상대})
