"""공지와 팝업 — 화면이 읽는 길(누구나)과 관리자가 고치는 길."""
import logging
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.db.database import engine, get_db
from app.models.user import User

from ._common import require_admin, 관리기록

log = logging.getLogger(__name__)
router = APIRouter()


# ── 공지사항 ──────────────────────────────────────────────────────────────────

#: 공지·팝업은 앱을 여는 모든 사람이 부른다(Layout). 바뀌는 일은 드문데
#: 그때마다 DB 를 읽었다 — 그 자리에서 첫 화면 요청들과 연결을 다툰다.
#: 잠깐 들고 있고, 관리자가 바꾸면 그 자리에서 버린다.
_공지_열쇠 = "site:announcement"
_팝업_열쇠 = "site:popups"
_배너_수명 = 300


@router.get("/announcement")
def get_announcement():
    if (담긴것 := cache.get(_공지_열쇠)) is not None:
        return 담긴것
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT value FROM system_settings WHERE key = 'announcement'")).fetchone()
            답 = {"text": row[0] if row else ""}
    except Exception:
        return {"text": ""}               # 못 읽은 것은 담지 않는다 — 다음 요청이 다시 본다
    cache.set(_공지_열쇠, 답, _배너_수명)
    return 답


class 공지요청(BaseModel):
    """공지는 모든 사용자가 보는 글이다.

    예전에는 body: dict 로 받고 `(body.get("text") or "")[:500]` 했다.
    text 자리에 숫자나 dict 가 오면 그 자리에서 500 이 난다 — 관리자만
    부르는 곳이라 급하진 않지만, 형식을 적어 두면 그런 요청은 422 로
    또렷하게 돌려보낸다."""
    text: str = Field(default="", max_length=500)


@router.post("/announcement")
def set_announcement(body: 공지요청, db: Session = Depends(get_db),
                     current: User = Depends(require_admin)):
    text_val = body.text
    try:
        with engine.connect() as conn:
            conn.execute(
                text("INSERT INTO system_settings (key, value) VALUES ('announcement', :v) ON CONFLICT (key) DO UPDATE SET value = :v"),
                {"v": text_val},
            )
            conn.commit()
        cache.delete(_공지_열쇠)
        관리기록(db, current, "announcement.set", "announcement", "-",
                 text_val[:200] or "(지움)")
        return {"text": text_val}
    except Exception as e:
        log.error(f"공지사항 저장 실패: {e}")
        raise HTTPException(status_code=500, detail="저장 실패")


# ── 팝업 관리 ──────────────────────────────────────────────────────────────────

