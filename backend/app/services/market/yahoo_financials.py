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
from collections import Counter
from datetime import datetime, timedelta, timezone

from app.core.cache import cache
from app.core.lazy_modules import yf
from app.core.single_flight import 한번만_스레드

# yf_service 를 들여오면 야후 세션에 시한이 걸리고 쿠키 저장소가 먼저 열린다(yf_service/session.py)
from app.services.market.yf_service.income import 되살린_총매출

_기둥 = "https://query2.finance.yahoo.com"

#: 표 이름(yfinance 의 이름 그대로) → 읽는 줄 이름. 야후의 항목 이름은 여기서 빈칸을 뺀 것이다('Total Revenue' → TotalRevenue).
#: 줄을 새로 읽으려면 여기에도 적어야 온다(tests/fundamentals/test_yahoo_financials.py 가 읽는 줄이 다 있는지 본다)
_손익 = ("Total Revenue", "Operating Revenue", "Cost Of Revenue", "Reconciled Cost Of Revenue", "Gross Profit",
        "Operating Income", "Total Operating Income As Reported", "Net Income", "Net Income Common Stockholders",
        "Net Income From Continuing Operation Net Minority Interest", "EBIT", "EBITDA", "Normalized EBITDA",
        "Diluted EPS", "Basic EPS", "Interest Expense", "Interest Expense Non Operating",
        "Total Expenses")                            # 총매출을 되살릴 때 쓴다(_모으기)
_재무상태 = ("Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest", "Total Debt",
          "Total Liabilities Net Minority Interest", "Total Assets", "Cash And Cash Equivalents",
          "Cash Cash Equivalents And Short Term Investments", "Current Assets", "Current Liabilities", "Inventory")
_현금흐름 = ("Operating Cash Flow", "Investing Cash Flow", "Financing Cash Flow", "Capital Expenditure",
          "Depreciation And Amortization", "Depreciation Amortization Depletion", "Free Cash Flow")
표들 = {
    "financials": ("annual", _손익), "balance_sheet": ("annual", _재무상태), "cashflow": ("annual", _현금흐름),
    "quarterly_financials": ("quarterly", _손익), "quarterly_balance_sheet": ("quarterly", _재무상태),
    "quarterly_cashflow": ("quarterly", _현금흐름),
}

#: 2016-12-31 부터(yfinance 와 같다) — 언제부터라 적든 야후는 연간 넷·분기 다섯쯤만 준다
_언제부터 = 1483142400
#: 회사의 크기를 보는 연간 줄 — 해마다 적힌 돈이 맞는지 견줄 때(앞의 것이 있으면 그것으로)
_크기줄 = ("annualTotalRevenue", "annualOperatingRevenue", "annualTotalAssets", "annualStockholdersEquity")
#: 받은 것을 담아 두는 시간(초). 두 탭이 나눠 쓰게만 — 오래 담는 것은 부른 쪽(메모리·DB)이 한다
_보관초 = 600


class 재무표:
    """줄(항목 이름) × 칸(기간 끝 'YYYY-MM-DD') — 우리가 쓰는 만큼만 pandas 표를 흉내 낸다.

    columns · index(이름이 있나) · empty · loc/at[줄, 칸]. 값이 없는 자리는 KeyError — 읽는 쪽이 다 '없음' 으로 받는다.
    돈 — 그 기간의 금액이 어느 나라 돈인가 {'2025-12-31': 'TWD'}(야후가 숫자마다 적어 준다)."""
    __slots__ = ("_줄", "columns", "돈")

    def __init__(self, 줄들: "dict[str, dict[str, float]]", 돈: "dict[str, str] | None" = None):
        self._줄 = {k: v for k, v in 줄들.items() if v}
        self.columns = sorted({칸 for v in self._줄.values() for 칸 in v}, reverse=True)
        self.돈 = dict(돈 or {})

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


def _값들(줄들: list):
    """시계열 목록의 값 하나하나 → (항목, 날, 수, 돈). 항목마다 {"annualTotalRevenue": [{"asOfDate", "currencyCode",
    "reportedValue": {"raw"}} | null …]}"""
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
                    돈 = v.get("currencyCode")
                    yield 항목, 날, 수, 돈 if isinstance(돈, str) and 돈 else None


