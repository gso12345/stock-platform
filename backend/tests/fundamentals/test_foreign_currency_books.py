"""미국에 상장한 해외 회사의 돈 — 장부는 제 나라 돈, 시세는 달러(2026-12-23 운영 점검).

TSMC 의 매출이 "$3.81T"(실은 대만 달러), PBR 이 67배(맞는 값 8.5배), 52주 최고가 시세의 일곱 배로 나왔다.
여기서 못 박는 것:
 1  재무제표·지표 추이·컨센서스 — 야후가 숫자마다 적어 준 돈을 보고 지금 환율로 달러로 바꾼다. 성장률은 장부에 적은 그대로다
 2  환율을 못 받으면 틀린 돈으로 적지 않는다(비우거나 못 받은 것으로) — 그 빈칸이 하루 동안 굳지도 않는다
 3  어느 돈인지 모르고 담아 둔 옛 기록은 달러로 장부를 쓰는 회사가 확실할 때만 쓴다
 4  PBR·PSR·기업가치 — 야후가 돈이나 주식을 섞어 나눈 것은 재무상태표의 자본으로 확인해 다시 낸다. 맞는 것과 자본잠식은 그대로
 5  핀허브의 돈 칸 — 제 나라에 상장한 주식(또는 다른 종류의 주식)의 것은 안 쓰고, 지표는 스크리닝과 같은 야후 것이 먼저다
 6  배당수익률은 연 배당금 ÷ 시세 — 0.3% 아래가 100배로 나오지 않는다
"""
import asyncio
import threading
from datetime import datetime, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from helpers import 한몸
from test_yahoo_financials import _가짜야후, _분기들, _시계열답, _초, _한벌, _해들

from app.api.routes.stocks import metrics as M
from app.api.routes.stocks import price as P
from app.core import fetchcache
from app.core.cache import cache
from app.main import app
from app.services.fundamentals import fundamentals_service as FS
from app.services.market import yahoo_financials as Y
from app.services.market.finnhub_service import FinnhubService, _미국시세_것만, finnhub_service
from app.services.screening import service as 스크리닝

table = 한몸("app.services.screening.table")

YS = 한몸("app.services.market.yf_service")

_TWD = {"TWDUSD=X": [(_초("2025-12-01"), 0.02), (_초("2026-09-01"), 0.025), (_초("2026-12-01"), 0.03)]}


@pytest.fixture(autouse=True)
def _비우기():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def _DB없이(monkeypatch):
    담김: list = []
    monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (None, None))
    monkeypatch.setattr(FS, "_db_set", lambda 표, 종목, 시장, 값: 담김.append(값))
    monkeypatch.setattr(스크리닝, "한종목", lambda *a: None)
    return 담김


def _받기(길: str) -> dict:
    r = TestClient(app).get(f"/api/v1/stocks/{길}")
    assert r.status_code == 200, r.text
    return r.json()


# ── 환율과 이름표 ────────────────────────────────────────────────

class Test돈이름표:
    def test_숫자마다_붙은_돈을_기간별로_연간과_분기_따로(self):
        값 = {"annualTotalRevenue": {"2024-12-31": 1, "2025-12-31": 2}, "quarterlyTotalRevenue": {"2025-12-31": 3},
             "annualDilutedEPS": {"2023-12-31": 9}}
        답 = _시계열답(값, 돈={"2024-12-31": "EUR", "2025-12-31": "TWD", "2023-12-31": "USD"})
        표 = Y._읽기(답["timeseries"]["result"])
        assert 표["financials"].돈 == {"2024-12-31": "EUR", "2025-12-31": "TWD"}, "주당 값(EPS)의 돈은 금액의 돈이 아니다"
        assert 표["quarterly_financials"].돈 == {"2025-12-31": "TWD"} == 표["quarterly_balance_sheet"].돈

    def test_돈을_안_적어_준_답(self):
        표 = Y._읽기(_시계열답({"annualTotalRevenue": {"2025-12-31": 2}}, 돈=None)["timeseries"]["result"])["financials"]
        assert 표.돈 == {} and 표.loc["Total Revenue", "2025-12-31"] == 2


