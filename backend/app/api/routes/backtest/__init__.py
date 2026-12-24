"""백테스트 API(/backtest) — 셈은 services/backtest 가 하고, 여기는 받는 값 확인·자료 모으기·저장을 맡는다.

  _common      횟수 제한, 저장해 둘 수 있는 개수, 지표를 데우는 날 수
  schemas      받는 값과 한도(조건 묶음·자산 칸·벤치마크 표)
  progress     진행 상황을 적고 보여 주기
  prices       시세·환율·배당 모으기, 상장 전 구간을 지수로 잇기
  symbols      종목 묶음(국내 시가총액 상위)과 종목 이름
  signals      매매 신호 — 단일 종목(/run)·유니버스(/universe)
  factor       팩터 전략(/factor)
  saved        돌린 결과와 저장한 전략
  allocation   자산배분(/portfolio)
  experiments  저장한 자산배분 실험
"""
from fastapi import APIRouter

from app.api.fast_include import 길_붙이기

from . import allocation, experiments, factor, progress, saved, signals

router = APIRouter(prefix="/backtest", tags=["백테스트"])

for _조각 in (signals, factor, saved, allocation, progress, experiments):
    길_붙이기(router, _조각.router)
