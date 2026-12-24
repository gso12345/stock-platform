"""알림 — 쌓기(_notify), 종류별로 끄기, 알림함."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.deps import require_user
from app.db.database import get_db
from app.models.community import Notification, UserProfile
from app.models.user import User

from ._common import _사진주소, display_name, get_profile, limiter
from .schemas import NotificationSettingsIn

router = APIRouter()


# ── 알림 쌓기 ─────────────────────────────────────────────────
_NOTI_PREVIEW_MAX = 100
# 같은 사람이 같은 대상에 몇 번을 눌러도 알림은 한 번만 남기는 종류
_NOTI_ONCE_KINDS = frozenset({"post_like", "comment_like", "follow"})

# 사용자가 켜고 끌 수 있는 알림 종류 — 화면의 설정 항목과 1:1로 대응한다.
# dm(1:1 메시지)은 알림 목록에 쌓이지 않고 휴대폰 알림만 간다 — 끄면 그것만 안 온다(push_service._메시지_보내기)
_NOTI_KINDS = ("comment", "reply", "post_like", "comment_like", "follow", "dm")


def _disabled_kinds(db: Session, user_id: int) -> frozenset:
    """이 사람이 받지 않기로 한 알림 종류.

    설정을 화면에서만 걸러내면 끈 알림도 DB에 계속 쌓이고 안 읽은 개수에
    잡힌다. 그래서 만들기 전에 여기서 확인한다."""
    row = db.query(UserProfile.noti_disabled).filter(UserProfile.user_id == user_id).first()
    raw = (row[0] if row else None) or ""
    return frozenset(k for k in (s.strip() for s in raw.split(",")) if k)


def _notify(db: Session, *, user_id: int, actor_id: int, kind: str,
            post_id: Optional[int] = None, comment_id: Optional[int] = None,
            preview: str = "") -> None:
    """반응이 생겼을 때 알림 한 줄을 남긴다.

    알림은 곁다리 기능이다. 여기서 실패했다고 원래 하려던 일(댓글 작성,
    좋아요)까지 같이 실패하면 안 된다. 그래서 반드시 '원래 작업을 커밋한
    뒤에' 호출하고, 실패하면 알림만 되돌린다.
    내가 내 글에 다는 댓글처럼 자기 행동은 알리지 않는다."""
    if not user_id or user_id == actor_id:
        return
    try:
        if kind in _disabled_kinds(db, user_id):
            return
        if kind in _NOTI_ONCE_KINDS:
            # 좋아요·팔로우는 '한 사람이 한 번 누른 상태'이지 사건의 연속이 아니다.
            # 껐다 켜기를 반복하면 알림이 계속 쌓여 상대 알림함을 도배할 수 있었다
            # (요청 제한만으로는 분당 30건까지 통과한다).
            dup = db.query(Notification.id).filter(
                Notification.user_id == user_id,
                Notification.actor_id == actor_id,
                Notification.kind == kind,
                Notification.post_id.is_(None) if post_id is None else Notification.post_id == post_id,
                Notification.comment_id.is_(None) if comment_id is None else Notification.comment_id == comment_id,
            ).first()
            if dup:
                return
        새것 = Notification(
            user_id=user_id, actor_id=actor_id, kind=kind,
            post_id=post_id, comment_id=comment_id,
            preview=(preview or "")[:_NOTI_PREVIEW_MAX] or None,
        )
        db.add(새것)
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        return
    # 커밋한 뒤에 — 켜 둔 기기가 있으면 휴대폰으로도(뒤에서 보낸다. 실패해도 알림은 남아 있다)
    try:
        새id = 새것.id
    except Exception:
        return
    from app.services import push_service
    push_service.알림_보내기([새id])


# ── 알림 ─────────────────────────────────────────────────────────────────────
#
# 목록은 자주 열리지 않지만 '안 읽은 개수'는 화면에 종이 떠 있는 내내 주기적으로
# 물어보게 된다. 그래서 개수는 COUNT 한 번만 하는 별도 엔드포인트로 분리하고,
# 사람이 셀 수 있는 수준을 넘어가면 굳이 정확한 수를 세지 않는다.
_NOTI_COUNT_CAP = 99
_NOTI_PAGE_SIZE = 30


@router.get("/notifications/settings")
def get_notification_settings(
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    off = _disabled_kinds(db, current_user.id)
    return {k: k not in off for k in _NOTI_KINDS}


@router.put("/notifications/settings")
@limiter.limit("30/minute")
def update_notification_settings(
    request: Request,
    body: NotificationSettingsIn,
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    p = get_profile(db, current_user.id)
    if not p:
        raise HTTPException(500, "설정을 저장하지 못했습니다")
    off = [k for k in _NOTI_KINDS if not getattr(body, k)]
    p.noti_disabled = ",".join(off) or None
    db.commit()
    return {k: k not in off for k in _NOTI_KINDS}


@router.get("/notifications/unread-count")
def get_unread_notification_count(
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    row = db.execute(text("""
        SELECT COUNT(*) FROM (
            SELECT 1 FROM notifications
            WHERE user_id = :uid AND is_read IS NOT TRUE
            LIMIT :cap
        ) t
    """), {"uid": current_user.id, "cap": _NOTI_COUNT_CAP + 1}).fetchone()
    n = row[0] if row else 0
    return {"count": min(n, _NOTI_COUNT_CAP), "capped": n > _NOTI_COUNT_CAP}


@router.get("/notifications")
def list_notifications(
    page: int = Query(1, ge=1, le=100_000),
    db:   Session = Depends(get_db),
    current_user=Depends(require_user),
):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * _NOTI_PAGE_SIZE)
        .limit(_NOTI_PAGE_SIZE)
        .all()
    )
    # 보낸 사람 이름·사진을 한 번에 가져온다 (알림마다 조회하면 30번이 된다)
    actor_ids = list({r.actor_id for r in rows if r.actor_id})
    actors   = {u.id: u for u in db.query(User).filter(User.id.in_(actor_ids)).all()} if actor_ids else {}
    profiles = ({p.user_id: p for p in db.query(UserProfile).filter(UserProfile.user_id.in_(actor_ids)).all()}
                if actor_ids else {})
    return {"items": [{
        "id":           r.id,
        "kind":         r.kind,
        "post_id":      r.post_id,
        "comment_id":   r.comment_id,
        "preview":      r.preview,
        # 가격 알림이 가리키는 종목 — 눌렀을 때 그리로 간다
        "symbol":       r.symbol,
        "market":       r.market,
        "is_read":      bool(r.is_read),
        "created_at":   r.created_at.isoformat() if r.created_at else "",
        "actor_id":     r.actor_id,
        "actor_name":   display_name(actors.get(r.actor_id), profiles.get(r.actor_id)),
        "actor_color":  profiles[r.actor_id].avatar_color if r.actor_id in profiles else 0,
        "actor_avatar": _사진주소(profiles.get(r.actor_id)),
    } for r in rows]}


@router.post("/notifications/read-all")
@limiter.limit("30/minute")
def mark_all_notifications_read(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    db.execute(
        text("UPDATE notifications SET is_read = true WHERE user_id = :uid AND is_read IS NOT TRUE"),
        {"uid": current_user.id},
    )
    db.commit()
    return {"ok": True}


@router.post("/notifications/{noti_id}/read")
@limiter.limit("120/minute")
def mark_notification_read(
    request: Request,
    noti_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    # user_id 조건이 없으면 남의 알림도 읽음 처리할 수 있다
    result = db.execute(
        text("UPDATE notifications SET is_read = true WHERE id = :id AND user_id = :uid"),
        {"id": noti_id, "uid": current_user.id},
    )
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(404, "알림을 찾을 수 없습니다")
    return {"ok": True}


@router.delete("/notifications/read")
@limiter.limit("30/minute")
def delete_read_notifications(
    request: Request,
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    """읽은 알림을 한 번에 치운다.

    '모두 읽음' 을 눌러도 목록은 그대로 남는다. 며칠 쓰면 다 읽은
    알림 수백 줄을 계속 넘겨야 새 것이 나온다 — 읽음 표시는 그 줄이
    쓸모없어졌다는 뜻인데 화면은 그걸 안 치운다.

    **안 읽은 알림은 안 지운다.** 아직 못 본 것까지 쓸어 버리면
    되돌릴 방법이 없다. 이 경로가 지우는 것은 사용자가 이미 본 것뿐이다.

    경로 자리가 중요하다 — /notifications/{noti_id} 보다 **위**에
    있어야 한다. 아래에 두면 "read" 가 noti_id 로 먹혀 422 가 난다.
    """
    result = db.execute(
        text("DELETE FROM notifications WHERE user_id = :uid AND is_read IS TRUE"),
        {"uid": current_user.id},
    )
    db.commit()
    return {"ok": True, "deleted": int(result.rowcount or 0)}


@router.delete("/notifications/{noti_id}")
@limiter.limit("120/minute")
def delete_notification(
    request: Request,
    noti_id: int = Path(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    """알림 한 줄을 지운다.

    user_id 조건이 빠지면 id 만 바꿔 부르는 것으로 **남의 알림을**
    지울 수 있다. 읽음 처리와 같은 자리이고, 여기가 더 위험하다 —
    읽음은 되돌릴 수 있지만 삭제는 못 되돌린다.

    안 읽은 것도 지울 수 있게 둔다. 안 읽은 알림을 못 지우게 하면
    '먼저 눌러서 읽고 나서 지우기' 라는 두 걸음이 생긴다.
    """
    result = db.execute(
        text("DELETE FROM notifications WHERE id = :id AND user_id = :uid"),
        {"id": noti_id, "uid": current_user.id},
    )
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(404, "알림을 찾을 수 없습니다")
    return {"ok": True}
