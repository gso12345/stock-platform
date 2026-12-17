"""투자 대가 포트폴리오 — 버핏·애크먼·국민연금 … 이 SEC 에 낸 13F(분기 말 미국 주식 보유)"""
import asyncio

from fastapi import APIRouter, HTTPException

from app.services.market import gurus as guru_service

router = APIRouter(prefix="/gurus", tags=["투자 대가"])


@router.get("")
async def guru_list():
    """대가들의 요약(최근 분기·평가액·상위 5종목·사고판 수) + 여럿이 함께 담은·산·판 종목"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, guru_service.목록)


@router.get("/{guru_id}")
async def guru_detail(guru_id: str):
    """대가 한 명의 보유 종목(평가액 큰 것부터) · 앞 분기와 견준 변화 · 다 판 종목"""
    if len(guru_id) > 40:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    loop = asyncio.get_running_loop()
    값 = await loop.run_in_executor(None, guru_service.상세, guru_id)
    if 값 is None:
        raise HTTPException(status_code=404, detail="모르는 투자자예요")
    return 값
