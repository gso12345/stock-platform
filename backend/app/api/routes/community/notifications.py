"""알림 — 쌓기(알리기 · _notify), 종류별로 끄기, 알림함."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy import case, exists, func, select, text
from sqlalchemy.orm import Session

from app.core import after_answer
from app.core.deps import require_user
from app.core.names import 보이는이름
from app.db.database import SessionLocal, get_db, 읽기만
from app.models.community import Notification, UserBlock, UserProfile

from ._common import _사진주소, get_profile, limiter
from .load import 사진있나칸, 프로필표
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
    return _끈종류(row[0] if row else None)


def _끈종류(적힌것: Optional[str]) -> frozenset:
    return frozenset(k for k in (s.strip() for s in (적힌것 or "").split(",")) if k)


def 알리기(db: Session, **무엇) -> None:
    """알림을 쌓는다(_notify). 답을 먼저 보내고 뒤에서 한다 — 누른 사람이 알림이 쌓이기를 기다릴 까닭이 없다.
    반드시 원래 하려던 일을 commit 한 뒤에 부른다."""
    if after_answer.켜졌나():
        after_answer.뒤에서(_따로알리기, 무엇)
    else:
        _notify(db, **무엇)


def _따로알리기(무엇: dict) -> None:
    db = SessionLocal()
    try:
        _notify(db, **무엇)
    finally:
        db.close()


def _notify(db: Session, *, user_id: int, actor_id: int, kind: str,
            post_id: Optional[int] = None, comment_id: Optional[int] = None,
            preview: str = "") -> None:
    """반응이 생겼을 때 알림 한 줄을 남긴다.

    알림은 곁다리 기능이다. 여기서 실패했다고 원래 하려던 일(댓글 작성,
    좋아요)까지 같이 실패하면 안 된다. 그래서 반드시 '원래 작업을 커밋한
    뒤에' 호출하고, 실패하면 알림만 되돌린다.
    내가 내 글에 다는 댓글처럼 자기 행동은 알리지 않는다. 받는 사람이 막은 사람의 것도 쌓지 않는다."""
    if not user_id or user_id == actor_id:
        return
    try:
        # 받는 사람이 끈 종류인가 · 이미 있는 알림인가 · 막은 사람인가 — 한 번에 묻는다
        같은알림 = exists().where(
            Notification.user_id == user_id, Notification.actor_id == actor_id, Notification.kind == kind,
            Notification.post_id.is_not_distinct_from(post_id),
            Notification.comment_id.is_not_distinct_from(comment_id))
        끈것, 이미, 막음 = db.query(
            select(UserProfile.noti_disabled).where(UserProfile.user_id == user_id).scalar_subquery(),
            같은알림,
            exists().where(UserBlock.blocker_id == user_id, UserBlock.blocked_id == actor_id)).one()
        if 막음 or kind in _끈종류(끈것):
            return
        # 좋아요·팔로우는 '한 사람이 한 번 누른 상태'이지 사건의 연속이 아니다.
        # 껐다 켜기를 반복하면 알림이 계속 쌓여 상대 알림함을 도배할 수 있었다
        # (요청 제한만으로는 분당 30건까지 통과한다).
        if 이미 and kind in _NOTI_ONCE_KINDS:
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

# 좋아요는 같은 글(댓글)끼리 한 줄로 묶는다 — "○○님 외 12명이 좋아해요". 글 하나에 좋아요가 서른 개 달리면 알림함이
# 그 글로만 가득 찼다. DB 에는 한 사람에 한 줄씩 그대로 두고, 읽을 때 묶는다(종류·글·댓글이 같으면 한 묶음).
_묶는종류 = ("post_like", "comment_like")
_묶음칸 = "kind, post_id, comment_id, CASE WHEN kind IN ('post_like', 'comment_like') THEN 0 ELSE id END"
#: 이 알림(:id)과 같은 묶음 — 읽음·지우기는 묶음째로 한다. user_id 조건이 없으면 남의 알림까지 건드린다
_같은묶음 = """user_id = :uid AND (id = :id OR (kind IN ('post_like', 'comment_like') AND EXISTS (
    SELECT 1 FROM notifications n WHERE n.id = :id AND n.user_id = :uid AND n.kind = notifications.kind
      AND COALESCE(n.post_id, 0) = COALESCE(notifications.post_id, 0)
      AND COALESCE(n.comment_id, 0) = COALESCE(notifications.comment_id, 0))))"""


@router.get("/notifications/settings")
@읽기만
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
    off = [k for k in _NOTI_KINDS if not getattr(body, k)]
    p.noti_disabled = ",".join(off) or None
    db.commit()
    return {k: k not in off for k in _NOTI_KINDS}


@router.get("/notifications/unread-count")
@읽기만
def get_unread_notification_count(
    db: Session = Depends(get_db),
    current_user=Depends(require_user),
):
    # 알림함에 보이는 줄 수로 센다 — 좋아요 서른 개가 한 줄이면 1 이다
    row = db.execute(text(f"""
        SELECT COUNT(*) FROM (
            SELECT 1 FROM notifications
            WHERE user_id = :uid AND is_read IS NOT TRUE
            GROUP BY {_묶음칸}
            LIMIT :cap
        ) t
    """), {"uid": current_user.id, "cap": _NOTI_COUNT_CAP + 1}).fetchone()
    n = row[0] if row else 0
    return {"count": min(n, _NOTI_COUNT_CAP), "capped": n > _NOTI_COUNT_CAP}


@router.get("/notifications")
@읽기만
def list_notifications(
    page: int = Query(1, ge=1, le=100_000),
    db:   Session = Depends(get_db),
    current_user=Depends(require_user),
):
    """최근 것부터 한 쪽(30줄). 묶인 좋아요는 가장 최근 것이 대표로 나오고 count 에 몇 명인지 담긴다."""
    대표 = func.max(Notification.id)
    묶음 = (
        db.query(대표.label("id"), func.count(Notification.id).label("수"),
                 func.max(case((Notification.is_read.isnot(True), 1), else_=0)).label("안읽음"))
        .filter(Notification.user_id == current_user.id)
        .group_by(Notification.kind, Notification.post_id, Notification.comment_id,
                  case((Notification.kind.in_(_묶는종류), 0), else_=Notification.id))
        .order_by(대표.desc())
        .offset((page - 1) * _NOTI_PAGE_SIZE)
        .limit(_NOTI_PAGE_SIZE)
        .subquery()
    )
    # 보낸 사람 이름·사진도 같은 질의에서 (알림마다 조회하면 30번이 된다)
    줄들 = (
        db.query(Notification, 묶음.c["수"], 묶음.c["안읽음"], UserProfile.nickname, UserProfile.avatar_color,
                 UserProfile.updated_at, 사진있나칸)
        .join(묶음, 묶음.c.id == Notification.id)
        .outerjoin(UserProfile, UserProfile.user_id == Notification.actor_id)
        .order_by(Notification.id.desc())
        .all()
    )
    답 = []
    for r, 수, 안읽음, 별명, 색, 고친때, 사진 in 줄들:
        프로필 = 프로필표(r.actor_id, 별명, 색, 고친때, 사진)
        답.append({
            "id":           r.id,
            "kind":         r.kind,
            "post_id":      r.post_id,
            "comment_id":   r.comment_id,
            "preview":      r.preview,
            # 가격 알림이 가리키는 종목 — 눌렀을 때 그리로 간다
            "symbol":       r.symbol,
            "market":       r.market,
            "is_read":      not 안읽음,
            "created_at":   r.created_at.isoformat() if r.created_at else "",
            #: 이 줄에 묶인 사람 수(좋아요). 다른 종류는 늘 1
            "count":        int(수),
            "actor_id":     r.actor_id,
            "actor_name":   보이는이름(r.actor_id, 별명),
            "actor_color":  프로필.avatar_color,
            "actor_avatar": _사진주소(프로필),
        })
    return {"items": 답}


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
    result = db.execute(
        text(f"UPDATE notifications SET is_read = true WHERE {_같은묶음}"),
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
    """알림 한 줄을 지운다 — 묶인 좋아요면 묶음째로.

    user_id 조건이 빠지면 id 만 바꿔 부르는 것으로 **남의 알림을**
    지울 수 있다. 읽음 처리와 같은 자리이고, 여기가 더 위험하다 —
    읽음은 되돌릴 수 있지만 삭제는 못 되돌린다.

    안 읽은 것도 지울 수 있게 둔다. 안 읽은 알림을 못 지우게 하면
    '먼저 눌러서 읽고 나서 지우기' 라는 두 걸음이 생긴다.
    """
    result = db.execute(
        text(f"DELETE FROM notifications WHERE {_같은묶음}"),
        {"id": noti_id, "uid": current_user.id},
    )
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(404, "알림을 찾을 수 없습니다")
    return {"ok": True}
