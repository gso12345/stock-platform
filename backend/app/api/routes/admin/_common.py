"""관리자 API 가 같이 쓰는 것 — 관리자인지 확인, 횟수 제한, 한 일 기록."""
import logging

from fastapi import Depends, HTTPException, status
from slowapi import Limiter
from sqlalchemy.orm import Session

from app.core.deps import require_user
from app.core.rate_limit_key import 제한열쇠
from app.models.user import User

log = logging.getLogger(__name__)


# 관리자 API 에도 상한을 둔다. 인가로 이미 막혀 있지만, 잘못 짠 스크립트가 관리자 토큰으로 돌면 0.15 CPU 서버가
# 그대로 멈춘다. 사람이 손으로 누르는 속도보다는 넉넉하게, 자동 반복은 걸리도록 잡는다.
# 열쇠 범위는 '길(함수)' 단위 — 기본(url)은 주소마다 따로 세어, 주소 속 값(종목·글 번호 등)만 바꾸면 제한이 새로 시작됐다(core/rate_limit_key 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")


def require_admin(current_user: User = Depends(require_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="관리자 권한이 필요합니다")
    return current_user


def 관리기록(db: Session, actor: User, action: str,
             target_type: str = "", target_id: str = "", detail: str = "") -> None:
    """관리자가 한 일을 남긴다.

    로그 파일에만 남기던 것을 DB 로 옮긴 이유 —
      · 예전 로그에는 '누가' 가 없었다. ADMIN_USERNAME 은 쉼표로 여러 명을
        받으므로 관리자가 둘 이상이면 누가 했는지 알 수 없었다.
      · Render 무료 플랜은 재시작이 잦아 로그가 곧 흘러간다.

    기록에 실패했다고 본 작업까지 막지는 않는다 — 글을 지웠는데 기록이
    안 남는 것보다, 기록 때문에 지우기가 실패하는 쪽이 더 곤란하다.
    다만 조용히 넘어가지는 않고 로그에는 남긴다."""
    from app.models.admin_log import AdminLog
    try:
        db.add(AdminLog(
            actor_id=actor.id,
            actor_name=actor.username or "",
            action=action,
            target_type=target_type,
            target_id=str(target_id)[:80],
            detail=detail[:2000],
        ))
        db.commit()
    except Exception as e:
        db.rollback()
        log.warning("관리 기록 실패 (%s): %s", action, type(e).__name__)
    # 로그에도 남긴다 — 이제는 누가 했는지 함께
    log.info("[관리] %s 가 %s %s %s %s", actor.username, action, target_type, target_id, detail[:120])