class Test환율:
    def test_그달의_환율과_지금_환율(self, monkeypatch):
        물음 = _가짜야후(monkeypatch, 환율=_TWD)
        assert Y.환율("TWD", "USD") == 0.03, "날을 안 주면 지금"
        assert Y.환율("TWD", "USD", "2025-12-31") == 0.02 and Y.환율("TWD", "USD", "2026-11-30") == 0.025
        assert Y.환율("TWD", "USD", "2019-01-31") == 0.02, "받은 것보다 앞이면 가장 오래된 달"
        assert 물음["환율"] == ["TWDUSD=X"], "하루에 한 번만 묻는다"

    def test_같은_돈이거나_모르면_안_묻는다(self, monkeypatch):
        물음 = _가짜야후(monkeypatch, 환율=_TWD)
        assert Y.환율("USD", "USD") == Y.환율(None, "USD") == Y.환율("", "USD") == Y.환율("KRW", "KRW") == 1.0
        assert 물음["환율"] == []

    def test_못_받으면_지난_환율_그다음_스크리닝의_환율(self, monkeypatch):
        _가짜야후(monkeypatch, 환율={})
        assert Y.환율("TWD", "USD") is None
        monkeypatch.setattr(스크리닝, "달러환율", lambda 돈: {"TWD": 0.029}.get(돈))
        assert Y.환율("TWD", "USD") == 0.029 and Y.환율("BRL", "USD") is None
        monkeypatch.setattr(cache, "get_stale", lambda ck: [("2026-11-01", 0.031)] if ck == "야후환율:TWDUSD" else None)
        assert Y.환율("TWD", "USD") == 0.031

    def test_빈_답은_못_받은_것(self, monkeypatch):
        _가짜야후(monkeypatch, 환율={"TWDUSD=X": [(_초("2026-12-01"), 0.0), (_초("2026-11-01"), None)]})
        with pytest.raises(ValueError):
            Y.환율_달마다("TWD", "USD")
        assert Y.환율("TWD", "USD") is None

    def test_지금_환율_하나로_바꾼다(self, monkeypatch):
        _가짜야후(monkeypatch, 환율=_TWD)
        답 = Y.시세돈으로({"annual": [{"period": "2025-12-31", "revenue": 1000, "eps": 10.0, "roe": 18.75, "per": 12.3,
                                       "revenue_growth": 8.3, "type": "실적", "capex": -100, "bps": None},
                                      {"period": "2024-12-31", "revenue": 900}],
                           "quarterly": [{"period": "2026-09-30", "revenue": 300}]},
                          {"2025-12-31": "TWD", "2024-12-31": "TWD", "2026-09-30": "TWD"}, "USD")
        해 = 답["annual"][0]
        assert (해["revenue"], 해["eps"], 해["capex"]) == (30, 0.3, -3), "그해 환율(0.02)이 아니라 지금 환율(0.03)"
        assert (해["roe"], 해["per"], 해["revenue_growth"], 해["type"], 해["bps"]) == (18.75, 12.3, 8.3, "실적", None)
        assert 답["annual"][1]["revenue"] == 27 and 답["quarterly"][0]["revenue"] == 9 and 답["fin_fx"] == "TWD"

    def test_달러_회사는_그대로_환율이_없으면_예외(self, monkeypatch):
        물음 = _가짜야후(monkeypatch, 환율={})
        답 = {"annual": [{"period": "2025-12-31", "revenue": 1000}], "quarterly": []}
        assert Y.시세돈으로(답, {"2025-12-31": "USD"}, "USD") == {
            "annual": [{"period": "2025-12-31", "revenue": 1000}], "quarterly": [], "fin_fx": None} and 물음["환율"] == []
        with pytest.raises(OSError):
            Y.시세돈으로(답, {"2025-12-31": "TWD"}, "USD")


# ── 재무제표·지표 추이 ──────────────────────────────────────────

class Test재무제표와_지표추이:
    @pytest.fixture(autouse=True)
    def _준비(self, _DB없이):
        self.담김 = _DB없이

    def _야후(self, monkeypatch, **k):
        종가 = [(_초(f"{해}-12-01"), 300.0) for 해 in range(2021, 2027)]
        return _가짜야후(monkeypatch, **{"주식수": [(1, 1e6)], "종가": 종가, "돈": "TWD", "환율": _TWD, **k})

    def test_대만_달러_장부를_달러로(self, monkeypatch):
        물음 = self._야후(monkeypatch)
        재무 = _받기("US/ZFA/financials")
        추이 = _받기("US/ZFA/metrics-history")
        assert 재무["fin_fx"] == 추이["fin_fx"] == "TWD"
        가, 나 = 재무["annual"][-1], 추이["annual"][-1]
        assert 가["revenue"] == 나["revenue"] == round(1000 * 1.3 * 1e6 * 0.03), "대만 달러에 '$' 를 붙인다"
        assert 가["operating_cf"] == 나["operating_cf"] == round(180 * 1.3 * 1e6 * 0.03)
        assert 나["eps"] == round(195 * 0.03, 2) and 나["bps"] == round(1040 * 0.03, 2)
        assert 가["roe"] == 나["roe"] == 18.75 and 가["debt_ratio"] == 나["debt_ratio"] == 87.5, "돈이 지워지는 비율은 그대로"
        assert 나["revenue_growth"] == round((1.3 - 1.2) / 1.2 * 100, 2), "환율이 섞이면 회사가 적은 성장률과 달라진다"
        assert 나["per"] == round(300 / (195 * 0.02), 2) and 나["pbr"] == round(300 / (1040 * 0.02), 2), "그때 시세엔 그때 환율"
        assert 나["psr"] == round(300 * 1e6 / (1300e6 * 0.02), 2)
        assert len(물음["환율"]) == 1 and len(물음["재무"]) == 1

    def test_달러_회사는_환율을_안_묻는다(self, monkeypatch):
        물음 = self._야후(monkeypatch, 돈=None)
        재무 = _받기("US/ZFB/financials")
        assert 재무["annual"][-1]["revenue"] == round(1000 * 1.3 * 1e6) and 재무["fin_fx"] is None
        assert _받기("US/ZFB/metrics-history")["fin_fx"] is None and 물음["환율"] == []

    def test_장부_돈을_바꾼_해는_성장률을_비운다(self, monkeypatch):
        """달러로 갈아탄 회사 — 유로 금액과 달러 금액을 견주면 성장이 아니라 환율이다"""
        돈 = {d: ("USD" if d >= "2025" else "TWD") for d in (*_해들, *_분기들)}
        self._야후(monkeypatch, 돈=돈)
        추이 = _받기("US/ZFC/metrics-history")["annual"]
        assert "revenue_growth" not in 추이[-1] and "revenue_growth" in 추이[-2]
        assert 추이[-1]["revenue"] == round(1300e6) and 추이[-2]["revenue"] == round(1200e6 * 0.03)

    def test_환율을_못_받으면_틀린_돈으로_적지_않는다(self, monkeypatch):
        self._야후(monkeypatch, 환율={})
        재무, 추이 = _받기("US/ZFD/financials"), _받기("US/ZFD/metrics-history")
        assert 재무["annual"] == [] == 추이["annual"] and self.담김 == [], "대만 달러를 담았다"
        남은 = cache._store[f"{M.지표추이열쇠('ZFD', 'US')}:miss"][1] - datetime.now(timezone.utc).timestamp()
        assert 0 < 남은 <= 60, "환율을 못 받은 것을 '재무제표가 없는 종목' 으로 세 시간 굳힌다"

    def test_FMP_도_장부의_돈을_본다(self, monkeypatch):
        _가짜야후(monkeypatch, 환율=_TWD)

        class FMP:
            @staticmethod
            def get_financials(s):
                return {"annual": [{"period": "2025-12-31", "revenue": 1000, "돈": "TWD"}],
                        "quarterly": [{"period": "2026-09-30", "revenue": 100, "돈": "USD"}]}
        r = FS._fmp_재무(FMP, "ZFE", "US")
        assert r == {"annual": [{"period": "2025-12-31", "revenue": 30}],
                     "quarterly": [{"period": "2026-09-30", "revenue": 100}], "fin_fx": "TWD"}


