from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session
from pydantic import AfterValidator, BaseModel, Field, ValidationInfo, field_validator
from typing import Annotated, Optional
from datetime import datetime, timedelta
import asyncio
import bisect
import re
from starlette.concurrency import run_in_threadpool
import logging
from slowapi import Limiter
from app.core.rate_limit_key import 제한열쇠

from app.db.database import get_db
from app.models.stock import Strategy, BacktestResult
from app.models.user import User
from app.core.deps import require_user, get_current_user
from app.services.backtest.backtest_engine import backtest_engine
from app.services.market.yf_service import yf_service
#: 자산 수 상한은 **엔진이 정한다.** 여기서 따로 숫자를 적으면 둘이
#  갈리는 순간 조용히 잘리거나 쓸데없이 422 가 난다.
from app.services.backtest.portfolio_backtest import 최대자산 as PB_최대자산
from app.core.cache import cache

log = logging.getLogger(__name__)

# 열쇠 범위는 '길(함수)' 단위 — 기본(url)은 주소마다 따로 세어, 주소 속 값(종목·글 번호 등)만 바꾸면 제한이 새로 시작됐다(core/rate_limit_key 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")

router = APIRouter(prefix="/backtest", tags=["백테스트"])


#: 받는 날짜의 범위. 시세는 1920년대(지수)보다 앞이 없다. 아래 끝이 없어서 0001-01-01 이 들어오면 '지표를 데울
#  만큼 앞당기기'(400일 빼기)에서 OverflowError 가 나 500 으로 끝났다
날짜아래, 날짜위 = 1900, 2100


def _parse_date(v: str) -> str:
    try:
        d = datetime.strptime(v, "%Y-%m-%d")
    except ValueError:
        raise ValueError("날짜 형식은 YYYY-MM-DD여야 합니다")
    if not 날짜아래 <= d.year <= 날짜위:
        raise ValueError(f"날짜는 {날짜아래}년부터 {날짜위}년 사이여야 합니다")
    #: 2020-1-5 처럼 와도 2020-01-05 로 — 뒤에서 날짜를 글자로 견주는 자리가 많다
    return d.date().isoformat()


#: 지표를 데우려고 **요청한 시작일보다 앞서** 더 받아 오는 날 수.
#
#  엔진에서 제일 긴 지표가 200일 이동평균과 52주(252일) 고저다.
#  거래일로 252일이면 달력으로는 주말·휴장 때문에 365일이 넘는다.
#  넉넉히 400일을 잡는다 — 모자라면 앞부분 지표가 비고, 남으면
#  받아 오는 자료만 조금 많아진다(계산은 안 늘어난다).
워밍업일수 = 400


#: 종목 코드에 들어올 수 있는 글자.
#
#  이게 없으면 '../../../etc/passwd' 같은 것이 그대로 yfinance 로 가고,
#  캐시 열쇠로도 쓰인다. 아래 자산배분(자산칸)에는 처음부터 있었는데
#  위쪽 두 엔드포인트에만 없었다 — 같은 파일 안에서 한쪽 문만 지키고
#  있었던 셈이다.
#
#  '^'(지수), '='(환율), '.'(거래소 접미사)까지 받는다. 실제로 쓰는
#  심볼이 ^GSPC · USDKRW=X · 005930.KS 같은 모양이기 때문이다.
심볼모양 = r"^[A-Za-z0-9.\^=\-가-힣]+$"

#: 목록 안의 항목마다 모양을 걸 때 쓴다
심볼 = Annotated[str, Field(min_length=1, max_length=20, pattern=심볼모양)]


#: 진입·청산 조건 한 묶음에 담을 수 있는 수. 화면은 많아야 서넛이다.
#
#  상한이 없었다. 엔진은 봉마다 조건을 하나씩 재므로, 조건 5,000개짜리 요청 하나가 서버(0.15 CPU)를
#  27초 붙잡았다(점검 실측) — 분당 20번이면 서버가 통째로 선다.
조건최대 = 20
#: 조건 한 묶음의 크기 상한(JSON 글자 수). 전략으로 저장되는 값이라, 칸 안에 긴 글을 못 넣게 한다
조건묶음최대 = 4000


#: 조건 묶음 칸 → 화면의 이름(ConditionBuilder label 과 같게)
_묶음이름 = {"entry_conditions": "진입 조건", "exit_conditions": "청산 조건"}


def _조건묶음확인(v: dict, info: ValidationInfo) -> dict:
    """{"logic": "AND"|"OR", "conditions": [{...}, ...]} 모양 · 개수 · 크기, 그리고 조건마다 엔진이 셀 수 있는지
    (모르는 지표·연산·값). 저장해 둔 전략을 불러오는 길은 이것을 거치지 않는다 — 돌리거나 새로 저장할 때만 본다.

    info 에 기본값을 주면 안 된다 — pydantic 이 '정보 없이 부르는 검사' 로 읽어 칸 이름을 안 넘긴다(그러면 오류가
    '조건 2번째' 라 진입·청산 어느 쪽인지 모른다)"""
    import json as _json
    if v.get("logic", "AND") not in ("AND", "OR"):
        raise ValueError("조건을 묶는 방법은 AND 또는 OR 이어야 해요")
    목록 = v.get("conditions", [])
    if not isinstance(목록, list) or not all(isinstance(c, dict) for c in 목록):
        raise ValueError("조건 모양이 맞지 않아요")
    if len(목록) > 조건최대:
        raise ValueError(f"조건은 한 묶음에 {조건최대}개까지 담을 수 있어요")
    # 엔진이 셀 수 없는 조건은 돌리기 전에 알려 준다 — 예전엔 모르는 값이 말없이 '안 맞음' 이라 거래 0건으로 끝났다
    # (점검: 'MA_6O' 오타, 화면 예시의 'MA_20 crosses_above MA_60')
    from app.services.backtest.backtest_engine import 조건문제
    묶음 = _묶음이름.get(getattr(info, "field_name", None) or "", "조건")
    for 차례, 조건 in enumerate(목록, 1):
        if (문제 := 조건문제(조건)):
            raise ValueError(f"{묶음} {차례}번째: {문제}")
    if len(_json.dumps(v, ensure_ascii=False, default=str)) > 조건묶음최대:
        raise ValueError("조건이 너무 커요")
    return v


조건묶음 = Annotated[dict, AfterValidator(_조건묶음확인)]


class BacktestRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20, pattern=심볼모양)
    market: str = Field("US", pattern="^(KR|US|ETF)$")
    start_date: str
    end_date: str
    initial_capital: float = Field(10_000_000, ge=100_000, le=100_000_000_000)
    entry_conditions: 조건묶음
    exit_conditions: 조건묶음
    stop_loss: Optional[float] = Field(None, ge=0.1, le=99.0)
    take_profit: Optional[float] = Field(None, ge=0.1, le=999.0)
    #: 한 번에 자본의 몇 %를 넣을까. 화면에 '투자비중' 슬라이더로 있다.
    #
    #  이 칸이 **없었다.** 화면은 값을 들고 있고 사람은 50% 로 내렸는데,
    #  서버는 그 값을 받지도 않으니 늘 95% 로 계산했다. 결과가 하나도
    #  안 바뀌니 '이 앱은 설정이 안 먹는다' 로 읽힌다 — 아무 일도 안 하는
    #  조작칸은 없느니만 못하다.
    position_size: float = Field(0.95, gt=0, le=1.0)
    #: 거래비용(%). 0.1 이면 0.1% — 화면이 퍼센트로 주고 서버가 나눈다.
    #  자산배분(/portfolio)에는 있었는데 여기만 없어서, 같은 화면의 두
    #  탭이 다른 기준으로 계산하고 있었다.
    cost_rate: float = Field(0, ge=0, le=5)
    #: 샤프를 잴 때 뺄 무위험수익률(연 %). 0 이면 '무위험 0%' 라는
    #  **가정**이고, 그 가정도 응답에 적어 내보낸다.
    risk_free_rate: float = Field(0, ge=0, le=20)
    strategy_id: Optional[int] = None
    #: 진행 상황을 적어 둘 열쇠 — 자산배분(/portfolio)과 같은 '열쇠 + 물어보기'(아래 진행 상황 참고).
    #  사용자: "단일종목 유니버스도 %로 진행률 확인할 수 있게 해줘". 안 보내도 계산은 그대로 돈다.
    progress_key: Optional[str] = Field(None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        return _parse_date(v)


class UniverseBacktestRequest(BaseModel):
    universe: str = Field("SP500", pattern="^(SP500|KR_TOP|KOSPI|KOSDAQ|ETF|CUSTOM)$")
    #: 길이만 막고 **내용은 안 봤다.** 100개를 아무 글자로 채워 보낼 수
    #  있었고, 그게 전부 야후 요청과 캐시 열쇠가 됐다.
    #
    #  Annotated 로 **항목마다** 모양을 건다. json_schema_extra 로 적으면
    #  문서에만 나오고 실제로는 아무것도 안 막는다(그렇게 짰다가 고쳤다).
    custom_symbols: list[심볼] = Field(default=[], max_length=100)
    market: str = Field("US", pattern="^(KR|US|ETF)$")
    start_date: str
    end_date: str
    initial_capital: float = Field(10_000_000, ge=100_000, le=100_000_000_000)
    entry_conditions: 조건묶음
    exit_conditions: 조건묶음
    stop_loss: Optional[float] = Field(None, ge=0.1, le=99.0)
    take_profit: Optional[float] = Field(None, ge=0.1, le=999.0)
    position_size: float = Field(0.95, gt=0, le=1.0)
    #: 샤프를 잴 때 뺄 무위험수익률(연 %). 0.0 이면 '무위험 0%' 라는
    #  **가정**이고, 그 가정도 응답에 적어 내보낸다.
    risk_free_rate: float = Field(0, ge=0, le=20)
    cost_rate: float = Field(0, ge=0, le=5)
    rank_by: str = Field("total_return", pattern="^(total_return|annual_return|mdd|sharpe_ratio|win_rate|profit_factor)$")
    top_n: int = Field(20, ge=1, le=50)
    #: 진행 상황을 적어 둘 열쇠(/run 과 같다). 종목 몇 개 중 몇 개를 돌렸는지 적는다
    progress_key: Optional[str] = Field(None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        return _parse_date(v)


#: 저장한 전략에 같이 담는 '돌린 설정'(종목·기간·자본…)의 크기 상한(JSON 글자 수). 화면이 만드는 것은 몇백 자다
돌린설정최대 = 4000

#: 한 사람이 저장해 둘 수 있는 전략·자산배분 실험 수(각각). 상한이 없어 한 계정이 끝없이 쌓을 수 있었고, 실험
#  목록은 최근 50개만 보여 줘서 그 앞의 것은 저장돼 있는데도 조용히 안 보였다 — 목록도 이 수만큼 보여 준다
저장최대 = 200


class StrategySaveRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    #: 설명 — 글자 수 상한이 없었다(DB 의 Text 칸이라 한 번에 몇 MB 도 들어갔다)
    description: Optional[str] = Field(None, max_length=2000)
    market: str = Field(..., pattern="^(KR|US|ETF)$")
    entry_conditions: 조건묶음
    exit_conditions: 조건묶음
    stop_loss: Optional[float] = Field(None, ge=0, le=1000, allow_inf_nan=False)
    take_profit: Optional[float] = Field(None, ge=0, le=1000, allow_inf_nan=False)
    #: 이 전략을 **무엇으로 돌려 봤나** — 종목(또는 유니버스)·기간·자본·투자비중·거래비용.
    #
    #  사용자: "결과나오면 저장을 어떻게해". 예전 저장은 진입·청산 조건만 담아서, 불러오면 종목·기간·자본이 빠진
    #  채로 열려 같은 결과를 다시 볼 수 없었다. 화면이 넣는 그대로 담고, 불러올 때 화면이 다시 가려 읽는다
    #  (shareResult.ts 의 공유읽기 와 같은 검사). 서버는 크기만 막는다.
    run_settings: Optional[dict] = None

    @field_validator("run_settings")
    @classmethod
    def _돌린설정크기(cls, v: Optional[dict]) -> Optional[dict]:
        import json as _json
        if v is not None and len(_json.dumps(v, ensure_ascii=False, default=str)) > 돌린설정최대:
            raise ValueError("저장할 설정이 너무 커요")
        return v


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
    from app.services.backtest.portfolio_backtest import _낙폭곡선, _낙폭순위, _달마다, _해마다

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


def _종목이름들(심볼들: list[str], 시장: str) -> dict[str, str]:
    """유니버스 결과 줄에 붙일 이름 — 'AIG' 만 보고는 무슨 회사인지 모른다. 이미 읽어 둔 종목 DB 에서만
    찾는다(여기서 새로 받지 않는다 — get_kr_db() 는 비어 있으면 바깥에서 받아 온다). 못 찾으면 코드 그대로."""
    try:
        from app.services.listings import ticker_service as ts
        if 시장 == "KR":
            표 = {str(r.get("c") or "").upper(): r.get("n") for r in (ts._kr_db or ts.KR_TICKERS_BUILTIN)}
            return {s: 표.get(s.split(".")[0].upper()) or s for s in 심볼들}
        표 = {str(r.get("s") or "").upper(): r.get("n") for r in ts.get_us_db()}
        #: 한국어 별칭(애플·엔비디아…)이 있으면 그걸로 — 앱의 다른 화면과 같은 이름
        return {s: ts.get_display_name(s, "US", 표.get(s.upper()) or s) for s in 심볼들}
    except Exception:
        return {s: s for s in 심볼들}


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
    from app.services.market.yf_service import SP500_SYMBOLS, KOSPI_SYMBOLS, KOSDAQ_SYMBOLS, ETF_SYMBOLS

    """캐시 열쇠를 **해시로 줄인다.**

    예전에는 요청 전체를 글자로 만들어 열쇠로 썼다. 종목 100개를 넣고
    재 보니 열쇠 하나가 2,852자였다. 조건을 조금만 바꿔도 완전히 다른
    열쇠가 생기고, 그게 전부 5분씩 남는다 — 512MB 서버에서는 그 자체가
    부담이다.

    sha1 로 40자로 줄인다. 값이 같으면 열쇠도 같으므로 캐시는 그대로
    듣고, 길이만 사라진다. (열쇠끼리 겹칠 일은 사실상 없고, 겹쳐도
    남의 자료가 새는 것이 아니라 같은 조건의 결과가 나온다.)"""
    import hashlib, json as _json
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


# ── 팩터 전략(/factor) ─────────────────────────────────────
#  사용자: "팩터전략백테스트 만들어줘". 위의 유니버스(/universe)는 종목마다 같은 매매 신호를 따로 돌려 순위를
#  매기는 것이고, 이것은 **여러 종목을 함께** 줄 세워 위쪽 몫만 사고 정해진 때마다 갈아타는 것이다(셈은
#  services/backtest/factor_backtest). 종목 수백 개의 일봉을 한꺼번에 들지 않으려고 받는 대로 달 끝 값만 남긴다.

#: 국내 시가총액 상위 몇 종목을 묶음으로 쓰나
국내상위수 = 100
#: 팩터 묶음 — 열쇠 → (이름, 시장). 이름에 '오늘 기준' 을 넣는다(생존 편향 — 유니버스와 같은 까닭)
팩터묶음 = {
    "KR_TOP": ("국내 시가총액 상위 100 (오늘 기준)", "KR"),
    "SP500": ("미국 대형주 (오늘 기준)", "US"),
}


class FactorBacktestRequest(BaseModel):
    universe: str = Field("KR_TOP", pattern="^(KR_TOP|SP500)$")
    factor: str = Field("mom_12_1", pattern="^(mom_12_1|mom_6_1|high_52w|low_vol|reversal_1m)$")
    #: 위쪽 몇 %를 살까 — 10·20·30
    pick_pct: int = Field(20)
    rebalance: str = Field("monthly", pattern="^(monthly|quarterly)$")
    start_date: str
    end_date: str
    #: 거래 비용(%, 한쪽) — 0.15 면 사고팔 때마다 0.15%. 퍼센트로 받아 서버 한 곳에서만 나눈다
    cost_rate: float = Field(0.15, ge=0, le=5)
    progress_key: Optional[str] = Field(None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        return _parse_date(v)

    @field_validator("pick_pct")
    @classmethod
    def _몫(cls, v: int) -> int:
        if v not in (10, 20, 30):
            raise ValueError("고를 몫은 10·20·30% 가운데 하나예요")
        return v


def _보통주인가(r: dict) -> bool:
    """우선주(코드 끝이 0 이 아님)·스팩·리츠는 뺀다 — 우선주는 보통주와 같은 회사가 두 번 들고, 스팩·리츠는 성격이 다르다"""
    코드 = str(r.get("symbol") or "").split(".")[0]
    이름 = str(r.get("name") or "")
    return len(코드) == 6 and 코드.endswith("0") and not any(x in 이름.upper() for x in ("스팩", "리츠", "SPAC", "REIT"))


def _국내상위(n: int = 국내상위수) -> list[str]:
    """오늘 시가총액 상위 n 보통주 — 순위표(ranking_service)가 들고 있는 전 종목 시세에서. 그 표가 아직 비었으면
    (서버가 막 떠 종목 목록을 못 읽었을 때) 유니버스의 국내 목록(코스피 30 · 코스닥 15)으로"""
    from app.services.market.yf_service import KOSPI_SYMBOLS, KOSDAQ_SYMBOLS
    try:
        from app.services.market import ranking_service
        줄들 = ranking_service._build_all_kr_rows()
    except Exception as e:
        log.info("국내 시가총액 순위 실패: %s", type(e).__name__)
        줄들 = []
    고른 = [r["symbol"] for r in sorted(줄들, key=lambda x: x.get("market_cap") or 0, reverse=True)
           if (r.get("market_cap") or 0) > 0 and _보통주인가(r)][:n]
    return 고른 if len(고른) >= 30 else list(dict.fromkeys(KOSPI_SYMBOLS + KOSDAQ_SYMBOLS))


@router.post("/factor")
@limiter.limit("5/minute")
async def run_factor_backtest(request: Request, req: FactorBacktestRequest):
    """팩터 전략 백테스트 — 위쪽 몫 · 아래쪽 몫 · 전부 똑같이(기준)의 달 끝 곡선, 성적, 해마다, 지금 신호로 고른 종목"""
    import hashlib, json as _json
    from app.services.backtest import factor_backtest as FB
    from app.services.market.yf_service import SP500_SYMBOLS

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


@router.get("/results")
def get_backtest_results(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """내 백테스트 결과 목록"""
    results = (
        db.query(BacktestResult)
        .join(Strategy, BacktestResult.strategy_id == Strategy.id, isouter=True)
        .filter(
            or_(
                BacktestResult.user_id == current_user.id,
                and_(BacktestResult.user_id == None, Strategy.user_id == current_user.id),
            )
        )
        .order_by(BacktestResult.created_at.desc())
        .limit(limit)
        .all()
    )
    return results


@router.get("/results/{result_id}")
def get_backtest_result(
    result_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    """백테스트 결과 상세 (본인 것만)"""
    result = (
        db.query(BacktestResult)
        .join(Strategy, BacktestResult.strategy_id == Strategy.id, isouter=True)
        .filter(
            BacktestResult.id == result_id,
            or_(
                BacktestResult.user_id == current_user.id,
                and_(BacktestResult.user_id == None, Strategy.user_id == current_user.id),
            ),
        )
        .first()
    )
    if not result:
        raise HTTPException(status_code=404, detail="백테스트 결과를 찾을 수 없습니다")
    return result


# 전략 관리
@router.get("/strategies")
def get_strategies(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    """내 전략 목록 (비로그인 시 빈 배열)"""
    if not current_user:
        return []
    return (
        db.query(Strategy)
        .filter(Strategy.is_active == True, Strategy.user_id == current_user.id)
        .all()
    )


@router.post("/strategies")
def save_strategy(req: StrategySaveRequest, db: Session = Depends(get_db), current_user: User = Depends(require_user)):
    """전략 저장"""
    if db.query(func.count(Strategy.id)).filter(
            Strategy.user_id == current_user.id, Strategy.is_active == True).scalar() >= 저장최대:  # noqa: E712
        raise HTTPException(status_code=400,
                            detail=f"전략은 {저장최대}개까지 저장할 수 있어요. 안 쓰는 전략을 지워 주세요")
    strategy = Strategy(
        name=req.name,
        description=req.description,
        market=req.market,
        entry_conditions=req.entry_conditions,
        exit_conditions=req.exit_conditions,
        stop_loss=req.stop_loss,
        take_profit=req.take_profit,
        run_settings=req.run_settings,
        user_id=current_user.id,
    )
    db.add(strategy)
    db.commit()
    db.refresh(strategy)
    return strategy


@router.put("/strategies/{strategy_id}")
def update_strategy(strategy_id: int, req: StrategySaveRequest, db: Session = Depends(get_db), current_user: User = Depends(require_user)):
    """전략 업데이트 (버전 관리)"""
    strategy = db.query(Strategy).filter(
        Strategy.id == strategy_id,
        Strategy.user_id == current_user.id,
    ).first()
    if not strategy:
        raise HTTPException(status_code=404, detail="전략을 찾을 수 없습니다")

    strategy.name = req.name
    strategy.description = req.description
    strategy.market = req.market
    strategy.entry_conditions = req.entry_conditions
    strategy.exit_conditions = req.exit_conditions
    strategy.stop_loss = req.stop_loss
    strategy.take_profit = req.take_profit
    #: 돌린 설정을 안 보내는 옛 화면이 고치면 지우지 않는다 — 보낸 것만 바꾼다
    if req.run_settings is not None:
        strategy.run_settings = req.run_settings
    strategy.version += 1
    db.commit()
    db.refresh(strategy)
    return strategy


@router.delete("/strategies/{strategy_id}")
def delete_strategy(strategy_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_user)):
    """전략 삭제 (비활성화)"""
    strategy = db.query(Strategy).filter(
        Strategy.id == strategy_id,
        Strategy.user_id == current_user.id,
    ).first()
    if not strategy:
        raise HTTPException(status_code=404, detail="전략을 찾을 수 없습니다")
    strategy.is_active = False
    db.commit()
    return {"message": "삭제 완료"}


# ═══════════════════════════════════════════════════════════════
#  자산배분 백테스트 — '이렇게 굴렸으면 어떻게 됐을까'
#
#  위쪽(/run·/universe)과 **다른 종류**다. 그쪽은 한 종목에 매매 신호를
#  걸어 보는 것이고, 이쪽은 여러 자산을 비중대로 담아 적립·리밸런싱하며
#  굴려 보는 것이다. 보통 사람이 실제로 하는 투자에 훨씬 가깝다.
# ═══════════════════════════════════════════════════════════════

class 자산칸(BaseModel):
    #: '^' 를 받아야 한다 — **지수 티커는 ^ 로 시작한다**(^KS11, ^GSPC).
    #
    #  예전에는 없었다. 그래서 벤치마크 '코스피'(^KS11)를 고르면
    #  벤치마크표의 칸을 이 모델로 만드는 자리에서 ValidationError 가
    #  나고, 그것이 바깥의 넓은 except 에 잡혀 **아무 말 없이** 비교
    #  줄만 사라졌다. 화면에는 고를 수 있게 떠 있는데 고르면 안 나오는,
    #  오류도 안 나는 모양이었다(실측으로 확인했다).
    symbol: str = Field(..., min_length=1, max_length=20, pattern=r"^[\^A-Za-z0-9.\-가-힣]+$")
    market: str = Field("US", pattern="^(KR|US|ETF)$")
    name: Optional[str] = Field(None, max_length=100)
    #: 비중. 60 으로 줘도 0.6 으로 줘도 된다 — 엔진이 합으로 나눠 맞춘다
    weight: float = Field(0, ge=0, le=1000)


#: 벤치마크 — '내 조합이 그냥 이렇게 둔 것보다 나았나'.
#
#  수익률만 보면 좋은지 나쁜지 알 수 없다. 8년에 연 9%가 잘한 것인지
#  아닌지는 같은 기간 S&P500 이 몇 %였나를 봐야 정해진다. 그래서 같은
#  기간·같은 납입·같은 비용으로 한 번 더 돌려 나란히 보여 준다.
벤치마크표: dict[str, dict] = {
    "none":   {"name": "없음", "assets": []},
    "6040":   {"name": "주식 60 · 채권 40",
               "assets": [{"symbol": "SPY", "market": "US", "weight": 60},
                          {"symbol": "AGG", "market": "US", "weight": 40}]},
    "spy":    {"name": "S&P500",
               "assets": [{"symbol": "SPY", "market": "US", "weight": 100}]},
    "qqq":    {"name": "나스닥100",
               "assets": [{"symbol": "QQQ", "market": "US", "weight": 100}]},
    #: 'kospi' 는 처음부터 069500(KODEX 200)이었다. **키의 뜻을 바꾸면
    #  안 된다** — 이미 저장된 실험들이 이 키를 들고 있어서, 뜻을 바꾸면
    #  같은 실험을 다시 열었을 때 조용히 다른 것과 견주게 된다.
    #  그래서 코스피 지수는 새 키로 더한다.
    "kospi":  {"name": "코스피200",
               "assets": [{"symbol": "069500", "market": "KR", "weight": 100}]},
    #: 코스피 지수 그 자체. ETF 가 아니라 **지수**라 배당이 없다 —
    #  토탈 리턴으로 잰 내 조합과 견주면 지수 쪽이 배당만큼 불리하다.
    #  그 사실을 화면이 적어 준다(index_only).
    "kospi_index": {"name": "코스피", "index_only": True,
                    "assets": [{"symbol": "^KS11", "market": "KR", "weight": 100}]},
    "allweather": {"name": "올웨더",
                   "assets": [{"symbol": "SPY", "market": "US", "weight": 30},
                              {"symbol": "TLT", "market": "US", "weight": 40},
                              {"symbol": "IEF", "market": "US", "weight": 15},
                              {"symbol": "GLD", "market": "US", "weight": 7.5},
                              {"symbol": "DBC", "market": "US", "weight": 7.5}]},
}

#: ETF 가 생기기 전 구간을 **그 ETF 가 따라가는 지수**로 잇는다.
#  화면의 '확장된 ETF 가격 사용'.
#
#  SPY 는 1993년에 생겼다. 1980년부터 보고 싶으면 그 앞 13년은 자료가
#  아예 없어서, 요청한 기간이 조용히 잘린다. 지수는 훨씬 길게 있다.
#
#  **공짜가 아니다** — 지수는 배당이 빠진 가격지수이고 운용보수도 없다.
#  이은 구간은 실제 ETF 보다 배당만큼 낮게, 보수만큼 높게 나온다.
#  그래서 어느 자산을 언제부터 이었는지 응답에 적어 화면에 띄운다.
지수잇기: dict[str, str] = {
    "SPY": "^GSPC", "VOO": "^GSPC", "IVV": "^GSPC", "SPLG": "^GSPC",
    "QQQ": "^IXIC", "QQQM": "^IXIC",
    "DIA": "^DJI",
    "IWM": "^RUT", "VTWO": "^RUT",
    "069500": "^KS11", "102110": "^KS11", "148020": "^KS11",
    "229200": "^KQ11",
}


class 자산배분요청(BaseModel):
    #: 상한은 **엔진의 최대자산과 같아야** 한다. 여기가 더 크면 엔진이
    #  조용히 잘라 버려, 스무 개를 담은 사람이 열두 개짜리 결과를 본다.
    assets: list[자산칸] = Field(..., min_length=1, max_length=PB_최대자산)
    currency: str = Field("KRW", pattern="^(KRW|USD)$")
    initial_amount: float = Field(..., gt=0, le=1e12)
    start_date: str
    end_date: str
    contribution_period: str = Field("none", pattern="^(none|monthly|quarterly|yearly)$")
    contribution_amount: float = Field(0, ge=0, le=1e11)
    rebalance_period: str = Field("none", pattern="^(none|monthly|quarterly|yearly)$")
    #: 배당을 재투자해 '토탈 리턴' 으로 잴까. 화면의 체크박스.
    total_return: bool = True

    #: 달의 며칠에 리밸런싱·적립을 할까. 월급날에 맞추는 사람이 많다.
    #  29~31 은 없는 달이 있어 28 까지만 받는다.
    rebalance_day: int = Field(1, ge=1, le=28)
    #: 거래비용(%). 0.1 이면 0.1% — 화면이 퍼센트로 주고 여기서 나눈다.
    cost_rate: float = Field(0, ge=0, le=5)
    #: 견줄 상대
    benchmark: str = Field("none")
    #: 비중을 화면에서 준 대로 쓸까, 똑같이 나눌까
    equal_weight: bool = False
    #: 현금에 붙는 연 이율(%). 0 이면 '현금은 안 불어난다' 는 가정이다.
    cash_rate: float = Field(0, ge=0, le=20)
    #: 샤프를 잴 때 뺄 무위험수익률(연 %).
    risk_free_rate: float = Field(0, ge=0, le=20)
    #: 진행 상황을 적어 둘 열쇠. 화면이 만들어 보내고 따로 물어본다.
    #  안 보내도 계산은 그대로 돈다 — 진행 표시만 어림으로 돌아간다.
    progress_key: Optional[str] = Field(None, min_length=8, max_length=64,
                                        pattern=r"^[A-Za-z0-9_-]+$")
    #: ETF 가 생기기 전 구간을 지수로 이을까
    extended: bool = False

    @field_validator("start_date", "end_date")
    @classmethod
    def _날짜(cls, v: str) -> str:
        return _parse_date(v)

    @field_validator("benchmark")
    @classmethod
    def _벤치(cls, v: str) -> str:
        if v not in 벤치마크표:
            raise ValueError(f"모르는 벤치마크입니다: {v}")
        return v


class 실험저장요청(자산배분요청):
    name: str = Field(..., min_length=1, max_length=100)


# ═══════════════════════════════════════════════════════════
#  진행 상황 — **서버가 실제로 어디까지 했나**
# ═══════════════════════════════════════════════════════════
#
#  ── 왜 필요한가 ───────────────────────────────────────────
#
#  화면의 진행바는 순전히 추측이었다. '설정을 보고 어림한 시간' 대비
#  '지난 시간' 이라 92%에서 멈춰 놓고, 실제로는 30초를 더 기다렸다.
#  자산 둘이면 어림이 4.2초인데 무료 서버가 자고 있었으면 첫 요청이
#  30초를 넘는다 — 4초 만에 92%를 찍고 그 뒤로는 안 움직였다.
#
#  멈춘 막대는 아무것도 없는 것보다 나쁘다. 사용자는 화면이 죽은 줄
#  알고 새로고침하는데, 그러면 처음부터 다시 시작한다.
#
#  ── 어떻게 ────────────────────────────────────────────────
#
#  스트리밍(SSE)이 아니라 **열쇠 + 물어보기**로 한다. 화면이 요청에
#  열쇠를 하나 실어 보내면, 서버가 일하면서 그 열쇠에 진행 상황을
#  적어 둔다. 화면은 따로 물어본다.
#
#  스트리밍을 안 쓴 이유 — 중간에 있는 프록시가 응답을 모아 뒀다가
#  한 번에 보내면 진행 상황이 통째로 안 온다. 그러면 '고쳤는데 그대로'
#  가 되는데, 그게 왜인지는 화면만 봐서는 알 수가 없다.
#
#  못 물어봐도 계산은 그대로 돈다 — 진행 표시만 예전처럼 어림으로
#  돌아간다. 덤이 본래 일을 막으면 안 된다.

#: 단계마다 전체에서 차지하는 몫. 실제로 시간을 먹는 순서다 —
#  시세 받기가 제일 크고, 엔진이 도는 것은 순식간이다.
_진행무게 = {"시세": 0.40, "환율": 0.05, "배당": 0.30, "계산": 0.05, "벤치마크": 0.20}
_진행순서 = ["시세", "환율", "배당", "계산", "벤치마크"]
#: 단일 종목(/run) — 시세 받기가 대부분이고, 전략·'그냥 들고 있기' 계산은 순식간이다
_신호진행 = {"무게": {"시세": 0.70, "계산": 0.20, "견주기": 0.10}, "순서": ["시세", "계산", "견주기"]}
#: 유니버스(/universe) — 종목마다 시세를 받아 돌리는 것이 한 칸이다. '종목 37/311' 로 읽힌다
_유니버스진행 = {"무게": {"종목": 1.0}, "순서": ["종목"]}


def _진행쓰기(열쇠: Optional[str], 단계: str, 된것: int = 1, 전체: int = 1,
              글: str = "", 무게: Optional[dict] = None, 순서: Optional[list] = None) -> None:
    """지금 무슨 단계의 몇 분의 몇인지 적어 둔다.

    앞 단계들의 몫을 다 더하고, 지금 단계는 된 만큼만 더한다. 그래서
    퍼센트가 **뒤로 가지 않는다** — 뒤로 가는 막대는 고장으로 읽힌다.

    무게·순서는 백테스트 종류마다 다르다(자산배분이 기본, 단일 종목은 _신호진행, 유니버스는 _유니버스진행).
    """
    if not 열쇠:
        return
    무게 = 무게 or _진행무게
    순서 = 순서 or _진행순서
    앞 = sum(무게[s] for s in 순서[:순서.index(단계)])
    몫 = 무게[단계] * (된것 / 전체 if 전체 > 0 else 1)
    try:
        cache.set(f"진행:{열쇠}", {
            "단계": 단계,
            "done": 된것,
            "total": 전체,
            "글": 글,
            #: 99 를 넘지 않는다. 100 은 응답이 실제로 왔을 때만이다 —
            #  다 됐다고 해 놓고 계속 도는 것이 제일 나쁘다.
            "percent": min(round((앞 + 몫) * 100), 99),
        }, 180)
    except Exception:
        #: 진행 표시 때문에 계산이 멈추면 안 된다
        pass


def _기간이름(시작: str, 끝: str) -> str:
    """yfinance 가 받는 기간 이름. 넉넉히 잡는다.

    yfinance 의 period 는 **오늘 기준**이라, 옛날 구간을 보려면 그만큼
    길게 받아 와서 날짜로 잘라야 한다. 짧게 잡으면 요청한 구간이
    통째로 비어 '자료가 없다' 가 된다."""
    from datetime import datetime as _dt
    오늘 = _dt.now().date()
    시작일 = _dt.strptime(시작, "%Y-%m-%d").date()
    지난날 = (오늘 - 시작일).days
    #: 기간 이름이 덮는 날수에서 열흘쯤 덜어 낸 데까지 — 예전엔 두 배씩 넉넉히(365일이면 2y, 730일이면 5y, 넘으면
    #  10y·max) 잡아, 기본인 5년 백테스트(앞의 400일 워밍업까지 2,200일쯤)가 max(상장 이후 전부)를 받았다.
    #  15y 는 야후 이름에 없어 시작 날짜로 받는다(yf_service.날짜로받는기간)
    for 한계, 이름 in [(720, "2y"), (1815, "5y"), (3640, "10y"), (5465, "15y")]:
        if 지난날 <= 한계:
            return 이름
    return "max"


def 앞에잇기(짧은것: dict, 긴것: dict) -> tuple[dict, Optional[str]]:
    """ETF 가 생기기 전 구간을 지수로 잇는다.

    **가격을 그대로 이어 붙이면 안 된다.** SPY 는 400 근처이고 ^GSPC 는
    5,000 근처라, 그냥 붙이면 ETF 가 시작하는 날 하루 만에 92% 폭락한
    것으로 잡힌다. 최대 낙폭이 -92% 로 나오고 수익률도 통째로 망가진다.

    이어야 할 것은 **수익률**이다. ETF 첫날 가격을 기준으로 지수를
    비율만큼 되감아, 두 구간이 그 지점에서 이어지게 만든다.

        되감은 가격(d) = ETF 첫날 가격 × 지수(d) / 지수(ETF 첫날)

    돌려주는 둘째 값은 '언제부터 이었나'. 조용히 이으면 사용자는
    1980년치 SPY 자료가 있는 줄 안다 — 실제로는 지수를 본 것이다.
    """
    if not 짧은것 or not 긴것:
        return 짧은것, None
    이음날 = min(짧은것)
    앞날들 = [d for d in 긴것 if d < 이음날]
    if not 앞날들:
        return 짧은것, None
    기준 = 긴것.get(이음날)
    if not 기준 or 기준 <= 0:
        """이음날에 지수 값이 없으면(그날 지수가 휴장) 바로 앞 날로 맞춘다.
        기준이 없다고 1.0 으로 두면 배율이 통째로 어긋난다."""
        앞선것 = [d for d in 긴것 if d <= 이음날]
        if not 앞선것:
            return 짧은것, None
        기준 = 긴것[max(앞선것)]
        if 기준 <= 0:
            return 짧은것, None
    배율 = 짧은것[이음날] / 기준
    이은것 = {d: 긴것[d] * 배율 for d in 앞날들}
    이은것.update(짧은것)
    return 이은것, min(앞날들).isoformat()


def _구간자르기(표들: dict, 시작: str, 끝: str) -> dict:
    """{심볼: {날짜: 값}} 을 [시작, 끝] 으로 자른다. 비면 그 심볼은 뺀다."""
    잘린것 = {}
    for 심볼, 표 in (표들 or {}).items():
        남은것 = {d: v for d, v in 표.items() if 시작 <= d.isoformat() <= 끝}
        if 남은것:
            잘린것[심볼] = 남은것
    return 잘린것


async def _시세모으기(자산들: list, 기간: str, 시작: str, 끝: str,
                      확장: bool = False, 알림=None) -> tuple[dict, dict]:
    """자산마다 일봉을 받아 {심볼: {날짜: 종가}} 로 만든다.

    현금은 건너뛴다 — 받아올 시세가 없다.
    동시에 받는 수를 묶는다. 0.15 CPU 에서 열두 개를 한꺼번에 던지면
    그 자체가 부담이고, 야후도 몰아치면 막는다.

    확장 — ETF 가 생기기 전 구간을 지수로 이을까(앞에잇기 참고).

    둘째로 돌려주는 것은 {심볼: 이은 시작일} 이다. 화면에 띄워야 한다.
    """
    from datetime import date as _date
    from app.services.backtest.portfolio_backtest import 현금류

    loop = asyncio.get_running_loop()
    sem = asyncio.Semaphore(4)

    def 표만들기(봉들) -> dict:
        표 = {}
        for r in 봉들 or []:
            d = r.get("date")
            종가 = r.get("close")
            if not d or not 종가 or not (시작 <= d <= 끝):
                continue
            try:
                표[_date.fromisoformat(d)] = float(종가)
            except (ValueError, TypeError):
                continue
        return 표

    async def 받기(심볼: str, 시장: str) -> dict:
        async with sem:
            try:
                봉들 = await loop.run_in_executor(
                    None, yf_service.get_ohlcv, 심볼, 기간, "1d", 시장)
            except Exception as e:
                log.info("자산배분 시세 실패 %s: %s", 심볼, type(e).__name__)
                return {}
        return 표만들기(봉들)

    async def 하나(a):
        if a.symbol in 현금류:
            return a.symbol, {}, None
        mkt = "KR" if a.market == "KR" else "US"
        표 = await 받기(a.symbol, mkt)
        이은날 = None
        #: 꼬리(.KS·.KQ)를 떼고 찾는다 — 화면의 'KODEX 200' 은 069500.KS 로 와서, 표의 069500 과 안 맞아
        #  '확장' 을 켜도 조용히 안 이어졌다
        지수 = 지수잇기.get(re.sub(r"\.(KS|KQ)$", "", a.symbol.upper())) if 확장 else None
        if 지수 and 표:
            """지수를 받는 데 실패해도 원래 시세는 그대로 쓴다.
            '확장' 은 더 보여 주려는 것이지 없으면 못 쓰는 것이 아니다."""
            표, 이은날 = 앞에잇기(표, await 받기(지수, mkt))
        return a.symbol, 표, 이은날

    """하나 받을 때마다 알려 준다.

    gather 가 다 끝난 뒤에 한 번 알리면 진행바가 그 사이 내내 멈춰
    있다 — 자산 여덟이면 제일 오래 걸리는 구간이 통째로 죽은 시간이
    된다. 끝난 순서대로 세어 올린다(시작한 순서가 아니다)."""
    센것 = [0]

    async def 하나세며(a):
        결과 = await 하나(a)
        센것[0] += 1
        if 알림:
            알림(센것[0], len(자산들), getattr(a, "name", None) or getattr(a, "symbol", ""))
        return 결과

    나온것 = await asyncio.gather(*[하나세며(a) for a in 자산들])
    return ({심볼: 표 for 심볼, 표, _ in 나온것 if 표},
            {심볼: 날 for 심볼, _, 날 in 나온것 if 날})


async def _환율표(시작: str, 끝: str, 기간: str) -> dict:
    """일별 원/달러. {날짜: 환율}.

    통화를 맞추는 것이 이 기능에서 제일 놓치기 쉬운 자리다. 원화로 보는
    사람에게 미국 주식은 '주가 × 환율' 이고, 환율을 빼면 2022년처럼
    환율이 20% 오른 해의 결과가 통째로 틀린다. 한국 투자자에게 이건
    작은 항이 아니다.
    """
    from datetime import date as _date
    loop = asyncio.get_running_loop()
    try:
        봉들 = await loop.run_in_executor(
            None, yf_service.get_ohlcv, "USDKRW=X", 기간, "1d", "US")
    except Exception as e:
        log.info("환율 시계열 실패: %s", type(e).__name__)
        return {}
    표 = {}
    for r in 봉들 or []:
        d, 값 = r.get("date"), r.get("close")
        if d and 값 and 시작 <= d <= 끝:
            try:
                표[_date.fromisoformat(d)] = float(값)
            except (ValueError, TypeError):
                continue
    return 표


def _통화맞추기(가격표: dict, 자산들: list, 표시통화: str, 환율: dict) -> tuple[dict, list]:
    """자산의 원래 통화를 표시 통화로 바꾼다.

    국내 종목은 원, 해외는 달러로 온다. 한 포트폴리오 안에서 둘을 그냥
    더하면 '71,000 + 225' 같은 뜻 없는 수가 된다 — 조용히 틀리고
    화면에는 아무 표시도 안 난다.

    환율을 못 받았으면 **바꾸지 않고 그 자산을 뺀다.** 억지로 1:1 로
    더하느니 빼고 그 사실을 알리는 쪽이 낫다.

    그 '뺀다' 는 아래 한 군데에서만 일어난다 — 날마다 환율을 찾다가
    하나도 못 찾으면 새표가 비고, 빈 표는 뺀 것으로 친다. 환율 표가
    통째로 비었을 때를 위에서 따로 걸러도 결과는 똑같아서(그렇게
    짰다가 뮤테이션이 살아남는 것으로 확인했다) 두지 않는다.
    길이 하나면 한 군데만 맞으면 된다.
    """
    from app.services.backtest.portfolio_backtest import 현금류

    바뀐것, 뺀것 = {}, []
    for a in 자산들:
        표 = 가격표.get(a.symbol)
        if not 표 or a.symbol in 현금류:
            continue
        원래통화 = "KRW" if a.market == "KR" else "USD"
        if 원래통화 == 표시통화:
            바뀐것[a.symbol] = 표
            continue
        새표 = {}
        for d, 값 in 표.items():
            fx = 환율.get(d)
            if fx is None or fx <= 0:
                continue                      # 환율이 없는 날은 통째로 뺀다
            새표[d] = 값 * fx if 표시통화 == "KRW" else 값 / fx
        if 새표:
            바뀐것[a.symbol] = 새표
        else:
            뺀것.append(a.symbol)
    return 바뀐것, 뺀것


async def _배당표(자산들: list, 시작: str, 끝: str, 표시통화: str, 환율: dict,
                  알림=None) -> dict:
    """{심볼: {날짜: 주당 배당금}} — 표시 통화로 바꾼 값.

    배당도 통화를 맞춰야 한다. 안 맞추면 달러 배당이 원화 포트폴리오에
    1/1400 크기로 들어가 사실상 없는 것이 된다.
    """
    from datetime import date as _date
    from app.services.portfolio import dividend_service as DV
    from app.services.backtest.portfolio_backtest import 현금류

    loop = asyncio.get_running_loop()
    sem = asyncio.Semaphore(4)
    환율날들 = sorted(환율)

    def 그날환율(날) -> Optional[float]:
        """배당락일의 환율 — 그날 값이 없으면(환율 시세가 빈 날) 앞 이레 안의 가장 가까운 값.
        예전엔 그날 값이 없으면 그 배당을 통째로 버렸다."""
        if fx := 환율.get(날):
            return fx
        칸 = bisect.bisect_right(환율날들, 날) - 1
        if 칸 >= 0 and (날 - 환율날들[칸]).days <= 7:
            return 환율[환율날들[칸]] or None
        return None

    async def 하나(a):
        if a.symbol in 현금류:
            return a.symbol, {}
        async with sem:
            try:
                받은것 = await loop.run_in_executor(None, DV.한종목, a.symbol, a.market, True)
            except Exception:
                return a.symbol, {}
        원래통화 = "KRW" if a.market == "KR" else "USD"
        표 = {}
        #: 전부(history)를 쓴다 — recent 는 최근 120건뿐이라 긴 기간의 앞쪽 배당이 빠진다. 전부가 없는
        #  지난 캐시 값이면 recent 로 대신한다
        받은것 = 받은것 or {}
        for x in 받은것.get("history") or 받은것.get("recent") or []:
            d, 금액 = x.get("date"), x.get("amount")
            if not d or not 금액 or not (시작 <= d <= 끝):
                continue
            try:
                날 = _date.fromisoformat(d)
            except ValueError:
                continue
            값 = float(금액)
            if 원래통화 != 표시통화:
                fx = 그날환율(날)
                if not fx:
                    continue
                값 = 값 * fx if 표시통화 == "KRW" else 값 / fx
            표[날] = 값
        return a.symbol, 표

    센것 = [0]

    async def 하나세며(a):
        결과 = await 하나(a)
        센것[0] += 1
        if 알림:
            알림(센것[0], len(자산들), getattr(a, "name", None) or getattr(a, "symbol", ""))
        return 결과

    나온것 = await asyncio.gather(*[하나세며(a) for a in 자산들])
    return {심볼: 표 for 심볼, 표 in 나온것 if 표}


def 같은종목_합치기(자산들: list) -> list:
    """같은 종목이 두 번 오면 비중을 더해 한 줄로(처음 것의 시장·이름을 쓴다).

    엔진도 합치지만(정규화) 여기서 먼저 합쳐야 시세·배당을 두 번 받지 않고, 응답의 assets 가
    엔진이 실제로 굴린 줄과 하나씩 맞는다."""
    칸: dict[str, 자산칸] = {}
    for a in 자산들:
        if a.symbol in 칸:
            칸[a.symbol] = 칸[a.symbol].model_copy(update={"weight": 칸[a.symbol].weight + a.weight})
        else:
            칸[a.symbol] = a
    return list(칸.values())


@router.post("/portfolio")
@limiter.limit("10/minute")
async def run_portfolio_backtest(request: Request, req: 자산배분요청):
    """자산배분 백테스트 실행."""
    from app.services.backtest import portfolio_backtest as PB

    req.assets = 같은종목_합치기(req.assets)
    시작dt = datetime.strptime(req.start_date, "%Y-%m-%d")
    끝dt = datetime.strptime(req.end_date, "%Y-%m-%d")
    if 끝dt <= 시작dt:
        raise HTTPException(status_code=400, detail="종료일은 시작일보다 이후여야 합니다")
    if (끝dt - 시작dt).days < 60:
        raise HTTPException(status_code=400, detail="기간이 너무 짧습니다 (최소 2개월)")

    기간 = _기간이름(req.start_date, req.end_date)
    열쇠 = req.progress_key

    고른벤치 = 벤치마크표.get(req.benchmark) or 벤치마크표["none"]

    def _통화(시장: str) -> str:
        return "KRW" if 시장 == "KR" else "USD"

    """서로 기다릴 이유가 없는 것은 **처음부터 같이** 받는다.

    예전에는 내 자산 시세 → 환율 → 배당 → 계산 → 벤치마크 시세 → 벤치마크
    배당 을 차례로 했다. 환율과 벤치마크 시세는 요청만 보면 무엇을 받을지
    정해지는데도 앞의 일이 끝나길 기다렸다 — 왕복이 그만큼 줄줄이 붙었다.
    벤치마크 시세는 요청한 기간으로 받아 두고, 내 포트폴리오가 실제로 잰
    구간으로 나중에 자른다(아래 '내 포트폴리오가 실제로 잰 구간' 참고)."""
    바꿔야하나 = any(_통화(a.market) != req.currency for a in req.assets) or \
        any(_통화(x["market"]) != req.currency for x in 고른벤치["assets"])
    환율일 = asyncio.ensure_future(_환율표(req.start_date, req.end_date, 기간)) if 바꿔야하나 else None
    벤치칸들 = [자산칸(**x) for x in 고른벤치["assets"]]
    벤치시세일 = (asyncio.ensure_future(_시세모으기(
        벤치칸들, 기간, req.start_date, req.end_date, req.extended)) if 벤치칸들 else None)
    미리받는것 = [환율일, 벤치시세일]
    try:
        return await _자산배분_본문(req, PB, 기간, 열쇠, 고른벤치, _통화, 바꿔야하나,
                                    환율일, 벤치칸들, 벤치시세일, 미리받는것)
    finally:
        # 앞에서 터져 끝났으면(시세를 하나도 못 받음 등) 미리 받던 것은 버린다
        for 일 in 미리받는것:
            if 일 is not None and not 일.done():
                일.cancel()


async def _자산배분_본문(req, PB, 기간, 열쇠, 고른벤치, _통화, 바꿔야하나,
                       환율일, 벤치칸들, 벤치시세일, 미리받는것):
    _진행쓰기(열쇠, "시세", 0, max(len(req.assets), 1), "시세를 받는 중")
    가격표, 이은것 = await _시세모으기(
        req.assets, 기간, req.start_date, req.end_date, req.extended,
        알림=lambda 된, 전, 이름: _진행쓰기(열쇠, "시세", 된, 전, f"{이름} 시세"))

    섞였나 = len({_통화(a.market) for a in req.assets}) > 1
    """환율은 **벤치마크 몫까지** 생각해서 받아야 한다.

    예전에는 내 자산만 봤다. 그러면 원화로 한국 종목만 담은 사람이
    S&P500 과 견주려 할 때 — 제일 흔한 조합이다 — 환율을 아예 안
    받는다. 벤치마크는 달러라 바꿀 환율이 없어 통째로 빠지고,
    화면에는 **아무 말도 없이** 비교 줄만 사라진다. 고른 것이 왜
    안 나오는지 알 길이 없다(실측: KRW+005930+S&P500 → benchmark None).
    """
    if 바꿔야하나:
        _진행쓰기(열쇠, "환율", 0, 1, "환율을 받는 중")
    환율 = await 환율일 if 환율일 is not None else {}
    _진행쓰기(열쇠, "환율", 1, 1, "환율 정리")
    가격표, 뺀것 = _통화맞추기(가격표, req.assets, req.currency, 환율)

    쓸자산 = [a for a in req.assets
              if a.symbol in 가격표 or a.symbol in PB.현금류]
    못받음 = [a.symbol for a in req.assets
              if a.symbol not in 가격표 and a.symbol not in PB.현금류]
    if not [a for a in 쓸자산 if a.symbol not in PB.현금류]:
        raise HTTPException(
            status_code=400,
            detail="시세를 받을 수 있는 자산이 없습니다. 종목 코드를 확인해 주세요")

    배당 = None
    벤치배당일 = None
    if req.total_return and 벤치칸들:
        # 벤치마크 배당도 내 배당과 같이 받는다(요청한 기간 — 나중에 자른다)
        벤치배당일 = asyncio.ensure_future(_배당표(
            벤치칸들, req.start_date, req.end_date, req.currency, 환율))
        미리받는것.append(벤치배당일)
    if req.total_return:
        _진행쓰기(열쇠, "배당", 0, max(len(쓸자산), 1), "배당 기록을 받는 중")
        배당 = await _배당표(
            쓸자산, req.start_date, req.end_date, req.currency, 환율,
            알림=lambda 된, 전, 이름: _진행쓰기(열쇠, "배당", 된, 전, f"{이름} 배당"))
    _진행쓰기(열쇠, "배당", 1, 1, "배당 정리")

    #: 화면은 퍼센트(0.1)로 주고 엔진은 비율(0.001)로 받는다.
    #  이 자리를 안 나누면 수수료가 100배가 된다 — 결과가 통째로 무너지는데
    #  오류는 안 나므로 '왜 이렇게 손해지' 만 남는다.
    비용률 = (req.cost_rate or 0) / 100

    def 돌리자(표: dict, 자산들: list[dict], 그배당: Optional[dict]) -> dict:
        return PB.돌리기(
            가격표=표,
            자산들=자산들,
            초기금액=req.initial_amount,
            적립주기=req.contribution_period,
            적립금액=req.contribution_amount,
            리밸런싱=req.rebalance_period,
            배당=그배당,
            거래비용=비용률,
            리밸런싱날=req.rebalance_day,
            적립날짜=req.rebalance_day,
            현금이자=(req.cash_rate or 0) / 100,
            무위험수익률=(req.risk_free_rate or 0) / 100,
        )

    내자산 = [a.model_dump() for a in 쓸자산]
    if req.equal_weight:
        #: '동일 비중' — 화면에서 적은 비중을 무시하고 똑같이 나눈다.
        #  0 을 넣으면 정규화가 알아서 균등하게 만든다.
        내자산 = [{**a, "weight": 0} for a in 내자산]

    loop = asyncio.get_running_loop()
    _진행쓰기(열쇠, "계산", 0, 1, "굴려 보는 중")
    결과 = await loop.run_in_executor(None, lambda: 돌리자(가격표, 내자산, 배당))
    _진행쓰기(열쇠, "계산", 1, 1, "계산 끝")
    if not 결과:
        raise HTTPException(
            status_code=400,
            detail="겹치는 기간이 너무 짧습니다. 기간을 늘리거나 자산을 줄여 주세요")

    # ── 벤치마크 ──
    #
    # 수익률만 보면 잘한 것인지 알 수 없다. 8년에 연 9%가 좋은 성적인지는
    # 같은 기간 S&P500 이 몇 %였나를 봐야 정해진다. **같은 기간·같은
    # 납입·같은 비용**으로 한 번 더 돌린다 — 조건이 하나라도 다르면
    # 견줄 수 없는 수가 된다.
    벤치 = None
    #: 고른벤치 는 위(환율을 받을지 정하는 자리)에서 이미 뽑아 뒀다.
    if 고른벤치["assets"]:
        _진행쓰기(열쇠, "벤치마크", 0, 1, f"{고른벤치['name']} 와 견주는 중")
        try:
            벤치표, _ = await 벤치시세일
            벤치표 = _구간자르기(벤치표, 결과["start_date"], 결과["end_date"])
            벤치표, _ = _통화맞추기(벤치표, 벤치칸들, req.currency, 환율)
            """**내 포트폴리오가 실제로 잰 구간**으로 자른다.

            요청한 기간이 아니라 결과의 기간이다. 자산 하나가 늦게
            상장해 2004년부터 재게 됐는데 벤치마크만 2003년부터 재면,
            더 긴 기간의 수익률과 견주는 셈이라 둘 다 맞고 비교만
            틀린 수가 된다 — 제일 알아채기 어려운 모양이다.
            (실제로 6040 이 277점, 내 것이 263점으로 나왔다.)"""
            쓸벤치 = [x for x in 고른벤치["assets"] if x["symbol"] in 벤치표]
            if 쓸벤치:
                """**벤치마크도 배당을 받아야 한다.**

                예전에는 여기에 None 을 넣었다. '토탈 리턴' 을 켜면 내
                포트폴리오만 배당을 재투자하고 견주는 상대는 못 받았다.
                SPY 한 종목으로 10년을 재 보니 **16.6% 차이**가 났다
                (배당 있음 2,347만원 · 없음 2,013만원). 이기는 쪽으로
                기울어진 비교라, 어떤 조합을 넣어도 '벤치마크를 이겼다'
                가 나오기 쉬웠다.

                같은 기간·같은 납입·같은 비용으로 재겠다고 바로 위에
                적어 놓고, 배당만 빠져 있었다."""
                벤치배당 = None
                if 벤치배당일 is not None:
                    벤치배당 = _구간자르기(await 벤치배당일, 결과["start_date"], 결과["end_date"])
                벤치결과 = await loop.run_in_executor(
                    None, lambda: 돌리자(벤치표, [dict(x) for x in 쓸벤치], 벤치배당))
                if 벤치결과:
                    """곡선까지 다 담으면 응답이 두 배가 된다. 견주는 데
                    필요한 것은 수치 몇 개와 곡선뿐이라 나머지는 뺀다."""
                    벤치 = {"key": req.benchmark, "name": 고른벤치["name"],
                            #: 지수는 배당이 없다. 감추면 사용자는 같은
                            #  기준으로 견준 줄 안다.
                            "index_only": bool(고른벤치.get("index_only")),
                            **{k: 벤치결과.get(k) for k in
                               #: 벤치마크가 실제로 잰 기간 — 내 조합보다 늦게 시작할 수 있다(6040 의 AGG 는
                               #  2003년부터라 1993년부터 잰 SPY 조합과 견주면 벤치마크만 열 해 짧다). 화면이
                               #  기간이 다르다고 말할 수 있게 싣는다
                               ("start_date", "end_date", "years",
                                "final_value", "total_return", "twr_annual",
                                "irr_annual", "mdd", "volatility", "sharpe",
                                #: 낙폭 곡선까지 준다 — 화면이 내 것과
                                #  나란히 그린다. 'mdd 는 6040 이 더
                                #  작았다' 만으로는 언제 얼마나 오래
                                #  잠겨 있었는지를 알 수 없다.
                                #: 요약표에서 나란히 견주는 것들. 없으면
                                #  '내 조합만 잰 수' 가 되어 비교가 안 된다.
                                "sortino", "best_month", "worst_month",
                                "positive_months", "total_months",
                                "this_month", "ytd",
                                "return_1y", "return_3y", "return_5y",
                                "std_1y", "std_3y", "std_5y",
                                "mdd_date", "crises",
                                #: **해마다도 준다.** 전체 수익률 하나로는
                                #  '언제 이겼나' 를 알 수 없다. 8년 중
                                #  6년을 지고도 한 해에 몰아쳐서 총합만
                                #  이긴 조합과, 해마다 조금씩 이긴 조합은
                                #  전혀 다른 것인데 합계는 비슷하게 나온다.
                                #  2008년·2022년 같은 하락장에서 어땠는지도
                                #  여기서만 보인다.
                                "yearly",
                                #: 아무 때나 사서 N년 — 내 조합의 것과 나란히 그린다
                                "rolling",
                                "contributed", "curve", "drawdown")}}
        except Exception as e:
            #: 벤치마크를 못 받았다고 내 결과까지 버리면 안 된다.
            #  견주는 것은 덤이고, 본래 답은 이미 나와 있다.
            log.info("벤치마크 실패 %s: %s", req.benchmark, type(e).__name__)

    """무엇을 못 했는지 **반드시 적어 보낸다.**

    자산 하나를 조용히 빼고 계산하면 사용자는 세 개를 담은 줄 알고
    두 개짜리 결과를 본다. 그건 틀린 값을 자신 있게 보여 주는 것이고,
    백테스트에서는 그게 가장 나쁜 실패다."""
    결과["currency"] = req.currency
    결과["assets"] = [{"symbol": a.symbol, "market": a.market, "name": a.name,
                       "weight": w["weight"]}
                      for a, w in zip(쓸자산, PB.정규화(내자산))]
    결과["skipped"] = 못받음
    결과["fx_skipped"] = 뺀것
    """**어느 자산 때문에 기간이 짧아졌는지** 말할 수 있게 한다.

    자산마다 상장일이 다르다. 2015년에 생긴 ETF 와 1993년 S&P500 을
    같이 담으면 **모든 자산에 값이 있는 날**만 쓰므로 2015년부터 재진다.
    그 자체는 맞는 처리인데, 화면이 '2015-01-02 ~ 2024-12-31' 만 보여
    주면 사용자는 왜 1993년이 사라졌는지 알 길이 없다. 기간을 늘려도
    또 같은 결과가 나오고, 무엇을 빼야 길어지는지도 모른다.

    자산마다 자료가 언제부터 언제까지 있는지 그대로 적어 보낸다.
    누가 발목을 잡았는지는 화면이 골라 말한다 — 여기서 한 자산만
    집어 보내면, 같은 날 시작하는 자산이 둘일 때 한쪽만 말하게 된다.

    요청한 기간도 같이 보낸다. 안 보내면 화면은 '짧아졌는지' 자체를
    알 수 없다(저장한 실험을 다시 열었을 때는 설정이 화면에 없다)."""
    결과["requested_start"] = req.start_date
    결과["requested_end"] = req.end_date
    결과["asset_range"] = {
        심볼: {"first": min(표).isoformat(), "last": max(표).isoformat()}
        for 심볼, 표 in 가격표.items() if 표
    }
    결과["mixed_currency"] = 섞였나
    결과["costs_included"] = 비용률 > 0
    #: 곡선을 솎는다 — 계산이 다 끝난 **뒤에** 한다. 수익률·낙폭은 모두
    #  날마다 곡선으로 이미 쟀고, 여기서는 보내는 양만 줄인다.
    결과["curve"] = PB.곡선솎기(결과["curve"])
    if 벤치 and 벤치.get("curve"):
        벤치["curve"] = PB.날짜맞추기(벤치["curve"], [x["date"] for x in 결과["curve"]])
    결과["benchmark"] = 벤치
    #: 어느 자산을 언제부터 지수로 이었나. 조용히 이으면 사용자는
    #  1980년치 SPY 자료가 있는 줄 안다 — 실제로는 지수를 본 것이다.
    결과["extended_from"] = {s: 날 for s, 날 in 이은것.items() if s in 가격표}
    #: 다 끝났다고 적어 둔다. 답이 늦게 와도 막대가 92% 에 걸려 있지
    #  않고 99 까지는 차 있다. **100 은 아니다** — 100 은 응답이
    #  실제로 왔을 때만이고, 그 몫은 화면이 맡는다(_진행쓰기 참고).
    _진행쓰기(열쇠, "벤치마크", 1, 1, "다 됐어요")
    return 결과


#: 경로 칸 이름만은 **영문**으로 둔다.
#
#  이 저장소는 이름을 한글로 짓지만, 여기만은 안 된다. Starlette 이
#  경로에서 칸을 찾을 때 쓰는 규칙이 [a-zA-Z_][a-zA-Z0-9_]* 라, {열쇠}
#  는 칸으로 안 잡히고 **글자 그대로**가 된다. 그러면 /progress/abc 가
#  어느 경로에도 안 걸려 404 가 난다 — 라우트 목록에는 멀쩡히 보이는데
#  부르면 없다고 하는, 눈으로는 못 찾는 모양이다(실제로 그렇게 짰다가
#  라우트 맞춰 보기로 확인했다).
#: 단일 종목·유니버스도 같은 열쇠 자리를 쓴다 — 이름에 portfolio 가 붙은 옛 주소는 그대로 둔다(옛 화면이 부른다)
@router.get("/progress/{key}")
@router.get("/portfolio/progress/{key}")
async def 진행보기(key: str):
    """지금 서버가 어디까지 했나.

    **어림이 아니라 실제**다 — 시세를 여덟 개 중 셋 받았으면 셋이라고
    적혀 있다. 화면은 이걸 그대로 그린다.

    아직 시작 전이거나 이미 지워졌으면 빈 값을 준다. 404 를 내면 화면이
    '실패' 로 읽어 에러를 띄우는데, 진행 표시는 덤이라 없다고 해서
    계산이 실패한 것이 아니다.

    로그인을 안 봐도 된다 — 열쇠는 화면이 만든 임의의 수라, 남의 것을
    맞히려면 그 수를 알아내야 하고 알아낸들 나오는 것은 '시세 3/8' 뿐
    이다. 진행 상황에는 무엇을 담았는지도, 결과도 들어 있지 않다."""
    if not key or len(key) > 64:
        return {}
    return cache.get(f"진행:{key}") or {}


@router.post("/experiments", status_code=201)
def save_experiment(req: 실험저장요청, db: Session = Depends(get_db),
                    current_user: User = Depends(require_user)):
    """실험 설정을 저장한다 — 전략 저장소에 놓이는 자산배분 실험.

    비중은 **화면이 준 그대로** 담는다. 예전에는 여기서 PB.정규화 를
    불렀는데, 그것은 합이 1이 되게 나누는 함수다 — 60/20/20 을 넣으면
    0.6/0.2/0.2 가 저장됐다. 화면은 이 수를 퍼센트로 읽으니 저장소에
    '20%' 가 '0.2%' 로 떴고, 실험을 다시 열면 비중 칸에 0.2 가 들어와
    있었다.

    정규화는 **계산할 때** 하는 일이지 보관할 때 하는 일이 아니다.
    돌릴 때 엔진이 어차피 합으로 나누므로 여기서 미리 나눌 이유가
    없고, 미리 나누면 사용자가 적은 수를 잃는다. 자산 수 상한(12)과
    빈 종목 걸러내기는 이미 요청 모델이 막는다.
    """
    from app.models.stock import PortfolioExperiment

    if db.query(func.count(PortfolioExperiment.id)).filter(
            PortfolioExperiment.user_id == current_user.id).scalar() >= 저장최대:
        raise HTTPException(status_code=400,
                            detail=f"실험은 {저장최대}개까지 저장할 수 있어요. 안 쓰는 실험을 지워 주세요")
    exp = PortfolioExperiment(
        user_id=current_user.id,
        name=req.name,
        currency=req.currency,
        initial_amount=req.initial_amount,
        start_date=req.start_date,
        end_date=req.end_date,
        assets=[a.model_dump() for a in req.assets],
        contribution_period=req.contribution_period,
        contribution_amount=req.contribution_amount,
        rebalance_period=req.rebalance_period,
        total_return=req.total_return,
        #: 나머지 설정도 빠짐없이 담는다 — 하나라도 빠지면 불러와
        #  다시 돌렸을 때 저장할 때와 다른 수가 나온다.
        rebalance_day=req.rebalance_day,
        cost_rate=req.cost_rate,
        benchmark=req.benchmark,
        equal_weight=req.equal_weight,
        extended=req.extended,
        cash_rate=req.cash_rate,
        risk_free_rate=req.risk_free_rate,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp


def _비중되살리기(자산들: list[dict]) -> list[dict]:
    """이미 0.6/0.2/0.2 로 저장돼 버린 옛날 실험을 60/20/20 으로 되돌린다.

    저장할 때 합으로 나눠 버리던 시절의 줄들이 사람들 계정에 이미
    들어 있다. 저장 쪽만 고치면 그 줄들은 영영 '0.2%' 로 남고, 열면
    비중 칸에 0.2 가 들어와 손으로 다시 쳐야 한다.

    합을 보고 가른다 — 퍼센트로 적은 조합은 합이 100 근처고, 나눠져
    버린 것은 정확히 1 이다. 합이 1 이하인 조합, 즉 자산을 다 합쳐도
    1% 만 담는 조합은 뜻이 없으므로 이 갈림에 걸릴 진짜 설정은 없다.

    비중을 아예 안 적은 줄(합이 0 — '동일비중' 으로 두고 저장한 경우)은
    어느 쪽으로 가도 0 이라 결과가 같다. 그래서 따로 막지 않는다.
    """
    합 = sum(float(a.get("weight") or 0) for a in 자산들)
    if 합 > 1.5:
        return 자산들
    return [{**a, "weight": round(float(a.get("weight") or 0) * 100, 4)}
            for a in 자산들]


@router.get("/experiments")
def list_experiments(db: Session = Depends(get_db),
                     current_user: Optional[User] = Depends(get_current_user)):
    """내 실험 목록 (비로그인은 빈 배열).

    401 을 내지 않는다 — 이 화면은 로그인 없이도 백테스트를 돌릴 수
    있고, 목록만 비면 된다. 401 을 내면 화면이 '실패' 로 읽는다."""
    from app.models.stock import PortfolioExperiment
    if not current_user:
        return []
    줄들 = (db.query(PortfolioExperiment)
            .filter(PortfolioExperiment.user_id == current_user.id)
            .order_by(PortfolioExperiment.created_at.desc())
            .limit(저장최대).all())
    #: 옛날 줄은 비중이 나눠진 채로 들어 있다. 보낼 때 되돌린다.
    #
    #  ORM 객체의 assets 를 그 자리에서 고치지 않고 **평범한 dict 로
    #  베껴서** 고친다. ORM 객체를 고치면 그 객체는 '바뀐 것' 으로
    #  표시되고, 이 세션에서 누가 commit 하는 순간 읽기만 한 요청이
    #  DB 를 조용히 바꿔 버린다. 그렇게 바뀐 값은 나중에 어디서
    #  바뀐 것인지 아무도 못 찾는다.
    #
    #  칸 이름을 손으로 적지 않고 표에서 가져온다 — 손으로 적으면
    #  나중에 칸이 하나 늘었을 때 그 칸만 조용히 빠진다.
    칸들 = [c.name for c in PortfolioExperiment.__table__.columns]
    return [{**{c: getattr(x, c) for c in 칸들},
             "assets": _비중되살리기(x.assets or [])}
            for x in 줄들]


@router.delete("/experiments/{experiment_id}")
def delete_experiment(experiment_id: int, db: Session = Depends(get_db),
                      current_user: User = Depends(require_user)):
    from app.models.stock import PortfolioExperiment
    exp = (db.query(PortfolioExperiment)
           .filter(PortfolioExperiment.id == experiment_id,
                   PortfolioExperiment.user_id == current_user.id)
           .first())
    if not exp:
        raise HTTPException(status_code=404, detail="실험을 찾을 수 없습니다")
    db.delete(exp)
    db.commit()
    return {"message": "삭제 완료"}
