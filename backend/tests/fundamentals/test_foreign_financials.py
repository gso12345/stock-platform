"""SEC 묶음 자료에 없는 해외 회사 — 연간 재무를 야후에서 채우고, 제 나라 돈으로 온 시가총액을 가린다.

사용자: "스크리닝 지표가 아예 안나오는 종목이 있어". 운영을 재 보니(2026-12-24) 해외 상위 2천 곳 가운데 해외 회사 387곳의
204곳(SAP·노보노디스크·소니·HSBC·셸 …)이 PER·PBR 도 매출도 비어 있었다 — 국제회계기준으로 적는 회사는 SEC frames 에 없다.
그리고 인포시스가 시가총액 4.5조 '달러'(루피)로 애플 다음 2위였다.
"""
import time
from datetime import date

import pytest

from app.services.market import yahoo_financials as 야후재무
from app.services.screening import service as S
from app.services.screening import sources, statements
from app.services.screening.table.build import 만들기
from app.services.screening.table.columns import 요약_묵음, 최근칸
from app.services.screening.table.history import 원천표

환율표 = {"EUR": 1.2, "DKK": 0.15, "JPY": 0.0065, "TWD": 0.03, "INR": 0.011}


@pytest.fixture(autouse=True)
def _환율(monkeypatch):
    monkeypatch.setattr(야후재무, "환율", lambda 돈, 바꿀, 날=None: 1.0 if 돈 in (None, 바꿀) else 환율표.get(돈))


def _값(돈="EUR", 앞="annual", **항목들):
    """{항목: {기간 끝: 값}} → 야후재무.골라받기 의 꼴"""
    return {앞 + k: {날: (v, 돈) for 날, v in 줄.items()} for k, 줄 in 항목들.items()}


SAP = _값(
    TotalRevenue={"2022-12-31": 30e9, "2023-12-31": 31e9, "2024-12-31": 34e9, "2025-12-31": 37e9},
    OperatingRevenue={"2025-12-31": 1.0},
    NetIncomeCommonStockholders={"2022-12-31": 2e9, "2023-12-31": 6e9, "2024-12-31": 3e9, "2025-12-31": 7e9},
    NetIncome={"2025-12-31": 7.5e9},
    OperatingIncome={"2024-12-31": 5e9, "2025-12-31": 10e9},
    OperatingCashFlow={"2025-12-31": 9e9}, CapitalExpenditure={"2025-12-31": -1e9},
    CashDividendsPaid={"2025-12-31": -3e9},
    CommonStockEquity={"2024-12-31": 44e9, "2025-12-31": 45e9},
    TotalLiabilitiesNetMinorityInterest={"2025-12-31": 27e9}, TotalAssets={"2025-12-31": 72e9})


class Test_연간재무_줄:
    오늘 = date(2026, 12, 24)

    def test_SEC_줄과_같은_꼴로_달러로_바꾼다(self):
        줄 = sources.연간재무_줄(SAP, self.오늘)
        assert 줄["revenue"] == 44_400_000_000 and 줄["earnings"] == 8_400_000_000, "앞의 항목(총매출·보통주 몫)이 먼저"
        assert (줄["op_income"], 줄["equity"], 줄["liabilities"], 줄["assets"]) == (12e9, 54e9, 32.4e9, 86.4e9)
        assert 줄["ocf"] == 10.8e9 and 줄["capex"] == 1.2e9 and 줄["dividends"] == 3.6e9, \
            "나간 돈은 음수로 온다 — SEC 처럼 양수로(FCF 는 영업현금 − 설비투자)"
        assert (줄["earnings_prev"], 줄["op_income_prev"]) == (3.6e9, 6e9)
        assert 줄["fin_years"] == [2022, 2023, 2024, 2025] and 줄["fin_year"] == 2025
        assert 줄["rev_hist"] == [36e9, 37.2e9, 40.8e9, 44.4e9] and 줄["ni_hist"] == [2.4e9, 7.2e9, 3.6e9, 8.4e9]
        assert (줄["foreign"], 줄["fin_fx"]) == (1.0, "EUR")
        assert "eps" not in 줄, "야후의 EPS 는 원주 1주의 값이다 — 표가 시세 1주의 몫으로 낸다"

    def test_달러로_적는_회사는_바꾼_돈을_적지_않는다(self):
        줄 = sources.연간재무_줄(_값("USD", TotalRevenue={"2025-12-31": 2.0}, NetIncome={"2025-12-31": 1.0}), self.오늘)
        assert (줄["revenue"], 줄["earnings"], 줄["foreign"]) == (2, 1, 1.0) and "fin_fx" not in 줄
        assert "earnings_prev" not in 줄 and 줄["fin_years"] == [2025]

    def test_장부_돈을_바꾼_회사는_해마다_그해의_돈으로(self):
        값들 = {"annualTotalRevenue": {"2024-12-31": (100.0, "EUR"), "2025-12-31": (100.0, "USD")}}
        줄 = sources.연간재무_줄(값들, self.오늘)
        assert 줄["rev_hist"] == [120, 100] and "fin_fx" not in 줄

    def test_환율을_모르면_틀린_돈으로_적지_않는다(self):
        with pytest.raises(OSError):
            sources.연간재무_줄(_값("VND", TotalRevenue={"2025-12-31": 1e12}), self.오늘)

    def test_재무제표가_없거나_몇_해_묵었으면_빈_것(self):
        assert sources.연간재무_줄({}, self.오늘) == {}
        assert sources.연간재무_줄(_값(TotalAssets={"2025-12-31": 5.0}), self.오늘) == {}, "매출도 순이익도 없다"
        assert sources.연간재무_줄(_값(TotalRevenue={"2023-12-31": 5.0}), self.오늘) == {}, "더는 안 내는 회사"

    def test_가운데_해가_비면_전년_대비를_내지_않는다(self):
        줄 = sources.연간재무_줄(_값(NetIncome={"2023-12-31": 1.0, "2025-12-31": 5.0}), self.오늘)
        assert "earnings_prev" not in 줄 and 줄["fin_years"] == [2023, 2025]

    def test_1월_초에_끝나는_회계연도는_앞_해(self):
        줄 = sources.연간재무_줄(_값(TotalRevenue={"2025-01-04": 10.0, "2026-01-03": 20.0}), self.오늘)
        assert 줄["fin_years"] == [2024, 2025], "52·53주로 세는 회사 — 2026-01-03 에 끝난 해는 2025년이다"
        토요타 = sources.연간재무_줄(_값(TotalRevenue={"2025-03-31": 10.0, "2026-03-31": 20.0}), self.오늘)
        assert 토요타["fin_years"] == [2025, 2026], "재무제표 탭과 같은 해로 부른다"