class Test옛기록:
    """fin_fx 를 같이 담기 전에 받아 둔 것 — 어느 돈인지 안 적혀 있다"""

    @pytest.fixture(autouse=True)
    def _준비(self, _DB없이, monkeypatch):
        self.줄 = None
        monkeypatch.setattr(스크리닝, "한종목", lambda 시장, 종목: self.줄)

    @pytest.mark.parametrize("줄, 쓴다", [
        ({"fin_currency": "USD"}, True), ({"fin_currency": "TWD"}, False),
        ({"fin_currency": "USD", "fin_fx": "TWD"}, False), ({}, False), (None, False)])
    def test_미국은_달러_회사가_확실할_때만(self, 줄, 쓴다):
        self.줄 = 줄
        기록 = {"annual": [1]}
        assert asyncio.run(FS.쓸_기록(기록, "ZFA", "US")) is (기록 if 쓴다 else None)

    def test_돈이_적혀_있거나_국내_ETF_면_그대로(self):
        for 기록, 시장 in (({"fin_fx": None}, "US"), ({"fin_fx": "TWD"}, "US"), ({"annual": [1]}, "KR"), ({"per": 1}, "ETF")):
            assert asyncio.run(FS.쓸_기록(기록, "ZFA", 시장)) is 기록
        assert asyncio.run(FS.쓸_기록(None, "ZFA", "US")) is None

    def test_옛_지표의_배당수익률은_버린다(self, monkeypatch):
        """0.3% 아래를 100배로 적던 때의 것 — 달러 회사라 기록은 쓰지만 이 칸은 표가 채운다"""
        옛 = {"per": 20.0, "dividend_yield": 29.0}
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (dict(옛), 1.0))
        self.줄 = {"fin_currency": "USD", "dividend_yield": 0.29}
        assert _받기("US/ZFA/fundamentals")["dividend_yield"] == 0.29
        cache.clear()
        self.줄 = {"fin_currency": "USD"}
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: ({**옛, "fin_fx": None, "dividend_yield": 4.0}, 1.0))
        assert _받기("US/ZFA/fundamentals")["dividend_yield"] == 4.0, "지금 판의 기록은 그대로"


# ── 컨센서스 ────────────────────────────────────────────────────

class Test컨센서스:
    @pytest.fixture(autouse=True)
    def _준비(self, _DB없이, monkeypatch):
        self.담김 = _DB없이
        self.물음 = 0

        def 표(돈, **칸들):
            return pd.DataFrame({k: [v] for k, v in 칸들.items()}, index=["0y"]).assign(currency=돈)
        검사 = self

        class 종목:
            def __init__(self, s):
                검사.물음 += 1
            earnings_estimate = 표("USD", avg=15.5, low=14.0, high=17.0, numberOfAnalysts=20)
            revenue_estimate = 표("TWD", avg=5.0e12, low=4.8e12, high=5.2e12)
            eps_trend = 표("USD", **{"current": 15.5, "7daysAgo": 15.4, "30daysAgo": 15.0, "90daysAgo": 14.0})
            growth_estimates = pd.DataFrame({"stockTrend": [0.3], "indexTrend": [0.1]}, index=["0y"])
        monkeypatch.setattr("yfinance.Ticker", 종목)
        fetchcache.잊기(M.컨센서스열쇠("ZFA", "US"))
        M._컨센서스받는중.clear()

    def test_표마다_그_돈으로_본다(self, monkeypatch):
        _가짜야후(monkeypatch, 환율=_TWD)
        해 = (답 := _받기("US/ZFA/forecasts"))["annual"][0]
        assert (해["eps_est"], 해["eps_current"]) == (15.5, 15.5), "달러로 온 EPS 까지 환율을 곱했다"
        assert (해["revenue_est"], 해["revenue_low"], 해["revenue_high"]) == (1.5e11, 1.44e11, 1.56e11)
        assert 해["growth_est"] == 0.3 and 답["fin_fx"] == "TWD"
        assert self.담김[-1]["_판"] == M.컨센서스판

    def test_환율을_못_받은_표만_비우고_다음에_다시_받는다(self, monkeypatch):
        _가짜야후(monkeypatch, 환율={})
        해 = _받기("US/ZFA/forecasts")["annual"][0]
        assert 해["eps_est"] == 15.5 and "revenue_est" not in 해
        assert self.담김[-1]["_판"] < M.컨센서스판
        # 서버가 다시 떴다 — 담긴 지 한 시간 된 기록이라도 빈칸을 그대로 믿지 않고, 있던 값은 잃지 않는다
        기록 = {**self.담김[-1], "annual": [{**해, "op_income_est": 7.0}]}
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (dict(기록), 1.0))
        cache.clear()
        _가짜야후(monkeypatch, 환율=_TWD)
        해 = _받기("US/ZFA/forecasts")["annual"][0]
        assert 해["revenue_est"] == 1.5e11 and 해["op_income_est"] == 7.0
        assert self.담김[-1]["_판"] == M.컨센서스판

    def test_판이_없는_옛_해외_기록(self, monkeypatch):
        """해외는 받는 법이 그대로라 판이 안 적힌 것도 쓴다 — 어느 돈인지 알 때만"""
        _가짜야후(monkeypatch, 환율=_TWD)
        옛 = {"annual": [{"period": "2026", "eps_est": 5.0, "revenue_est": 9.9e12}], "quarterly": []}
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (dict(옛), 1.0))
        monkeypatch.setattr(스크리닝, "한종목", lambda *a: {"fin_currency": "USD"})
        assert _받기("US/ZFA/forecasts")["annual"][0]["revenue_est"] == 9.9e12 and self.물음 == 0
        cache.clear()
        monkeypatch.setattr(스크리닝, "한종목", lambda *a: {"fin_currency": "TWD"})
        assert _받기("US/ZFA/forecasts")["annual"][0]["revenue_est"] == 1.5e11, "대만 달러에 '$' 를 붙인 채 내보냈다"


