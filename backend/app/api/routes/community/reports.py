"""신고 — 글·댓글. 쪽지 신고는 dm.py 가 받는다.

신고가 여러 사람에게서 모이면 관리자가 보기 전에 먼저 가린다(_모였으면_가리기). 관리자 화면에서 기각하면 다시 보인다."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Request
from sqlalchemy import exists, func, insert, literal, select
from sqlalchemy.orm import Session

from app.core import community_cache
from app.core.deps import require_community_active
from app.db.database import get_db
from app.models.community import Report, StockComment, StockPost
from app.models.user import User

from ._common import limiter
from .schemas import ReportIn

router = APIRouter()

#: 서로 다른 사람 이만큼이 신고하면 가린다
가리는_사람수 = 5
#: 가입한 지 이보다 안 된 계정의 신고는 이 수에 넣지 않는다 — 계정을 여럿 만들어 남의 글을 가리지 못하게
세는_계정나이 = timedelta(days=1)


@router.post("/posts/{post_id}/report", status_code=201)
@limiter.limit("20/hour")
def report_post(
    request: Request,
    post_id: int = Path(...),
    body: ReportIn = Body(...),
    db: Session = Depends(get_db),
    current: User = Depends(require_community_active),
):
    """게시글 신고"""
    글 = _붙들기(db, StockPost, post_id)
    if not 글:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    if 글.user_id == current.id:
        raise HTTPException(400, "내가 쓴 글은 신고할 수 없어요")
    if not 신고_넣기(db, Report.post_id, post_id, current.id, body.reason):
        raise HTTPException(409, "이미 신고한 게시글입니다")
    가렸나 = _모였으면_가리기(db, StockPost, post_id, Report.post_id, 글.user_id)
    db.commit()
    if 가렸나:
        community_cache.글_비우기(post_id)
    return {"message": "신고가 접수되었습니다"}


@router.post("/comments/{comment_id}/report", status_code=201)
@limiter.limit("20/hour")
def report_comment(
    request: Request,
    comment_id: int = Path(...),
    body: ReportIn = Body(...),
    db: Session = Depends(get_db),
    current: User = Depends(require_community_active),
):
    """댓글 신고"""
    댓글 = _붙들기(db, StockComment, comment_id, StockComment.post_id)
    if not 댓글:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    if 댓글.user_id == current.id:
        raise HTTPException(400, "내가 쓴 댓글은 신고할 수 없어요")
    if not 신고_넣기(db, Report.comment_id, comment_id, current.id, body.reason):
        raise HTTPException(409, "이미 신고한 댓글입니다")
    가렸나 = _모였으면_가리기(db, StockComment, comment_id, Report.comment_id, 댓글.user_id)
    db.commit()
    if 가렸나:
        community_cache.댓글_비우기(댓글.post_id)
    return {"message": "신고가 접수되었습니다"}


def _붙들기(db: Session, 표, 번호: int, *칸들):
    """신고할 글(댓글)을 붙들고 읽는다. 없으면 None.

    같은 것을 신고하는 사람들이 차례로 들어온다 — 그러지 않으면 마지막 두 사람이 같은 순간에 신고했을 때 서로의 신고를 못
    보고, 다섯이 모였는데 안 가려진다. 지우는 중이면 끝나기를 기다렸다가 없다고 답한다."""
    return (db.query(표.user_id, *칸들).filter(표.id == 번호, 표.is_deleted.isnot(True))
            .with_for_update(key_share=True).first())


def 신고_넣기(db: Session, 칸, 번호: int, 나: int, 사유: str) -> bool:
    """내 신고 한 줄. 이미 신고했으면 False. commit 은 부르는 쪽이 한다."""
    이미 = exists().where(Report.reporter_id == 나, 칸 == 번호)
    return bool(db.execute(insert(Report).from_select(
        ["reporter_id", 칸.key, "reason"], select(literal(나), literal(번호), literal(사유)).where(~이미))).rowcount)


def _모였으면_가리기(db: Session, 표, 번호: int, 칸, 글쓴이: Optional[int]) -> bool:
    """처리 안 된 신고가 서로 다른 사람 다섯에게서 모였으면 글(댓글)을 가린다. commit 은 부르는 쪽이 한다.

    가린 신고에는 action="auto" 를 적는다 — 관리자가 기각하면 이것을 보고 다시 보이게 한다(admin/reports.py).
    관리자가 쓴 글은 저절로 가리지 않는다."""
    사람수 = (db.query(func.count(func.distinct(Report.reporter_id)))
              .join(User, User.id == Report.reporter_id)
              .filter(칸 == 번호, Report.status == "pending", User.is_active.is_(True),
                      User.created_at <= datetime.now(timezone.utc) - 세는_계정나이).scalar()) or 0
    if 사람수 < 가리는_사람수:
        return False
    if db.query(User.id).filter(User.id == 글쓴이, User.is_admin.is_(True)).first():
        return False
    가린수 = (db.query(표).filter(표.id == 번호, 표.is_blinded.isnot(True))
              .update({표.is_blinded: True}, synchronize_session=False))
    if 가린수:
        (db.query(Report).filter(칸 == 번호, Report.status == "pending")
         .update({Report.action: "auto"}, synchronize_session=False))
    return bool(가린수)
