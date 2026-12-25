"""야후 재무표를 가볍게 받기(services/market/yahoo_financials) — 재무제표·지표 추이 두 탭이 한 벌을 나눠 쓴다.

yfinance 는 표마다 항목 375가지를 다 받아 pandas 표로 짠다. 우리가 읽는 것은 33가지뿐이라 그것만 요청 하나로 받는다.
여기서 못 박는 것
 1  값이 yfinance 의 표와 같다(같은 답을 yfinance 에도 먹여 견준다)
 2  읽는 줄은 모두 묻는다 — 줄을 새로 읽으면서 물을 이름을 안 적으면 그 칸이 조용히 빈다
 3  재무제표·지표 추이를 같이 열어도 재무표 요청은 한 번이다
 4  주식 수·월별 종가 — 국내·미국의 달 첫날, 배당·분할을 반영한 값, 빈 자리
 5  못 받은 것(예외)과 재무제표가 없는 것(빈 표)을 가른다
"""
import asyncio
import inspect
import json
import re
import threading
import time
from datetime import datetime, timezone

import pytest
from helpers import 한몸

from app.api.routes.stocks import metrics
from app.core.cache import cache
from app.services.fundamentals import fundamentals_service as FS
from app.services.market import yahoo_financials as Y

yf_service = 한몸("app.services.market.yf_service")

#: 준비물(conftest)이 바꿔 끼우기 전의 진짜
_진짜_받기 = Y._받기

_해들 = ["2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"]
_분기들 = ["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"]


@pytest.fixture(autouse=True)
def _비우기():
    cache.clear()
    yield
    cache.clear()