def _돈이름_고치기(값: dict) -> None:
    """연간 값에서 돈 이름표만 틀린 해를 그 자리에서 바로잡는다. 야후는 YPF·에넬 칠레의 2022년 달러 장부를 '페소' 라 적는다 — 적힌
    대로 바꾸면 매출 184억 달러가 1,132만 달러가 되어 3년 성장률이 1,073% 였다. 장부 돈을 정말 바꾼 회사도 있으니, 적힌 돈으로는
    가까운 해와 서른 배 넘게 어긋나고 그 해의 돈으로 보면 다섯 배 안일 때만"""
    줄 = next((값[k] for k in _크기줄 if len(값.get(k) or ()) > 1), {})
    돈들 = Counter(돈 for _, 돈 in 줄.values() if 돈)
    if len(돈들) < 2:
        return
    기준돈 = 돈들.most_common(1)[0][0]
    기준들 = {날: 수 for 날, (수, 돈) in 줄.items() if 돈 == 기준돈}
    for 날, (수, 돈) in list(줄.items()):
        if not 돈 or 돈 == 기준돈:
            continue
        기준 = 기준들[min(기준들, key=lambda d: abs(int(d[:4]) - int(날[:4])))]
        배, 기준배 = 환율(돈, "USD"), 환율(기준돈, "USD")
        if not (배 and 기준배 and 수 > 0 and 기준 > 0):
            continue
        if not 1 / 30 < 수 * 배 / (기준 * 기준배) < 30 and 1 / 5 < 수 / 기준 < 5:
            for 항목, 칸들 in 값.items():
                if 항목.startswith("annual") and 칸들.get(날, (0, None))[1] == 돈:
                    칸들[날] = (칸들[날][0], 기준돈)


def _모으기(줄들: list) -> "dict[str, dict[str, tuple[float, str | None]]]":
    """시계열 목록 → {항목: {날: (수, 돈)}}. 야후가 뺀 총매출('…TotalRevenue')은 되살려 넣는다(되살린_총매출).

    연간·분기·최근 1년을 따로 본다 — 어긋난 기간이 하나라도 있으면 그 줄을 통째로 되살린 것으로 바꾸고(총비용이 없는 기간은
    빈칸 — 뜻이 다른 매출을 한 줄에 섞지 않게), 없으면 야후의 'OperatingRevenue' 를 그대로 둔다. 연간은 맞는데 분기만 틀린
    회사가 있다 — 스냅은 분기에 광고 매출만 적고, 4분기는 연간 총매출에서 그 셋을 뺀 값이라 거꾸로 크다."""
    값: dict = {}
    for 항목, 날, 수, 돈 in _값들(줄들):
        값.setdefault(항목, {})[날] = (수, 돈)
    _돈이름_고치기(값)
    if any(항목.endswith("TotalRevenue") for 항목 in 값):
        return 값                                    # 야후가 다시 주기 시작했으면 그것을

    for 앞 in ("annual", "quarterly", "trailing"):
        셋 = [값.get(앞 + 이름) or {} for 이름 in ("OperatingRevenue", "OperatingIncome", "TotalExpenses")]
        되살린, 어긋남 = 되살린_총매출(*({날: v for 날, (v, _) in 줄.items()} for 줄 in 셋))
        if 어긋남:
            값[f"{앞}TotalRevenue"] = {날: (v, 셋[0][날][1]) for 날, v in 되살린.items()}
            del 값[f"{앞}OperatingRevenue"]
    return 값


def _읽기(줄들: list) -> "dict[str, 재무표]":
    """시계열 목록 → 표 여섯"""
    값 = _모으기(줄들)
    돈: dict[str, dict[str, str]] = {"annual": {}, "quarterly": {}}
    for 항목, 칸들 in 값.items():
        if not 항목.endswith("EPS"):                  # 기간의 돈은 금액 줄로 안다 — 주당 값은 다른 돈으로 올 수도 있다
            돈["annual" if 항목.startswith("annual") else "quarterly"].update(
                {날: 그돈 for 날, (_, 그돈) in 칸들.items() if 그돈})
    return {표: 재무표({이름: {날: v for 날, (v, _) in 값.get(앞 + 이름.replace(" ", ""), {}).items()} for 이름 in 이름들},
                  돈[앞]) for 표, (앞, 이름들) in 표들.items()}


