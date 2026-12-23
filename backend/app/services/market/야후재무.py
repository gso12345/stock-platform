"""야후의 재무제표·주식 수·월별 종가를 가볍게 받는다 — 쓰는 항목만, pandas 없이.

종목 상세의 '재무제표'(fundamentals_service._yf_financials)와 '지표 추이'(metrics-history)는 같은 여섯 표(손익·재무상태·
현금흐름 × 연간·분기)를 저마다 yfinance 로 받았다. yfinance 는 표마다 있는 항목을 다(모두 375가지) 받아 pandas 표로 짜는데,
그 일만 종목 하나에 CPU 0.11초·622KB 다(실측). CPU 가 0.1개인 서버에서는 1초가 넘고, 두 탭이 같이 열리면 두 번이다.

우리가 읽는 것은 33가지다. 그것만 요청 하나로 받아(74KB) 표 흉내만 내는 가벼운 것(재무표)으로 낸다 — 0.5ms. 같은 주소에
같은 것을 물으므로 값도 같다. 받은 것은 잠깐 담아 두 탭이 나눠 쓴다.

쿠키·열쇠(crumb)·연결·시한은 yfinance 의 세션을 그대로 빌린다(YfData().get)."""
from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone

from app.core.cache import cache
from app.core.겹침 import 한번만_스레드
from app.core.느린모듈 import yf
from app.services.market import yf_service  # noqa: F401 — 야후 세션에 시한을 걸고 쿠키 저장소를 여는 일이 여기 걸려 있다

_기둥 = "https://query2.finance.yahoo.com"

#: 표 이름(yfinance 의 이름 그대로) → 읽는 줄 이름. 야후의 항목 이름은 여기서 빈칸을 뺀 것이다('Total Revenue' → TotalRevenue).
#: 줄을 새로 읽으려면 여기에도 적어야 온다(tests/test_야후재무.py 가 읽는 줄이 다 있는지 본다)
_손익 = ("Total Revenue", "Operating Revenue", "Cost Of Revenue", "Reconciled Cost Of Revenue", "Gross Profit",
        "Operating Income", "Total Operating Income As Reported", "Net Income", "Net Income Common Stockholders",
        "Net Income From Continuing Operation Net Minority Interest", "EBIT", "EBITDA", "Normalized EBITDA",
        "Diluted EPS", "Basic EPS", "Interest Expense", "Interest Expense Non Operating")
_재무상태 = ("Stockholders Equity", "Common Stock Equity", "Total Debt", "Total Assets", "Cash And Cash Equivalents",
          "Cash Cash Equivalents And Short Term Investments", "Current Assets", "Current Liabilities", "Inventory")
_현금흐름 = ("Operating Cash Flow", "Investing Cash Flow", "Financing Cash Flow", "Capital Expenditure",
          "Depreciation And Amortization", "Depreciation Amortization Depletion", "Free Cash Flow")
표들 = {
    "financials": ("annual", _손익), "balance_sheet": ("annual", _재무상태), "cashflow": ("annual", _현금흐름),
    "quarterly_financials": ("quarterly", _손익), "quarterly_balance_sheet": ("quarterly", _재무상태),
    "quarterly_cashflow": ("quarterly", _현금흐름),
}

#: 받은 것을 담아 두는 시간(초). 두 탭이 나눠 쓰게만 — 오래 담는 것은 부른 쪽(메모리·DB)이 한다
_보관초 = 600


class 재무표:
    """줄(항목 이름) × 칸(기간 끝 'YYYY-MM-DD') — 우리가 쓰는 만큼만 pandas 표를 흉내 낸다.

    columns · index(이름이 있나) · empty · loc/at[줄, 칸]. 값이 없는 자리는 KeyError — 읽는 쪽이 다 '없음' 으로 받는다."""
    __slots__ = ("_줄", "columns")

    def __init__(self, 줄들: "dict[str, dict[str, float]]"):
        self._줄 = {k: v for k, v in 줄들.items() if v}
        self.columns = sorted({칸 for v in self._줄.values() for 칸 in v}, reverse=True)

    @property
    def empty(self) -> bool:
        return not self.columns

    @property
    def index(self):
        return self._줄

    @property
    def loc(self):
        return self

    at = loc

    def __getitem__(self, 자리):
        줄, 칸 = 자리
        return self._줄[줄][칸]