def _초(날: str) -> int:
    return int(datetime.strptime(날, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def _시계열답(값들: dict, 안온것=(), 돈="USD") -> dict:
    """야후 재무 시계열의 답 모양 — 값들 = {"annualTotalRevenue": {"2025-12-31": 100, …}}. 안온것은 이름표만 온다.
    돈 — 숫자마다 붙어 오는 돈 이름표(또는 {날: 돈})"""
    줄들 = []
    for 항목, 칸들 in 값들.items():
        줄들.append({"meta": {"symbol": ["X"], "type": [항목]}, "timestamp": [_초(d) for d in 칸들],
                   항목: [None if v is None else
                        {"dataId": 20100, "asOfDate": d, "periodType": "12M",
                         "currencyCode": 돈.get(d) if isinstance(돈, dict) else 돈,
                         "reportedValue": {"raw": v, "fmt": "1"}} for d, v in 칸들.items()]})
    줄들 += [{"meta": {"symbol": ["X"], "type": [항목]}} for 항목 in 안온것]
    return {"timeseries": {"result": 줄들, "error": None}}


def _한벌() -> dict:
    """매출·원가·이익·재무상태·현금흐름이 다 있는 종목"""
    기본 = {"OperatingRevenue": 1000, "CostOfRevenue": 600, "OperatingIncome": 200, "NetIncome": 150, "EBIT": 210,
           "NormalizedEBITDA": 260, "InterestExpense": 10, "StockholdersEquity": 800, "TotalDebt": 300,
           "TotalAssets": 1500, "CashAndCashEquivalents": 120, "CurrentAssets": 500, "CurrentLiabilities": 250,
           "Inventory": 90, "OperatingCashFlow": 180, "InvestingCashFlow": -70, "FinancingCashFlow": -40,
           "CapitalExpenditure": -60, "DepreciationAndAmortization": 50, "FreeCashFlow": 120}
    값들 = {}
    for 이름, v in 기본.items():
        값들["annual" + 이름] = {d: v * (1 + i / 10) * 1e6 for i, d in enumerate(_해들)}
        값들["quarterly" + 이름] = {d: v * (1 + i / 20) * 25e4 for i, d in enumerate(_분기들)}
    return 값들


def _가짜야후(monkeypatch, 재무=None, 주식수=(), 종가=(), 늦게=0.0, 돈=None, 환율=None):
    """_받기 의 대역. 물은 것을 종류별로 센다. 돈 — 장부 돈(안 주면 시세 돈), 환율 — {"TWDUSD=X": [(초, 값) …]}"""
    물음 = {"재무": [], "주식수": [], "종가": [], "환율": []}

    def 받기(주소, 값들):
        time.sleep(늦게)
        if 주소.endswith("=X"):
            이름 = 주소.rsplit("/", 1)[1]
            물음["환율"].append(이름)
            if 이름 not in (환율 or {}):
                raise OSError("그런 환율은 없다")
            return {"chart": {"result": [{"timestamp": [t for t, _ in 환율[이름]], "indicators": {
                "quote": [{"close": [v for _, v in 환율[이름]]}]}}]}}
        if "/chart/" in 주소:
            물음["종가"].append(값들)
            때, 값 = [t for t, _ in 종가], [v for _, v in 종가]
            return {"chart": {"result": [{"timestamp": 때, "indicators": {
                "quote": [{"close": [None if v is None else v * 2 for v in 값]}], "adjclose": [{"adjclose": 값}]}}]}}
        if "type" in 값들:
            물음["재무"].append(값들)
            return _시계열답(재무 if 재무 is not None else _한벌(),
                         돈=돈 or ("KRW" if 값들["symbol"].endswith((".KS", ".KQ")) else "USD"))
        물음["주식수"].append(값들)
        return {"timeseries": {"result": [{"meta": {}, "timestamp": [t for t, _ in 주식수],
                                          "shares_out": [v for _, v in 주식수]}]}}
    monkeypatch.setattr(Y, "_받기", 받기)
    return 물음


class Test재무표:
    def test_yfinance_의_표와_값이_같다(self):
        """같은 답을 yfinance 의 표 짜기에도 먹여 줄·칸마다 견준다"""
        from yfinance import utils
        from yfinance.scrapers.fundamentals import Financials
        값들 = _한벌()
        del 값들["annualNetIncome"]["2022-12-31"]                 # 야후가 비워 두는 맨 앞 해
        del 값들["quarterlyInventory"]["2025-09-30"]

        class 답:
            def __init__(self, 글): self.text = 글

        class 가짜자료:
            fundamentals_use_chunked = False

            def cache_get(self, url, **k):
                물은것 = url.split("&type=")[1].split("&")[0].split(",")
                return 답(json.dumps(_시계열답({k: v for k, v in 값들.items() if k in 물은것},
                                         안온것=[k for k in 물은것 if k not in 값들])))
        f = Financials(가짜자료(), "X")
        원래 = {"financials": f.get_income_time_series("yearly"), "balance_sheet": f.get_balance_sheet_time_series("yearly"),
              "cashflow": f.get_cash_flow_time_series("yearly"),
              "quarterly_financials": f.get_income_time_series("quarterly"),
              "quarterly_balance_sheet": f.get_balance_sheet_time_series("quarterly"),
              "quarterly_cashflow": f.get_cash_flow_time_series("quarterly")}
        내것 = Y._읽기(_시계열답(값들)["timeseries"]["result"])
        assert set(내것) == set(원래)
        견준수 = 0
        for 표이름, 표 in 원래.items():
            표.index = utils.camel2title(표.index, sep=" ", acronyms=["EBIT", "EBITDA", "EPS", "NI"])
            assert [str(c)[:10] for c in 표.columns] == 내것[표이름].columns, 표이름
            for 줄 in Y.표들[표이름][1]:
                for 칸 in 표.columns:
                    원 = yf_service.야후값(표, (줄,), 칸)
                    assert yf_service.야후값(내것[표이름], (줄,), str(칸)[:10]) == 원, (표이름, 줄, 칸)
                    견준수 += 원 is not None
        assert 견준수 > 150, "견준 것이 너무 적다"

    def test_읽는_줄은_모두_묻는다(self):
        """줄 이름을 새로 읽으면서 물을 이름(야후재무.표들)에 안 적으면 그 칸이 조용히 빈다"""
        손익 = {이름 for 이름들 in yf_service.야후줄.values() for 이름 in 이름들}
        assert 손익 <= set(Y._손익), 손익 - set(Y._손익)
        원문 = inspect.getsource(FS._yf_financials) + inspect.getsource(metrics.get_metrics_history)
        읽는것 = set(re.findall(r'sv\((?:\w+, )?"([^"]+)"', 원문))
        assert {"Total Debt", "Operating Cash Flow", "Free Cash Flow", "Inventory"} <= 읽는것, "읽는 줄을 못 찾았다"
        묻는것 = set(Y._재무상태) | set(Y._현금흐름)
        assert 읽는것 <= 묻는것, 읽는것 - 묻는것

    def test_야후가_아는_이름이다(self):
        """야후의 항목 이름은 줄 이름에서 빈칸을 뺀 것 — yfinance 가 아는 이름표와 견준다"""
        from yfinance import const
        아는것 = {k for ks in const.fundamentals_keys.values() for k in ks}
        for 앞, 이름들 in Y.표들.values():
            assert 앞 in ("annual", "quarterly")
            for 이름 in 이름들:
                assert 이름.replace(" ", "") in 아는것, 이름

    def test_빈_자리와_없는_줄(self):
        """빈 자리가 null 로 와도(yfinance 는 그러면 표를 통째로 버린다) 있는 해는 읽는다"""
        표 = Y._읽기(_시계열답({"annualTotalRevenue": {"2024-12-31": None, "2025-12-31": 10}},
                           안온것=["annualEBIT"])["timeseries"]["result"])["financials"]
        assert 표.columns == ["2025-12-31"] and not 표.empty
        assert "Total Revenue" in 표.index and "EBIT" not in 표.index
        assert 표.loc["Total Revenue", "2025-12-31"] == 10 == 표.at["Total Revenue", "2025-12-31"]
        with pytest.raises(KeyError):
            표.loc["Total Revenue", "2024-12-31"]
        with pytest.raises(KeyError):
            표.loc["EBIT", "2025-12-31"]


class Test돈_이름표가_틀린_해:
    """야후는 YPF·에넬 칠레의 2022년 달러 장부를 '페소' 라 적는다 — 바꾸면 매출 184억 달러가 1,132만 달러였다"""
    환율 = {"ARSUSD=X": [(_초("2026-12-24"), 1 / 1500)], "CNYUSD=X": [(_초("2026-12-24"), 0.14)], "KRWUSD=X": [(_초("2026-12-24"), 1 / 1400)]}

    def _받기(self, monkeypatch, 매출들: dict, 돈들: dict) -> dict:
        _가짜야후(monkeypatch, 재무={"annualOperatingRevenue": 매출들, "annualNetIncome": {d: v / 10 for d, v in 매출들.items()}},
              돈=돈들, 환율=self.환율)
        return Y.골라받기("QZQ", ("annualOperatingRevenue", "annualNetIncome"))

    def test_가까운_해의_돈으로_바로잡는다(self, monkeypatch):
        해 = ["2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"]
        r = self._받기(monkeypatch, dict(zip(해, [18437e6, 16995e6, 19124e6, 18284e6])), dict(zip(해, ["ARS", "USD", "USD", "USD"])))
        assert r["annualOperatingRevenue"]["2022-12-31"] == (18437e6, "USD") and r["annualNetIncome"]["2022-12-31"][1] == "USD"

    @pytest.mark.parametrize("매출들, 돈들", [
        ([1.4e12, 1.05e9, 1.1e9], ["KRW", "USD", "USD"]),          # 원으로 적다가 달러로 바꾼 회사
        ([7.1e9, 1.02e9, 1.1e9], ["CNY", "USD", "USD"]),           # 위안 → 달러(일곱 배라 헷갈리기 쉽다)
        ([1.4e12, 1.5e12, 1.6e12], ["KRW", "KRW", "KRW"]),
    ])
    def test_장부_돈을_정말_바꾼_회사는_그대로(self, monkeypatch, 매출들, 돈들):
        해 = ["2023-12-31", "2024-12-31", "2025-12-31"]
        r = self._받기(monkeypatch, dict(zip(해, 매출들)), dict(zip(해, 돈들)))
        assert [r["annualOperatingRevenue"][d] for d in 해] == list(zip(매출들, 돈들))

    def test_환율을_못_받으면_적힌_대로_둔다(self, monkeypatch):
        r = self._받기(monkeypatch, {"2024-12-31": 5e9, "2025-12-31": 6e9}, {"2024-12-31": "CLP", "2025-12-31": "USD"})
        assert r["annualOperatingRevenue"]["2024-12-31"] == (5e9, "CLP")


class Test여섯표:
    def test_한_번_묻고_나눠_쓴다(self, monkeypatch):
        물음 = _가짜야후(monkeypatch)
        가 = Y.여섯표("AAA")
        assert Y.여섯표("AAA") is 가 and len(물음["재무"]) == 1
        항목 = 물음["재무"][0]["type"].split(",")
        assert len(항목) == len(set(항목)) == sum(len(이름들) for _, 이름들 in Y.표들.values())
        assert 물음["재무"][0]["symbol"] == "AAA"
        Y.여섯표("BBB")
        assert len(물음["재무"]) == 2, "다른 종목은 따로 묻는다"

    def test_한꺼번에_물어도_한_번(self, monkeypatch):
        물음 = _가짜야후(monkeypatch, 늦게=0.1)
        답 = []
        줄 = [threading.Thread(target=lambda: 답.append(Y.여섯표("AAA"))) for _ in range(5)]
        [t.start() for t in 줄]
        [t.join() for t in 줄]
        assert len(답) == 5 and len(물음["재무"]) == 1

    def test_못_받으면_예외_담지_않는다(self, monkeypatch):
        """'없는 종목' 으로 굳히면 야후가 잠깐 막힌 동안 연 종목이 몇 시간씩 빈다"""
        with pytest.raises(OSError):
            Y.여섯표("AAA")                                       # 준비물이 막아 둔 채
        for 이상한답 in ({}, {"finance": {"error": {"code": "Bad Request"}}}, {"timeseries": {"result": []}}):
            monkeypatch.setattr(Y, "_받기", lambda *a, 답=이상한답: 답)
            with pytest.raises(ValueError):
                Y.여섯표("AAA")
        _가짜야후(monkeypatch)
        assert not Y.여섯표("AAA")["financials"].empty, "실패를 담아 두었다"

    def test_재무제표가_없는_종목은_빈_표(self, monkeypatch):
        monkeypatch.setattr(Y, "_받기", lambda *a: _시계열답({}, 안온것=["annualTotalRevenue", "quarterlyNetIncome"]))
        표들 = Y.여섯표("SPY")
        assert set(표들) == set(Y.표들) and all(t.empty for t in 표들.values())


class Test주식수와_종가:
    def test_가장_최근의_주식_수(self, monkeypatch):
        _가짜야후(monkeypatch, 주식수=[(300, 30.0), (100, 10.0), (400, None), (200, 20.0)])
        assert Y.주식수("AAA") == 30.0
        _가짜야후(monkeypatch, 주식수=[])
        assert Y.주식수("AAA") is None

    @pytest.mark.parametrize("첫날시각, 설명", [
        ("2025-10-31T15:00:00", "국내 — 11월 1일 0시(KST)"),
        ("2025-11-01T04:00:00", "미국 여름 — 11월 1일 0시(EDT)"),
        ("2025-11-01T05:00:00", "미국 겨울 — 11월 1일 0시(EST)"),
        ("2025-11-01T00:00:00", "런던"),
    ])
    def test_달의_첫날(self, monkeypatch, 첫날시각, 설명):
        t = int(datetime.fromisoformat(첫날시각).replace(tzinfo=timezone.utc).timestamp())
        _가짜야후(monkeypatch, 종가=[(t, 70.5)])
        assert Y.월별종가("AAA") == [("2025-11-01", 70.5)], 설명

    def test_배당_분할을_반영한_값_빈_달은_뺀다(self, monkeypatch):
        물음 = _가짜야후(monkeypatch, 종가=[(_초("2025-10-01"), 10.0), (_초("2025-11-01"), None), (_초("2025-12-01"), 12.0)])
        assert Y.월별종가("AAA") == [("2025-10-01", 10.0), ("2025-12-01", 12.0)], "그냥 종가(두 배)를 썼다"
        assert 물음["종가"][0]["interval"] == "1mo"
        몇해 = (물음["종가"][0]["period2"] - 물음["종가"][0]["period1"]) / 86400 / 365.25
        assert 5.9 < 몇해 < 6.1

    def test_조정종가가_없으면_종가(self, monkeypatch):
        monkeypatch.setattr(Y, "_받기", lambda *a: {"chart": {"result": [
            {"timestamp": [_초("2025-12-01")], "indicators": {"quote": [{"close": [9.0]}]}}]}})
        assert Y.월별종가("AAA") == [("2025-12-01", 9.0)]
        monkeypatch.setattr(Y, "_받기", lambda *a: {"chart": {"result": None}})
        assert Y.월별종가("AAA") == []


class Test받기:
    """yfinance 가 같이 쓰는 세션(쿠키·열쇠·시한)을 빌린다"""

    def _세션(self, monkeypatch, 상태=200):
        import yfinance.data as D
        물음 = []

        class 답:
            status_code = 상태

            @staticmethod
            def json():
                return {"본문": 1}

        def 가짜get(self, url, params=None, timeout=30):
            물음.append((url, params))
            return 답
        monkeypatch.setattr(D.YfData, "get", 가짜get)
        return 물음

    def test_야후세션으로_묻는다(self, monkeypatch):
        물음 = self._세션(monkeypatch)
        assert _진짜_받기("https://x", {"a": 1}) == {"본문": 1}
        assert 물음 == [("https://x", {"a": 1})]

    def test_200_이_아니면_예외(self, monkeypatch):
        self._세션(monkeypatch, 429)
        with pytest.raises(OSError):
            _진짜_받기("https://x", {})


class Test두_탭:
    """재무제표(_yf_financials)와 지표 추이(metrics-history)"""

    @pytest.fixture(autouse=True)
    def _DB없이(self, monkeypatch):
        """담아 둔 것이 있으면 안 받는다 — 검사용 DB 에 남기지도, 거기서 읽지도 않는다"""
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (None, None))
        monkeypatch.setattr(FS, "_db_set", lambda *a, **k: None)

    def _지표추이(self, 종목="ZYF1", 시장="US"):
        from fastapi.testclient import TestClient

        from app.main import app
        return TestClient(app).get(f"/api/v1/stocks/{시장}/{종목}/metrics-history").json()

    def test_둘_다_열어도_재무표_요청은_한_번(self, monkeypatch):
        물음 = _가짜야후(monkeypatch, 주식수=[(1, 1e6)], 종가=[(_초(f"{해}-12-01"), 해 / 10) for 해 in range(2021, 2027)])
        재무 = asyncio.run(FS._yf_financials("ZYF1", "US"))
        추이 = self._지표추이()
        assert len(물음["재무"]) == 1, "두 탭이 저마다 받았다"
        assert len(물음["주식수"]) == 1 and len(물음["종가"]) == 1

        assert [r["period"] for r in 재무["annual"]] == _해들 and [r["period"] for r in 재무["quarterly"]] == _분기들
        해 = 재무["annual"][-1]
        assert 해["revenue"] == int(1000 * 1.3 * 1e6) and 해["gross_profit"] == 해["revenue"] - int(600 * 1.3 * 1e6)
        assert 해["operating_cf"] == int(180 * 1.3 * 1e6) and 해["free_cf"] == 해["operating_cf"] + 해["capex"]
        assert 해["debt_ratio"] == 추이["annual"][-1]["debt_ratio"] == 87.5 and 해["roe"] == 18.75

        해 = 추이["annual"][-1]
        assert 해["period"] == "2025-12-31" and 해["revenue"] == 재무["annual"][-1]["revenue"]
        assert 해["eps"] == round(150 * 1.3 * 1e6 / 1e6, 2) == 195.0, "순이익 ÷ 주식 수"
        assert 해["period_close"] == 202.5, "2025년 12월의 종가"
        assert 해["per"] == round(202.5 / 195, 2) and 해["pbr"] == round(202.5 / (800 * 1.3), 2)
        assert 해["quick_ratio"] == round((500 - 90) / 250, 2) and 해["interest_coverage"] == 21.0
        assert 해["operating_cf"] == 재무["annual"][-1]["operating_cf"] and 해["free_cf"] == int(120 * 1.3 * 1e6)
        assert 해["revenue_growth"] == round((1.3 - 1.2) / 1.2 * 100, 2)
        assert len(추이["quarterly"]) == 5

    def test_주식_수를_못_받으면_다른_길로(self, monkeypatch):
        _가짜야후(monkeypatch, 주식수=[], 종가=[(_초("2025-12-01"), 200.0)])

        class 종목:
            info = {"sharesOutstanding": 2e6}

            def __init__(self, *a, **k):
                pass
        monkeypatch.setattr("yfinance.Ticker", 종목)
        assert self._지표추이("ZYF2")["annual"][-1]["eps"] == 97.5

    def test_국내도_야후_한_벌뿐_DART_에_종목마다_묻지_않는다(self, monkeypatch):
        """예전엔 재무제표가 DART 에 11~22번 먼저 묻고 빈손으로 야후에 갔고, 지표 추이도 첫 해 성장률을 메우려고 같은 것을
        또 물었다(그것도 빈손). 운영의 국내 재무제표는 모두 야후 것이었다(2026-12-23 다섯 종목)"""
        from app.core.config import settings
        from app.services.fundamentals.dart_service import DARTService
        dart = []
        monkeypatch.setattr(settings, "DART_API_KEY", "시험키")
        monkeypatch.setattr(DARTService, "_get", lambda self, 곳, 값들: dart.append(곳) or {"status": "013"})
        for 모듈 in (yf_service, metrics):
            monkeypatch.setattr(모듈, "_resolve_kr_symbol", lambda c, 기본="KS": f"{c}.{기본}")
        물음 = _가짜야후(monkeypatch, 주식수=[(1, 1e6)], 종가=[(_초("2025-12-01"), 200.0)])
        재무, 추이 = asyncio.run(FS._fetch_fin("005930", "KR")), self._지표추이("005930", "KR")
        assert [r["period"] for r in 재무["annual"]] == _해들 and 추이["annual"][-1]["eps"] == 195.0
        assert len(물음["재무"]) == 1 and dart == []

    def test_종가를_못_받아도_재무_지표는_나온다(self, monkeypatch):
        _가짜야후(monkeypatch, 주식수=[(1, 1e6)])
        monkeypatch.setattr(Y, "월별종가", lambda 기호: (_ for _ in ()).throw(OSError("막힘")))
        해 = self._지표추이("ZYF3")["annual"][-1]
        assert 해["roe"] == 18.75 and "per" not in 해