def 여섯표(야후기호: str) -> "dict[str, 재무표]":
    """재무제표 여섯 장(표들의 이름). 재무제표가 없는 종목(ETF 따위)은 빈 표들, 못 받으면 예외.

    같은 종목을 여럿이 한꺼번에 물으면 한 번만 받는다."""
    ck = f"야후재무:{야후기호}"
    if (담긴 := cache.get(ck)) is not None:
        return 담긴

    def 받아담기():
        항목 = ",".join(앞 + 이름.replace(" ", "") for 앞, 이름들 in 표들.values() for 이름 in 이름들)
        받은 = _읽기(_시계열(야후기호, type=항목, period1=_언제부터))
        cache.set(ck, 받은, _보관초)
        return 받은

    return 한번만_스레드(ck, 받아담기)


def 골라받기(야후기호: str, 항목들: "tuple[str, ...]") -> "dict[str, dict[str, tuple[float, str | None]]]":
    """고른 항목('annualNetIncome'·'trailingNetIncome'(최근 1년)·'quarterlyTotalAssets' …)만 요청 하나로 → {항목: {기간 끝:
    (값, 돈)}}. 총매출을 되살리려면 영업수익·영업이익·총비용을 같이 고른다(_모으기). 재무제표가 없는 종목(펀드·우선주)은 빈 것,
    못 받으면 예외."""
    return _모으기(_시계열(야후기호, type=",".join(항목들), period1=_언제부터))


def 부채비율(표: "재무표", 날: str, market: str = "") -> "float | None":
    """부채총계 ÷ 자본총계(%) — 국내에서 말하는 그 부채비율. 스크리닝 표·퀀트와 같은 셈이다(국내는 남의 몫까지 든 자본총계, 해외는 주주
    몫). 부채총계를 안 적는 회사는 자산총계 − 자본총계. 자본이 0 이하면(자본잠식) 없다.

    예전엔 재무제표 탭만 '빌린 돈 ÷ 자본' 이라 삼성전자가 재무제표에서 2.8%, 스크리닝에서 28.9% 였다"""
    def 값(*이름들: str) -> "float | None":
        for 이름 in 이름들:
            try:
                if v := float(표.loc[이름, 날]):
                    return v
            except (KeyError, TypeError, ValueError):
                continue
        return None
    주주몫, 자본총계 = 값("Common Stock Equity", "Stockholders Equity"), 값("Total Equity Gross Minority Interest")
    자본 = (자본총계 or 주주몫) if market == "KR" else 주주몫
    부채, 자산, 전체 = 값("Total Liabilities Net Minority Interest"), 값("Total Assets"), 자본총계 or 주주몫
    if 부채 is None and 자산 is not None and 전체 is not None:
        부채 = 자산 - 전체
    return round(부채 / 자본 * 100, 2) if 부채 is not None and 자본 is not None and 자본 > 0 else None