def _받기(주소: str, 값들: dict) -> dict:
    """야후에 묻고 JSON 을 준다. 200 이 아니거나 못 읽으면 예외."""
    r = yf.data.YfData().get(url=주소, params=값들)
    if r.status_code != 200:
        raise OSError(f"야후 HTTP {r.status_code}")
    return r.json()


def _시계열(야후기호: str, **값들) -> list:
    """재무 시계열 답의 목록. 비었으면 예외 — 야후는 재무제표가 없는 종목에도 항목마다 이름표(meta)는 준다."""
    끝 = (int(time.time()) // 86400 + 1) * 86400
    답 = _받기(f"{_기둥}/ws/fundamentals-timeseries/v1/finance/timeseries/{야후기호}",
              {"symbol": 야후기호, "period2": 끝, **값들})
    if not (줄들 := (답.get("timeseries") or {}).get("result")):
        raise ValueError("야후 재무 시계열이 비었다")
    return 줄들


def _읽기(줄들: list) -> "dict[str, 재무표]":
    """시계열 목록 → 표 여섯. 항목마다 {"annualTotalRevenue": [{"asOfDate", "reportedValue": {"raw"}} | null …]}"""
    값: dict[str, dict[str, float]] = {}
    for x in 줄들:
        for 항목, 줄 in x.items():
            if 항목 in ("meta", "timestamp") or not isinstance(줄, list):
                continue
            for v in 줄:
                try:
                    날, 수 = str(v["asOfDate"])[:10], float(v["reportedValue"]["raw"])
                except (TypeError, KeyError, ValueError):
                    continue                        # 빈 자리(null)
                if math.isfinite(수):
                    값.setdefault(항목, {})[날] = 수
    return {표: 재무표({이름: 값.get(앞 + 이름.replace(" ", ""), {}) for 이름 in 이름들})
            for 표, (앞, 이름들) in 표들.items()}


def 여섯표(야후기호: str) -> "dict[str, 재무표]":
    """재무제표 여섯 장(표들의 이름). 재무제표가 없는 종목(ETF 따위)은 빈 표들, 못 받으면 예외.

    같은 종목을 여럿이 한꺼번에 물으면 한 번만 받는다."""
    ck = f"야후재무:{야후기호}"
    if (담긴 := cache.get(ck)) is not None:
        return 담긴

    def 받아담기():
        항목 = ",".join(앞 + 이름.replace(" ", "") for 앞, 이름들 in 표들.values() for 이름 in 이름들)
        # 2016-12-31 부터(yfinance 와 같다) — 언제부터라 적든 야후는 연간 넷·분기 다섯쯤만 준다
        받은 = _읽기(_시계열(야후기호, type=항목, period1=1483142400))
        cache.set(ck, 받은, _보관초)
        return 받은

    return 한번만_스레드(ck, 받아담기)


def 주식수(야후기호: str) -> "float | None":
    """가장 최근의 주식 수 — yfinance fast_info.shares 와 같은 자리(지난 18개월의 마지막 값). 없으면 None."""
    for x in _시계열(야후기호, period1=(int(time.time()) // 86400 - 548) * 86400):
        짝 = [(t, v) for t, v in zip(x.get("timestamp") or [], x.get("shares_out") or []) if v]
        if 짝:
            return float(max(짝)[1])
    return None


def 월별종가(야후기호: str, 몇해: int = 6) -> "list[tuple[str, float]]":
    """[(그달 첫날 'YYYY-MM-DD', 종가)] 오래된 달부터. 배당·분할을 반영한 값 — yfinance history(interval="1mo") 의 Close 와 같다."""
    지금 = int(time.time())
    답 = _받기(f"{_기둥}/v8/finance/chart/{야후기호}",
              {"period1": 지금 - int(몇해 * 365.25 * 86400), "period2": 지금, "interval": "1mo",
               "events": "div,splits,capitalGains", "includePrePost": "false"})
    r = (((답.get("chart") or {}).get("result")) or [None])[0] or {}
    지표 = r.get("indicators") or {}
    고친 = ((지표.get("adjclose") or [{}])[0] or {}).get("adjclose")
    그냥 = ((지표.get("quote") or [{}])[0] or {}).get("close")
    때들, 값들 = r.get("timestamp") or [], 고친 or 그냥 or []
    # 달의 첫날 0시(그 시장의 시각)로 온다 — 반나절을 더하면 어느 나라든 UTC 로 그날이 된다
    return [((datetime.fromtimestamp(t, timezone.utc) + timedelta(hours=12)).strftime("%Y-%m-%d"), float(v))
            for t, v in zip(때들, 값들) if v is not None]