class Test_최근값:
    """마지막 회계연도 뒤의 최근 1년 실적·최근 분기 재무상태 — 종목 상세(야후)와 같은 기준으로 PER·PBR 을 낸다. 운영 자료로 재 보니
    (2026-12-24, 해외 279곳) 회계연도 값으로는 PER 이 야후 상세와 ±25% 안에 드는 곳이 94곳, 최근 값으로는 195곳이다"""
    오늘 = date(2026, 12, 24)
    흐름 = _값(앞="trailing", TotalRevenue={"2025-06-30": 1.0, "2026-09-30": 39e9},
             NetIncomeCommonStockholders={"2025-06-30": 1.0, "2026-09-30": 9e9}, OperatingIncome={"2026-09-30": 12e9},
             OperatingCashFlow={"2026-09-30": 11e9}, CapitalExpenditure={"2026-09-30": -2e9},
             CashDividendsPaid={"2026-09-30": -3.5e9})
    잔액 = _값(앞="quarterly", CommonStockEquity={"2025-09-30": 1.0, "2026-06-30": 48e9, "2026-09-30": 50e9},
             TotalLiabilitiesNetMinorityInterest={"2026-09-30": 25e9}, TotalAssets={"2026-06-30": 70e9, "2026-09-30": 75e9})

    def test_회계연도_뒤의_값을_따로_넣는다(self):
        줄 = sources.연간재무_줄({**SAP, **self.흐름, **self.잔액}, self.오늘)
        assert (줄["revenue_now"], 줄["earnings_now"], 줄["op_income_now"]) == (46.8e9, 10.8e9, 14.4e9)
        assert (줄["ocf_now"], 줄["capex_now"], 줄["dividends_now"]) == (13.2e9, 2.4e9, 4.2e9)
        assert (줄["equity_now"], 줄["liabilities_now"], 줄["assets_now"]) == (60e9, 30e9, 90e9)
        assert 줄["revenue"] == 44.4e9 and 줄["rev_hist"][-1] == 44.4e9 and 줄["earnings_prev"] == 3.6e9, "회계연도 칸은 그대로"

    def test_회계연도보다_새롭지_않으면_안_넣는다(self):
        흐름 = _값(앞="trailing", TotalRevenue={"2025-12-31": 37e9}, NetIncomeCommonStockholders={"2025-12-31": 7e9})
        잔액 = _값(앞="quarterly", CommonStockEquity={"2025-12-31": 45e9})
        assert not [k for k in sources.연간재무_줄({**SAP, **흐름, **잔액}, self.오늘) if k.endswith("_now")]

    def test_매출만_새것이면_섞지_않는다(self):
        """매출만 최근 1년이고 순이익은 지난해면 이익률이 어긋난다. 잉여현금흐름의 두 칸도 같이만"""
        흐름 = _값(앞="trailing", TotalRevenue={"2026-09-30": 39e9}, NetIncomeCommonStockholders={"2026-06-30": 9e9})
        assert "revenue_now" not in sources.연간재무_줄({**SAP, **흐름}, self.오늘)
        흐름 = {k: v for k, v in self.흐름.items() if "CapitalExpenditure" not in k}
        줄 = sources.연간재무_줄({**SAP, **흐름}, self.오늘)
        assert "revenue_now" in 줄 and "ocf_now" not in 줄 and "capex_now" not in 줄

    def test_순이익이_원래_없는_회사는_매출만으로(self):
        줄 = sources.연간재무_줄({**_값(TotalRevenue={"2025-12-31": 10.0}), **_값(앞="trailing", TotalRevenue={"2026-09-30": 20.0})},
                            self.오늘)
        assert (줄["revenue"], 줄["revenue_now"]) == (12, 24) and "earnings_now" not in 줄

    def test_최근_값의_돈이_다르면_그_돈으로(self):
        흐름 = {k: {날: (v, "USD") for 날, (v, _) in 칸.items()} for k, 칸 in self.흐름.items()}
        줄 = sources.연간재무_줄({**SAP, **흐름}, self.오늘)
        assert (줄["revenue"], 줄["revenue_now"]) == (44.4e9, 39e9) and 줄["fin_fx"] == "EUR"

    def test_표는_최근_값으로_배수를_내고_성장률은_회계연도끼리(self):
        줄 = {**sources.연간재무_줄({**SAP, **self.흐름, **self.잔액}, self.오늘), "at": 1.0, "v": 1}
        r = 만들기("US", [{"symbol": "SAP", "price": 200.0, "market_cap": 240e9, "country": "Germany"}], [],
                {"us_fin": 원천표("us_fin", {"SAP": 줄})}).한줄("SAP")
        assert (r["per"], r["pbr"], r["ps_ratio"], r["eps"]) == (22.22, 4.0, 5.13, 9.0)
        assert (r["revenue"], r["earnings"]) == (46.8e9, 10.8e9) and r["fcf"] == 10.8e9
        assert (r["roe"], r["roa"], r["debt_ratio"]) == (18.0, 12.0, 50.0)
        assert (r["operating_margin"], r["profit_margin"], r["dividend_yield"]) == (30.77, 23.08, 1.75)
        assert r["_ni_yoy"] == pytest.approx(133.33, abs=0.01), "최근 1년 ÷ 지지난해가 되면 안 된다"
        assert r["rev_hist"][-1] == 44.4e9 and r["fin_years"][-1] == 2025


