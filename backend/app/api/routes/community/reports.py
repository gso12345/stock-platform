"""신고 — 글·댓글. 쪽지 신고는 dm.py 가 받는다."""
from fastapi import APIRouter, Body, Depends, HTTPException, Path, Request
from sqlalchemy.orm import Session

from app.core.deps import require_community_active
from app.db.database import get_db
from app.models.community import Report, StockComment, StockPost
from app.models.user import User

from ._common import limiter
from .schemas import ReportIn

router = APIRouter()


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
    post = db.query(StockPost).filter(StockPost.id == post_id, StockPost.is_deleted.isnot(True)).first()
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    existing = db.query(Report).filter(Report.reporter_id == current.id, Report.post_id == post_id).first()
    if existing:
        raise HTTPException(409, "이미 신고한 게시글입니다")
    report = Report(reporter_id=current.id, post_id=post_id, reason=body.reason)
    db.add(report)
    db.commit()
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
    comment = db.query(StockComment).filter(StockComment.id == comment_id, StockComment.is_deleted.isnot(True)).first()
    if not comment:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    existing = db.query(Report).filter(Report.reporter_id == current.id, Report.comment_id == comment_id).first()
    if existing:
        raise HTTPException(409, "이미 신고한 댓글입니다")
    report = Report(reporter_id=current.id, comment_id=comment_id, reason=body.reason)
    db.add(report)
    db.commit()
    return {"message": "신고가 접수되었습니다"}
