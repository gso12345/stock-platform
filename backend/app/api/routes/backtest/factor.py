"""팩터 전략 백테스트(/factor).

유니버스(/universe)는 종목마다 같은 매매 신호를 따로 돌려 순위를 매기는 것이고, 이것은 **여러 종목을 함께** 줄 세워
위쪽 몫만 사고 정해진 때마다 갈아타는 것이다(셈은 services/backtest/factor_backtest). 종목 수백 개의 일봉을 한꺼번에
들지 않으려고 받는 대로 달 끝 값만 남긴다."""
import asyncio
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.core.cache import cache
from app.services.market.yf_service import yf_service

from ._common import limiter, 워밍업일수
from .prices import _기간이름
from .progress import _유니버스진행, _진행쓰기
from .schemas import FactorBacktestRequest
from .symbols import _국내상위, _종목이름들

router = APIRouter()


#: 팩터 묶음 — 열쇠 → (이름, 시장). 이름에 '오늘 기준' 을 넣는다(생존 편향 — 유니버스와 같은 까닭)
팩터묶음 = {
    "KR_TOP": ("국내 시가총액 상위 100 (오늘 기준)", "KR"),
    "SP500": ("미국 대형주 (오늘 기준)", "US"),
}


@router.post("/factor")
@limiter.limit("5/minute")
async def run_factor_backtest(request: Request, req: FactorBacktestRequest):
    """팩터 전략 백테스트 — 위쪽 몫 · 아래쪽 몫 · 전부 똑같이(기준)의 달 끝 곡선, 성적, 해마다, 지금 신호로 고른 종목"""
    import hashlib
    import json as _json

    from app.services.backtest import factor_backtest as FB
    from app.services.market.yf_service.symbols import SP500_SYMBOLS

    _재료 = _json.dumps(req.model_dump(exclude={"progress_key"}), sort_keys=True, default=str, ensure_ascii=False)
    ck = f"factor_bt:{hashlib.sha1(_재료.encode(), usedforsecurity=False).hexdigest()}"
    if cached := cache.get(ck):
        return cached
    start_dt = datetime.strptime(req.start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(req.end_date, "%Y-%m-%d")
    if end_dt <= start_dt:
        raise HTTPException(status_code=400, detail="종료일은 시작일보다 이후여야 합니다")

    이름, 시장 = 팩터묶음[req.universe]
    #: 국내 상위는 2,800여 종목을 훑어 줄 세운다 — 이벤트 루프 밖에서(다른 요청이 그동안 멈추지 않게)
    symbols = (await run_in_threadpool(_국내상위) if req.universe == "KR_TOP"
               else list(dict.fromkeys(SP500_SYMBOLS)))
    열쇠 = req.progress_key
    _진행쓰기(열쇠, "종목", 0, len(symbols), "종목 목록을 준비하는 중", **_유니버스진행)
    #: 모멘텀 12개월 · 변동성 252 거래일을 셀 앞부분까지 — 단일 종목·유니버스의 워밍업과 같은 400일
    데울시작 = (start_dt - timedelta(days=워밍업일수)).date().isoformat()
    period = _기간이름(데울시작, req.end_date)
    loop = asyncio.get_running_loop()
    sem = asyncio.Semaphore(5)
    끝낸수 = [0]

    async def 한종목(symbol: str):
        async with sem:
            try:
                봉들 = await loop.run_in_executor(None, yf_service.get_ohlcv, symbol, period, "1d", 시장)
                return symbol, FB.달표([r for r in 봉들 or [] if 데울시작 <= str(r.get("date"))[:10] <= req.end_date])
            except Exception:
                return symbol, None
            finally:
                끝낸수[0] += 1
                _진행쓰기(열쇠, "종목", 끝낸수[0], len(symbols), f"{symbol} 시세를 받는 중", **_유니버스진행)

    표들 = {s: t for s, t in await asyncio.gather(*[한종목(s) for s in symbols]) if t is not None}
    if not 표들:
        raise HTTPException(status_code=503, detail="시세를 받지 못했어요. 잠시 뒤 다시 해 주세요")
    try:
        결과 = await run_in_threadpool(FB.굴리기, 표들, req.factor, req.pick_pct / 100, req.rebalance,
                                     req.cost_rate / 100, req.start_date, req.end_date)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    이름들 = _종목이름들([x["symbol"] for x in 결과["picks"]["items"]], 시장)
    for x in 결과["picks"]["items"]:
        x["name"] = 이름들.get(x["symbol"]) or x["symbol"]
    팩터이름, 팩터설명 = FB.팩터들[req.factor]
    payload = {
        "universe": req.universe, "universe_label": 이름, "market": 시장,
        "factor": req.factor, "factor_label": 팩터이름, "factor_desc": 팩터설명,
        "pick_pct": req.pick_pct, "rebalance": req.rebalance, "cost_rate": req.cost_rate,
        "symbols_total": len(symbols),
        **결과,
        "생존편향": (
            f"종목 {len(symbols)}개는 오늘 기준 목록이에요. 그동안 상장폐지되거나 밀려난 회사는 처음부터 빠져 있어서, "
            "실제로 그때 돌렸을 때보다 결과가 좋게 나와요. 크게 오른 종목이 많이 들어 있어 '많이 출렁인 종목' 쪽이 특히 "
            "좋아 보일 수 있어요."
        ),
    }
    cache.set(ck, payload, 600)
    return payload