# ── PBR·PSR·기업가치 ────────────────────────────────────────────

#: 운영에서 받은 것(2026-12-23, 야후 info)
_TSM = {"currency": "USD", "financialCurrency": "TWD", "country": "Taiwan", "currentPrice": 341.76,
        "marketCap": 1772528992256, "sharesOutstanding": 5186472994, "impliedSharesOutstanding": 5186472994,
        "bookValue": 5.2061195, "priceToBook": 65.64583, "priceToSalesTrailing12Months": 0.35846195,
        "totalRevenue": 4944817553408, "ebitda": 3600238510080, "totalDebt": 1069741834240, "totalCash": 4016968302592,
        "enterpriseValue": 11499482382336, "enterpriseToRevenue": 2.326, "enterpriseToEbitda": 3.194,
        "trailingEps": 14.96, "trailingPE": 22.844921, "netIncomeToCommon": 2527571476480, "debtToEquity": 15.188,
        "returnOnEquity": 0.4186, "fiftyTwoWeekHigh": 380.0, "fiftyTwoWeekLow": 190.0}
_HSBC = {"currency": "USD", "financialCurrency": "USD", "country": "United Kingdom", "currentPrice": 78.04,
         "marketCap": 266383638528, "sharesOutstanding": 3413424289, "bookValue": 12.6725, "priceToBook": 6.158217,
         "priceToSalesTrailing12Months": 3.9499352, "totalRevenue": 67440001024, "ebitda": None,
         "totalDebt": 851906002944, "totalCash": 1188199006208, "netIncomeToCommon": 26435000320,
         "debtToEquity": None, "returnOnEquity": 0.14219}
_환율TWD = 0.03024803288280964


def _회사(pbr, 시총=1000.0, 나라="Canada", 장부="USD", **k) -> dict:
    """시총 1,000 · 시세 10(100주). 빚 ÷ 부채비율, 순이익 ÷ ROE 로 낸 자본은 k 로"""
    return {"currency": "USD", "financialCurrency": 장부, "country": 나라, "currentPrice": 10.0, "marketCap": 시총,
            "sharesOutstanding": 100.0, "priceToBook": pbr, "totalRevenue": 500.0, "ebitda": 100.0, "totalDebt": 200.0,
            "totalCash": 50.0, **k}


def _안물음():
    raise AssertionError("맞는 값인데 재무상태표까지 물었다")