def 주식수(야후기호: str) -> "float | None":
    """가장 최근의 주식 수 — yfinance fast_info.shares 와 같은 자리(지난 18개월의 마지막 값). 없으면 None."""
    for x in _시계열(야후기호, period1=(int(time.time()) // 86400 - 548) * 86400):
        짝 = [(t, v) for t, v in zip(x.get("timestamp") or [], x.get("shares_out") or []) if v]
        if 짝:
            return float(max(짝)[1])
    return None


def 지금자본(야후기호: str) -> "tuple[float, str] | None":
    """가장 최근 재무상태표(분기·연간 가운데 늦은 것)의 자본(보통주 몫)과 그 돈 — (6.99e12, 'TWD'). 재무제표가 없으면 None,
    못 받으면 예외. 재무제표 탭이 받아 둔 표가 있으면 묻지 않고 거기서 읽는다."""
    줄이름 = ("Common Stock Equity", "Stockholders Equity")
    표들_ = cache.get(f"야후재무:{야후기호}")
    if 표들_ is None:
        항목 = ",".join(앞 + 이름.replace(" ", "") for 앞 in ("annual", "quarterly") for 이름 in 줄이름)
        표들_ = _읽기(_시계열(야후기호, type=항목, period1=(int(time.time()) // 86400 - 800) * 86400))
    후보 = []
    for 표 in (표들_["balance_sheet"], 표들_["quarterly_balance_sheet"]):
        for 차례, 이름 in enumerate(줄이름):
            for 날, 값 in (표.index.get(이름) or {}).items():
                if 돈 := 표.돈.get(날):
                    후보.append((날, -차례, 값, 돈))      # 늦은 날, 같은 날이면 보통주 몫
    return max(후보)[2:] if 후보 else None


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


# ── 장부의 돈 → 시세의 돈 ─────────────────────────────────────
# 미국에 상장한 해외 회사는 제 나라 돈으로 장부를 쓴다. 야후는 그 숫자를 그대로 주고, 화면은 거기에 '$' 를 붙였다 — 운영에서
# TSMC 의 매출이 3.81조 '달러'(실은 대만 달러 — 1,150억 달러쯤), 소니가 12.5조 '달러'(엔)였다. 어느 나라 돈인지는 야후가
# 숫자마다 적어 준다(currencyCode).

#: 재무제표·지표 추이 줄에서 돈으로 적는 칸
금액칸 = frozenset({"revenue", "op_income", "net_income", "gross_profit", "ebit", "ebitda", "operating_cf", "investing_cf",
                "financing_cf", "free_cf", "capex", "da", "total_debt", "total_equity", "equity", "total_assets",
                "total_liabilities", "cash", "net_debt"})
#: 주당 값도 돈이다 — 소수 둘째 자리까지
주당칸 = frozenset({"eps", "bps"})


def 시세돈(market: str) -> str:
    """그 시장의 주가를 적는 돈"""
    return "KRW" if market == "KR" else "USD"


def 환율_달마다(돈: str, 바꿀: str) -> "list[tuple[str, float]]":
    """돈 1 = 바꿀 얼마 → [(그달 첫날, 그달 마지막 값)] 여섯 해. 맨 끝이 지금 환율이다. 못 받으면 예외.
    하루 담아 둔다 — 같은 돈을 쓰는 회사가 여럿이다."""
    ck = f"야후환율:{돈}{바꿀}"
    if (담긴 := cache.get(ck)) is not None:
        return 담긴

    def 받아담기():
        받은 = [(날, v) for 날, v in 월별종가(f"{돈}{바꿀}=X") if math.isfinite(v) and v > 0]
        if not 받은:
            raise ValueError(f"환율이 비었다: {돈}{바꿀}")
        cache.set(ck, 받은, 86400)
        return 받은

    return 한번만_스레드(ck, 받아담기)


def 환율(돈: "str | None", 바꿀: str, 날: "str | None" = None) -> "float | None":
    """돈 1 = 바꿀 얼마. 날('YYYY-MM-DD')을 주면 그 달의, 안 주면 지금 환율. 어느 돈인지 모르거나 같은 돈이면 1.
    못 받으면 스크리닝이 들고 있는 환율(달러만), 그것도 없으면 None."""
    if not 돈 or 돈 == 바꿀:
        return 1.0
    try:
        달들 = 환율_달마다(돈, 바꿀)
    except Exception:
        달들 = cache.get_stale(f"야후환율:{돈}{바꿀}") or []
    if not 달들:
        if 바꿀 != "USD":
            return None
        from app.services.screening.service import 달러환율
        return 달러환율(돈)
    if 날 is None:
        return 달들[-1][1]
    return next((v for 첫날, v in reversed(달들) if 첫날 <= 날), 달들[0][1])


def 시세돈으로(답: dict, 돈들: "dict[str, str]", 바꿀: str) -> dict:
    """재무제표·지표 추이({"annual": [줄], "quarterly": [줄]})의 금액을 시세의 돈으로 — 줄을 그 자리에서 고친다.

    돈들 — {기간: 그 기간의 장부 돈}. 해마다 그해 환율이 아니라 **지금 환율** 하나로 바꾼다. 그래야 표에서 읽는 성장률이 회사가
    장부에 적은 성장률과 같다(스크리닝의 4년 흐름과 같은 셈 — table._흐름_달러로). 환율을 못 받으면 예외 — 틀린 돈으로 적느니
    못 받은 것으로 친다.
    바꿨으면 답["fin_fx"] 에 원래 돈을, 안 바꿨으면 None 을 적는다. 이 칸이 없는 기록은 어느 돈인지 모르고 담은 옛 것이다."""
    바꾼돈 = None
    for 줄 in (*(답.get("annual") or ()), *(답.get("quarterly") or ())):
        돈 = 돈들.get(줄.get("period"))
        배 = 환율(돈, 바꿀)
        if 배 is None:
            raise OSError(f"환율을 못 받았다: {돈}→{바꿀}")
        if 배 == 1.0:
            continue
        바꾼돈 = 돈
        for 칸, v in 줄.items():
            if not isinstance(v, (int, float)):
                continue
            if 칸 in 금액칸:
                줄[칸] = round(v * 배)
            elif 칸 in 주당칸:
                줄[칸] = round(v * 배, 2)
    답["fin_fx"] = 바꾼돈
    return 답
