"""투자 대가 포트폴리오 — 버핏·애크먼·국민연금 … 이 SEC 에 낸 13F(분기 말 미국 주식 보유)

읽기만 한다 — SEC 에서 받는 일은 스케줄러가 맡긴다(services/market/gurus.주기_확인). 예전엔 이 길을 여는 요청이
받기를 깨웠다. 길마다 분당 60번 — 앱 전체 한도(분당 300번)만으로는 한 사람이 이 길만 두드릴 수 있었다(공모주와 같다).
"""
import asyncio

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter

from app.core.제한열쇠 import 제한열쇠
from app.services.market import gurus as guru_service

router = APIRouter(prefix="/gurus", tags=["투자 대가"])
# 열쇠 범위는 '길(함수)' 단위 — 주소 속 값(대가 id·종목)만 바꿔 한도를 새로 시작하지 못하게(core/제한열쇠 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")


@router.get("")
@limiter.limit("60/minute")
async def guru_list(request: Request):
    """대가들의 요약(최근 분기·평가액·상위 5종목·사고판 수) + 여럿이 함께 담은·산·판 종목"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, guru_service.목록)


@router.get("/holders/{symbol}")
@limiter.limit("60/minute")
async def guru_holders(request: Request, symbol: str):
    """종목 상세의 '이 종목을 가진 투자 대가' — 최근 13F 에 이 종목을 담은 대가(비중 큰 순)와 이번 분기에 다 판 대가"""
    if len(symbol) > 20:
        raise HTTPException(status_code=404, detail="모르는 종목이에요")
    loop = asyncio.get_running_loop()
    값 = await loop.run_in_executor(None, guru_service.가진대가, symbol)
    if 값 is None:
        raise HTTPException(status_code=404, detail="모르는 종목이에요")
    return 값


@router.get("/{guru_id}")
@limiter.limit("60/minute")
async def guru_detail(request: Request, guru_id: str):
    """대가 한 명의 보유 종목(평가액 큰 것부터) · 앞 분기와 견준 변화 · 다 판 종목"""
    if len(guru_id) > 40:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    loop = asyncio.get_running_loop()
    값 = await loop.run_in_executor(None, guru_service.상세, guru_id)
    if 값 is None:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    return 값