class Test_최근값만:
    """SEC 에 있는 회사 — 해마다의 값은 SEC 것, 야후에서는 가장 최근 값만"""
    오늘 = date(2026, 12, 24)
    잔액 = _값(앞="quarterly", CommonStockEquity={"2026-09-30": 50e9}, TotalEquityGrossMinorityInterest={"2026-09-30": 60e9},
             OrdinarySharesNumber={"2026-06-30": 1.0, "2026-09-30": 1.2e9})

    def test_주식_수는_환율로_바꾸지_않는다(self):
        줄 = sources.연간재무_줄({**SAP, **self.잔액, **_값(OrdinarySharesNumber={"2025-12-31": 1.1e9})}, self.오늘)
        assert (줄["shares"], 줄["shares_now"]) == (1_100_000_000, 1_200_000_000), "야후는 주식 수에도 돈 이름(EUR)을 붙인다"
        assert (줄["equity_now"], 줄["equity_all_now"]) == (60e9, 72e9)

    def test_최근_것이_없으면_마지막_회계연도(self):
        """9월 결산 회사(애플)는 막 끝난 회계연도가 곧 최근 1년이다 — SEC 묶음은 아직 지난해 것이다"""
        줄 = sources.연간재무_줄({**SAP, **self.잔액}, self.오늘)
        assert 줄["fin_end"] == 20251231 and "revenue_now" not in 줄
        assert sources.최근값만(줄, date(2026, 6, 1)) == {
            "revenue_now": 44.4e9, "earnings_now": 8.4e9, "op_income_now": 12e9, "ocf_now": 10.8e9, "capex_now": 1.2e9,
            "dividends_now": 3.6e9, "equity_now": 60e9, "liabilities_now": 32.4e9, "assets_now": 86.4e9,
            "equity_all_now": 72e9, "shares_now": 1_200_000_000, "fin_fx": "EUR"}

    def test_묵었으면_SEC_것을_쓰게_빈_것(self):
        assert sources.최근값만(sources.연간재무_줄(SAP, self.오늘), self.오늘) == {}, "358일 전 것이다"
        흐름 = _값(앞="trailing", TotalRevenue={"2026-09-30": 39e9}, NetIncomeCommonStockholders={"2026-09-30": 9e9})
        줄 = sources.연간재무_줄({**SAP, **흐름}, self.오늘)
        assert 줄["fin_end"] == 20260930 and sources.최근값만(줄, self.오늘)["earnings_now"] == 10.8e9
        assert sources.최근값만(줄, self.오늘)["fin_fx"] == "EUR", "어느 돈의 장부인지는 남긴다"
        assert "fin_fx" not in sources.최근값만({k: v for k, v in 줄.items() if k != "fin_fx"}, self.오늘)
        assert sources.최근값만({}) == {}, "재무제표가 없는 종목"


class Test_덜_더한_최근_1년:
    """푸투 — 야후의 '최근 1년' 이 매출 83억 홍콩달러인데 네 분기를 더하면 253억이다(지난해 228억). PER 이 세 배로 나왔다"""
    분기날 = ("2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")

    def _값들(self, 최근매출=8.32e9, 지난해=22.77e9):
        return {**_값("HKD", OperatingRevenue={"2025-12-31": 지난해}, NetIncomeCommonStockholders={"2025-12-31": 11.34e9}),
                **_값("HKD", 앞="trailing", OperatingRevenue={"2025-03-31": 15.48e9, "2026-09-30": 최근매출},
                     NetIncomeCommonStockholders={"2026-09-30": 3.8e9}, FreeCashFlow={"2026-09-30": 1e9}),
                **_값("HKD", 앞="quarterly", CommonStockEquity={"2026-09-30": 40e9})}

    def _분기(self, 매출=(7.56e9, 5.29e9, 6.48e9, 5.96e9), 날들=분기날):
        return _값("HKD", 앞="quarterly", TotalRevenue={"2025-09-30": 5.96e9, **dict(zip(날들, 매출))},
                  NetIncomeCommonStockholders=dict(zip(날들, (3.39e9, 0.85e9, 3.65e9, 3.19e9))), FreeCashFlow={날들[-1]: 1e9})

    def test_분기_넷을_더한_것으로(self):
        값들 = self._값들()
        assert statements.덜더했나(값들)
        새 = statements.분기로_다시(값들, self._분기())
        줄 = sources.연간재무_줄({k: {날: (v, "USD") for 날, (v, _) in 줄.items()} for k, 줄 in 새.items()}, date(2026, 12, 24))
        assert (줄["revenue_now"], 줄["earnings_now"], 줄["equity_now"]) == (25.29e9, 11.08e9, 40e9)
        assert "fcf_now" not in 줄, "분기가 다 없는 항목은 덜 더한 값이다"
        assert (줄["revenue"], 줄["fin_end"]) == (22.77e9, 20260930) and 값들 == self._값들(), "받은 것은 그대로 둔다"

    @pytest.mark.parametrize("분기", [
        {"매출": (2e9, 2e9, 2.2e9, 2.1e9)},                                                   # 정말 줄었다 — 네 분기를 더해도 같다
        {"매출": (2.9e9, 2.9e9, 2.9e9, 2.9e9)},                                               # 조금 다른 것은 정의가 달라서다
        {"날들": ("2025-06-30", "2026-03-31", "2026-06-30", "2026-09-30")},                    # 한 분기가 빈다
        {"날들": ("2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30")},                    # 마지막 분기가 아직 없다
    ])
    def test_아니면_야후의_최근_1년_그대로(self, 분기):
        값들 = self._값들()
        assert statements.분기로_다시(값들, self._분기(**분기)) is 값들
        assert statements.분기로_다시(값들, {}) is 값들

    def test_미심쩍은_회사만_분기를_더_묻는다(self, monkeypatch):
        물음 = []
        답들 = {"FUTU": self._값들(), "SAP": self._값들(최근매출=20e9), "NEW": self._값들(지난해=0.0)}

        def 골라받기(s, 항목들):
            물음.append((s, "quarterlyTotalRevenue" in 항목들))
            return self._분기() if 물음[-1][1] else 답들[s]
        monkeypatch.setattr(야후재무, "골라받기", 골라받기)
        monkeypatch.setitem(환율표, "HKD", 0.1)
        monkeypatch.setattr(statements, "_재무_묵음", 10 ** 5)
        받음 = statements.야후_연간재무(list(답들))
        assert sorted(물음) == [("FUTU", False), ("FUTU", True), ("NEW", False), ("SAP", False)]
        assert 받음["FUTU"]["revenue_now"] == 2.529e9 and 받음["SAP"]["revenue_now"] == 2e9


