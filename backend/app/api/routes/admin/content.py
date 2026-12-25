"""커뮤니티 글·댓글 — 살펴보기, 지우기, 가리기."""
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session, defer, selectinload

from app.api.routes.community.removal import 글_지우기, 댓글_지우기
from app.core import community_cache
from app.db.database import get_db
from app.models.user import User

from ._common import limiter, require_admin, 관리기록
from .reports import 남은신고_닫기, 저절로표시_떼기

router = APIRouter()


@router.get("/community/posts/{post_id}/likes")
def admin_post_likes(
    post_id: int,
    limit:  int = Query(100, ge=1, le=300),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """이 글에 좋아요를 누른 사람들.

    화면에는 개수만 있었다. 그런데 좋아요가 갑자기 몰리면 관리자가 보고
    싶은 것은 '몇 개' 가 아니라 '누가' 다 — 같은 사람이 여러 계정으로
    누르는지, 서로 밀어 주는 무리가 있는지는 이름을 봐야 알 수 있다.

    관리자 전용이다. 일반 사용자에게는 이 목록을 주지 않는다 —
    누가 눌렀는지는 그 사람의 활동 기록이고, 공개할 이유가 없다.
    """
    총 = db.execute(text("SELECT COUNT(*) FROM stock_post_likes WHERE post_id = :p"),
                    {"p": post_id}).scalar() or 0
    rows = db.execute(text("""
        SELECT l.user_id, u.username, u.is_active, u.is_admin
        FROM stock_post_likes l
        LEFT JOIN users u ON u.id = l.user_id
        WHERE l.post_id = :p
        ORDER BY l.id DESC LIMIT :l OFFSET :o
    """), {"p": post_id, "l": limit, "o": offset}).mappings().all()
    return {
        "total": 총,
        "items": [{
            "id": r["user_id"],
            # 탈퇴한 사람도 좋아요 행은 남는다 — 빈 줄이 되지 않게 표시한다
            "username": r["username"] or f"(탈퇴 {r['user_id']})",
            "is_active": bool(r["is_active"]) if r["is_active"] is not None else None,
            "is_admin": bool(r["is_admin"]) if r["is_admin"] is not None else False,
        } for r in rows],
    }


# ── 커뮤니티 관리 ────────────────────────────────────────────────────────────

@router.get("/community/posts")
def admin_list_posts(
    page:   int           = Query(1, ge=1, le=100_000),
    limit:  int           = Query(20, ge=1, le=50),
    market: Optional[str] = Query(None),
    db:     Session       = Depends(get_db),
    _:      User          = Depends(require_admin),
):
    from app.models.community import StockPost
    q = db.query(StockPost).filter(StockPost.is_deleted.isnot(True))
    if market and market in ("KR", "US", "ETF"):
        q = q.filter(StockPost.market == market)
    total = q.count()
    posts = (
        q.options(
            defer(StockPost.comment_count),
            defer(StockPost.updated_at),
            selectinload(StockPost.user),
        )
        .order_by(StockPost.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    result = []
    for p in posts:
        try:
            cd = json.loads(p.content)
            title = cd.get("title", "")[:200]
            body  = cd.get("body",  "")[:200]
        except Exception:
            title = ""
            body  = str(p.content)[:200]
        result.append({
            "id":         p.id,
            "symbol":     p.symbol,
            "market":     p.market,
            "user_id":    p.user_id,
            "username":   p.user.username if p.user else "—",
            "title":      title,
            "body":       body,
            "like_count": getattr(p, "like_count", 0) or 0,
            "is_blinded": bool(getattr(p, "is_blinded", False)),
            "created_at": p.created_at.isoformat(),
        })
    return {"total": total, "items": result}


@router.delete("/community/posts/{post_id}", status_code=204)
@limiter.limit("60/minute")
def admin_delete_post(
    request: Request,
    post_id: int     = Path(...),
    db:      Session = Depends(get_db),
    current: User    = Depends(require_admin),
):
    from app.models.community import StockPost
    if not db.query(StockPost.id).filter(StockPost.id == post_id).first():
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    글_지우기(db, post_id)
    db.commit()
    community_cache.글_비우기(post_id)
    관리기록(db, current, "post.delete", "post", post_id)


@router.patch("/community/posts/{post_id}/blind")
def admin_blind_post(
    post_id: int     = Path(...),
    db:      Session = Depends(get_db),
    current: User    = Depends(require_admin),
):
    from app.models.community import StockPost
    post = db.query(StockPost).filter(StockPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    post.is_blinded = True
    저절로표시_떼기(db, post_id, None)
    db.commit()
    community_cache.글_비우기(post_id)
    관리기록(db, current, "post.blind", "post", post_id)
    return {"id": post_id, "is_blinded": True}


@router.patch("/community/posts/{post_id}/unblind")
def admin_unblind_post(
    post_id: int     = Path(...),
    db:      Session = Depends(get_db),
    current: User    = Depends(require_admin),
):
    from app.models.community import StockPost
    post = db.query(StockPost).filter(StockPost.id == post_id).first()
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    post.is_blinded = False
    남은신고_닫기(db, post_id, None)
    db.commit()
    community_cache.글_비우기(post_id)
    관리기록(db, current, "post.unblind", "post", post_id)
    return {"id": post_id, "is_blinded": False}


# ── 댓글 관리 ────────────────────────────────────────────────────────────────

@router.get("/community/comments")
def admin_list_comments(
    page:    int           = Query(1, ge=1, le=100_000),
    limit:   int           = Query(20, ge=1, le=50),
    post_id: Optional[int] = Query(None),
    db:      Session       = Depends(get_db),
    _:       User          = Depends(require_admin),
):
    from app.models.community import StockComment
    q = db.query(StockComment).filter(StockComment.is_deleted.isnot(True))
    if post_id:
        q = q.filter(StockComment.post_id == post_id)
    total = q.count()
    comments = (
        q.options(selectinload(StockComment.user))
        .order_by(StockComment.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "items": [
            {
                "id":         c.id,
                "post_id":    c.post_id,
                "user_id":    c.user_id,
                "username":   c.user.username if c.user else "—",
                "content":    str(c.content)[:300],
                "is_blinded": bool(getattr(c, "is_blinded", False)),
                "parent_id":  c.parent_id,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in comments
        ],
    }


@router.delete("/community/comments/{comment_id}", status_code=204)
@limiter.limit("60/minute")
def admin_delete_comment(
    request: Request,
    comment_id: int     = Path(...),
    db:         Session = Depends(get_db),
    current:    User    = Depends(require_admin),
):
    from app.models.community import StockComment
    글 = db.query(StockComment.post_id).filter(StockComment.id == comment_id).scalar()
    if 글 is None:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    댓글_지우기(db, comment_id)
    db.commit()
    community_cache.댓글_비우기(글)
    관리기록(db, current, "comment.delete", "comment", comment_id)


@router.patch("/community/comments/{comment_id}/blind")
def admin_blind_comment(
    comment_id: int     = Path(...),
    db:         Session = Depends(get_db),
    current:    User    = Depends(require_admin),
):
    from app.models.community import StockComment
    comment = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    글 = comment.post_id
    comment.is_blinded = True
    저절로표시_떼기(db, None, comment_id)
    db.commit()
    community_cache.댓글_비우기(글)
    관리기록(db, current, "comment.blind", "comment", comment_id)
    return {"id": comment_id, "is_blinded": True}


@router.patch("/community/comments/{comment_id}/unblind")
def admin_unblind_comment(
    comment_id: int     = Path(...),
    db:         Session = Depends(get_db),
    current:    User    = Depends(require_admin),
):
    from app.models.community import StockComment
    comment = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    글 = comment.post_id
    comment.is_blinded = False
    남은신고_닫기(db, None, comment_id)
    db.commit()
    community_cache.댓글_비우기(글)
    관리기록(db, current, "comment.unblind", "comment", comment_id)
    return {"id": comment_id, "is_blinded": False}
