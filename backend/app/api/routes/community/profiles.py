"""프로필·팔로우·최근 활동."""
from fastapi import APIRouter, Depends, HTTPException, Path, Request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from app.core.cache import cache
from app.core.deps import get_current_user, require_community_active, require_user
from app.db.database import get_db
from app.models.community import StockComment, StockPost, UserFollow, UserProfile
from app.models.user import User

from ._common import (
    _COMMENT_VISIBLE,
    _POST_VISIBLE,
    _validate_uploaded_image,
    _사진주소,
    get_profile,
    limiter,
)
from .content import decode_content
from .notifications import _notify
from .schemas import ProfileUpdate
from .serialize import _댓글수

router = APIRouter()


# ── 프로필 조회 ────────────────────────────────────────────────
@router.get("/profile/me")
def get_my_profile(
    db:           Session = Depends(get_db),
    current_user=Depends(require_user),
):
    p = get_profile(db, current_user.id)
    db.commit()
    return {
        "user_id":      current_user.id,
        "username":     current_user.username,
        "nickname":     p.nickname,
        "avatar_color": p.avatar_color,
        "bio":          p.bio,
        "avatar_url":   p.avatar_url,
    }


@router.put("/profile/me")
@limiter.limit("10/minute")
def update_my_profile(
    request: Request,
    body:         ProfileUpdate,
    db:           Session = Depends(get_db),
    current_user=Depends(require_user),
):
    p = get_profile(db, current_user.id)
    if body.nickname is not None:
        nick = body.nickname.strip()
        if len(nick) > 50:
            raise HTTPException(422, "닉네임은 50자 이내로 입력해 주세요")
        p.nickname = nick or None
    if body.avatar_color is not None:
        if not (0 <= body.avatar_color <= 7):
            raise HTTPException(422, "유효하지 않은 색상입니다")
        p.avatar_color = body.avatar_color
    if body.bio is not None:
        bio = body.bio.strip()
        if len(bio) > 200:
            raise HTTPException(422, "소개는 200자 이내로 입력해 주세요")
        p.bio = bio or None
    if body.avatar_url is not None:
        _validate_uploaded_image(body.avatar_url, "프로필 사진")
        p.avatar_url = body.avatar_url or None
        cache.delete(f"avatar:{p.user_id}")      # 풀어 둔 사진도 버린다(get_user_avatar)
    db.commit()
    return {
        "user_id":      current_user.id,
        "username":     current_user.username,
        "nickname":     p.nickname,
        "avatar_color": p.avatar_color,
        "bio":          p.bio,
        "avatar_url":   p.avatar_url,
    }


