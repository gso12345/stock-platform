"""매매 신호 백테스트 — 단일 종목(/run)과 여러 종목(/universe)."""
import asyncio
import bisect
import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.cache import cache
from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.stock import BacktestResult, Strategy
from app.models.user import User
from app.services.backtest.backtest_engine import backtest_engine
from app.services.market.yf_service import yf_service

from ._common import limiter, 워밍업일수
from .prices import _기간이름, _환율표
from .progress import _신호진행, _유니버스진행, _진행쓰기
from .schemas import BacktestRequest, UniverseBacktestRequest
from .symbols import _국내상위, _종목이름들

log = logging.getLogger(__name__)
router = APIRouter()


def _환율찾기(환율: dict):
    """{날짜: 원/달러} → 날짜(글자·date)를 주면 그날 또는 그 앞의 마지막 환율. 미국과 한국은 쉬는 날이 달라 같은 날
    값이 없을 때가 있다. 앞에 아무것도 없으면 가장 이른 값"""
    from datetime import date as _date
    날들 = sorted(환율)
    값들 = [float(환율[d]) for d in 날들]

    def 찾기(날) -> float:
        d = 날 if isinstance(날, _date) else _date.fromisoformat(str(날)[:10])
        i = bisect.bisect_right(날들, d) - 1
        return 값들[max(i, 0)]
    return 찾기


def _원화로(result: dict, 찾기, 원자본: float, 비용률: float, 무위험: float) -> dict:
    """달러로 돌린 결과(엔진)를 원화로 — 사용자: "미국종목백테스트 금액은 환율을 반영해 원화로 적어줘".

    넣은 원화를 첫 거래일 환율로 달러로 바꿔 돌리고(부르는 쪽), 여기서 자산 곡선을 **그날 환율**로 원화로 바꾼 뒤 곡선으로
    재는 수(총수익률·연환산·낙폭·샤프)를 원화 곡선으로 다시 잰다 — 한국에서 미국 주식을 산 사람이 겪는 그대로 환율의
    오르내림이 들어간다. 수수료는 거래마다 그날 환율로(엔진처럼 산 값·판 값에 비용률). 거래 표(매수가·매도가·거래별
    손익·승률·손익비)는 종목의 값이라 달러 그대로 둔다"""
    곡선 = result.get("equity_curve") or []
    if not 곡선:
        return result
    원곡선 = [{"date": p["date"], "value": round(float(p["value"]) * 찾기(p["date"]))} for p in 곡선]
    거래 = result.get("trades") or []
    비용합 = (sum(float(t["shares"]) * (float(t["entry_price"]) * 찾기(t["entry_date"])
                                      + float(t["exit_price"]) * 찾기(t["exit_date"])) * 비용률 for t in 거래)
             if 비용률 > 0 else None)
    m = backtest_engine._metrics(원곡선, 거래, 비용합, 비용률, 무위험, 시작값=원자본)
    return {**result, **m, "currency": "KRW",
            "fx": {"pair": "USD/KRW", "start": round(찾기(곡선[0]["date"]), 2), "end": round(찾기(곡선[-1]["date"]), 2)}}


def _첫평가날(데운것: list, 시작: str) -> str:
    """엔진이 매매·기록을 시작하는 날 — 시작 날이나 그 뒤의 첫 봉(엔진처럼 종가가 0 보다 큰 줄만). 시작 날이 쉬는 날이면
    다음 거래일이다. 넣은 원화를 이날 환율로 바꿔야 첫날 자산이 넣은 돈과 같다 — 시작 날(일요일)의 환율, 곧 금요일
    환율로 바꾸던 때는 운영에서 1,000만 원이 첫날 1,002만 9,173원으로 적혔다"""
    def 쓸(r) -> bool:
        try:
            return float(r.get("close")) > 0
        except (TypeError, ValueError):
            return False
    뒤 = [str(r["date"])[:10] for r in 데운것
         if isinstance(r, dict) and str(r.get("date") or "")[:10] >= 시작 and 쓸(r)]
    return min(뒤) if 뒤 else 시작


