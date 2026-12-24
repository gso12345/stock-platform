"""백테스트가 받는 값과 한도 — 날짜·종목 코드·조건 묶음·자산 칸·벤치마크 표."""
from datetime import datetime
from typing import Annotated, Optional

from pydantic import AfterValidator, BaseModel, Field, ValidationInfo, field_validator

from app.services.backtest.portfolio_backtest import 최대자산 as PB_최대자산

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