@router.get("/profile/{user_id}")
def get_user_profile(
    user_id: int = Path(...),
    db:      Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    p = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    return {
        "user_id":      user.id,
        "username":     user.username,
        "nickname":     p.nickname if p else None,
        "avatar_color": p.avatar_color if p else 0,
        "bio":          p.bio if p else None,
        "avatar_url":   p.avatar_url if p else None,
    }


# ── 팔로우 토글 ───────────────────────────────────────────────
@router.post("/users/{user_id}/follow")
@limiter.limit("30/minute")
def toggle_follow(
    request: Request,
    user_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_community_active),
):
    if user_id == current_user.id:
        raise HTTPException(400, "자기 자신을 팔로우할 수 없습니다")
    existing = db.query(UserFollow).filter(
        UserFollow.follower_id == current_user.id,
        UserFollow.following_id == user_id,
    ).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"followed": False}
    if not db.query(User.id).filter(User.id == user_id, User.is_active.is_(True)).first():
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    db.add(UserFollow(follower_id=current_user.id, following_id=user_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()          # 두 번 눌러 같은 줄이 먼저 들어갔다 — 이미 팔로우 중이다
        return {"followed": True}
    _notify(db, user_id=user_id, actor_id=current_user.id, kind="follow")
    return {"followed": True}


# ── 유저 공개 프로필 ──────────────────────────────────────────
@router.get("/users/{user_id}/profile")
def get_user_public_profile(
    user_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    p = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
    # COUNT 4번 → 단일 SQL로 통합
    me_id = current_user.id if current_user else 0
    stat_row = db.execute(text("""
        SELECT
            (SELECT COUNT(*) FROM user_follows WHERE following_id = :uid) AS follower_count,
            (SELECT COUNT(*) FROM user_follows WHERE follower_id  = :uid) AS following_count,
            (SELECT COUNT(*) FROM stock_posts  WHERE user_id = :uid AND is_deleted IS NOT TRUE AND is_blinded IS NOT TRUE) AS post_count,
            (SELECT 1 FROM user_follows WHERE follower_id = :me AND following_id = :uid LIMIT 1) AS is_following,
            (SELECT 1 FROM user_blocks  WHERE blocker_id  = :me AND blocked_id   = :uid LIMIT 1) AS i_blocked
    """), {"uid": user_id, "me": me_id}).fetchone()
    follower_count  = stat_row[0] or 0
    following_count = stat_row[1] or 0
    post_count      = stat_row[2] or 0
    is_following    = bool(stat_row[3]) if current_user else False
    #: 내가 이 사람을 막았나 — 프로필의 '차단 풀기'. 상대가 나를 막았는지는 알리지 않는다
    i_blocked       = bool(stat_row[4]) if current_user else False
    is_me = current_user.id == user_id if current_user else False
    return {
        "user_id":        user.id,
        "username":       user.username,
        "nickname":       p.nickname if p else None,
        "avatar_color":   p.avatar_color if p else 0,
        "avatar_url":     p.avatar_url if p else None,
        "bio":            p.bio if p else None,
        "follower_count": follower_count,
        "following_count": following_count,
        "post_count":     post_count,
        "is_following":   is_following,
        "i_blocked":      i_blocked,
        "is_me":          is_me,
    }


# ── 유저 최근 활동 ────────────────────────────────────────────
@router.get("/users/{user_id}/activity")
def get_user_activity(
    user_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    posts = (
        db.query(StockPost)
        .filter(StockPost.user_id == user_id, *_POST_VISIBLE)
        .options(defer(StockPost.comment_count), defer(StockPost.updated_at))
        .order_by(StockPost.created_at.desc())
        .limit(10)
        .all()
    )
    comments = db.query(StockComment).filter(
        StockComment.user_id == user_id, *_COMMENT_VISIBLE
    ).order_by(StockComment.created_at.desc()).limit(10).all()
    act_post_ids = [p.id for p in posts]
    act_comment_counts: dict = {}
    if act_post_ids:
        act_comment_counts = _댓글수(db, act_post_ids)
    post_items = []
    for p in posts:
        parsed = decode_content(p.content)
        post_items.append({
            "type": "post",
            "id": p.id,
            "symbol": p.symbol,
            "market": p.market,
            "title": parsed["title"],
            "body": parsed["body"],
            "like_count": getattr(p, "like_count", 0) or 0,
            "comment_count": act_comment_counts.get(p.id, 0),
            "created_at": p.created_at.isoformat(),
        })
    comment_post_ids = [c.post_id for c in comments]
    post_meta: dict = {}
    if comment_post_ids:
        meta_rows = db.query(StockPost.id, StockPost.symbol, StockPost.market).filter(
            StockPost.id.in_(comment_post_ids),
            *_POST_VISIBLE,
        ).all()
        post_meta = {r[0]: (r[1], r[2]) for r in meta_rows}

    # 부모 글이 삭제·블라인드됐거나 존재하지 않는 댓글은 제외
    comment_items = [{
        "type": "comment",
        "id": c.id,
        "post_id": c.post_id,
        "symbol": post_meta[c.post_id][0],
        "market": post_meta[c.post_id][1],
        "content": c.content,
        "like_count": c.like_count,
        "created_at": c.created_at.isoformat(),
    } for c in comments if c.post_id in post_meta]
    activity = sorted(post_items + comment_items, key=lambda x: x["created_at"], reverse=True)[:15]
    return {"items": activity}


# ── 팔로워/팔로잉 목록 ────────────────────────────────────────
#: 목록에 싣는 사람 수 — 새로 맺은 사람부터. 전체 수는 프로필의 follower_count 가 따로 센다
_팔로우목록_최대 = 500


@router.get("/users/{user_id}/followers")
def get_followers(user_id: int = Path(...), db: Session = Depends(get_db)):
    follower_ids = [r[0] for r in db.query(UserFollow.follower_id).filter(UserFollow.following_id == user_id)
                    .order_by(UserFollow.id.desc()).limit(_팔로우목록_최대).all()]
    if not follower_ids:
        return []
    users    = {u.id: u for u in db.query(User).filter(User.id.in_(follower_ids), User.is_active == True).all()}
    profiles = {p.user_id: p for p in db.query(UserProfile).filter(UserProfile.user_id.in_(follower_ids)).all()}
    return [
        {
            "user_id":      uid,
            "username":     users[uid].username,
            "nickname":     profiles[uid].nickname if uid in profiles else None,
            "avatar_color": profiles[uid].avatar_color if uid in profiles else 0,
            # 사진 주소 — 메시지의 '새 메시지' 창이 같은 목록에서 사진을 그린다(글·댓글과 같은 주소)
            "avatar_url":   _사진주소(profiles.get(uid)),
        }
        for uid in follower_ids if uid in users
    ]


@router.get("/users/{user_id}/following")
def get_following(user_id: int = Path(...), db: Session = Depends(get_db)):
    following_ids = [r[0] for r in db.query(UserFollow.following_id).filter(UserFollow.follower_id == user_id)
                     .order_by(UserFollow.id.desc()).limit(_팔로우목록_최대).all()]
    if not following_ids:
        return []
    users    = {u.id: u for u in db.query(User).filter(User.id.in_(following_ids), User.is_active == True).all()}
    profiles = {p.user_id: p for p in db.query(UserProfile).filter(UserProfile.user_id.in_(following_ids)).all()}
    return [
        {
            "user_id":      uid,
            "username":     users[uid].username,
            "nickname":     profiles[uid].nickname if uid in profiles else None,
            "avatar_color": profiles[uid].avatar_color if uid in profiles else 0,
            "avatar_url":   _사진주소(profiles.get(uid)),
        }
        for uid in following_ids if uid in users
    ]