def _돈맞춰돌리기(req, 데운것: list, 찾기, entry_conditions: dict, exit_conditions: dict,
                 stop_loss=None, take_profit=None) -> dict:
    """엔진 한 번 — 미국 종목(찾기가 있으면)은 넣은 원화를 첫 거래일 환율로 달러로 바꿔 돌리고 결과를 원화로(_원화로)"""
    비용률 = (req.cost_rate or 0) / 100
    무위험 = (req.risk_free_rate or 0) / 100
    자본 = (float(req.initial_capital) / 찾기(_첫평가날(데운것, req.start_date)) if 찾기
            else req.initial_capital)
    result = backtest_engine.run(
        ohlcv=데운것,
        entry_conditions=entry_conditions,
        exit_conditions=exit_conditions,
        stop_loss=stop_loss,
        take_profit=take_profit,
        position_size=req.position_size,
        initial_capital=자본,
        #: 화면은 퍼센트(0.1)로 주고 엔진은 비율(0.001)로 받는다.
        #  이 자리를 안 나누면 수수료가 100배가 된다.
        거래비용=비용률,
        평가시작=req.start_date,
        무위험수익률=무위험,
        #: 달러 곡선은 자르지 않고 원화로 바꾼 뒤에 원 단위로 자른다(_원화로)
        금액자리=None if 찾기 else 0,
    )
    if result and 찾기:
        result = _원화로(result, 찾기, float(req.initial_capital), 비용률, 무위험)
    return result


def _신호_백테스트_계산(req: "BacktestRequest", 데운것: list, 환율: Optional[dict] = None) -> dict:
    """전략 한 번 + '그냥 들고 있기' 한 번. CPU 만 쓰는 일이라 스레드에서 돈다
    (run_backtest 참고). 환율 — 미국 종목이면 {날짜: 원/달러}(금액을 원화로, _원화로). 못 받았으면 빈 것"""
    열쇠 = getattr(req, "progress_key", None)
    _진행쓰기(열쇠, "계산", 0, 1, "전략을 돌리는 중", **_신호진행)
    찾기 = _환율찾기(환율) if 환율 else None
    # 백테스트 실행
    result = _돈맞춰돌리기(req, 데운것, 찾기, req.entry_conditions, req.exit_conditions,
                         stop_loss=req.stop_loss, take_profit=req.take_profit)
    if result and 환율 is not None and not 찾기:
        #: 미국 종목인데 환율을 못 받았다 — 달러 그대로라고 적는다(화면이 '$' 로)
        result["currency"] = "USD"

    """**그냥 들고 있었으면 어땠나**를 같이 낸다.

    '연 12%' 만 보면 잘한 것인지 알 수 없다. 같은 기간 그 종목을 그냥
    사서 들고만 있어도 15% 였다면, 그 전략은 사고파느라 3%를 버린 것이다.
    신호 백테스트에서 제일 먼저 물어야 할 질문인데 답이 없었다.

    같은 자료·같은 기간·같은 수수료로 **한 번만 사서 끝까지 들고 가는**
    전략을 돌린다. 시세를 더 받지 않으므로 느려지지도 않는다.
    (자산배분 쪽은 지수와 견주지만, 신호 백테스트는 '이 종목을 그냥
     들고 있기' 가 훨씬 정직한 상대다 — 종목을 고른 것까지 성과로
     치면 전략이 한 일을 알 수 없다.)"""
    _진행쓰기(열쇠, "견주기", 0, 1, "그냥 들고 있기와 견주는 중", **_신호진행)
    사고버티기 = None
    try:
        묻지도않고삼 = {"logic": "AND", "conditions": [
            {"indicator": "PRICE", "operator": ">", "value": 0}]}
        안팜 = {"logic": "AND", "conditions": []}
        기준 = _돈맞춰돌리기(req, 데운것, 찾기, 묻지도않고삼, 안팜)
        if 기준:
            사고버티기 = {k: 기준.get(k) for k in
                          ("total_return", "annual_return", "mdd", "sharpe_ratio")}
            사고버티기["curve"] = _날짜맞춘곡선(result.get("equity_curve") or [], 기준.get("equity_curve") or [])
    except Exception as e:
        #: 견주는 것은 덤이다. 덤 때문에 본래 답까지 버리면 안 된다.
        log.info("사고버티기 계산 실패: %s", type(e).__name__)
    result["buy_and_hold"] = 사고버티기
    try:
        result["analysis"] = _신호분석(result.get("equity_curve") or [],
                                       (사고버티기 or {}).get("curve"), req.initial_capital)
    except Exception as e:
        #: 상세 분석도 덤이다 — 못 내도 본래 결과는 그대로 보낸다
        log.info("상세 분석 실패: %s", type(e).__name__)
    _진행쓰기(열쇠, "견주기", 1, 1, "다 됐어요", **_신호진행)
    return result