def _popup_dict(p) -> dict:
    return {
        "id":         p.id,
        "popup_type": p.popup_type,
        "title":      p.title,
        "content":    p.content,
        "link_url":   p.link_url,
        "link_text":  p.link_text,
        "bg_color":   p.bg_color,
        "is_active":  p.is_active,
        "starts_at":  p.starts_at.isoformat() if p.starts_at else None,
        "ends_at":    p.ends_at.isoformat() if p.ends_at else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _시각(v) -> "datetime | None":
    """저장된 시각(ISO 문자열) → 시간대가 붙은 datetime. 시간대가 없으면 UTC 로 본다."""
    if not v:
        return None
    t = datetime.fromisoformat(v)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


@router.get("/popups/active")
def get_active_popups(db: Session = Depends(get_db)):
    """현재 노출 중인 팝업 목록 (인증 불필요 — 프론트엔드 레이아웃에서 호출)

    켜 둔 팝업 **전부**를 잠깐 들고 있고, 노출 기간은 요청마다 지금 시각으로
    다시 거른다. 걸러 낸 결과를 담으면, 예약해 둔 팝업이 시작 시각에 늦게
    뜨고 끝난 팝업이 수명만큼 더 남는다."""
    from app.models.community import SitePopup
    켜진것 = cache.get(_팝업_열쇠)
    if 켜진것 is None:
        켜진것 = [_popup_dict(p) for p in
                  db.query(SitePopup).filter(SitePopup.is_active == True)
                  .order_by(SitePopup.id.desc()).all()]
        cache.set(_팝업_열쇠, 켜진것, _배너_수명)
    now = datetime.now(timezone.utc)
    return [p for p in 켜진것
            if (not p["starts_at"] or _시각(p["starts_at"]) <= now)
            and (not p["ends_at"] or _시각(p["ends_at"]) >= now)]


@router.get("/popups")
def list_popups(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    from app.models.community import SitePopup
    popups = db.query(SitePopup).order_by(SitePopup.id.desc()).all()
    return [_popup_dict(p) for p in popups]


def _safe_link_url(raw):
    """팝업 배너의 이동 주소 — http/https만 허용한다.

    관리자만 입력하지만 모든 사용자에게 노출되는 링크다. 계정이 탈취되면
    javascript: 같은 실행 가능한 스킴이 들어갈 수 있고, 배너를 누른 사용자의
    브라우저에서 우리 사이트 권한으로 코드가 돈다.
    """
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        raise HTTPException(422, "링크 형식이 올바르지 않습니다")
    cleaned = re.sub(r"[\s\x00-\x1f]+", "", raw)
    if not cleaned:
        return None
    if cleaned.startswith("//"):
        return "https:" + raw.strip()
    scheme = cleaned.split(":", 1)[0].lower() if ":" in cleaned else ""
    if scheme in ("http", "https"):
        return raw.strip()
    raise HTTPException(422, "링크는 http:// 또는 https:// 로 시작해야 합니다")


class 팝업요청(BaseModel):
    """팝업도 모든 사용자가 보는 것이다.

    예전에는 body: dict 였고 세 가지가 새어 나갔다.
      · content·link_text 에 길이 제한이 없었다. 몇 MB 짜리 글이 그대로
        DB 에 들어간다.
      · starts_at·ends_at 을 문자열 그대로 DateTime 칸에 넣었다.
        모양이 틀리면 그 자리에서 500 이 난다.
      · popup_type 에 숫자가 오면 `[:20]` 이 터진다.

    관리자만 부르는 곳이라 공격보다는 '실수로 화면을 망가뜨리는' 쪽이
    문제다. 그래도 형식을 적어 두면 잘못된 요청이 422 로 또렷하게 돌아간다."""
    popup_type: str = Field(default="info", max_length=20)
    title: str = Field(default="", max_length=200)
    content: Optional[str] = Field(default=None, max_length=4000)
    link_url: Optional[str] = None
    link_text: Optional[str] = Field(default=None, max_length=100)
    bg_color: str = Field(default="blue", max_length=20)
    is_active: bool = True
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


@router.post("/popups", status_code=201)
def create_popup(body: 팝업요청, db: Session = Depends(get_db),
                 current: User = Depends(require_admin)):
    from app.models.community import SitePopup
    popup = SitePopup(
        popup_type=body.popup_type,
        title=body.title,
        content=body.content,
        link_url=_safe_link_url(body.link_url),
        link_text=body.link_text,
        bg_color=body.bg_color,
        is_active=body.is_active,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
    )
    db.add(popup)
    db.commit()
    db.refresh(popup)
    cache.delete(_팝업_열쇠)
    관리기록(db, current, "popup.create", "popup", popup.id, body.title[:200])
    return _popup_dict(popup)


@router.put("/popups/{popup_id}")
def update_popup(
    popup_id: int,
    body: 팝업요청,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    from app.models.community import SitePopup
    popup = db.query(SitePopup).filter(SitePopup.id == popup_id).first()
    if not popup:
        raise HTTPException(404, "팝업을 찾을 수 없습니다")
    """보낸 칸만 고친다.

    exclude_unset 이 핵심이다. 이걸 안 쓰면 모델의 기본값(popup_type="info",
    is_active=True …)이 안 보낸 칸까지 덮어써서, 제목만 고치려다 꺼 둔
    팝업이 켜진다."""
    for 이름, 값 in body.model_dump(exclude_unset=True).items():
        if 이름 == "link_url":
            popup.link_url = _safe_link_url(값)
        else:
            setattr(popup, 이름, 값)
    db.commit()
    db.refresh(popup)
    cache.delete(_팝업_열쇠)
    관리기록(db, current, "popup.update", "popup", popup_id, popup.title[:200] or "")
    return _popup_dict(popup)


@router.delete("/popups/{popup_id}", status_code=204)
def delete_popup(popup_id: int, db: Session = Depends(get_db),
                 current: User = Depends(require_admin)):
    from app.models.community import SitePopup
    popup = db.query(SitePopup).filter(SitePopup.id == popup_id).first()
    if not popup:
        raise HTTPException(404, "팝업을 찾을 수 없습니다")
    제목 = popup.title or ""
    db.delete(popup)
    db.commit()
    cache.delete(_팝업_열쇠)
    관리기록(db, current, "popup.delete", "popup", popup_id, 제목[:200])