class Test_야후_연간재무:
    def _야후(self, monkeypatch, 답들):
        물음: list = []

        def 골라받기(s, 항목들):
            물음.append(s)
            assert {"annualOperatingRevenue", "annualOperatingIncome", "annualTotalExpenses", "trailingTotalExpenses",
                    "trailingNetIncome", "quarterlyTotalAssets"} <= set(항목들) and len(set(항목들)) == len(항목들)
            답 = 답들.get(s, OSError("야후 HTTP 429"))
            if isinstance(답, Exception):
                raise 답
            return 답
        monkeypatch.setattr(야후재무, "골라받기", 골라받기)
        return 물음

    def test_못_받은_곳만_빼고_재무제표가_없는_곳은_받은_때만(self, monkeypatch):
        올해 = f"{date.today().year - 1}-12-31"
        self._야후(monkeypatch, {"SAP": _값(TotalRevenue={올해: 10.0}), "GAB": {}})
        받음 = sources.야후_연간재무(["SAP", "GAB", "BAD"])      # GAB — 펀드(재무제표가 없다)
        assert set(받음) == {"SAP", "GAB"} and 받음["SAP"]["revenue"] == 12
        assert set(받음["GAB"]) == {"at"} and abs(받음["GAB"]["at"] - time.time()) < 5

    def test_처음_열_곳이_다_막히면_그만_묻는다(self, monkeypatch):
        물음 = self._야후(monkeypatch, {})
        assert sources.야후_연간재무([f"S{i}" for i in range(60)]) == {} and len(물음) == 10
        assert sources.야후_연간재무([]) == {}

    def test_요청_하나로_고른_항목만(self, monkeypatch):
        물음: list = []

        def 시계열(기호, **값들):
            물음.append((기호, 값들))
            return [{"meta": {}, "timestamp": [1], "annualTotalRevenue": [
                None, {"asOfDate": "2025-12-31", "currencyCode": "DKK", "reportedValue": {"raw": 7.0}}]},
                {"meta": {}, "annualNetIncome": [{"asOfDate": "2025-12-31", "reportedValue": {"raw": 2.0}}]}]
        monkeypatch.setattr(야후재무, "_시계열", 시계열)
        assert 야후재무.골라받기("NVO", ("annualTotalRevenue", "annualNetIncome")) == {
            "annualTotalRevenue": {"2025-12-31": (7.0, "DKK")}, "annualNetIncome": {"2025-12-31": (2.0, None)}}
        assert len(물음) == 1 and 물음[0][1]["type"] == "annualTotalRevenue,annualNetIncome"


def _줄(**더) -> dict:
    return {**sources.연간재무_줄(SAP, date(2026, 12, 24)), "at": 1.0, "v": 1, **더}


