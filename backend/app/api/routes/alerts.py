"""가격 알림 — "삼성전자 8만원 되면 알려줘".

자산 앱에 사람을 다시 오게 하는 가장 큰 힘인데 이 자리가 비어 있었다.
알림 화면은 진작 있었지만 커뮤니티 반응(댓글·좋아요)만 받았다.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, Field
from slowapi import Limiter
from sqlalchemy import and_, case, or_
from sqlalchemy.orm import Session

from app.api.routes.stocks._common import _SYMBOL_PATTERN
from app.core.deps import require_user
from app.core.inputs import 수량
from app.core.rate_limit_key import 제한열쇠
from app.db.database import get_db
from app.models.stock import PriceAlert
from app.services.listings.ticker_service import get_display_name

log = logging.getLogger(__name__)

router = APIRouter(prefix="/alerts", tags=["가격 알림"])
# 열쇠 범위는 '길(함수)' 단위 — 기본(url)은 주소마다 따로 세어, 주소 속 값(종목·글 번호 등)만 바꾸면 제한이 새로 시작됐다(core/rate_limit_key 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")

#: 한 사람이 걸 수 있는 알림 수.
#
# 확인은 30초마다 '켜져 있는 것 전부' 를 훑는다. 캐시만 읽으므로 한 건에
# 거의 값이 안 들지만, 한 사람이 수천 개를 걸면 그것만으로 0.15 CPU 가
# 밀린다. 나중에 유료로 풀어 줄 자리이기도 하다(무료 30 / 유료 무제한).
최대_알림수 = 30

#: 종목 꼴 — 종목 길과 같은 꼴(_SYMBOL_PATTERN: 글자·숫자로 시작). 예전 꼴은 '..'·'-' 처럼 점·붙임표만으로 된
#  값도 받아, 그 값이 시세 받기(바깥 조회) 대상에 그대로 올라갔다(점검)
_기호패턴 = _SYMBOL_PATTERN

_상한_문구 = f"알림은 {최대_알림수}개까지 걸 수 있어요. 안 쓰는 것을 지워 주세요."


def _켜진수(db: Session, uid: int) -> int:
    """켜져 있는 알림 수 — DB 가 센다(COUNT)"""
    return _내알림(db, uid).filter(PriceAlert.is_active.is_(True)).count()


class 고치기요청(BaseModel):
    """이미 걸어 둔 알림의 조건을 바꾼다.

    예전에는 이 자리가 없었다. 목표가를 79,000 에서 78,000 으로 낮추려면
    지우고 다시 걸어야 했는데, 그러면 왕복이 두 번이고 실수로 지우기만
    하고 끝나기도 쉽다. '8만원 되면 알려줘' 는 한 번에 딱 맞게 잡히는
    값이 아니라 몇 번 만져 보게 되는 값이다."""
    direction: str   = Field(..., pattern=r"^(above|below)$")
    target:    수량


class 알림요청(BaseModel):
    symbol:    str   = Field(..., pattern=_기호패턴)
    market:    str   = Field(..., pattern=r"^(KR|US|ETF)$")
    name:      str   = Field(default="", max_length=100)
    direction: str   = Field(..., pattern=r"^(above|below)$")
    target:    수량


def _내알림(db: Session, uid: int):
    return db.query(PriceAlert).filter(PriceAlert.user_id == uid)


def _내보내기(a: PriceAlert) -> dict:
    return {
        "id": a.id, "symbol": a.symbol, "market": a.market,
        # 만들 때 적힌 이름(영문일 수 있다) 대신 지금의 한글 이름 — 해외 종목은 별칭 → 네이버
        "name": get_display_name(a.symbol, a.market, a.name or a.symbol),
        "direction": a.direction, "target": a.target,
        "made_at_price": a.made_at_price,
        "is_active": bool(a.is_active),
        "fired_at": a.fired_at.isoformat() if a.fired_at else None,
        "fired_price": a.fired_price,
    }


@router.get("")
def 목록(symbol: str | None = Query(default=None),
         db: Session = Depends(get_db), me=Depends(require_user)):
    """내 알림. symbol 을 주면 그 종목 것만."""
    q = _내알림(db, me.id)
    if symbol:
        q = q.filter(PriceAlert.symbol == symbol)
    rows = q.order_by(PriceAlert.is_active.desc(), PriceAlert.id.desc()).limit(200).all()
    return {"items": [_내보내기(a) for a in rows], "limit": 최대_알림수}


@router.post("")
@limiter.limit("30/minute")
def 만들기(request: Request, 본문: 알림요청,
           db: Session = Depends(get_db), me=Depends(require_user)):
    """알림을 건다. 같은 조건이 이미 있으면 새로 안 만들고 켜기만 한다.

    껐다 켰다 하는 것이 흔한 동작인데, 그때마다 새 줄이 쌓이면 목록이
    같은 알림으로 뒤덮인다. 표에도 (user, symbol, direction, target) 을
    한 벌로 못 박아 뒀다.

    ── DB 왕복을 줄인다 ──

    예전에는 '켜진 것 세기'(count) 와 '같은 조건 찾기'(first) 를 따로
    물어봤다. DB 가 같은 기계에 있으면 공짜지만 여기는 Supabase 라
    한 번 물어볼 때마다 네트워크를 건넌다. 어차피 한 사람의 알림은
    30개까지라 통째로 한 번에 꺼내서 둘 다 여기서 센다.

    commit 뒤의 refresh 도 뺐다. 그건 방금 쓴 줄을 다시 읽어 오는
    일인데(왕복 하나 더), flush 로 id 만 받아 두면 그럴 이유가 없다.
    """
    # 한 번에 꺼낸다 — 같은 조건인 줄(있으면 맨 앞)과 켜진 것들. 예전엔 순서 없이 120줄(최대_알림수 × 4)만 꺼내
    # 그 안에서 셌다. 꺼진 알림이 120개를 넘게 쌓인 사람은 켜진 것이 창 밖으로 밀려 상한을 넘겨 걸 수 있었고,
    # 같은 조건인 줄이 창 밖이면 새로 만들다 한 벌 제약에 걸려 500 이 났다(점검). 상한 + 1 줄이면 '상한에
    # 닿았나' 와 '같은 조건이 있나' 를 둘 다 정확히 안다.
    같은조건 = and_(PriceAlert.symbol == 본문.symbol, PriceAlert.direction == 본문.direction,
                  PriceAlert.target == 본문.target)
    내것 = (_내알림(db, me.id)
            .filter(or_(PriceAlert.is_active.is_(True), 같은조건))
            .order_by(case((같은조건, 0), else_=1), PriceAlert.id)
            .limit(최대_알림수 + 1).all())

    if sum(1 for a in 내것 if a.is_active) >= 최대_알림수:
        raise HTTPException(400, _상한_문구)

    있던것 = next((a for a in 내것
                   if a.symbol == 본문.symbol
                   and a.direction == 본문.direction
                   and a.target == 본문.target), None)

    지금값 = _지금값(본문.symbol)
    if 있던것:
        있던것.is_active = True
        있던것.fired_at = None
        있던것.fired_price = None
        있던것.made_at_price = 지금값
        있던것.name = 본문.name or 있던것.name
        답 = _내보내기(있던것)          # 커밋 전에 만들어 둔다 — 뒤에 다시 안 읽는다
        db.commit()
        return 답

    새것 = PriceAlert(
        user_id=me.id, symbol=본문.symbol, market=본문.market,
        name=본문.name or 본문.symbol, direction=본문.direction,
        target=본문.target, made_at_price=지금값, is_active=True,
    )
    db.add(새것)
    db.flush()                           # id 를 받는다. 아직 커밋은 아니다
    답 = _내보내기(새것)
    db.commit()
    return 답


"""경로 파라미터 이름은 **반드시 ASCII** 여야 한다.

