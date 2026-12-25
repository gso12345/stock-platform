"""좋아요·투표·저장 — 같은 순간에 여럿이 눌러도, 한 사람이 두 번 눌러도 수가 맞게.

읽은 수에 1을 더해 다시 적으면, 셋이 동시에 눌렀을 때 셋 다 같은 수를 읽어 1만 는다. 그래서 '몇이 됐나' 를 DB 에 맡긴다.
  1) 내 줄을 지우거나 넣는다 — **정말로 바뀐 줄 수** 를 본다(이미 있으면 0줄)
  2) 바뀐 만큼만 DB 안에서 더하거나 뺀다(like_count = like_count + 1) — 여럿이 눌러도 DB 가 차례로 더한다"""
import logging
from typing import NamedTuple, Optional

from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.community import StockPostPollVote

log = logging.getLogger(__name__)

_보임 = "is_deleted IS NOT TRUE AND is_blinded IS NOT TRUE"


class 누른결과(NamedTuple):
    눌렀나: bool
    수: int
    #: 이번에 새로 눌렀나 — 알림은 그때만
    새로: bool
    글쓴이: int
    글: int
    #: 댓글이면 그 내용(알림 미리보기), 글이면 빈 글자
    내용: str


#: 종류 → (대상 표, 좋아요 표, 대상을 가리키는 칸, 글 번호 칸, 미리보기 칸)
_종류 = {
    "글":   ("stock_posts", "stock_post_likes", "post_id", "id", "''"),
    "댓글": ("stock_comments", "stock_comment_likes", "comment_id", "post_id", "content"),
}


def 좋아요(db: Session, 종류: str, 대상: int, 나: int, 켤까: Optional[bool] = None) -> Optional[누른결과]:
    """켤까 — True 켜기, False 끄기, None 이면 뒤집기. 대상이 없거나 안 보이면 None. commit 까지 한다."""
    표, 좋아요표, 칸, 글칸, 내용칸 = _종류[종류]
    값 = {"t": 대상, "u": 나}
    더할수 = 0
    try:
        if 켤까 is not True:
            더할수 = -(db.execute(text(f"DELETE FROM {좋아요표} WHERE {칸} = :t AND user_id = :u"), 값).rowcount or 0)
        if 더할수 == 0 and 켤까 is not False:
            더할수 = db.execute(text(
                f"INSERT INTO {좋아요표} ({칸}, user_id) SELECT id, :u FROM {표} WHERE id = :t AND {_보임} "
                "ON CONFLICT DO NOTHING"), 값).rowcount or 0
        줄 = db.execute(text(
            f"UPDATE {표} SET like_count = CASE WHEN COALESCE(like_count, 0) + :d < 0 THEN 0 "
            f"ELSE COALESCE(like_count, 0) + :d END WHERE id = :t AND {_보임} "
            f"RETURNING like_count, user_id, {글칸}, {내용칸}"), {"t": 대상, "d": 더할수}).first()
        if 줄 is None:
            db.rollback()
            return None
        db.commit()
    except IntegrityError:
        db.rollback()                   # 누르는 사이에 지워졌다
        return None
    눌렀나 = 더할수 > 0 or (더할수 == 0 and 켤까 is not False)
    return 누른결과(눌렀나, int(줄[0] or 0), 더할수 > 0, 줄[1], 줄[2], 줄[3] or "")


def 투표(db: Session, 글: int, 나: int, 고른것: int) -> bool:
    """고른 칸을 적는다(다시 고르면 바꾼다). commit 까지. 그 사이 글이 지워졌으면 False."""
    값 = {"p": 글, "u": 나, "o": 고른것}
    바꾸기 = text("UPDATE stock_post_poll_votes SET option_index = :o WHERE post_id = :p AND user_id = :u")
    try:
        if not db.execute(바꾸기, 값).rowcount:
            넣었나 = db.execute(text("INSERT INTO stock_post_poll_votes (post_id, user_id, option_index) "
                                  "VALUES (:p, :u, :o) ON CONFLICT DO NOTHING"), 값).rowcount
            if not 넣었나:
                db.execute(바꾸기, 값)      # 두 번 눌러 다른 요청이 먼저 넣었다
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def 표수(db: Session, 글: int) -> dict[int, int]:
    return {항목: 수 for 항목, 수 in db.query(StockPostPollVote.option_index, func.count(StockPostPollVote.id))
            .filter(StockPostPollVote.post_id == 글).group_by(StockPostPollVote.option_index).all()}


def 저장(db: Session, 글: int, 나: int, 켤까: bool) -> bool:
    """글을 저장하거나 저장을 푼다. commit 까지. 글이 없으면 False."""
    값 = {"p": 글, "u": 나}
    try:
        if 켤까:
            있나 = db.execute(text(f"SELECT 1 FROM stock_posts WHERE id = :p AND {_보임}"), 값).first()
            if not 있나:
                return False
            db.execute(text("INSERT INTO stock_post_saves (post_id, user_id) VALUES (:p, :u) ON CONFLICT DO NOTHING"), 값)
        else:
            db.execute(text("DELETE FROM stock_post_saves WHERE post_id = :p AND user_id = :u"), 값)
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def 좋아요수_맞추기() -> int:
    """적힌 좋아요 수가 실제로 누른 수와 다른 줄만 고친다 — 서버가 뜬 뒤 한 번(main._뒤늦은_손질)."""
    from app.db.database import SessionLocal
    db = SessionLocal()
    고친수 = 0
    try:
        for 표, 좋아요표, 칸, _글칸, _내용칸 in _종류.values():
            실제 = f"(SELECT COUNT(*) FROM {좋아요표} l WHERE l.{칸} = {표}.id)"
            고친수 += db.execute(text(f"UPDATE {표} SET like_count = {실제} "
                                    f"WHERE COALESCE(like_count, 0) <> {실제}")).rowcount or 0
        db.commit()
        return 고친수
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