class Test_표:
    """빈 회사의 PER·PBR·PSR·ROE·배당·흐름이 야후 연간 재무로 찬다"""

    def _표(self, 원천, 기초=None, 풍부=()):
        기초 = 기초 or [{"symbol": "SAP", "price": 200.0, "market_cap": 240e9, "country": "Germany"}]
        return 만들기("US", 기초, list(풍부), 원천)

    def test_SEC_에_없는_회사를_채운다(self):
        r = self._표({"us_sec": 원천표("us_sec", {"AAPL": {"revenue": 1.0, "earnings": 1.0}}),
                      "us_fin": 원천표("us_fin", {"SAP": _줄(), "GAB": {"at": 1.0, "v": 1}})}).한줄("SAP")
        assert (r["revenue"], r["earnings"]) == (44.4e9, 8.4e9)
        assert r["per"] == 28.57 and r["pbr"] == 4.44 and r["ps_ratio"] == 5.41, "시가총액 ÷ 순이익 · 자본 · 매출"
        assert r["eps"] == 7.0, "시세 1주의 몫 — 순이익 × 시세 ÷ 시가총액"
        assert (r["roe"], r["roa"], r["debt_ratio"]) == (15.56, 9.72, 60.0)
        assert (r["operating_margin"], r["profit_margin"]) == (27.03, 18.92)
        assert r["fcf"] == 9.6e9 and r["dividend_yield"] == 1.5 and r["dividend_rate"] == 3.0
        assert r["fin_years"] == [2022, 2023, 2024, 2025] and r["rev_hist"] == [36e9, 37.2e9, 40.8e9, 44.4e9]
        assert r["eps_hist"] == [2.0, 6.0, 3.0, 7.0], "EPS 막대도 시세 1주로"
        assert (r["fin_currency"], r["fin_fx"], r["eps_basis"]) == ("USD", "EUR", "implied")
        assert r["_ni_yoy"] == pytest.approx(133.33, abs=0.01) and r["_op_yoy"] == 100.0

    def test_SEC_에_있는_회사는_SEC_의_것(self):
        sec = 원천표("us_sec", {"SAP": {"revenue": 50e9, "earnings": 10e9, "equity": 60e9}})
        r = self._표({"us_sec": sec, "us_fin": 원천표("us_fin", {"SAP": _줄()})}).한줄("SAP")
        assert (r["revenue"], r["per"], r["pbr"]) == (50e9, 24.0, 4.0) and "fcf" not in r, "두 곳을 섞지 않는다"

    def test_SEC_에_있는_회사에는_최근_값만_얹는다(self):
        """SEC 묶음은 지난 회계연도 것이다 — PER 은 상세처럼 최근 1년으로, 4년 흐름·성장률은 SEC 의 회계연도끼리"""
        sec = 원천표("us_sec", {"SAP": {"revenue": 50e9, "earnings": 10e9, "earnings_prev": 8e9, "eps": 8.0, "equity": 60e9,
                                      "fin_years": [2024, 2025], "rev_hist": [40e9, 50e9], "eps_hist": [6.0, 8.0]},
                               "AAPL": {"revenue": 1.0, "earnings": 1.0, "eps": 1.0}})
        최근 = {"revenue_now": 60e9, "earnings_now": 12e9, "equity_now": 80e9, "op_income_now": 15e9, "shares_now": 1.2e9}
        r = self._표({"us_sec": sec, "us_fin": 원천표("us_fin", {"SAP": {**최근, "at": 1.0, "v": 2}})}).한줄("SAP")
        assert (r["revenue"], r["earnings"], r["eps"], r["per"]) == (60e9, 12e9, 10.0, 20.0)
        assert (r["pbr"], r["ps_ratio"], r["roe"], r["operating_margin"]) == (3.0, 4.0, 15.0, 25.0)
        assert r["fin_years"][-2:] == [2024, 2025] and r["eps_hist"][-2:] == [6.0, 8.0], "막대는 회계연도 것 그대로"
        assert (r["_ni_yoy"], r["_rev_yoy"]) == (25.0, 25.0), "최근 1년 ÷ 지지난해가 되면 안 된다"
        assert r[최근칸] == 1.0, "상세 화면이 이 줄의 PER 을 쓴다"
        옛 = self._표({"us_sec": sec}).한줄("SAP")
        assert (옛["eps"], 옛["per"], 옛["revenue"]) == (8.0, 25.0, 50e9) and 최근칸 not in 옛

    def test_장부를_어느_돈으로_쓰나(self, monkeypatch):
        """예상치가 어느 돈인지 안 적혀 오면 이것으로 가린다 — 카바처럼 종목별 야후 줄이 없는 달러 회사의 예상치가 비었다"""
        import asyncio

        from app.services.fundamentals import fundamentals_service as FS
        sec = 원천표("us_sec", {"SAP": {"revenue": 50e9, "earnings": 10e9}, "AAPL": {"revenue": 1.0}})
        def 줄(칸):
            r = self._표({"us_sec": sec, "us_fin": 원천표("us_fin", {"SAP": {**칸, "at": 1.0, "v": 2}, "AAPL": {"at": 1.0}})}).한줄("SAP")
            monkeypatch.setattr(S, "한종목", lambda 시장, 종목: r)
            return r, asyncio.run(FS.시세돈_장부인가("SAP", "US"))
        r, 달러 = 줄({"revenue_now": 6e10, "earnings_now": 1e10})
        assert (r["_장부돈"], 달러) == ("USD", True)
        r, 달러 = 줄({"revenue_now": 6e10, "earnings_now": 1e10, "fin_fx": "CNY"})
        assert (r["_장부돈"], 달러) == ("CNY", False) and "fin_fx" not in r, "4년 막대는 SEC 의 달러라 '환율로 바꿈' 이 아니다"
        r, 달러 = 줄({})
        assert "_장부돈" not in r and 달러 is False, "재무제표가 없던 줄은 모른다"

    def test_얹을_것이_없는_줄뿐이어도_그대로(self):
        sec = 원천표("us_sec", {"SAP": {"revenue": 50e9, "earnings": 10e9, "equity": 60e9}})
        r = self._표({"us_sec": sec, "us_fin": 원천표("us_fin", {"SAP": {"at": 1.0, "v": 2}})}).한줄("SAP")
        assert (r["revenue"], r["per"]) == (50e9, 24.0)

    def test_SEC_에_자산만_있으면_야후_것(self):
        sec = 원천표("us_sec", {"SAP": {"assets": 1.0, "dps": 9.0}, "AAPL": {"revenue": 1.0}})
        r = self._표({"us_sec": sec, "us_fin": 원천표("us_fin", {"SAP": _줄()})}).한줄("SAP")
        assert r["revenue"] == 44.4e9 and r["dividend_yield"] == 1.5

    def test_SEC_를_아직_못_받았어도_채운다(self):
        r = self._표({"us_sec": None, "us_fin": 원천표("us_fin", {"SAP": _줄()})}).한줄("SAP")
        assert r["per"] == 28.57

    def test_재무제표가_없던_종목뿐이면_그대로(self):
        표 = self._표({"us_sec": None, "us_fin": 원천표("us_fin", {"SAP": {"at": 1.0, "v": 1}})})
        assert "per" not in 표.한줄("SAP") and "revenue" not in 표.한줄("SAP")

    def test_종목별_야후_줄이_있으면_그_값이_먼저(self):
        풍부 = [{"symbol": "SAP", "price": 200.0, "market_cap": 240e9, "per": 25.0, "revenue": 46e9, "earnings": 9e9}]
        r = self._표({"us_fin": 원천표("us_fin", {"SAP": _줄()})}, 풍부=풍부).한줄("SAP")
        assert (r["per"], r["revenue"]) == (25.0, 46e9) and r["roe"] == 15.56, "최근 1년 실적이 먼저, 빈 칸만 연간으로"

    def test_다른_종류_주식도_그_회사의_재무로(self):
        기초 = [{"symbol": "BBD", "price": 3.0, "market_cap": 30e9, "name_en": "Banco Bradesco Sa", "country": "Brazil"},
                {"symbol": "BBDO", "price": 3.0, "market_cap": 30e9, "name_en": "Banco Bradesco Sa", "country": "Brazil"}]
        표 = self._표({"us_fin": 원천표("us_fin", {"BBD": _줄()})}, 기초)
        assert 표.한줄("BBDO")["revenue"] == 표.한줄("BBD")["revenue"] == 44.4e9