def _신호분석(곡선: list, 기준곡선: Optional[list], 자본: float) -> dict:
    """결과를 더 쪼개 보는 수 — 낙폭 흐름·깊었던 낙폭 순위·해마다·달마다(사용자: "백테스팅 결과를 더
    상세분석할 수 있도록").

    자산배분과 **같은 함수**로 잰다(portfolio_backtest). 낙폭·해마다의 정의를 두 군데 두면 같은 화면의 두 탭이
    다른 숫자를 말한다. 신호 백테스트는 넣는 돈이 처음 한 번뿐이라 평가액 곡선이 곧 납입을 지운 곡선이다 — 첫해는
    초기 자본에서 잰다(_해마다 의 첫밑).

    '그냥 들고 있기' 도 같은 것을 재서 낙폭·해마다를 나란히 그린다(값이 없는 날은 빼고 잰다)."""
    from datetime import date as _date

    from app.services.backtest.portfolio_backtest import (
        _낙폭곡선,
        _낙폭순위,
        _달마다,
        _해마다,
    )

    def _잴것(날들: list, 값들: list) -> dict:
        return {"drawdown": _낙폭곡선(날들, 값들), "drawdowns": _낙폭순위(날들, 값들),
                "yearly": _해마다(날들, 값들, float(자본)),
                "monthly": [{"month": m, "return": v} for m, v in _달마다(날들, 값들)]}

    날들 = [_date.fromisoformat(x["date"]) for x in 곡선]
    값들 = [float(x["value"]) for x in 곡선]
    if len(날들) < 2:
        return {}
    나온것 = _잴것(날들, 값들)
    짝 = [(d, float(v)) for d, v in zip(날들, 기준곡선 or []) if v is not None]
    if len(짝) >= 2:
        기준 = _잴것([d for d, _ in 짝], [v for _, v in 짝])
        나온것["buy_and_hold"] = {"drawdown": 기준["drawdown"], "yearly": 기준["yearly"]}
    return 나온것


def _날짜맞춘곡선(내것: list, 저것: list) -> list:
    """'그냥 들고 있기' 의 평가액을 **내 전략 곡선의 날짜마다** 하나씩 — 값만(날짜는 내 곡선 것을 쓴다).

    화면이 수익 곡선·낙폭·해마다를 내 전략과 나란히 그리려고 쓴다(사용자: "백테스팅 결과를 더 상세분석할 수
    있도록"). 날짜를 같이 실으면 응답이 곱절이 된다 — 같은 시세·같은 시작일이라 날짜가 같으므로 값만 보낸다.
    날짜로 짝짓는 것은 혹시 하루라도 어긋나면 그 뒤가 통째로 밀려 엉뚱한 날과 견주기 때문이다(빈 날은 None)."""
    표 = {x.get("date"): x.get("value") for x in 저것}
    return [None if (v := 표.get(x.get("date"))) is None else round(float(v)) for x in 내것]