class Test바로잡은_비율:
    def test_TSMC(self):
        물음 = []
        r = YS.바로잡은_비율(_TSM, 341.76, _환율TWD, lambda: 물음.append(1) or 6997901424000 * _환율TWD)
        assert 물음 == [1]
        assert (r["pbr"], r["psr"], r["ev_ebitda"]) == (8.37, 11.85, 15.46), "야후는 65.65 · 0.36 · 3.19"
        assert r["bps"] == round(341.76 / (_TSM["marketCap"] / (6997901424000 * _환율TWD)), 2)
        assert r["ev_revenue"] == round(r["enterprise_value"] / (4944817553408 * _환율TWD), 2)

    def test_못_물었으면_어림으로(self):
        """빚 ÷ 부채비율, 순이익 ÷ ROE 둘이 서로 맞으면 — 재무상태표로 낸 8.37배와 가깝다"""
        for 자본찾기 in (None, lambda: None):
            r = YS.바로잡은_비율(_TSM, 341.76, _환율TWD, 자본찾기)
            assert r["pbr"] == 8.32 and r["psr"] == 11.85

    def test_달러로_장부를_쓰는_HSBC(self):
        """1 ADR = 5주 — 달러 장부인데도 어긋난다. 은행은 부채비율이 없어 ROE 로 가린다"""
        r = YS.바로잡은_비율(_HSBC, 78.04, None, lambda: 196682000000.0)
        assert r["pbr"] == 1.35 and r["psr"] == 3.95
        assert r["enterprise_value"] is None and r["ev_ebitda"] is None, "은행의 기업가치는 뜻이 없다"

    def test_장부가_다른_돈이면_PBR_이_맞아도_나머지는_환율로(self):
        i = _회사(2.0, 장부="EUR", debtToEquity=44.0, totalDebt=200.0)       # 자본 454.5유로 → 1000 / (454.5 × 1.1) = 2.0배
        r = YS.바로잡은_비율(i, 10.0, 1.1, _안물음)
        assert r["pbr"] == 2.0 and r["bps"] == 5.0
        assert r["psr"] == round(1000 / 550, 2) and r["enterprise_value"] == 1000 + 220 - 55

    def test_맞는_해외_회사와_미국_회사는_손대지_않는다(self):
        assert YS.바로잡은_비율(_회사(2.0, debtToEquity=40.0), 10.0, None, _안물음) == {}
        assert YS.바로잡은_비율(_회사(2.0, returnOnEquity=0.1, netIncomeToCommon=50.0, debtToEquity=5.0), 10.0, None, _안물음) == {}, \
            "두 어림 가운데 하나만 맞아도 맞는 값이다"
        assert YS.바로잡은_비율(_회사(6.0, 나라="United States", debtToEquity=40.0), 10.0, None, _안물음) == {}, \
            "비지배 지분이 큰 미국 회사(3배 차이)"
        assert YS.바로잡은_비율({**_TSM, "currency": "TWD"}, 1000.0, None, _안물음) == {}, "시세가 달러가 아니다"

    @pytest.mark.parametrize("야후, 어림, 진짜, 이름", [
        (2.165, {"debtToEquity": 10.6, "netIncomeToCommon": 80.0, "returnOnEquity": 0.1}, 505.0, "브룩필드 — 비지배 지분"),
        (9.84, {"debtToEquity": 58.6, "netIncomeToCommon": 30.7, "returnOnEquity": 0.1}, 90.0, "NIO")])
    def test_어림이_틀리고_야후가_맞는_회사(self, 야후, 어림, 진짜, 이름):
        assert YS.바로잡은_비율(_회사(야후, **어림), 10.0, None, lambda: 진짜) == {}, 이름

    def test_확인을_못_했고_어림끼리도_다르면_야후_것을_둔다(self):
        i = _회사(2.165, debtToEquity=10.6, netIncomeToCommon=80.0, returnOnEquity=0.1)      # 0.53배 · 1.25배
        assert YS.바로잡은_비율(i, 10.0, None, lambda: None) == {}
        r = YS.바로잡은_비율({**i, "financialCurrency": "EUR"}, 10.0, 1.0, lambda: None)
        assert r["pbr"] is None and r["bps"] is None and r["psr"] == 2.0, "다른 돈이면 틀린 값보다 빈칸"

    def test_자본잠식은_음수_그대로(self):
        """라스베이거스샌즈 −64배 · 클로락스 −326배 — 어림(빚 ÷ 부채비율)은 양수로 나온다. 퀀트가 이 음수로 자본잠식을 안다"""
        i = _회사(-64.0, 나라="United States", debtToEquity=40.0)
        assert YS.바로잡은_비율(i, 10.0, None, _안물음) == {}
        i = _회사(-12.4, debtToEquity=40.0)
        assert YS.바로잡은_비율(i, 10.0, None, lambda: -149.0)["pbr"] == -6.71
        assert YS.바로잡은_비율(i, 10.0, None, lambda: None) == {}
        assert YS.바로잡은_비율({**i, "financialCurrency": "VND"}, 10.0, 0.5, lambda: None)["pbr"] == -12.4, "부호는 지킨다"

    def test_버크셔_B(self):
        """A 주의 주당 장부가(53만 달러)로 나눠 0.001배"""
        i = _회사(0.0010890303, 나라="United States", debtToEquity=17.127, netIncomeToCommon=62.0, returnOnEquity=0.1057,
                totalDebt=100.0)
        r = YS.바로잡은_비율(i, 10.0, None, lambda: 570.0)
        assert r["pbr"] == 1.75 and r["bps"] == 5.7 and r["ev_ebitda"] == round((1000 + 100 - 50) / 100, 2)

    def test_야후가_자본을_하나도_안_준_회사(self):
        """에릭슨·에코페트롤 — 어림할 수가 없다. 재무상태표의 자본으로, 못 물었으면 빈칸"""
        i = _회사(0.0063, 장부="COP", totalDebt=None, totalCash=None, totalRevenue=None, ebitda=None)
        assert YS.바로잡은_비율(i, 10.0, 0.00025, lambda: 1010.0)["pbr"] == 0.99
        assert YS.바로잡은_비율(i, 10.0, 0.00025, lambda: None)["pbr"] is None
        assert YS.바로잡은_비율({**i, "financialCurrency": "USD"}, 10.0, None, lambda: None) == {}

    def test_환율을_모르면_비운다(self):
        r = YS.바로잡은_비율(_TSM, 341.76, None, lambda: None)
        assert (r["pbr"], r["psr"], r["enterprise_value"]) == (None, None, None), "대만 달러로 나눈 값을 그대로 냈다"


class Test지금자본:
    def test_가장_늦은_날의_보통주_몫(self, monkeypatch):
        값 = {"annualStockholdersEquity": {"2025-12-31": 700.0}, "annualCommonStockEquity": {"2025-12-31": 650.0},
             "quarterlyStockholdersEquity": {"2026-06-30": 720.0, "2026-09-30": 800.0},
             "quarterlyCommonStockEquity": {"2026-06-30": 710.0}}
        물음 = _가짜야후(monkeypatch, 재무=값, 돈="TWD")
        assert Y.지금자본("ZFA") == (800.0, "TWD"), "늦은 날이 먼저"
        assert len(물음["재무"][0]["type"].split(",")) == 4, "자본만 묻는다"
        값["quarterlyCommonStockEquity"]["2026-09-30"] = 780.0
        assert Y.지금자본("ZFA") == (780.0, "TWD"), "같은 날이면 보통주 몫"

    def test_탭이_받아_둔_표가_있으면_안_묻는다(self, monkeypatch):
        물음 = _가짜야후(monkeypatch, 재무=_한벌())
        Y.여섯표("ZFA")
        assert Y.지금자본("ZFA") == (800 * 1.2 * 25e4, "USD") and len(물음["재무"]) == 1

    def test_자본이_없는_종목(self, monkeypatch):
        monkeypatch.setattr(Y, "_받기", lambda *a: _시계열답({}, 안온것=["annualStockholdersEquity"]))
        assert Y.지금자본("SPY") is None

    def test_달러로_바꿔_준다_못_받으면_None(self, monkeypatch):
        svc = YS.yf_service
        monkeypatch.setattr(svc, "_환율", lambda 돈, 바꿀: {"TWD": 0.03}.get(돈))
        for 받은, 나온 in (((800.0, "TWD"), 24.0), ((800.0, "USD"), 800.0), ((800.0, "XXX"), None), (None, None)):
            monkeypatch.setattr(Y, "지금자본", lambda s: 받은)
            assert svc._자본찾기("ZFA")() == 나온

        def 터짐(s):
            raise OSError("막힘")
        monkeypatch.setattr(Y, "지금자본", 터짐)
        assert svc._자본찾기("ZFA")() is None


