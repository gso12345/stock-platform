"""야후 손익계산서 줄 이름이 바뀌어 매출이 전 종목 비던 것 — 사용자: "손익계산서에 매출이 안나옴"

2026-12 야후(yfinance 1.7.0)는 'Total Revenue'·'Diluted EPS'·'Basic EPS'·'EBITDA' 줄을 안 주고 'Operating Revenue'·
'Normalized EBITDA' 를 준다. 국내 종목은 'Gross Profit' 도 없고 'Cost Of Revenue' 만 있다(확인: AAPL·NVDA·JPM·
삼성전자·SK하이닉스·NAVER·KB금융). 재무제표(_yf_financials)와 지표 이력(metrics-history)이 'Total Revenue' 만 찾아
운영 응답의 매출이 모든 종목·모든 기간 null 이었다.

또 하나 — 담아 둔 재무제표·지표 이력(재무제표 7일·지표 이력 30일)이 그 빈 매출을 그대로 들고 있다. 판(_판)을 달아
판이 다른 것은 신선해도 다시 받는다.
"""
import asyncio

import pandas as pd
import pytest

from app.core.cache import cache
from app.services.fundamentals import fundamentals_service as FS
from app.services.market.yf_service import 야후값, 야후손익

_해들 = [pd.Timestamp("2025-12-31"), pd.Timestamp("2024-12-31")]


def _요즘_야후_국내():
    """삼성전자 모양 — Operating Revenue·Cost Of Revenue·Normalized EBITDA, Gross Profit·EPS·Total Revenue 없음"""
    return pd.DataFrame({
        "Operating Revenue": [333.6e12, 300.9e12],
        "Cost Of Revenue": [202.2e12, 186.6e12],
        "Operating Income": [43.6e12, 32.7e12],
        "Net Income": [44.3e12, 33.6e12],
        "Normalized EBITDA": [96.7e12, 81.2e12],
    }, index=_해들).T


def _요즘_야후_미국():
    """애플 모양 — Gross Profit 은 있고 Total Revenue·EPS 는 없다. 순이익은 'Net Income' 이 없는 해도 있다"""
    return pd.DataFrame({
        "Operating Revenue": [478.8e9, 416.2e9],
        "Gross Profit": [233.6e9, 195.2e9],
        "Total Operating Income As Reported": [158.1e9, 133.1e9],
        "EBIT": [158.1e9, 133.1e9],
        "Net Income Common Stockholders": [132.2e9, 112.0e9],
        "Interest Expense Non Operating": [float("nan"), 3.9e9],
    }, index=_해들).T


def _옛_야후():
    return pd.DataFrame({
        "Total Revenue": [100.0, 90.0], "Operating Revenue": [99.0, 89.0],
        "Gross Profit": [40.0, 35.0], "Operating Income": [20.0, 18.0], "Net Income": [15.0, 12.0],
        "Diluted EPS": [1.5, 1.2], "EBITDA": [30.0, 27.0],
    }, index=_해들).T


class Test줄이름:
    def test_매출은_Operating_Revenue_로도(self):
        손익 = 야후손익(_요즘_야후_국내(), _해들[0])
        assert 손익["매출"] == 333.6e12
        assert 손익["영업이익"] == 43.6e12 and 손익["순이익"] == 44.3e12

    def test_매출총이익이_없으면_매출_빼기_매출원가(self):
        손익 = 야후손익(_요즘_야후_국내(), _해들[0])
        assert 손익["매출총이익"] == pytest.approx(333.6e12 - 202.2e12)

    def test_EBITDA_는_Normalized_로도(self):
        assert 야후손익(_요즘_야후_국내(), _해들[1])["EBITDA"] == 81.2e12

    def test_영업이익·순이익·이자비용의_다른_이름(self):
        손익 = 야후손익(_요즘_야후_미국(), _해들[0])
        assert 손익["영업이익"] == 158.1e9, "Operating Income 이 없으면 Total Operating Income As Reported"
        assert 손익["순이익"] == 132.2e9, "Net Income 이 없으면 Net Income Common Stockholders"
        assert 손익["매출총이익"] == 233.6e9, "있는 Gross Profit 은 그대로(빼서 만들지 않는다)"
        assert 손익["이자비용"] is None, "그해가 비었으면(NaN) 없음"
        assert 야후손익(_요즘_야후_미국(), _해들[1])["이자비용"] == 3.9e9

    def test_옛_이름이_있으면_그것이_먼저(self):
        손익 = 야후손익(_옛_야후(), _해들[0])
        assert (손익["매출"], 손익["EPS"], 손익["EBITDA"]) == (100.0, 1.5, 30.0)

    def test_앞_이름의_그해가_비었으면_뒤_이름으로(self):
        표 = pd.DataFrame({"Total Revenue": [float("nan"), 90.0], "Operating Revenue": [99.0, 89.0]}, index=_해들).T
        assert 야후값(표, ("Total Revenue", "Operating Revenue"), _해들[0]) == 99.0
        assert 야후값(표, ("Total Revenue", "Operating Revenue"), _해들[1]) == 90.0

    def test_없으면_None(self):
        assert 야후값(None, ("Total Revenue",), _해들[0]) is None
        assert 야후값(pd.DataFrame(), ("Total Revenue",), _해들[0]) is None
        assert 야후값(_요즘_야후_국내(), ("Diluted EPS", "Basic EPS"), _해들[0]) is None