@router.post("/run")
@limiter.limit("20/minute")
async def run_backtest(request: Request, req: BacktestRequest, db: Session = Depends(get_db), current_user: Optional[User] = Depends(get_current_user)):
    """백테스트 실행"""
    start_dt = datetime.strptime(req.start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(req.end_date, "%Y-%m-%d")
    if end_dt <= start_dt:
        raise HTTPException(status_code=400, detail="종료일은 시작일보다 이후여야 합니다")
    """기간은 **오늘부터 거꾸로** 잡아야 한다. 길이로 잡으면 안 된다.

    예전에는 `days = 끝 - 시작` 으로 period 를 골랐다. 3년짜리 요청이면
    '5y' 를 받아 오는데, yfinance 의 period 는 **오늘 기준**이라 그건
    '오늘부터 5년 전까지' 다. 2020~2023 을 요청하면 겹치는 1.28년만
    남았고, 화면은 3년을 쟀다고 믿었다(실측). 2015년이나 2008년처럼
    아예 안 겹치는 구간은 '데이터가 부족합니다' 로 막혔다.

    10년 요청만 우연히 맞았다 — period_map 을 넘어가 'max' 로 떨어졌기
    때문이다. 그래서 '10년은 되는데 3년은 이상하다' 는, 원인을 짐작하기
    가장 어려운 모양이 됐다.

    자산배분 쪽 `_기간이름` 은 처음부터 오늘 기준으로 세고 있었다.
    같은 화면의 두 탭이 다른 규칙을 쓰고 있었던 셈이다."""
    mkt = "KR" if req.market == "KR" else "US"
    #: 지표를 데울 구간까지 거슬러 받는다(아래 워밍업 설명 참고)
    데울시작 = (start_dt - timedelta(days=워밍업일수)).date().isoformat()
    period = _기간이름(데울시작, req.end_date)
    loop = asyncio.get_running_loop()
    """시세를 못 받는 것은 **사용자가 고칠 수 있는 일**이다.

    감싸지 않으면 야후가 한 번 삐끗할 때마다 500 이 나가고, 화면에는
    '알 수 없는 오류' 만 뜬다. 종목 코드를 잘못 쳤는지 서버가 고장
    났는지 구분할 수가 없다.

    자산배분 쪽에서 이미 같은 것을 고쳤다 — 여기만 남아 있었다."""
    _진행쓰기(req.progress_key, "시세", 0, 1, f"{req.symbol} 시세를 받는 중", **_신호진행)
    try:
        ohlcv = await loop.run_in_executor(
            None, yf_service.get_ohlcv, req.symbol, period, "1d", mkt)
    except Exception as e:
        log.info("백테스트 시세 실패 %s: %s", req.symbol, type(e).__name__)
        raise HTTPException(
            status_code=400,
            detail="시세를 받지 못했어요. 종목 코드를 확인해 주세요")
    if not ohlcv:
        # 없는 종목 — 야후가 '자료 없음' 이라 답하면 빈 목록이 온다(예전에는 예외라 위에서 같은 말을 했다)
        raise HTTPException(status_code=400, detail="시세를 받지 못했어요. 종목 코드를 확인해 주세요")
    _진행쓰기(req.progress_key, "시세", 1, 1, "시세 받음", **_신호진행)
    """**지표를 데울 구간을 앞에 붙여 준다.**

    예전에는 요청한 기간으로 딱 잘라서 엔진에 줬다. 엔진은 받은
    자료로만 지표를 만드니 앞부분이 비어 있고, 빈 값에서는 어떤 신호도
    안 난다. 1년 백테스트에 MA200 을 걸면 **1년 중 79%(199봉)가 죽은
    구간**이었다 — 거래 1건, 데워서 재면 6건이었다(실측). MA120 이면
    47%, MA60 이면 23% 다.

    그래서 자료는 데울 구간까지 주고, **매매와 기록은 요청한 날부터**
    하게 한다(평가시작). 지표는 데운 값으로 계산되고 성과는 요청한
    구간만 잡힌다 — 둘을 섞으면 안 된다."""
    데운것 = [row for row in (ohlcv or []) if 데울시작 <= row["date"] <= req.end_date]
    ohlcv = [row for row in 데운것 if req.start_date <= row["date"]]

    if len(ohlcv) < 20:
        raise HTTPException(status_code=400, detail="데이터가 부족합니다 (최소 20일 필요)")

    # 미국 종목은 금액을 원화로 — 데울 구간부터 끝까지의 원/달러(못 받으면 빈 것 → 달러 그대로라고 적는다)
    환율 = await _환율표(데울시작, req.end_date, period) if mkt == "US" else None

    # 계산은 스레드에서 한다. 이 라우트는 async 라, 여기서 엔진을 그냥 돌리면
    # 두 번 도는 동안(0.15 CPU 에서 0.5초 남짓) 이벤트 루프가 통째로 멈춰
    # 그 순간 들어온 모든 사람의 요청이 같이 섰다.
    result = await loop.run_in_executor(None, _신호_백테스트_계산, req, 데운것, 환율)

    # 로그인 시에만 결과 DB 저장
    if current_user:
        bt_record = BacktestResult(
            strategy_id=req.strategy_id,
            user_id=current_user.id,
            symbol=req.symbol,
            market=req.market,
            start_date=req.start_date,
            end_date=req.end_date,
            initial_capital=req.initial_capital,
            total_return=result.get("total_return"),
            annual_return=result.get("annual_return"),
            mdd=result.get("mdd"),
            sharpe_ratio=result.get("sharpe_ratio"),
            win_rate=result.get("win_rate"),
            total_trades=result.get("total_trades"),
            equity_curve=result.get("equity_curve"),
            trades=result.get("trades"),
        )
        def _저장():
            #: 내 전략이 아니면(남의 것이거나 없는 번호) 결과를 그 전략에 붙이지 않는다 — 번호만 적어 보내면
            #  남의 전략에 내 결과가 매달렸다
            if bt_record.strategy_id is not None and db.query(Strategy.id).filter(
                    Strategy.id == bt_record.strategy_id, Strategy.user_id == current_user.id).first() is None:
                bt_record.strategy_id = None
            db.add(bt_record)
            db.commit()
            db.refresh(bt_record)
            return bt_record.id
        # DB 왕복(INSERT·COMMIT·SELECT)도 루프 밖에서
        return {"id": await run_in_threadpool(_저장), **result}

    return result


@router.post("/universe")
@limiter.limit("5/minute")
async def run_universe_backtest(request: Request, req: UniverseBacktestRequest, current_user: Optional[User] = Depends(get_current_user)):
    """전체 종목 유니버스 백테스트"""
    from app.services.market.yf_service import (
        ETF_SYMBOLS,
        KOSDAQ_SYMBOLS,
        KOSPI_SYMBOLS,
        SP500_SYMBOLS,
    )

    """캐시 열쇠를 **해시로 줄인다.**

    예전에는 요청 전체를 글자로 만들어 열쇠로 썼다. 종목 100개를 넣고
    재 보니 열쇠 하나가 2,852자였다. 조건을 조금만 바꿔도 완전히 다른
    열쇠가 생기고, 그게 전부 5분씩 남는다 — 512MB 서버에서는 그 자체가
    부담이다.

    sha1 로 40자로 줄인다. 값이 같으면 열쇠도 같으므로 캐시는 그대로
    듣고, 길이만 사라진다. (열쇠끼리 겹칠 일은 사실상 없고, 겹쳐도
    남의 자료가 새는 것이 아니라 같은 조건의 결과가 나온다.)"""
    import hashlib
    import json as _json
    #: 국내 상위는 시장이 정해져 있다 — 'US' 가 실려 와도 국내로 받는다(아니면 국내 코드를 미국에서 찾아 다 빈다)
    if req.universe == "KR_TOP":
        req.market = "KR"
    #: 진행 열쇠는 **열쇠에서 뺀다** — 돌릴 때마다 새로 만드는 수라, 넣으면 같은 조건도 늘 다른 열쇠가 되어
    #  캐시가 한 번도 안 듣는다
    _재료 = _json.dumps(req.model_dump(exclude={"progress_key"}), sort_keys=True, default=str, ensure_ascii=False)
    #: v2 — 미국 종목은 원화(환율 반영)로 잰다. 예전 판(달러로 잰 것)으로 담아 둔 결과를 주지 않게 열쇠를 바꾼다
    ck = f"universe_bt:v2:{hashlib.sha1(_재료.encode(), usedforsecurity=False).hexdigest()}"
    if cached := cache.get(ck):
        return cached

    start_dt = datetime.strptime(req.start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(req.end_date, "%Y-%m-%d")
    if end_dt <= start_dt:
        raise HTTPException(status_code=400, detail="종료일은 시작일보다 이후여야 합니다")

    universe_map = {
        "SP500": SP500_SYMBOLS,
        "KOSPI": KOSPI_SYMBOLS,
        "KOSDAQ": KOSDAQ_SYMBOLS,
        "ETF": ETF_SYMBOLS,
        "CUSTOM": req.custom_symbols,
    }
    #: 국내 시가총액 상위 100 — 팩터 탭과 같은 묶음(국내는 KOSPI 30 · KOSDAQ 15 뿐이라 좁았다). 2,800여 종목을
    #  훑어 줄 세우므로 이벤트 루프 밖에서
    고른목록 = (await run_in_threadpool(_국내상위) if req.universe == "KR_TOP"
              else universe_map.get(req.universe, SP500_SYMBOLS))
    #: 같은 종목을 두 번 돌리지 않는다 — 손으로 고른 목록에 겹친 것이 있었다(SP500 에 AMZN·NFLX 등 다섯).
    #  겹치면 결과 순위에 같은 종목이 두 줄로 나오고, '316개' 라는 개수도 실제(311)보다 부풀었다
    symbols = list(dict.fromkeys(고른목록 or []))
    if not symbols:
        raise HTTPException(status_code=400, detail="종목 목록이 비어있습니다")
    열쇠 = req.progress_key
    _진행쓰기(열쇠, "종목", 0, len(symbols), "종목 목록을 준비하는 중", **_유니버스진행)
    #: 몇 개를 끝냈나 — run_one 들은 이벤트 루프 한 줄에서 번갈아 돌아서 그냥 더해도 엇갈리지 않는다
    끝낸수 = [0]

    #: 기간과 워밍업은 /run 과 똑같은 규칙이다. 두 탭이 같은 전략을
    #  다른 구간으로 재면 나란히 놓고 볼 수가 없다.
    데울시작 = (start_dt - timedelta(days=워밍업일수)).date().isoformat()
    period = _기간이름(데울시작, req.end_date)

    loop = asyncio.get_running_loop()
    mkt = "KR" if req.market == "KR" else "US"
    #: 미국 종목은 금액·수익률을 원화(환율 반영)로 — 원/달러는 한 번만 받아 모든 종목이 같이 쓴다. 못 받으면 달러 그대로
    환율 = await _환율표(데울시작, req.end_date, period) if mkt == "US" else None
    찾기 = _환율찾기(환율) if 환율 else None

    sem = asyncio.Semaphore(5)  # 동시 5개 제한

    async def run_one(symbol: str):
        async with sem:
            try:
                ohlcv = await loop.run_in_executor(None, yf_service.get_ohlcv, symbol, period, "1d", mkt)
                데운것 = [r for r in ohlcv if 데울시작 <= r["date"] <= req.end_date]
                ohlcv = [r for r in 데운것 if req.start_date <= r["date"]]
                if len(ohlcv) < 30:
                    return None
                # 미국 종목은 단일 종목과 같게 원화(환율 반영)로 — 유니버스에서 누른 종목을 단일 종목으로 열면 같은 수가 나와야 한다
                result = await loop.run_in_executor(
                    None,
                    lambda: _돈맞춰돌리기(req, 데운것, 찾기, req.entry_conditions, req.exit_conditions,
                                         stop_loss=req.stop_loss, take_profit=req.take_profit)
                )
                if not result:
                    return None
                return {
                    "symbol": symbol,
                    "market": req.market,
                    "total_return": result.get("total_return"),
                    "annual_return": result.get("annual_return"),
                    "mdd": result.get("mdd"),
                    "sharpe_ratio": result.get("sharpe_ratio"),
                    "win_rate": result.get("win_rate"),
                    "total_trades": result.get("total_trades"),
                    "profit_factor": result.get("profit_factor"),
                    "equity_curve": result.get("equity_curve", [])[-1:],
                }
            except Exception:
                return None
            finally:
                #: 받았든 못 받았든 한 종목은 끝났다 — 못 받은 것을 안 세면 막대가 끝에 못 닿는다
                끝낸수[0] += 1
                _진행쓰기(열쇠, "종목", 끝낸수[0], len(symbols), f"{symbol} 돌리는 중", **_유니버스진행)

    raw = await asyncio.gather(*[run_one(s) for s in symbols])
    results = [r for r in raw if r is not None and r.get("total_trades", 0) > 0]

    """**못 잰 값을 0 으로 뭉개지 않는다.**

    손실이 한 번도 없으면 손익비는 나눌 수가 없어 None 이 온다.
    그런데 `or 0` 으로 두면 그게 0점이 되고, 0점은 '최악' 이라는 뜻이다 —
    **한 번도 안 진 전략이 순위 맨 아래로 밀렸다**(실측: 완벽 < 나쁨).

    손실이 없다는 것은 손익비가 무한대라는 뜻이므로, 높은 순으로 볼
    때는 맨 앞이 맞다. 낮은 순(최대 낙폭)일 때는 못 잰 것을 맨 뒤로
    보낸다 — 어느 쪽이든 '모르는 것' 이 '나쁜 것' 행세를 하면 안 된다.

    엔진이 없는 값을 None 으로 주는 것은 그렇게 쓰라고 그런 것이다.
    받는 쪽에서 0 으로 되돌리면 그 공이 통째로 헛일이 된다."""
    높은순 = req.rank_by not in ("mdd",)

    def 순위값(x):
        """못 잰 값의 자리 — 손익비 None 은 '한 번도 안 짐'(무한대)이라 맨 앞, 나머지(연환산·샤프·승률·낙폭)의 None 은
        '잴 수 없음'(1년이 안 됨 · 거래가 적음)이라 맨 뒤. 예전엔 모두 무한대라 1년이 안 된 종목이 '연환산 높은 순'
        맨 위에 섰다(점검: 1년 미만이면 순위가 그저 목록 차례였다)"""
        v = x.get(req.rank_by)
        if v is not None:
            return v
        if req.rank_by == "profit_factor":
            return float("inf")
        return float("-inf") if 높은순 else float("inf")

    results.sort(key=순위값, reverse=높은순)

    """**생존 편향을 반드시 적어 보낸다.**

    종목 목록이 '오늘 살아남아 시총 상위에 있는 것들' 로 고정돼 있다.
    그동안 망했거나 상장폐지됐거나 밀려난 회사는 애초에 목록에 없다.
    그래서 어떤 전략을 넣어도 실제보다 좋게 나온다 — 10년 전에 그
    전략을 돌렸다면 지금 목록에 없는 종목들도 같이 샀을 것이다.

    과거 시점의 구성 종목표가 있어야 제대로 고칠 수 있는데 지금은
    그 자료가 없다. 자료가 없으면 **없다고 말하는 것**이 맞다 —
    조용히 두면 사용자는 이 결과를 실제 성적으로 읽는다.

    'SP500' 이라는 이름도 정직하지 않아 개수를 같이 보낸다. 진짜
    S&P 500 이 아니라 손으로 고른 311개다(겹친 다섯을 빼고)."""
    윗줄 = results[:req.top_n]
    이름들 = _종목이름들([r["symbol"] for r in 윗줄], req.market)
    for r in 윗줄:
        r["name"] = 이름들.get(r["symbol"]) or r["symbol"]
    payload = {
        "universe": req.universe,
        "total_symbols": len(symbols),
        "tested": len(results),
        "results": 윗줄,
        #: 수익률을 무슨 돈으로 쟀나 — 미국 종목은 원화(환율 반영), 환율을 못 받았으면 달러
        "currency": "USD" if mkt == "US" and not 찾기 else "KRW",
        "fx": ({"pair": "USD/KRW", "start": round(찾기(req.start_date), 2), "end": round(찾기(req.end_date), 2)}
               if 찾기 else None),
        #: 돌린 **모든** 종목의 총수익률 — 상위 N개만으로는 '이 전략이 대체로 통하나' 를 알 수 없다.
        #  화면이 분포(몇 %가 플러스인가·가운데값)를 그린다. 수만 보내 가볍다(300개 남짓)
        "all_returns": [round(float(r["total_return"]), 1) for r in results if r.get("total_return") is not None],
        "생존편향": (
            # 화면은 이 글을 그대로 적는다 — 마크다운(**…**)을 넣으면 별표가 그대로 보인다
            f"종목 {len(symbols)}개는 오늘 기준 목록이에요. "
            "그동안 상장폐지되거나 밀려난 회사는 처음부터 빠져 있어서, "
            "실제로 그때 돌렸을 때보다 결과가 좋게 나와요."
        ),
    }
    cache.set(ck, payload, 300)
    return payload
