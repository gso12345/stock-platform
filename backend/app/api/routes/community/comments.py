"""댓글 — 목록, 쓰기·고치기·지우기, 좋아요."""
from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session, defer, selectinload

from app.core import inputs as 한도
from app.core.deps import get_current_user, require_community_active
from app.db.database import get_db
from app.models.community import StockComment, StockCommentLike, StockPost, UserProfile

from ._common import _COMMENT_VISIBLE, _POST_VISIBLE, display_name, get_profile, limiter
from .notifications import _notify
from .schemas import CommentCreate, CommentUpdate
from .serialize import _liked_comment_ids, _ser_comment

router = APIRouter()


# ── 댓글 목록 ─────────────────────────────────────────────────
@router.get("/posts/{post_id}/comments")
def list_comments(
    post_id: int = Path(...),
    sort:    str = Query(default="latest", pattern="^(latest|popular)$"),
    db:      Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    exists = db.execute(
        text("SELECT 1 FROM stock_posts WHERE id = :pid AND is_deleted IS NOT TRUE AND is_blinded IS NOT TRUE LIMIT 1"),
        {"pid": post_id},
    ).fetchone()
    if not exists:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    uid = current_user.id if current_user else None
    order = StockComment.like_count.desc() if sort == "popular" else StockComment.created_at.asc()
    root = (
        db.query(StockComment)
        .filter(
            StockComment.post_id == post_id,
            StockComment.parent_id == None,
            StockComment.is_deleted.isnot(True),
            StockComment.is_blinded.isnot(True),
        )
        .options(
            selectinload(StockComment.user),
            selectinload(StockComment.replies).selectinload(StockComment.user),
        )
        .order_by(order)
        .all()
    )
    # 작성자 프로필과 '내가 누른 좋아요'를 각각 한 번에 가져온다
    all_user_ids: set = set()
    all_comment_ids: list = []
    for c in root:
        all_user_ids.add(c.user_id)
        all_comment_ids.append(c.id)
        for r in c.replies:
            all_user_ids.add(r.user_id)
            all_comment_ids.append(r.id)
    cm_profiles_map: dict = (
        {p.user_id: p for p in db.query(UserProfile).filter(UserProfile.user_id.in_(list(all_user_ids))).all()}
        if all_user_ids else {}
    )
    cm_liked = _liked_comment_ids(db, uid, all_comment_ids)
    return [_ser_comment(c, uid, db, cm_profiles_map, cm_liked) for c in root]


# ── 댓글 작성 ─────────────────────────────────────────────────
@router.post("/posts/{post_id}/comments", status_code=201)
@limiter.limit("20/minute")
def create_comment(
    request: Request,
    body:    CommentCreate,
    post_id: int = Path(...),
    db:      Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    post = (
        db.query(StockPost)
        .filter(StockPost.id == post_id, *_POST_VISIBLE)
        .options(defer(StockPost.comment_count), defer(StockPost.updated_at))
        .first()
    )
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다")
    parent = None
    if body.parent_id:
        parent = db.query(StockComment).filter(
            StockComment.id == body.parent_id, StockComment.post_id == post_id,
            *_COMMENT_VISIBLE,
        ).first()
        if not parent:
            raise HTTPException(404, "부모 댓글을 찾을 수 없습니다")
    post_author_id = post.user_id
    parent_author_id = parent.user_id if parent else None
    달린수 = db.query(StockComment.id).filter(StockComment.post_id == post_id, *_COMMENT_VISIBLE).count()
    if 달린수 >= 한도.글당댓글_최대:
        raise HTTPException(400, "이 글에는 댓글을 더 달 수 없어요")
    c = StockComment(post_id=post_id, parent_id=body.parent_id,
                     user_id=current_user.id, content=body.content.strip())
    db.add(c)
    db.commit()
    db.refresh(c)
    uid = current_user.id

    # 답글이면 부모 댓글 작성자에게, 아니면 글쓴이에게 알린다.
    # 답글이 글쓴이의 댓글에 달린 경우 두 번 알리지 않도록 받는 사람을 모아서 처리한다
    if parent_author_id is not None:
        _notify(db, user_id=parent_author_id, actor_id=uid, kind="reply",
                post_id=post_id, comment_id=c.id, preview=c.content)
        if post_author_id != parent_author_id:
            _notify(db, user_id=post_author_id, actor_id=uid, kind="comment",
                    post_id=post_id, comment_id=c.id, preview=c.content)
    else:
        _notify(db, user_id=post_author_id, actor_id=uid, kind="comment",
                post_id=post_id, comment_id=c.id, preview=c.content)

    profile = get_profile(db, uid)
    return {
        "id": c.id, "parent_id": c.parent_id, "user_id": uid,
        "username": display_name(current_user, profile),
        "avatar_color": profile.avatar_color,
        "content": c.content, "like_count": 0, "liked": False,
        "created_at": c.created_at.isoformat(), "is_mine": True, "replies": [],
    }

@router.put("/comments/{comment_id}")
@limiter.limit("20/minute")
def update_comment(
    request: Request,
    comment_id: int = Path(...),
    payload:    CommentUpdate = Body(...),
    db:         Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    c = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not c or c.is_deleted:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    if c.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(403, "수정 권한이 없습니다")
    c.content = payload.content.strip()
    db.commit()
    return {"id": comment_id, "content": c.content}


# ── 댓글 삭제 ─────────────────────────────────────────────────
@router.delete("/comments/{comment_id}", status_code=204)
@limiter.limit("20/minute")
def delete_comment(
    request: Request,
    comment_id: int = Path(...),
    db:         Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    c = db.query(StockComment).filter(StockComment.id == comment_id).first()
    if not c or c.is_deleted:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    if c.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(403, "삭제 권한이 없습니다")
    # 대댓글 좋아요 → 대댓글 → 댓글 좋아요 순으로 명시적 삭제.
    # 이 댓글과 대댓글을 가리키는 알림도 함께 지운다(외래키)
    db.execute(text("DELETE FROM notifications WHERE comment_id = :cid OR comment_id IN (SELECT id FROM stock_comments WHERE parent_id = :cid)"), {"cid": comment_id})
    db.execute(text("DELETE FROM stock_comment_likes WHERE comment_id IN (SELECT id FROM stock_comments WHERE parent_id = :cid)"), {"cid": comment_id})
    db.execute(text("DELETE FROM stock_comments WHERE parent_id = :cid"), {"cid": comment_id})
    db.execute(text("DELETE FROM stock_comment_likes WHERE comment_id = :cid"), {"cid": comment_id})
    db.delete(c)
    db.commit()


# ── 댓글 좋아요 ───────────────────────────────────────────────
@router.post("/comments/{comment_id}/like")
@limiter.limit("60/minute")
def toggle_comment_like(
    request: Request,
    comment_id: int = Path(...),
    db:         Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    c = db.query(StockComment).filter(StockComment.id == comment_id, *_COMMENT_VISIBLE).first()
    if not c:
        raise HTTPException(404, "댓글을 찾을 수 없습니다")
    existing = db.query(StockCommentLike).filter(
        StockCommentLike.comment_id == comment_id, StockCommentLike.user_id == current_user.id
    ).first()
    if existing:
        db.delete(existing)
        c.like_count = max(0, c.like_count - 1)
        liked = False
    else:
        db.add(StockCommentLike(comment_id=comment_id, user_id=current_user.id))
        c.like_count += 1
        liked = True
    like_count, author_id, post_id, preview = c.like_count, c.user_id, c.post_id, c.content
    db.commit()
    if liked:
        _notify(db, user_id=author_id, actor_id=current_user.id, kind="comment_like",
                post_id=post_id, comment_id=comment_id, preview=preview)
    return {"liked": liked, "like_count": like_count}
