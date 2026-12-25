"""프로필·팔로우·최근 활동.

다른 사람에게 보이는 이름은 별명, 없으면 '투자자 12' 다(core/names). 로그인에 쓰는 아이디는 본인이 보는
`/profile/me` 에만 나온다."""
from fastapi import APIRouter, Depends, HTTPException, Path, Request
from sqlalchemy import exists, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import community_cache
from app.core.deps import get_current_user, require_community_active, require_user
from app.core.names import 번호이름_꼴인가, 보이는이름
from app.db.database import get_db, 읽기만
from app.models.community import StockComment, StockPost, UserFollow, UserProfile
from app.models.user import User

from ._common import _COMMENT_VISIBLE, _POST_VISIBLE, _validate_uploaded_image, _사진주소, get_profile, limiter
from .blocks import 막힌사이
from .content import decode_content
from .load import 댓글수칸, 사진있나칸, 프로필표
from .notifications import 알리기
from .schemas import ProfileUpdate
from .serialize import _종목이름

router = APIRouter()


# ── 프로필 조회 ────────────────────────────────────────────────
def _내프로필(user, p) -> dict:
    return {
        "user_id":      user.id,
        "username":     user.username,
        "display_name": 보이는이름(user.id, p.nickname if p else None),
        "nickname":     p.nickname if p else None,
        "avatar_color": (p.avatar_color if p else 0) or 0,
        "bio":          p.bio if p else None,
        "avatar_url":   p.avatar_url if p else None,
    }


@router.get("/profile/me")
@읽기만
def get_my_profile(
    db:           Session = Depends(get_db),
    current_user=Depends(require_user),
):
    return _내프로필(current_user, db.query(UserProfile).filter(UserProfile.user_id == current_user.id).first())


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
        # 별명이 없는 사람에게 붙는 이름의 꼴이다. 전부터 쓰던 사람이 다른 칸만 고치는 것은 막지 않는다
        if 번호이름_꼴인가(nick) and nick != p.nickname:
            raise HTTPException(422, "이 닉네임은 쓸 수 없어요")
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
    if body.avatar_url is not None and body.avatar_url != (p.avatar_url or ""):
        _validate_uploaded_image(body.avatar_url, "프로필 사진")
        p.avatar_url = body.avatar_url or None
    답 = _내프로필(current_user, p)      # 확정하고 나면 다시 읽어야 한다
    db.commit()
    community_cache.사람_비우기(답["user_id"])      # 내가 쓴 글·댓글에 붙은 이름과 사진도 바뀐다
    return 답