class Test_주당_주식수:
    """시가총액은 회사의 모든 지분인데 순이익·자본은 상장사 몫이거나, 공시 뒤에 주식이 늘어난 회사. 실제 값이다(2026-12-24)"""

    def _줄(self, 가격, 지금주, 순이익, 자본, 전체, 공시주, 외국=None):
        sec = 원천표("us_sec", {"X": {"revenue": 1e9, "earnings": 순이익, "foreign": 외국}, "Y": {"revenue": 1.0}})
        최근 = {"revenue_now": 1e9, "earnings_now": 순이익, "equity_now": 자본, "equity_all_now": 전체, "shares_now": 공시주}
        기초 = [{"symbol": "X", "price": 가격, "market_cap": 가격 * 지금주, "country": "United States"}]
        return 만들기("US", 기초, [], {"us_sec": sec, "us_fin": 원천표("us_fin", {"X": {**최근, "at": 1.0}})}).한줄("X")

    @pytest.mark.parametrize("이름,가격,지금주,순이익,자본,전체,공시주,eps,pbr", [
        ("인터랙티브브로커스 — 창업자 지분이 상장사 밖에", 81.74, 1704e6, 1177e6, 6215e6, 23251e6, 453e6, 2.5982, 5.96),
        ("스카이웍스 — 공시 뒤 합병", 78.61, 235e6, 172e6, 5710e6, 5710e6, 149e6, 1.1544, 2.05),
        ("메드라인 — 배가 1.5 로 떨어져도 남의 몫이 크면 공시 때", 41.79, 1316e6, 560e6, 11800e6, 19350e6, 877e6, 0.6385, 3.11),
        ("키네틱 — 자본이 음수여도 남의 몫은 안다", 58.82, 163e6, 206e6, -1360e6, 1000e6, 81e6, 2.5432, None),
    ])
    def test_공시_때의_주식_수로(self, 이름, 가격, 지금주, 순이익, 자본, 전체, 공시주, eps, pbr):
        r = self._줄(가격, 지금주, 순이익, 자본, 전체, 공시주)
        assert r["eps"] == eps and r.get("pbr") == pbr, 이름
        assert r["market_cap"] == round(가격 * 지금주) and r["ps_ratio"] == pytest.approx(가격 * 지금주 / 1e9, abs=0.006), \
            "매출은 회사 전체의 것이다 — PSR 은 시가총액으로"

    @pytest.mark.parametrize("이름,가격,지금주,순이익,자본,전체,공시주,외국", [
        ("애플 — 자사주를 사들여 조금 준 곳", 341.04, 14.53e9, 132e9, 112e9, 112e9, 14.69e9, None),
        ("조금 는 곳", 10.0, 1.2e9, 1e9, 5e9, 5e9, 1e9, None),
        ("ADR 1주 = 1/3주", 10.04, 558e6, 740e6, 4210e6, 4210e6, 186e6, None),
        ("3대 1로 쪼개고 합병까지 한 곳(사이타임)", 159.55, 91e6, 26.6e6, 3500e6, 3500e6, 26.6e6, None),
        ("ADR 2주 = 원주 3주(아이후이서우)", 5.0, 225e6, 60e6, 520e6, 520e6, 150e6, None),
        ("공시 뒤에 2대 1로 쪼갠 곳", 50.0, 200e6, 500e6, 2e9, 2e9, 100e6, None),
        ("버크셔 B — 공시는 A 주로 센다", 587.28, 2091e6, 77e9, 761e9, 763e9, 1.4189e6, None),
        ("남의 몫이 커도 100배를 넘으면 세는 단위가 다른 것", 20.0, 300e6, 90e6, 1e9, 2e9, 1.5e6, None),
        ("ADR 1주 = 원주 5주(TSMC)", 344.17, 5186e6, 76e9, 212e9, 213e9, 25932e6, 1.0),
        ("원주로 센 해외 회사", 10.0, 2e9, 1e9, 5e9, 9e9, 1.2e9, 1.0),
    ])
    def test_지금_주식_수로(self, 이름, 가격, 지금주, 순이익, 자본, 전체, 공시주, 외국):
        r = self._줄(가격, 지금주, 순이익, 자본, 전체, 공시주, 외국)
        assert r["eps"] == round(순이익 / 지금주, 4) and r["pbr"] == round(가격 * 지금주 / 자본, 2), 이름


class Test_주요_종목의_야후_줄:
    """종목별 야후 줄(주요 종목 318곳)이 준 배수가 엉뚱하거나 묵었을 때"""

    def _표(self, 풍부, 재무, 최근=None):
        sec = 원천표("us_sec", {"X": {"revenue": 100.0, "earnings": 50.0, "eps": 5.0, "equity": 200.0, **재무}})
        원천 = {"us_sec": sec, **({"us_fin": 원천표("us_fin", {"X": {**최근, "at": 1.0}})} if 최근 else {})}
        return 만들기("US", [], [{"symbol": "X", "price": 100.0, "market_cap": 1000.0, **풍부}], 원천).한줄("X")

    def test_미국_회사도_엉뚱한_PBR_은_낸_값으로(self):
        """버크셔 B 의 PBR 이 0.001배였다 — 야후가 B 주 시세를 A 주의 주당 장부가로 나눈 것이다"""
        최근 = {"earnings_now": 60.0, "equity_now": 210.0, "revenue_now": 100.0}
        r = self._표({"pbr": 0.001, "ps_ratio": 0.5}, {}, 최근)
        assert (r["pbr"], r["ps_ratio"]) == (4.76, 10.0)
        r = self._표({"pbr": 5.1, "ps_ratio": 9.0}, {}, 최근)
        assert (r["pbr"], r["ps_ratio"]) == (5.1, 9.0), "가까우면 야후 것"
        r = self._표({"pbr": 0.001, "ps_ratio": 0.5}, {})
        assert (r["pbr"], r["ps_ratio"]) == (0.001, 0.5), "지난 회계연도의 자본·매출로는 덮지 않는다"
        assert self._표({"pbr": -3.0}, {}, 최근)["pbr"] == -3.0, "자본잠식은 상태다"

    def test_적자인데_남은_PER_은_비운다(self):
        assert "per" not in self._표({"per": 166.6, "eps": -0.76}, {}), "쿠팡이 EPS −0.76 에 PER 166배였다"
        assert self._표({"per": 20.0, "eps": 5.0}, {})["per"] == 20.0

    def test_요약이_두_주_넘게_묵으면_최근_재무로_낸_값이_먼저(self):
        묵은 = {"per": 30.0, "eps": 3.3, "pbr": 6.0, "revenue": 90.0, "forward_per": 15.0}
        최근 = {"earnings_now": 60.0, "equity_now": 250.0, "revenue_now": 120.0}
        r = self._표({**묵은, "info_at": time.time() - 요약_묵음 - 60}, {}, 최근)
        assert (r["per"], r["eps"], r["pbr"], r["revenue"], r["forward_per"]) == (16.67, 6.0, 4.0, 120.0, 15.0)
        for 때 in ({"info_at": time.time() - 요약_묵음 + 600}, {}):
            r = self._표({**묵은, **때}, {}, 최근)
            assert (r["per"], r["eps"], r["pbr"], r["revenue"]) == (30.0, 3.3, 6.0, 90.0), \
                "요약이 새것이면(또는 온 때를 모르면) 요약 — 이쪽 재무는 발표보다 몇 주 늦다"
        r = self._표({**묵은, "info_at": 1.0}, {})
        assert (r["per"], r["eps"]) == (30.0, 3.3), "최근 재무가 없으면 지난 회계연도로 덮지 않는다"