# ── 야후 한 벌에서 나오는 곳 — 종목 지표와 스크리닝 줄 ─────────────

class Test야후지표:
    @pytest.fixture(autouse=True)
    def _준비(self, monkeypatch):
        self.info = dict(_TSM)
        검사 = self

        class 종목:
            def __init__(self, s):
                self.s = s

            @property
            def info(self):
                return 검사.info

            def history(self, **k):
                assert self.s == "TWDUSD=X", self.s
                return pd.DataFrame({"Close": [0.03, _환율TWD]})
        monkeypatch.setattr("yfinance.Ticker", 종목)
        _가짜야후(monkeypatch, 재무={"quarterlyStockholdersEquity": {"2026-09-30": 6997901424000.0}}, 돈="TWD")

    def test_종목_지표(self):
        r = YS.yf_service.get_fundamentals("ZFA", "US")
        assert (r["pbr"], r["psr"], r["ev_ebitda"], r["fin_fx"]) == (8.37, 11.85, 15.46, "TWD")
        assert (r["eps"], r["per"], r["market_cap"], r["week52_high"]) == (14.96, 22.844921, 1772528992256, 380.0), \
            "달러로 맞게 오는 칸은 그대로"

    def test_달러_회사도_어느_돈인지_적는다(self):
        self.info = _회사(2.0, 나라="United States", debtToEquity=40.0, dividendRate=0.029)
        r = YS.yf_service.get_fundamentals("ZFA", "US")
        assert "fin_fx" in r and r["fin_fx"] is None and r["pbr"] == 2.0

    def test_스크리닝_줄(self):
        r = YS.스크리닝줄("ZFA", "US", _TSM, pd.DataFrame(), 환율=_환율TWD, 자본찾기=lambda: 6997901424000 * _환율TWD)
        assert (r["pbr"], r["ps_ratio"], r["ev_ebitda"], r["fin_currency"]) == (8.37, 11.85, 15.46, "TWD")
        r = YS.스크리닝줄("ZFA", "US", _회사(2.0, 나라="United States", priceToSalesTrailing12Months=2.1,
                                           enterpriseToEbitda=11.5, debtToEquity=40.0), pd.DataFrame())
        assert (r["pbr"], r["ps_ratio"], r["ev_ebitda"]) == (2.0, 2.1, 11.5)

    def test_환율을_못_받으면_지난_환율로(self, monkeypatch):
        svc = YS.yf_service

        class 막힘:
            def __init__(self, s):
                raise OSError("막힘")
        monkeypatch.setattr("yfinance.Ticker", 막힘)
        assert svc._환율("TWD", "USD") is None
        monkeypatch.setattr(스크리닝, "달러환율", lambda 돈: 0.029)
        assert svc._환율("TWD", "USD") == 0.029 and cache.get("fx:TWDUSD") is None, "빌린 환율을 하루 동안 담았다"
        monkeypatch.setattr(cache, "get_stale", lambda ck: 0.031 if ck == "fx:TWDUSD" else None)
        assert svc._환율("TWD", "USD") == 0.031


class Test배당수익률:
    @pytest.mark.parametrize("info, 시세, 나온", [
        ({"dividendRate": 0.84, "dividendYield": 0.29}, 288.19, 0.29),      # 구글 — 예전엔 29%
        ({"dividendRate": 1.08, "dividendYield": 0.32}, 341.96, 0.32),      # 애플 — 예전엔 32% 라 버렸다
        ({"dividendRate": 2.04, "dividendYield": 2.28}, 89.5, 2.28),
        ({"trailingAnnualDividendRate": 3.6}, 100.0, 3.6),
        ({"trailingAnnualDividendRate": 0.0}, 100.0, 0.0),                   # 배당을 안 준다 — '모름' 이 아니다
        ({"yield": 0.0118, "dividendYield": 1.18}, 600.0, 1.18),             # ETF 는 비율로 온다
        ({"yield": 0.0298, "trailingAnnualDividendRate": 0.0}, 34.475, 2.98),        # SCHD — 연 배당금 칸은 0 이다
        ({"yield": 0.010299999, "trailingAnnualDividendRate": 5.662}, 730.3, 1.03),  # SPY — 그 칸으로는 0.78%
        ({"yield": 0.0047, "trailingAnnualDividendRate": 1.77}, 672.48, 0.47),       # QQQ — 예전엔 47% 라 버렸다
        ({"yield": 1.52, "trailingAnnualDividendRate": 0.0}, 9.0, 152.0),            # 1 이 넘는 비율도 비율이다(옵션 배당 ETF)
        ({}, 100.0, None), ({"dividendRate": 1.0}, None, None)])
    def test_연_배당금을_시세로_나눈다(self, info, 시세, 나온):
        assert YS._배당수익률(info, 시세) == 나온

    def test_ETF_는_시세가_바뀌어도_맞는다(self):
        """가격만 새로 받을 때 연 배당금으로 다시 나눈다 — 그 칸이 0 이면 받아 둔 2.98% 가 5분 만에 0% 가 됐다"""
        날들 = pd.date_range("2026-01-02", periods=40, freq="B")
        시세 = pd.DataFrame({"Close": [34.475] * 40, "Volume": [1000] * 40}, index=날들)
        줄 = YS.스크리닝줄("SCHD", "ETF", {"longName": "SCHD", "yield": 0.0298, "trailingAnnualDividendRate": 0.0}, 시세)
        assert (줄["dividend_yield"], 줄["dividend_rate"]) == (2.98, pytest.approx(1.0274, abs=0.001))
        YS._시세_덮기(줄, {"price": 34.475 * 2})
        assert 줄["dividend_yield"] == 1.49


# ── 핀허브 ─────────────────────────────────────────────────────

