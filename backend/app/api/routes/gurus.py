"""투자 대가 포트폴리오 — 버핏·애크먼·국민연금 … 이 SEC 에 낸 13F(분기 말 미국 주식 보유)

읽기만 한다 — SEC 에서 받는 일은 스케줄러가 맡긴다(services/market/gurus.주기_확인). 예전엔 이 길을 여는 요청이
받기를 깨웠다. 길마다 분당 60번 — 앱 전체 한도(분당 300번)만으로는 한 사람이 이 길만 두드릴 수 있었다(공모주와 같다).

목록과 상세는 미리 지어 눌러 둔 글을 그대로 보낸다(core/ready_json).
"""
import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from slowapi import Limiter
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.deps import require_user
from app.core.rate_limit_key import 제한열쇠
from app.core.ready_json import 답하기
from app.db.database import get_db
from app.models.stock import GuruFollow
from app.services.market import gurus as guru_service

router = APIRouter(prefix="/gurus", tags=["투자 대가"])
# 열쇠 범위는 '길(함수)' 단위 — 주소 속 값(대가 id·종목)만 바꿔 한도를 새로 시작하지 못하게(core/rate_limit_key 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")


@router.get("")
@limiter.limit("60/minute")
async def guru_list(request: Request):
    """대가들의 요약(최근 분기·평가액·상위 5종목·사고판 수) + 여럿이 고른 종목(많이 담은·순매수·순매도·신규·추가·축소·매도·
    새로 크게 산) + 다음 공시 마감일"""
    loop = asyncio.get_running_loop()
    return 답하기(request, await loop.run_in_executor(None, guru_service.보낼목록))


class 종목들(BaseModel):
    symbols: list[Annotated[str, Field(min_length=1, max_length=20)]] = Field(max_length=guru_service.종목최대)


@router.post("/stocks")
@limiter.limit("60/minute")
async def guru_stocks(request: Request, body: 종목들):
    """내 종목(내 자산·관심종목의 해외 종목)마다 그것을 가진 대가들. 로그인이 필요 없다 — 누구 것인지 묻지도 남기지도 않는다.
    읽기인데 POST 인 까닭: 주소에 실으면 가진 종목이 접속 기록에 남는다"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, guru_service.종목들의_대가, body.symbols)


@router.get("/holders/{symbol}")
@limiter.limit("60/minute")
async def guru_holders(request: Request, symbol: str):
    """종목 상세의 '투자 대가 보유' — 최근 13F 에 이 종목을 담은 대가(비중 큰 순)와 이번 분기에 다 판 대가, 분기마다 가졌던
    사람 수"""
    if len(symbol) > 20:
        raise HTTPException(status_code=404, detail="모르는 종목이에요")
    loop = asyncio.get_running_loop()
    값 = await loop.run_in_executor(None, guru_service.가진대가, symbol)
    if 값 is None:
        raise HTTPException(status_code=404, detail="모르는 종목이에요")
    return 값


def _팔로우목록(db: Session, uid: int) -> list[str]:
    """내가 팔로우한 대가 id — 목록에서 빠진 대가(예전 id)는 뺀다"""
    return [g for (g,) in db.query(GuruFollow.guru_id).filter(GuruFollow.user_id == uid)
            .order_by(GuruFollow.id).all() if g in guru_service._대가]


# '/follows' 는 '/{guru_id}' 보다 위에 — 아니면 'follows' 라는 대가를 찾는다
@router.get("/follows")
@limiter.limit("60/minute")
def guru_follows(request: Request, db: Session = Depends(get_db), current_user=Depends(require_user)):
    """내가 팔로우한 대가들 — 새 13F 공시가 나오면 알림을 받는다"""
    return {"follows": _팔로우목록(db, current_user.id)}


@router.put("/{guru_id}/follow")
@limiter.limit("30/minute")
def guru_follow(request: Request, guru_id: str, db: Session = Depends(get_db), current_user=Depends(require_user)):
    """대가 팔로우 — 이미 했으면 그대로(몇 번 눌러도 하나)"""
    if guru_id not in guru_service._대가:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    있음 = db.query(GuruFollow.id).filter(GuruFollow.user_id == current_user.id,
                                         GuruFollow.guru_id == guru_id).first()
    if not 있음:
        db.add(GuruFollow(user_id=current_user.id, guru_id=guru_id))
        try:
            db.commit()
        except IntegrityError:      # 두 번 빠르게 눌러 함께 들어왔다 — 하나는 이미 들어갔다
            db.rollback()
    return {"follows": _팔로우목록(db, current_user.id)}


@router.delete("/{guru_id}/follow")
@limiter.limit("30/minute")
def guru_unfollow(request: Request, guru_id: str, db: Session = Depends(get_db), current_user=Depends(require_user)):
    """대가 팔로우 끊기 — 안 했어도 그대로"""
    if len(guru_id) > 40:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    db.query(GuruFollow).filter(GuruFollow.user_id == current_user.id, GuruFollow.guru_id == guru_id).delete()
    db.commit()
    return {"follows": _팔로우목록(db, current_user.id)}


@router.get("/{guru_id}")
@limiter.limit("60/minute")
async def guru_detail(request: Request, guru_id: str):
    """대가 한 명의 보유 종목(평가액 큰 것부터) · 앞 분기와 견준 변화 · 다 판 종목"""
    if len(guru_id) > 40:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    loop = asyncio.get_running_loop()
    글 = await loop.run_in_executor(None, guru_service.보낼상세, guru_id)
    if 글 is None:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    return 답하기(request, 글)