class Test_시가총액:
    """운영: 인포시스 4조 5,250억 '달러'(루피)로 2위, 발레 2,450억 '달러'(헤알) — 재무제표는 달러로 적어서 장부 돈으로는 못
    가린다. 대시보드 순위는 나스닥 주식 수 × 시세와 견줘 맞았다"""

    def _미국(self):
        return [{"symbol": s, "price": 100.0, "market_cap": m, "country": "United States"}
                for s, m in (("AAPL", 5e12), ("GOOG", 4.5e12), ("MSFT", 4e12), ("BIG", 9e11))]

    def test_제_나라_돈으로_온_시가총액은_주식수로_바로잡는다(self):
        기초 = self._미국() + [
            {"symbol": "INFY", "price": 11.7, "market_cap": 4.525e12, "country": "India"},
            {"symbol": "VALE", "price": 9.7, "market_cap": 245e9, "country": "Brazil"},
            {"symbol": "SAP", "price": 200.0, "market_cap": 240e9, "country": "Germany"},
            {"symbol": "NOCO", "price": 10.0, "market_cap": 100e9}]
        표 = 만들기("US", 기초, [], {"us_shares": {"INFY": 4.15e9, "VALE": 4.27e9, "SAP": 1.23e9, "BIG": 1e8,
                                              "NOCO": 1e8}})
        assert 표.한줄("INFY")["market_cap"] == round(4.15e9 * 11.7)
        assert 표.한줄("VALE")["market_cap"] == round(4.27e9 * 9.7)
        assert 표.한줄("SAP")["market_cap"] == 240e9, "맞는 값은 그대로(닻과 조금 다르다)"
        assert 표.한줄("BIG")["market_cap"] == 9e11, "미국 회사는 보지 않는다 — 나스닥 목록이 틀릴 때도 있다"
        assert 표.한줄("NOCO")["market_cap"] == 100e9, "나라를 모르면 두다"
        assert 표.시총바꿈 == {"INFY": "닻", "VALE": "닻"}
        assert [r["symbol"] for r in 표.결과({}, "", "market_cap", True, 0, 3)[0]] == ["AAPL", "GOOG", "MSFT"]

    def test_나스닥_주식수가_엉뚱하면_재무가_맞는_쪽(self):
        """닻이 엉뚱하게 작은 회사(나스닥 목록이 틀렸다) — 매출의 1% 도 안 되는 시가총액은 아니다"""
        기초 = self._미국() + [{"symbol": "SAP", "price": 200.0, "market_cap": 240e9, "country": "Germany"}]
        표 = 만들기("US", 기초, [], {"us_shares": {"SAP": 1e6}, "us_fin": 원천표("us_fin", {"SAP": _줄()})})
        assert 표.한줄("SAP")["market_cap"] == 240e9 and 표.시총바꿈 == {}

    def test_고친_시가총액으로_배수를_낸다(self):
        기초 = self._미국() + [{"symbol": "INFY", "price": 11.7, "market_cap": 4.525e12, "country": "India"}]
        달러장부 = sources.연간재무_줄(_값("USD", TotalRevenue={"2026-03-31": 19.8e9}, NetIncome={"2026-03-31": 3.3e9}),
                                  date(2026, 12, 24))
        r = 만들기("US", 기초, [], {"us_shares": {"INFY": 4.15e9},
                                  "us_fin": 원천표("us_fin", {"INFY": 달러장부})}).한줄("INFY")
        assert r["per"] == 14.71 and r["ps_ratio"] == 2.45, "4.5조 달러로 나누면 PER 1,371배다"


@pytest.fixture
def 서비스():
    S.비우기()
    S._원천_읽음[0] = True
    yield S
    S.비우기()