_핀허브TSM = {"price": 341.76, "market_cap": 57_000_000_000_000, "eps": 98.25, "enterprise_value": 5.5e13, "per": 22.9,
             "pbr": 8.9, "week52_high": 2590.0, "week52_low": 1200.0, "currency": "USD", "dividend_yield": 1.99}


class Test핀허브:
    def test_해외_회사의_돈_칸은_비운다(self):
        for 나라, 돈 in (("TW", "TWD"), ("GB", "USD"), ("GB", "GBP"), ("US", "TWD")):
            r = _미국시세_것만(dict(_핀허브TSM), 나라, 돈)
            assert [r[k] for k in ("market_cap", "eps", "enterprise_value", "week52_high", "week52_low")] == [None] * 5, 나라
            assert (r["price"], r["per"], r["pbr"]) == (341.76, 22.9, 8.9), "돈이 지워지는 배수는 쓴다"

    def test_미국_회사는_그대로(self):
        d = {"price": 341.96, "market_cap": 4.97e12, "eps": 8.97, "per": 37.6, "week52_high": 350.0, "week52_low": 190.0}
        for 나라, 돈 in (("US", "USD"), (None, None), ("", "USD")):
            assert _미국시세_것만(d, 나라, 돈) is d
        for 뺀것 in ({"week52_high": None, "week52_low": None}, {"eps": None}, {"per": None}, {"eps": -3.0}, {"price": None},
                    {"price": 351.0}):                                  # 새 고점을 막 지난 날에도
            assert _미국시세_것만({**d, **뺀것}, "US", "USD") == {**d, **뺀것}

    def test_다른_종류_주식의_값은_비운다(self):
        """버크셔 B 에 A 주의 EPS 와 52주가 왔다"""
        r = _미국시세_것만({"price": 586.54, "per": 15.94, "eps": 53755.2, "week52_high": 894950.0, "week52_low": 698000.0,
                         "market_cap": 1.23e12}, "US", "USD")
        assert (r["eps"], r["week52_high"], r["week52_low"], r["market_cap"]) == (None, None, None, 1.23e12)

    def test_지금_값이_지난_회계연도보다_먼저(self, monkeypatch):
        s = FinnhubService()
        지표 = {"pb": 12.7, "pbQuarterly": 13.0, "pbAnnual": 28.8, "psTTM": 9.4, "psAnnual": 15.7, "netProfitMarginTTM": 55.0,
              "netProfitMarginAnnual": 50.0, "currentRatioQuarterly": 4.0, "currentRatioAnnual": 3.0,
              "totalDebt/totalEquityQuarterly": 0.7277, "totalDebt/totalEquityAnnual": 0.9,
              "currentDividendYieldTTM": 0.03, "dividendYieldIndicatedAnnual": 0.5}
        monkeypatch.setattr(P.settings, "FINNHUB_API_KEY", "시험키")
        monkeypatch.setattr(FinnhubService, "_get", lambda self, *a, **k: {"metric": 지표})
        r = s.get_metrics("ZFA")
        assert (r["pbr"], r["psr"], r["net_margin"], r["current_ratio"], r["dividend_yield"]) == (12.7, 9.4, 55.0, 4.0, 0.03)
        assert "debt_ratio" not in r, "핀허브의 것은 '빌린 돈 ÷ 자본' 이라 스크리닝의 부채비율과 뜻이 다르다"
        for k in ("pb", "pbQuarterly", "psTTM", "netProfitMarginTTM", "totalDebt/totalEquityQuarterly"):
            del 지표[k]
        cache.clear()
        r = s.get_metrics("ZFA")
        assert (r["pbr"], r["psr"], r["net_margin"]) == (28.8, 15.7, 50.0), "없으면 지난 회계연도라도"

    def test_상세는_회사의_나라를_본다(self, monkeypatch):
        monkeypatch.setattr(finnhub_service, "get_quote", lambda s: {"price": 341.76, "currency": "USD"})
        monkeypatch.setattr(finnhub_service, "get_metrics", lambda s: {"per": 22.9, "eps": 98.25, "week52_high": 2590.0})
        monkeypatch.setattr(finnhub_service, "get_profile", lambda s: {"name": "TSMC", "market_cap": 57_000_000, "currency": "TWD",
                                                                       "country": "TW"})
        r = finnhub_service.get_stock_detail("ZFA")
        assert (r["market_cap"], r["eps"], r["week52_high"], r["currency"], r["per"]) == (None, None, None, "USD", 22.9)