이 파일에 `{알림id}` 로 적혀 있었고, 그래서 끄기·고치기·지우기가
전부 404 였다. Starlette 의 경로 컴파일러는 파라미터 이름에
[A-Za-z_][A-Za-z0-9_]* 만 받는다 — 한글이면 이름을 아예 못 읽어서
`/alerts/1` 이 이 라우트에 **매칭되지 않는다.**

조용히 망가지는 방식이 나빴다. 라우트 목록에는 멀쩡히 뜨고, 응답도
우리가 쓴 '없는 알림입니다' 가 아니라 FastAPI 기본 '{"detail":"Not Found"}'
라 서버 로그만 봐서는 원인이 안 보인다. 화면에서는 낙관 갱신이 먼저
지워 놓고 404 를 받아 되돌리므로, **지웠는데 다시 살아나는** 것으로
보였다. 그 제보를 받고서야 찾았다.

(함수 이름은 한글이어도 된다 — 경로 안의 파라미터 이름만 걸린다.)
"""


@router.patch("/{alert_id}")
@limiter.limit("60/minute")
def 켜고끄기(request: Request, alert_id: int = Path(..., ge=1),
             db: Session = Depends(get_db), me=Depends(require_user)):
    a = _내알림(db, me.id).filter(PriceAlert.id == alert_id).first()
    if not a:
        raise HTTPException(404, "없는 알림입니다")
    if not a.is_active and _켜진수(db, me.id) >= 최대_알림수:
        # 다시 켜는 것도 상한을 본다 — 예전엔 거는 길(POST)만 셌다. 30개를 걸고 하나씩 끈 뒤 새로 걸고 다시 켜면
        # 끝없이 켜 둘 수 있었다(점검). 켤 때만 한 번 더 묻는다(끄는 것은 그대로 한 번)
        raise HTTPException(400, _상한_문구)
    a.is_active = not a.is_active
    if a.is_active:
        # 다시 켜는 것은 '한 번 더 받겠다' 는 뜻이다. 지난 기록은 지운다
        a.fired_at = None
        a.fired_price = None
        a.made_at_price = _지금값(a.symbol)
    답 = _내보내기(a)                    # 커밋 전에. refresh 는 왕복 하나 더다
    db.commit()
    return 답


@router.put("/{alert_id}")
@limiter.limit("60/minute")
def 고치기(request: Request, 본문: 고치기요청, alert_id: int = Path(..., ge=1),
           db: Session = Depends(get_db), me=Depends(require_user)):
    """목표가·방향을 바꾼다.

    바꾸면 '아직 안 울린 알림' 으로 되돌린다. 79,000 에서 울렸던 알림의
    목표를 85,000 으로 올렸는데 여전히 '울림' 으로 남아 있으면, 새 조건은
    영영 안 울린다 — 울린 알림은 스스로 꺼지기 때문이다.

    같은 조건이 이미 따로 걸려 있으면 거절한다. 표에
    (user, symbol, direction, target) 이 한 벌로 못 박혀 있어서, 그냥
    두면 DB 가 거절하고 사용자에게는 알 수 없는 500 이 간다."""
    # 만들기() 와 같은 방식으로 한 번에 꺼내 화면에서 고른다.
    # DB 가 Supabase 라 물어볼 때마다 네트워크를 건넌다 — '고칠 줄 찾기'
    # 와 '겹치는 것 찾기' 를 따로 물으면 왕복이 둘이다.
    # 고칠 줄과, 새 조건(방향·목표가)이 같은 줄들만 꺼낸다 — 예전처럼 순서 없는 120줄 창이면 고칠 줄이나 겹치는
    # 줄이 창 밖일 때 404·500 이 났다(만들기 참고). 같은 방향·목표가인 줄은 종목마다 하나뿐이라 적다
    내것 = (_내알림(db, me.id)
            .filter(or_(PriceAlert.id == alert_id,
                        and_(PriceAlert.direction == 본문.direction, PriceAlert.target == 본문.target)))
            .all())
    a = next((x for x in 내것 if x.id == alert_id), None)
    if not a:
        raise HTTPException(404, "없는 알림입니다")

    겹침 = next((x for x in 내것
                 if x.id != alert_id
                 and x.symbol == a.symbol
                 and x.direction == 본문.direction
                 and x.target == 본문.target), None)
    if 겹침:
        raise HTTPException(400, "같은 조건의 알림이 이미 있어요")
    if not a.is_active and _켜진수(db, me.id) >= 최대_알림수:
        # 고치면 다시 켜진다 — 꺼진 것을 고쳐 켜는 것도 상한을 본다(켜고끄기 와 같은 까닭). 켜진 것을 고칠 때는 안 묻는다
        raise HTTPException(400, _상한_문구)

    a.direction = 본문.direction
    a.target = 본문.target
    a.is_active = True
    a.fired_at = None
    a.fired_price = None
    a.made_at_price = _지금값(a.symbol)
    답 = _내보내기(a)                    # 커밋 전에. refresh 는 왕복 하나 더다
    db.commit()
    return 답


@router.delete("/{alert_id}")
@limiter.limit("60/minute")
def 지우기(request: Request, alert_id: int = Path(..., ge=1),
           db: Session = Depends(get_db), me=Depends(require_user)):
    a = _내알림(db, me.id).filter(PriceAlert.id == alert_id).first()
    if not a:
        raise HTTPException(404, "없는 알림입니다")
    db.delete(a)
    db.commit()
    return {"ok": True}


def _지금값(symbol: str) -> "float | None":
    """이미 받아 둔 시세에서 꺼낸다. 알림 때문에 새로 조회하지 않는다."""
    try:
        from app.core.cache import cache
        p = cache.get(f"price:{symbol}") or cache.get_stale(f"price:{symbol}")
        v = (p or {}).get("price")
        return float(v) if v else None
    except Exception:
        return None
