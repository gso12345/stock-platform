"""글과 댓글 지우기 — 가리키는 것까지 빠짐없이, 순서대로. 글쓴이와 관리자가 같은 길을 쓴다.

외래키에 ON DELETE 가 없어서 가리키는 줄을 먼저 지우지 않으면 PostgreSQL 이 삭제를 막는다(신고·알림·저장·좋아요 …).
표가 새로 생기면 여기와 회원 지우기(services/account_delete)에 같이 넣는다. commit 은 부르는 쪽이 한다."""
from sqlalchemy import text
from sqlalchemy.orm import Session

#: 이 댓글과 그 아래 달린 답글 모두
_딸린댓글 = ("(WITH RECURSIVE t(id) AS (SELECT id FROM stock_comments WHERE id = :c UNION "
             "SELECT s.id FROM stock_comments s JOIN t ON s.parent_id = t.id) SELECT id FROM t)")
_글의댓글 = "(SELECT id FROM stock_comments WHERE post_id = :p)"

_글_지우는문장 = (
    f"DELETE FROM reports WHERE post_id = :p OR comment_id IN {_글의댓글}",
    f"DELETE FROM notifications WHERE post_id = :p OR comment_id IN {_글의댓글}",
    f"DELETE FROM stock_comment_likes WHERE comment_id IN {_글의댓글}",
    "DELETE FROM stock_comments WHERE post_id = :p",
    "DELETE FROM stock_post_poll_votes WHERE post_id = :p",
    "DELETE FROM stock_post_likes WHERE post_id = :p",
    "DELETE FROM stock_post_saves WHERE post_id = :p",
    "DELETE FROM stock_post_images WHERE post_id = :p",
    "DELETE FROM stock_posts WHERE id = :p",
)
_댓글_지우는문장 = (
    f"DELETE FROM reports WHERE comment_id IN {_딸린댓글}",
    f"DELETE FROM notifications WHERE comment_id IN {_딸린댓글}",
    f"DELETE FROM stock_comment_likes WHERE comment_id IN {_딸린댓글}",
    f"DELETE FROM stock_comments WHERE id IN {_딸린댓글}",
)


#: 지우는 사이에 새 댓글·좋아요·알림이 달리면 외래키에 걸려 삭제가 통째로 실패한다. 그래서 먼저 붙든다 — 맨 위(글·댓글)를
#: 붙들어 그 아래에 더 못 달게 한 뒤, 이미 달린 댓글을 붙든다(하나로 합치면 앞의 것을 기다리는 동안 달린 댓글을 놓친다)
_글_붙드는문장 = ("SELECT 1 FROM stock_posts WHERE id = :p FOR UPDATE",
             "SELECT 1 FROM stock_comments WHERE post_id = :p FOR UPDATE")
_댓글_붙드는문장 = ("SELECT 1 FROM stock_comments WHERE id = :c FOR UPDATE",
              f"SELECT 1 FROM stock_comments WHERE id IN {_딸린댓글} FOR UPDATE")


def _차례로(db: Session, 붙드는문장: tuple, 지우는문장: tuple, 값: dict) -> None:
    if db.get_bind().dialect.name == "postgresql":
        # 한 번에 보낸다 — DB 가 멀어서, 하나씩 보내면 문장 수만큼 오가는 시간이 붙는다
        db.execute(text(";\n".join(붙드는문장 + 지우는문장)), 값)
        return
    for 문장 in 지우는문장:                 # SQLite 는 쓰기를 하나씩 세우므로 붙들 것이 없다
        db.execute(text(문장), 값)


def 글_지우기(db: Session, 글: int) -> None:
    _차례로(db, _글_붙드는문장, _글_지우는문장, {"p": 글})


def 댓글_지우기(db: Session, 댓글: int) -> None:
    _차례로(db, _댓글_붙드는문장, _댓글_지우는문장, {"c": 댓글})