class Test상세:
    """/detail — 핀허브의 시세에 어느 지표를 붙이나"""

    @pytest.fixture(autouse=True)
    def _준비(self, monkeypatch):
        self.줄, self.받으러감 = None, []
        self.핀 = {"price": 341.76, "market_cap": None, "eps": None, "week52_high": None, "week52_low": None, "pbr": 9.9,
                  "per": 23.0, "dividend_yield": 1.99, "roe": 30.0, "sector": "Semiconductors",
                  "currency": "USD"}
        monkeypatch.setattr(P.settings, "FINNHUB_API_KEY", "시험키")
        monkeypatch.setattr(finnhub_service, "get_stock_detail", lambda s: dict(self.핀))
        monkeypatch.setattr(스크리닝, "한종목", lambda 시장, 종목: self.줄 if 시장 == "US" else None)
        monkeypatch.setattr(스크리닝, "해외시총_주식수", lambda: {})
        monkeypatch.setattr(YS.yf_service, "get_stock_price", lambda *a: {})

        async def 정식(symbol, market, **k):
            self.받으러감.append(symbol)
            return {}
        monkeypatch.setattr(FS, "get_fundamentals", 정식)

    def _상세(self):
        async def 부르기():
            r = await P._상세("US", "ZFA")
            await asyncio.sleep(0)                      # 뒤로 미룬 일이 시작될 틈
            return P.표로_채운_상세("US", "ZFA", r)
        return asyncio.run(부르기())

    def test_야후_지표가_먼저_시세에서_나오는_칸은_핀허브가_먼저(self):
        self.핀.update(week52_high=345.0, market_cap=1.8e12)
        cache.set(FS.지표열쇠("ZFA", "US"), {"pbr": 8.37, "per": 22.84, "eps": 14.96, "dividend_yield": 1.13,
                                           "roe": None, "week52_high": 340.0, "week52_low": 190.0, "market_cap": 1.77e12,
                                           "sector": "기술"}, 60)
        r = self._상세()
        assert (r["pbr"], r["per"], r["eps"], r["dividend_yield"]) == (8.37, 22.84, 14.96, 1.13)
        assert r["roe"] == 30.0, "야후가 비운 칸은 핀허브의 것"
        assert (r["week52_high"], r["market_cap"], r["week52_low"]) == (345.0, 1.8e12, 190.0), "하루 묵은 값으로 덮었다"
        assert r["currency"] == "USD" and self.받으러감 == []

    def test_지표를_아직_못_받았으면_표의_지금_배수로(self):
        """막 뜬 서버 — 핀허브의 PBR·배당은 지난 시세로 나눈 것이라 스크리닝 표의 것을, 돈 칸도 표의 것을"""
        self.줄 = {"price": 340.0, "market_cap": 1.76e12, "pbr": 8.4, "dividend_yield": 1.14, "eps": 14.96,
                  "high_52w": 380.0, "low_52w": 190.0, "per": 22.7, "roe": 41.0}
        r = self._상세()
        assert (r["pbr"], r["dividend_yield"], r["eps"], r["week52_high"], r["week52_low"]) == (8.44, 1.13, 14.96, 380.0, 190.0), \
            "표를 지은 때(340)의 배수를 지금 시세(341.76)로"
        assert (r["per"], r["roe"]) == (23.0, 30.0), "최근 12개월로 낸 핀허브의 것이 표(지난 회계연도일 수 있다)보다 새것이다"
        assert r["market_cap"] == round(1.76e12 / 340.0 * 341.76)
        assert self.받으러감 == ["ZFA"], "뒤에서 야후 지표를 받지 않는다"

    def test_표가_최근_1년_실적이면_PER_도_표의_것(self):
        """인터랙티브브로커스 — 핀허브는 회사 전체의 시가총액을 상장사 몫의 순이익으로 나눠 118배, 스크리닝은 31배였다"""
        self.핀.update(per=118.7, eps=2.2, psr=57.0)
        self.줄 = {"price": 340.0, "pbr": 5.96, "per": 31.5, "eps": 2.6, "ps_ratio": 12.1, table.최근칸: 1.0}
        r = self._상세()
        assert (r["pbr"], r["per"], r["eps"], r["psr"]) == (5.99, 31.66, 2.6, 12.16)
        assert table.최근칸 not in r

    def test_적자면_PER_은_없다(self):
        """사이타임 — 핀허브가 EPS −0.44 와 PER 590 을 같이 줬다"""
        self.핀.update(per=590.0, eps=-0.44)
        r = self._상세()
        assert r["eps"] == -0.44 and r["per"] is None

    def test_묵은_지표뿐이면_그것을_쓰고_뒤에서_새로(self, monkeypatch):
        묵은 = {"pbr": 8.0, "eps": 14.0}
        원래 = cache.get_stale
        monkeypatch.setattr(cache, "get_stale", lambda ck: 묵은 if ck == FS.지표열쇠("ZFA", "US") else 원래(ck))
        r = self._상세()
        assert (r["pbr"], r["eps"]) == (8.0, 14.0) and self.받으러감 == ["ZFA"]

    def test_표를_못_읽어도_상세는_나간다(self, monkeypatch):
        def 터짐(*a):
            raise RuntimeError("표")
        monkeypatch.setattr(스크리닝, "한종목", 터짐)
        assert self._상세()["pbr"] == 9.9


# ── 스크리닝 표 — 고치기 전에 담아 둔 줄 ─────────────────────────

class Test담아둔_야후줄:
    def _표(self, 외국, **칸):
        줄 = {"symbol": "ZFA", "name": "ZFA", "price": 100.0, "market_cap": 1000.0, "currency": "USD", "fin_currency": "USD",
             "pbr": 66.0, "ps_ratio": 0.36, **칸}
        sec = pd.DataFrame({"revenue": [100.0], "equity": [125.0], "earnings": [40.0], "foreign": [외국]}, index=["ZFA"])
        return table.만들기("US", [], [줄], {"us_sec": sec}).한줄("ZFA")

    def test_해외_회사는_SEC_의_자본과_매출로(self):
        r = self._표(1.0)
        assert (r["pbr"], r["ps_ratio"]) == (8.0, 10.0)

    def test_가까우면_야후_것을_둔다(self):
        r = self._표(1.0, pbr=6.0, ps_ratio=9.0)
        assert (r["pbr"], r["ps_ratio"]) == (6.0, 9.0), "SEC 는 지난 회계연도라 야후가 새것이다"

    def test_미국_회사와_자본잠식은_손대지_않는다(self):
        r = self._표(0.0)
        assert (r["pbr"], r["ps_ratio"]) == (66.0, 0.36)
        assert self._표(1.0, pbr=-12.4)["pbr"] == -12.4, "지난 회계연도의 자본이 양수라고 자본잠식을 지웠다"


def test_한꺼번에_물어도_환율은_한_번(monkeypatch):
    물음 = _가짜야후(monkeypatch, 환율=_TWD, 늦게=0.05)
    답: list = []
    줄 = [threading.Thread(target=lambda: 답.append(Y.환율("TWD", "USD"))) for _ in range(6)]
    [t.start() for t in 줄]
    [t.join() for t in 줄]
    assert 답 == [0.03] * 6 and 물음["환율"] == ["TWDUSD=X"]