class Test_돌아가며_받기:
    def _준비(self, monkeypatch, 물음, 못받음=()):
        monkeypatch.setattr(sources, "야후_연간재무", lambda 심볼들: 물음.append(list(심볼들)) or {
            s: _줄(at=time.time()) for s in 심볼들 if s not in 못받음})
        monkeypatch.setattr(sources, "미국_업종", lambda 심볼들: {})
        기초 = [{"symbol": s, "price": 10.0, "market_cap": m, "name_en": 이름, "country": "Germany"} for s, m, 이름 in (
            ("AAPL", 9e12, "Apple"), ("SAP", 3e11, "SAP SE"), ("NVO", 2e11, "Novo Nordisk"), ("SKHY", 1.5e11, "SK hynix"),
            ("ASML", 1.2e11, "ASML"), ("SONY", 1e11, "Sony"), ("BAC-PL", 9e10, "Bank of America 7.25% Preferred Stock"),
            ("KB", 5e10, "KB Financial"))]
        S._넣기("us_sec", {"rows": {"AAPL": {"revenue": 1.0, "earnings": 1.0}, "KB": {"assets": 5.0}}}, time.time())
        S._표["US"] = 만들기("US", 기초, [{"symbol": "ASML", "price": 10.0, "revenue": 4e10}], S._원천_모음())
        monkeypatch.setattr(S, "재무_한번", 2)
        monkeypatch.setattr(S, "재무_상위", 0)

    def test_상위_종목은_SEC_에_있어도_최근_값을_받는다(self, monkeypatch, 서비스):
        """TSMC 는 종목별 야후 줄이 있다고 건너뛰어 PBR 66.67배가 바로잡히지 않았다"""
        물음: list = []
        self._준비(monkeypatch, 물음)
        monkeypatch.setattr(S, "재무_상위", 5)
        monkeypatch.setattr(S, "재무_한번", 20)
        monkeypatch.setattr(sources, "최근값만", lambda 줄: {"earnings_now": 줄["earnings"]})
        값 = S._돌아가며_받기("us_fin")
        assert 물음 == [["AAPL", "SAP", "NVO", "ASML", "SONY", "KB"]], "상위 다섯은 있어도, 그 밖은 빈 곳만(우선주·국내 ADR 은 빼고)"
        assert set(값["rows"]["AAPL"]) == {"earnings_now", "fin_years", "rev_hist", "ni_hist", "at", "v"}, \
            "SEC 에 있는 회사는 최근 값과 네 해 흐름만 든다(메모리)"
        assert "rev_hist" in 값["rows"]["ASML"] and "rev_hist" in 값["rows"]["SAP"], "SEC 에 없는 회사는 통째로"

    def test_빈_회사만_시가총액_큰_것부터(self, monkeypatch, 서비스):
        물음: list = []
        self._준비(monkeypatch, 물음)
        for _ in range(2):
            S._넣기("us_fin", S._돌아가며_받기("us_fin"), time.time())
        assert 물음 == [["SAP", "NVO"], ["SONY", "KB"]], \
            "SEC(애플)·야후 줄(ASML)이 있는 곳, 국내 원주로 채우는 SK하이닉스, 우선주는 묻지 않는다"
        assert S._돌아가며_받기("us_fin") is None and len(물음) == 2, "다 물었으면 이레 동안 묻지 않는다"

    def test_받아_채운_회사는_이레_뒤에_다시(self, monkeypatch, 서비스):
        물음: list = []
        self._준비(monkeypatch, 물음)
        S._넣기("us_fin", S._돌아가며_받기("us_fin"), time.time())
        S._표["US"] = 만들기("US", [{"symbol": "SAP", "price": 10.0, "market_cap": 3e11}], [], S._원천_모음())
        assert S._표["US"].한줄("SAP")["revenue"] and S._돌아가며_받기("us_fin") is None
        S._원천["us_fin"].loc["SAP", "at"] -= S.재무_수명
        S._돌아가며_받기("us_fin")
        assert 물음[-1] == ["SAP"], "제가 채운 값 때문에 '이미 찬 곳' 으로 보고 다시는 안 물으면 안 된다"

    def test_한_번_못_받은_종목은_이레가_아니라_몇_시간_뒤에(self, monkeypatch, 서비스):
        물음: list = []
        self._준비(monkeypatch, 물음, 못받음={"NVO"})
        값 = S._돌아가며_받기("us_fin")
        남은 = 값["rows"]["NVO"]["at"] + S.재무_수명 - time.time()
        assert 0 < 남은 <= 6 * 3600 + 1 and 값["rows"]["SAP"]["at"] > time.time() - 5

    def test_판이_오르면_곧바로_다시_받는다(self, monkeypatch, 서비스):
        물음: list = []
        self._준비(monkeypatch, 물음)
        S._넣기("us_fin", S._돌아가며_받기("us_fin"), time.time())
        monkeypatch.setitem(S._줄판들, "us_fin", sources.야후재무_판 + 1)
        assert S._돌아가며_받기("us_fin")["rows"]["SAP"]["v"] == sources.야후재무_판 + 1 and 물음[-1] == ["SAP", "NVO"]

    def test_1분마다_도는_원천에_들어_있다(self):
        assert S.원천들["us_fin"][0] == "US_FIN" and S.원천들["us_fin"][3] == "US"
        assert "us_fin" in S._표가_필요 and "us_fin" in S._원천_모음()
        assert list(S.원천들).index("us_sec") < list(S.원천들).index("us_fin"), "SEC 를 받은 뒤에 빈 곳을 가린다"


class Test_상세_재무제표:
    def test_종목별로_못_받으면_스크리닝과_같은_숫자로(self, 서비스):
        from app.services.fundamentals.fundamentals_service import 일괄_재무
        S._넣기("us_sec", {"rows": {"AAPL": {"revenue": 1.0}, "NVO": {"assets": 7.0}}}, 1.0)
        S._넣기("us_fin", {"rows": {"SAP": _줄(), "GAB": {"at": 1.0, "v": 1},
                                 "TM": {**_줄(), "fin_year": 2026, "fin_years": [2025, 2026], "rev_hist": [1, 2],
                                        "ni_hist": [1, 2]}}}, 1.0)
        줄 = S.재무_원천줄("US", "SAP")
        assert 줄["_출처"] == "야후" and 줄["_끝해"] == 2025, "회사마다 제 마지막 해(토요타는 2026년)"
        연간 = 일괄_재무("US", 줄)["annual"]
        assert [r["period"] for r in 연간] == ["2022", "2023", "2024", "2025"]
        assert 연간[-1]["revenue"] == 44.4e9 and 연간[-1]["net_income"] == 8.4e9 and 연간[-1]["free_cf"] == 9.6e9
        assert S.재무_원천줄("US", "GAB") is None and S.재무_원천줄("US", "AAPL")["_출처"] == "SEC"
        assert S.재무_원천줄("US", "NVO")["_출처"] == "SEC", "야후에도 없으면 있는 것이라도"

    def test_SEC_에_자산만_있으면_야후_것(self, 서비스):
        S._넣기("us_sec", {"rows": {"SAP": {"assets": 7.0}}}, 1.0)
        S._넣기("us_fin", {"rows": {"SAP": _줄()}}, 1.0)
        assert S.재무_원천줄("US", "SAP")["revenue"] == 44.4e9
