"""관리자가 한 일 — 누가 언제 무엇을 했나."""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.user import User

from ._common import require_admin

router = APIRouter()


@router.get("/logs")
def get_admin_logs(
    request: Request,
    action: str = Query("", max_length=40),
    limit:  int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """누가·언제·무엇을 했는지.

    지우기와 정지는 되돌릴 수 없다. 되돌릴 수 없다면 최소한 무슨 일이
    있었는지는 알 수 있어야 한다 — 특히 관리자가 여럿일 때.
    """
    from app.models.admin_log import AdminLog
    q = db.query(AdminLog)
    if action:
        # 앞부분만 줘도 걸리게 한다("user" 로 user.delete·user.ban 을 함께)
        q = q.filter(AdminLog.action.like(f"{action}%"))
    total = q.count()
    rows = (q.order_by(AdminLog.created_at.desc())
              .offset(offset).limit(limit).all())
    return {
        "total": total,
        "items": [{
            "id": r.id,
            "actor": r.actor_name,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        } for r in rows],
    }
