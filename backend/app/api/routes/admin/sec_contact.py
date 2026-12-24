"""SEC 연락 이메일 — 투자 대가 메뉴(13F)를 받으려면 있어야 한다.

SEC 는 자료를 받아 가는 앱에 '이름 + 연락받을 이메일' 을 요구한다. 없으면 투자 대가 메뉴(13F)와 미국 종목 재무(frames)가
통째로 막힌다. 서버 환경변수(SEC_USER_AGENT)로 넣거나, 관리자 화면에서 넣는다 — 관리자가 서버 설정 화면까지 찾아
들어가지 않아도 되게. 이메일은 DB 에만 두고, 화면에는 가려서만 보인다."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.models.user import User

from ._common import limiter, require_admin, 관리기록

log = logging.getLogger(__name__)
router = APIRouter()


class SEC연락처요청(BaseModel):
    email: str = Field(..., max_length=200)


def _가린이메일(이메일: str) -> str:
    """name@gmail.com → na••@gmail.com — 관리자 화면을 남이 같이 볼 수도 있다"""
    이름, _, 도메인 = 이메일.partition("@")
    보일 = 이름[:2] if len(이름) > 3 else 이름[:1]
    return f"{보일}{'•' * max(2, min(6, len(이름) - len(보일)))}@{도메인}"


def _sec연락처_상태() -> dict:
    from app.services.fundamentals import sec_frames
    from app.services.market import gurus
    환경 = (getattr(settings, "SEC_USER_AGENT", "") or "").strip()
    저장 = sec_frames.저장된_연락처(새로=True)
    try:
        대가 = gurus.받기상태()
    except Exception as e:
        log.warning("투자 대가 상태 읽기 실패: %s", type(e).__name__)
        대가 = None
    return {"source": "env" if 환경 else ("admin" if 저장 else "none"),
            "masked": _가린이메일(저장) if 저장 else None,
            "gurus": 대가, "frames_error": sec_frames.마지막_실패[0] or ""}


def _sec_다시받기() -> None:
    """실패해서 쉬던 SEC 일들을 풀고 바로 다시 받게 한다"""
    from app.services.market import gurus
    from app.services.screening import service as screening
    for 이름, 일 in (("투자 대가", gurus.다시_받게), ("미국 재무", lambda: screening.원천_다시("us_sec"))):
        try:
            일()
        except Exception as e:
            log.warning("SEC 다시 받기(%s) 실패: %s", 이름, type(e).__name__)


@router.get("/sec-contact")
def get_sec_contact(_: User = Depends(require_admin)):
    return _sec연락처_상태()


@router.put("/sec-contact")
@limiter.limit("10/minute")
def put_sec_contact(request: Request, body: SEC연락처요청, db: Session = Depends(get_db),
                    current: User = Depends(require_admin)):
    """이메일을 SEC 에 한 번 시험해 보고 저장한다. SEC 가 그 주소를 막으면 저장하지 않는다"""
    from app.services.fundamentals import sec_frames
    try:
        이메일 = sec_frames.연락처_고르기(body.email)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    받음, 까닭 = sec_frames.연락처_시험(sec_frames.머리글(이메일))
    if 받음 is False:
        raise HTTPException(status_code=400, detail=f"SEC 가 이 이메일을 받아 주지 않았어요 — 다른 이메일로 해 주세요 ({까닭})")
    sec_frames.연락처_바꾸기(db, 이메일)
    관리기록(db, current, "sec.contact", "setting", "sec_contact", _가린이메일(이메일))
    _sec_다시받기()
    return {**_sec연락처_상태(), "checked": 받음, "check_reason": 까닭}


@router.delete("/sec-contact")
@limiter.limit("10/minute")
def delete_sec_contact(request: Request, db: Session = Depends(get_db), current: User = Depends(require_admin)):
    from app.services.fundamentals import sec_frames
    sec_frames.연락처_바꾸기(db, "")
    관리기록(db, current, "sec.contact_clear", "setting", "sec_contact")
    return _sec연락처_상태()