class _가짜종목:
    def __init__(self, *a, **k):
        self.financials = _요즘_야후_국내()
        self.quarterly_financials = _요즘_야후_국내()
        self.cashflow = pd.DataFrame()
        self.quarterly_cashflow = pd.DataFrame()
        self.balance_sheet = pd.DataFrame()
        self.quarterly_balance_sheet = pd.DataFrame()


def test_재무제표에_매출이_실린다(monkeypatch):
    """운영 응답의 매출이 모든 종목 null 이던 자리 — 요즘 야후 모양으로 받아도 매출·이익률이 있다"""
    import yfinance as yf
    monkeypatch.setattr(yf, "Ticker", _가짜종목)
    r = asyncio.run(FS._yf_financials("005930", "KR"))
    줄 = {x["period"]: x for x in r["annual"]}
    올해 = 줄["2025-12-31"]
    assert 올해["revenue"] == int(333.6e12)
    assert 올해["gross_profit"] == int(333.6e12 - 202.2e12)
    assert 올해["ebitda"] == int(96.7e12)
    assert 올해["op_margin"] == round(43.6e12 / 333.6e12 * 100, 2)
    assert 올해["gross_margin"] == round((333.6e12 - 202.2e12) / 333.6e12 * 100, 2)
    assert 올해["eps"] is None, "EPS 줄이 없으면 없음(지표 이력이 순이익 ÷ 주식 수로 메운다)"
    assert r["quarterly"] and r["quarterly"][0]["revenue"] is not None


class Test담아둔_재무제표의_판:
    """판이 다른(매출이 빈) 담아 둔 것은 신선해도 다시 받는다 — 못 받으면 그것이라도"""

    @pytest.fixture(autouse=True)
    def _비우기(self):
        cache.clear()
        yield
        cache.clear()

    def _db(self, monkeypatch, 담긴것):
        monkeypatch.setattr(FS, "_db_get", lambda model, s, m, h: 담긴것)
        # DB 는 한 번만 읽고 나이로 가른다(_db_읽기) — (담긴 것, 몇 시간 묵었나)
        monkeypatch.setattr(FS, "_db_읽기", lambda model, s, m, h: (담긴것, 1.0))
        저장 = []
        monkeypatch.setattr(FS, "_db_set", lambda model, s, m, d: 저장.append(d))
        return 저장

    def test_지금_판이면_담긴_것을_그대로(self, monkeypatch):
        담긴것 = {"annual": [{"period": "2025-12-31", "revenue": 1}], "quarterly": [], "_판": FS.재무판}
        self._db(monkeypatch, 담긴것)

        async def 받으면_안됨(*a, **k):
            pytest.fail("지금 판인데 다시 받았다")
        monkeypatch.setattr(FS, "_fetch_fin_원천", 받으면_안됨)
        assert asyncio.run(FS._재무제표("005930", "KR")) == 담긴것

    def test_옛_판이면_다시_받아_새_판으로_담는다(self, monkeypatch):
        옛것 = {"annual": [{"period": "2025-12-31", "revenue": None, "op_income": 5}], "quarterly": []}
        저장 = self._db(monkeypatch, 옛것)

        async def 받기(symbol, market):
            return {"annual": [{"period": "2025-12-31", "revenue": 10, "op_income": 5}], "quarterly": []}
        monkeypatch.setattr(FS, "_fetch_fin_원천", 받기)
        r = asyncio.run(FS._재무제표("005930", "KR", 기다림=5))
        assert r["annual"][0]["revenue"] == 10 and r["_판"] == FS.재무판
        assert 저장 and 저장[-1]["_판"] == FS.재무판

    def test_옛_판인데_못_받으면_옛_것이라도(self, monkeypatch):
        옛것 = {"annual": [{"period": "2025-12-31", "revenue": None, "op_income": 5}], "quarterly": []}
        저장 = self._db(monkeypatch, 옛것)

        async def 빈손(symbol, market):
            return {"annual": [], "quarterly": []}
        monkeypatch.setattr(FS, "_fetch_fin_원천", 빈손)
        assert asyncio.run(FS._재무제표("005930", "KR", 기다림=5)) == 옛것
        assert not 저장, "못 받은 것을 담지 않는다"