@router.get("/profile/{user_id}")
@읽기만
def get_user_profile(
    user_id: int = Path(...),
    db:      Session = Depends(get_db),
):
    줄 = (db.query(User.id, UserProfile.nickname, UserProfile.avatar_color, UserProfile.bio, UserProfile.avatar_url)
          .outerjoin(UserProfile, UserProfile.user_id == User.id)
          .filter(User.id == user_id, User.is_active.is_(True)).first())
    if not 줄:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    return {
        "user_id":      줄.id,
        "username":     보이는이름(줄.id, 줄.nickname),
        "nickname":     줄.nickname,
        "avatar_color": 줄.avatar_color or 0,
        "bio":          줄.bio,
        "avatar_url":   줄.avatar_url,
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
    나 = current_user.id
    if user_id == 나:
        raise HTTPException(400, "자기 자신을 팔로우할 수 없습니다")
    둘 = {"me": 나, "you": user_id}
    if db.execute(text("DELETE FROM user_follows WHERE follower_id = :me AND following_id = :you"), 둘).rowcount:
        db.commit()
        return {"followed": False}
    상대 = (db.query(User.id, exists().where(막힌사이(나, User.id)).correlate(User).label("막힘"))
            .filter(User.id == user_id, User.is_active.is_(True)).first())
    if not 상대:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    if 상대.막힘:
        raise HTTPException(403, "팔로우할 수 없어요")
    try:
        # 두 번 눌러 같은 줄이 먼저 들어갔으면 아무 일도 없다 — 이미 팔로우 중이다
        db.execute(text("INSERT INTO user_follows (follower_id, following_id) VALUES (:me, :you) "
                        "ON CONFLICT DO NOTHING"), 둘)
        db.commit()
    except IntegrityError:
        db.rollback()                   # 누르는 사이에 상대가 떠났다
        raise HTTPException(404, "사용자를 찾을 수 없습니다") from None
    알리기(db, user_id=user_id, actor_id=나, kind="follow")
    return {"followed": True}


# ── 유저 공개 프로필 ──────────────────────────────────────────
@router.get("/users/{user_id}/profile")
@읽기만
def get_user_public_profile(
    user_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    # 사람·프로필·수를 한 번에 묻는다
    줄 = db.execute(text("""
        SELECT u.id, p.nickname, p.avatar_color, p.avatar_url, p.bio,
            (SELECT COUNT(*) FROM user_follows WHERE following_id = u.id) AS follower_count,
            (SELECT COUNT(*) FROM user_follows WHERE follower_id  = u.id) AS following_count,
            (SELECT COUNT(*) FROM stock_posts  WHERE user_id = u.id AND is_deleted IS NOT TRUE AND is_blinded IS NOT TRUE) AS post_count,
            (SELECT 1 FROM user_follows WHERE follower_id = :me AND following_id = u.id LIMIT 1) AS is_following,
            (SELECT 1 FROM user_blocks  WHERE blocker_id  = :me AND blocked_id   = u.id LIMIT 1) AS i_blocked
        FROM users u LEFT JOIN user_profiles p ON p.user_id = u.id
        WHERE u.id = :uid AND u.is_active IS TRUE
    """), {"uid": user_id, "me": current_user.id if current_user else 0}).first()
    if not 줄:
        raise HTTPException(404, "사용자를 찾을 수 없습니다")
    return {
        "user_id":        줄.id,
        "username":       보이는이름(줄.id, 줄.nickname),
        "nickname":       줄.nickname,
        "avatar_color":   줄.avatar_color or 0,
        "avatar_url":     줄.avatar_url,
        "bio":            줄.bio,
        "follower_count": 줄.follower_count or 0,
        "following_count": 줄.following_count or 0,
        "post_count":     줄.post_count or 0,
        "is_following":   bool(줄.is_following),
        #: 내가 이 사람을 막았나 — 프로필의 '차단 풀기'. 상대가 나를 막았는지는 알리지 않는다
        "i_blocked":      bool(줄.i_blocked),
        "is_me":          bool(current_user and current_user.id == user_id),
    }


# ── 유저 최근 활동 ────────────────────────────────────────────
@router.get("/users/{user_id}/activity")
@읽기만
def get_user_activity(
    user_id: int = Path(...),
    db: Session = Depends(get_db),
):
    글들 = (
        db.query(StockPost.id, StockPost.symbol, StockPost.market, StockPost.content, StockPost.like_count,
                 StockPost.created_at, 댓글수칸.label("댓글수"))
        .filter(StockPost.user_id == user_id, *_POST_VISIBLE)
        .order_by(StockPost.created_at.desc()).limit(10).all()
    )
    # 부모 글이 삭제·블라인드됐거나 존재하지 않는 댓글은 제외
    댓글들 = (
        db.query(StockComment.id, StockComment.post_id, StockComment.content, StockComment.like_count,
                 StockComment.created_at, StockPost.symbol, StockPost.market)
        .join(StockPost, StockPost.id == StockComment.post_id)
        .filter(StockComment.user_id == user_id, *_COMMENT_VISIBLE, *_POST_VISIBLE)
        .order_by(StockComment.created_at.desc()).limit(10).all()
    )
    활동 = []
    for p in 글들:
        담긴글 = decode_content(p.content)
        활동.append({
            "type": "post",
            "id": p.id,
            "symbol": p.symbol,
            "market": p.market,
            "name": _종목이름(p.symbol, p.market),
            "title": 담긴글["title"],
            "body": 담긴글["body"],
            "like_count": p.like_count or 0,
            "comment_count": p.댓글수 or 0,
            "created_at": p.created_at.isoformat(),
        })
    활동 += [{
        "type": "comment",
        "id": c.id,
        "post_id": c.post_id,
        "symbol": c.symbol,
        "market": c.market,
        "name": _종목이름(c.symbol, c.market),
        "content": c.content,
        "like_count": c.like_count or 0,
        "created_at": c.created_at.isoformat(),
    } for c in 댓글들]
    return {"items": sorted(활동, key=lambda x: x["created_at"], reverse=True)[:15]}


# ── 팔로워/팔로잉 목록 ────────────────────────────────────────
#: 목록에 싣는 사람 수 — 새로 맺은 사람부터. 전체 수는 프로필의 follower_count 가 따로 센다
_팔로우목록_최대 = 500


def _사람들(db: Session, 누구칸, 조건) -> list[dict]:
    줄들 = (
        db.query(누구칸.label("번호"), UserProfile.nickname, UserProfile.avatar_color, UserProfile.updated_at,
                 사진있나칸.label("사진있나"))
        .select_from(UserFollow)
        .join(User, User.id == 누구칸)
        .outerjoin(UserProfile, UserProfile.user_id == 누구칸)
        .filter(조건, User.is_active.is_(True))
        .order_by(UserFollow.id.desc()).limit(_팔로우목록_최대).all()
    )
    return [{
        "user_id":      줄.번호,
        "username":     보이는이름(줄.번호, 줄.nickname),
        "nickname":     줄.nickname,
        "avatar_color": 줄.avatar_color or 0,
        # 사진 주소 — 메시지의 '새 메시지' 창이 같은 목록에서 사진을 그린다(글·댓글과 같은 주소)
        "avatar_url":   _사진주소(프로필표(줄.번호, 줄.nickname, 줄.avatar_color, 줄.updated_at, 줄.사진있나)),
    } for 줄 in 줄들]


@router.get("/users/{user_id}/followers")
@읽기만
def get_followers(user_id: int = Path(...), db: Session = Depends(get_db)):
    return _사람들(db, UserFollow.follower_id, UserFollow.following_id == user_id)


@router.get("/users/{user_id}/following")
@읽기만
def get_following(user_id: int = Path(...), db: Session = Depends(get_db)):
    return _사람들(db, UserFollow.following_id, UserFollow.follower_id == user_id)
