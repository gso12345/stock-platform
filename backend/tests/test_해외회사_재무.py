"""SEC 묶음 자료에 없는 해외 회사 — 연간 재무를 야후에서 채우고, 제 나라 돈으로 온 시가총액을 가린다.

사용자: "스크리닝 지표가 아예 안나오는 종목이 있어". 운영을 재 보니(2026-12-24) 해외 상위 2천 곳 가운데 해외 회사 387곳의
204곳(SAP·노보노디스크·소니·HSBC·셸 …)이 PER·PBR 도 매출도 비어 있었다 — 국제회계기준으로 적는 회사는 SEC frames 에 없다.
그리고 인포시스가 시가총액 4.5조 '달러'(루피)로 애플 다음 2위였다.
"""
import time
from datetime import date

import pytest

from app.services.market import 야후재무
from app.services.screening import service as S
from app.services.screening import sources
from app.services.screening.table import 만들기, 원천표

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
        기초 = [{"symbol": s, "price": 10.0, "market_cap": m, "name_en": 이름, "country": "Germany"} for s, m, 이름 in (
            ("AAPL", 9e12, "Apple"), ("SAP", 3e11, "SAP SE"), ("NVO", 2e11, "Novo Nordisk"), ("SKHY", 1.5e11, "SK hynix"),
            ("ASML", 1.2e11, "ASML"), ("SONY", 1e11, "Sony"), ("BAC-PL", 9e10, "Bank of America 7.25% Preferred Stock"),
            ("KB", 5e10, "KB Financial"))]
        S._넣기("us_sec", {"rows": {"AAPL": {"revenue": 1.0, "earnings": 1.0}, "KB": {"assets": 5.0}}}, time.time())
        S._표["US"] = 만들기("US", 기초, [{"symbol": "ASML", "price": 10.0, "revenue": 4e10}], S._원천_모음())
        monkeypatch.setattr(S, "재무_한번", 2)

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
        S._원천["us_fin_rows"]["SAP"]["at"] -= S.재무_수명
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
