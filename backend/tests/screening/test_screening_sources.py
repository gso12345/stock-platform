"""스크리닝 — 비던 지표를 받아 오는 곳들: 베타 · 연간 재무 · 묶음 호가 · ETF 정보, 그리고 남기는 꼴.

사용자: "스크리닝에 안나오는 지표 없도록 해줘". 종목마다 야후 상세를 묻는 주요 종목 몇백 곳 밖은 예상 PER·PEG·EV/EBITDA·순부채·
유동비율·베타가 60~100% 비어 있었다(운영 확인). 한 번에 수십 종목씩 묻는 길과 종목마다 요청 하나로 되는 길로 나머지를 채운다.
"""
import time
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from app.services.market.price_fetcher.naver_stocks import 네이버차트_읽기
from app.services.screening import prices, quotes, statements, store
from app.services.screening import service as S
from app.services.screening.table.build import 만들기
from app.services.screening.table.history import 원천표


def _초(해, 달, 날, 시=0) -> int:
    return int(datetime(해, 달, 날, 시, tzinfo=timezone.utc).timestamp())


class Test베타:
    """야후 요약과 같은 셈(다섯 해 월 수익률) — 국내는 코스피에 견준다"""

    지수 = {100 + i: v for i, v in enumerate([100, 104, 101, 107, 103, 110, 108, 115, 111, 118, 121, 117, 125, 130])}

    def _종목(self, 배: float) -> dict[int, float]:
        달들, 값 = sorted(self.지수), {100: 50.0}
        for 앞, 뒤 in zip(달들, 달들[1:]):
            값[뒤] = 값[앞] * (1 + 배 * (self.지수[뒤] / self.지수[앞] - 1))
        return 값

    def test_지수가_움직인_만큼의_몇_배인가(self):
        assert prices.베타_셈(self._종목(1.5), self.지수) == (1.5, 13)
        assert prices.베타_셈(self._종목(-0.4), self.지수) == (-0.4, 13)

    def test_견줄_달이_열두_달이_안_되면_달_수만(self):
        종목 = self._종목(1.5)
        짧은 = {달: v for 달, v in 종목.items() if 달 >= 105}
        assert prices.베타_셈(짧은, self.지수) == (None, 8)
        del 종목[107]                                         # 거래가 멈춘 달 — 그 앞뒤 두 짝이 빠진다
        assert prices.베타_셈(종목, self.지수) == (None, 11)

    def test_국내는_멈췄던_종목이_튄_달을_뺀다(self, monkeypatch):
        """STX — 감자한 뒤 야후가 월별 시세를 안 고쳐 한 달에 116배로 뛰었고, 베타가 −114.9 로 나왔다(운영)"""
        감자 = {달: v * (116 if 달 >= 110 else 1) for 달, v in self._종목(1.5).items()}
        지수 = {**self.지수, 114: 128, 115: 133}
        감자 |= {114: 감자[113] * (1 + 1.5 * (128 / 130 - 1)), 115: 감자[113] * (1 + 1.5 * (128 / 130 - 1)) * (1 + 1.5 * (133 / 128 - 1))}
        assert abs(prices.베타_셈(감자, 지수)[0]) > 20
        assert prices.베타_셈(감자, 지수, prices.국내_튄달) == (1.5, 14), "그 한 달만 빠진다"
        assert prices.베타_셈({달: 1 / v for 달, v in 감자.items()}, 지수, prices.국내_튄달)[1] == 14, "거꾸로 준 달도"
        물음: dict = {}
        monkeypatch.setattr(prices, "_베타들", lambda 심볼들, 지수, 모자란것=None, 튄달=None: 물음.update({지수: 튄달}) or {})
        prices.국내_베타({"011810": "KOSPI"})
        prices.미국_베타(["SBET"])
        assert 물음 == {prices.국내지수: prices.국내_튄달, prices.미국지수: None}, "미국은 실제로 한 달에 스무 배 뛰는 종목이 있다"

    def test_월봉은_그_거래소의_달_첫날_0시다(self):
        """서울의 9월 봉은 UTC 로 8월 31일 15시다 — 8월로 읽으면 지수와 한 달씩 어긋난다"""
        assert prices._달마다([(_초(2026, 8, 31, 15), 10.0), (_초(2026, 9, 1), 11.0)]) == {2026 * 12 + 9: 11.0}
        assert prices._달마다([(_초(2026, 9, 1, 4), 3.0), (_초(2026, 9, 25, 20), 4.0)]) == {2026 * 12 + 9: 4.0}, "그달의 마지막 값"

    def test_지수를_못_받으면_아무것도_안_낸다(self, monkeypatch):
        async def 없음(심볼들, **kw):
            return {}
        monkeypatch.setattr("app.services.market.price_fetcher.fetch_yf_closes", 없음)
        assert prices.미국_베타(["AAPL"]) == {}

    def test_베타는_스무닷새_동안_그대로_두고_묵은_것과_새_종목만_묻는다(self):
        지금, 물음 = time.time(), []
        있던 = pd.DataFrame({"rsi": [50.0] * 3, "beta": [1.1, 0.9, None], "months": [60.0, 60.0, 5.0],
                           "beta_at": [지금 - 86400, 지금 - 30 * 86400, 지금 - 86400]}, index=["새것", "묵은것", "짧은것"])

        def 묻기(심볼들):
            물음.extend(심볼들)
            return {"묵은것": {"beta": 0.95, "months": 60}}
        받음 = {s: {"rsi": 40.0} for s in ("새것", "묵은것", "짧은것", "처음")}
        S._베타_잇기(받음, 있던, 묻기)
        assert 물음 == ["묵은것", "처음"]
        assert (받음["새것"]["beta"], 받음["묵은것"]["beta"]) == (1.1, 0.95)
        assert "beta" not in 받음["짧은것"] and 받음["짧은것"]["months"] == 5.0, "빈 값(NaN)은 옮기지 않는다"
        assert 받음["처음"] == {"rsi": 40.0}, "못 받은 것은 때를 안 적어 다음에 다시 묻는다"

    def test_유난히_큰_베타는_묵지_않았어도_다시_묻는다(self):
        """감자한 종목의 튄 베타가 스무닷새 동안 남지 않게 — 빈 값과 보통 값은 그대로 둔다"""
        지금, 물음 = time.time(), []
        있던 = pd.DataFrame({"beta": [-114.9, 1.2, None], "months": [60.0, 60.0, 5.0], "beta_at": [지금 - 60] * 3}, index=["튄것", "보통", "짧은것"])
        받음 = {s: {"rsi": 40.0} for s in 있던.index}
        S._베타_잇기(받음, 있던, lambda 심볼들: 물음.extend(심볼들) or {"튄것": {"beta": 2.33, "months": 59}})
        assert 물음 == ["튄것"] and 받음["튄것"]["beta"] == 2.33 and 받음["보통"]["beta"] == 1.2


def test_네이버_차트는_종가가_있는_날만_오래된_날부터():
    j = [{"localDate": "20261224", "closePrice": 1200}, {"localDate": "20261223", "closePrice": "1,180"},
         {"localDate": "20261222", "closePrice": 0}, {"localDate": "2026", "closePrice": 5}, "엉뚱한 것"]
    assert 네이버차트_읽기(j) == [(_초(2026, 12, 23), 1180.0), (_초(2026, 12, 24), 1200.0)]
    assert 네이버차트_읽기({"code": "X"}) == []


def _재무(연간: dict, 최근: dict | None = None, 분기: dict | None = None, 돈: str = "KRW") -> dict:
    """{칸: {날: 값}} → 골라받기 꼴({항목: {날: (값, 돈)}})"""
    return {앞 + 이름: {날: (float(v), 돈) for 날, v in 값.items()}
            for 앞, 칸들 in (("annual", 연간), ("trailing", 최근 or {}), ("quarterly", 분기 or {})) for 이름, 값 in 칸들.items()}


class Test연간_재무:
    오늘 = date(2026, 12, 24)
    네해 = ["2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31"]

    def test_EBITDA_는_영업이익_더하기_감가상각비(self):
        """야후가 따로 적는 EBITDA 는 지분법 이익 같은 영업 밖의 돈까지 든다 — 종목 상세(야후 요약)의 EV/EBITDA 와 어긋난다"""
        줄 = statements.연간재무_줄(_재무(
            {"TotalRevenue": dict(zip(self.네해, [80, 90, 100, 110])), "NetIncome": {"2025-12-31": 9},
             "OperatingIncome": {"2025-12-31": 12}, "NormalizedEBITDA": {"2025-12-31": 40},
             "ReconciledDepreciation": {"2025-12-31": 5}},
            {"TotalRevenue": {"2026-09-30": 120}, "NetIncome": {"2026-09-30": 10}, "OperatingIncome": {"2026-09-30": 14},
             "ReconciledDepreciation": {"2026-09-30": 6}, "NormalizedEBITDA": {"2026-09-30": 44}}), self.오늘, 바꿀="KRW")
        assert (줄["ebitda"], 줄["ebitda_now"]) == (17, 20)
        assert "dep" not in 줄 and "dep_now" not in 줄

    @pytest.mark.parametrize("최근상각, 낸값", [(8, 22), (6, 24)])
    def test_최근_감가상각비가_지난해의_7할도_안_되면_덜_읽은_것이라_지난해_것을(self, 최근상각, 낸값):
        """한국타이어 — 야후의 최근 1년 감가상각비 2,410억(지난해 1조 3,828억)이면 EV/EBITDA 가 두 배로 뛴다"""
        줄 = statements.연간재무_줄(_재무(
            {"TotalRevenue": {"2025-12-31": 100}, "NetIncome": {"2025-12-31": 9}, "OperatingIncome": {"2025-12-31": 12},
             "ReconciledDepreciation": {"2025-12-31": 10}},
            {"TotalRevenue": {"2026-09-30": 120}, "NetIncome": {"2026-09-30": 10}, "OperatingIncome": {"2026-09-30": 14},
             "ReconciledDepreciation": {"2026-09-30": 최근상각}}), self.오늘, 바꿀="KRW")
        assert 줄["ebitda_now"] == 낸값

    def test_국내_영업이익은_회사가_적어_낸_것이_먼저_해외는_야후_것이_먼저(self):
        """에스원 — 야후의 최근 1년 영업이익 5,462억, 회사가 적은 것 2,064억(종목 상세의 재무제표도 이것이다)"""
        값 = _재무({"TotalRevenue": {"2025-12-31": 100}, "NetIncome": {"2025-12-31": 9},
                  "OperatingIncome": {"2025-12-31": 30}, "TotalOperatingIncomeAsReported": {"2025-12-31": 12}})
        assert statements.연간재무_줄(값, self.오늘, 바꿀="KRW")["op_income"] == 12
        달러 = {k: {날: (v, "USD") for 날, (v, _) in 줄.items()} for k, 줄 in 값.items()}
        assert statements.연간재무_줄(달러, self.오늘)["op_income"] == 30

    def test_둘을_나누거나_빼는_칸은_한때의_것끼리(self):
        """유동자산만 최근 분기 것이고 유동부채는 지난해 것이면 유동비율이 거짓이 된다"""
        줄 = statements.연간재무_줄(_재무(
            {"TotalRevenue": {"2025-12-31": 100}, "NetIncome": {"2025-12-31": 9}, "CurrentAssets": {"2025-12-31": 50},
             "CurrentLiabilities": {"2025-12-31": 25}, "TotalAssets": {"2025-12-31": 200}},
            분기={"CommonStockEquity": {"2026-06-30": 80, "2026-09-30": 90}, "CurrentLiabilities": {"2026-06-30": 40},
                "CurrentAssets": {"2026-06-30": 60, "2026-09-30": 70}}), self.오늘, 바꿀="KRW")
        assert 줄["equity_now"] == 90
        assert (줄["cur_assets_now"], 줄["cur_liab_now"]) == (60, 40)

    def test_재무상태표는_있는데_빚_줄만_없으면_빚이_0(self):
        """야후는 0 인 줄을 빼고 준다 — 빚 없는 회사의 순부채가 '모름' 으로 비었다"""
        줄 = statements.연간재무_줄(_재무(
            {"TotalRevenue": {"2025-12-31": 100}, "NetIncome": {"2025-12-31": 9}, "TotalAssets": {"2025-12-31": 200},
             "CashAndCashEquivalents": {"2025-12-31": 30}}), self.오늘, 바꿀="KRW")
        assert (줄["debt"], 줄["cash"]) == (0, 30)

    def test_반년마다_결산하는_리츠는_둘을_더해야_한_해다(self):
        """한화리츠 — 야후는 반년치를 '연간' 이라 준다. 그대로 두면 매출이 반 토막이고 해마다 두 줄이 선다"""
        끝들 = ["2024-04-30", "2024-10-31", "2025-04-30", "2025-10-31", "2026-04-30", "2026-10-31"]
        assert statements._회계연도들(끝들) == [끝들[0:2], 끝들[2:4], 끝들[4:6]]
        줄 = statements.연간재무_줄(_재무(
            {"TotalRevenue": dict(zip(끝들, [10, 11, 12, 13, 14, 15])), "NetIncome": dict(zip(끝들, [1, 2, 3, 4, 5, 6])),
             "CommonStockEquity": {"2026-10-31": 70}},
            {"TotalRevenue": {"2026-11-30": 15}, "NetIncome": {"2026-11-30": 6}}), self.오늘, 바꿀="KRW")
        assert (줄["fin_years"], 줄["rev_hist"], 줄["ni_hist"]) == ([2024, 2025, 2026], [21, 25, 29], [3, 7, 11])
        assert (줄["revenue"], 줄["earnings"], 줄["earnings_prev"], 줄["equity"], 줄["half"]) == (29, 11, 7, 70, 1.0)
        assert "revenue_now" not in 줄, "그 회사의 '최근 1년' 은 마지막 반년치다"

    def test_결산월을_바꾼_회사의_짧은_해는_견주지_않는다(self):
        # 사이에 낀 짧은 해(2024년 상반기 여섯 달) — 그 뒤만. 맨 끝의 짧은 해 — 빼고(최근 1년 값이 그 뒤를 맡는다)
        assert statements._회계연도들(["2022-12-31", "2023-12-31", "2024-06-30", "2025-06-30"]) == [["2025-06-30"]]
        assert statements._회계연도들(["2023-12-31", "2024-12-31", "2025-06-30"]) == [["2023-12-31"], ["2024-12-31"]]
        assert statements._회계연도들(["2025-12-31"]) == [["2025-12-31"]]

    def test_국내는_거래소로_야후_종목을_짓고_코드로_돌려준다(self, monkeypatch):
        물음: list = []

        def 가짜(심볼들, **kw):
            물음.append((sorted(심볼들), kw["바꿀"]))
            return {s: {"revenue": 1, "at": 1.0} for s in 심볼들}
        monkeypatch.setattr(statements, "야후_연간재무", 가짜)
        받음 = statements.국내_연간재무({"005930": "KOSPI", "247540": "KOSDAQ GLOBAL", "199290": "KONEX", "999990": None})
        assert 물음 == [(["005930.KS", "199290.KQ", "247540.KQ"], "KRW")]
        assert set(받음) == {"005930", "247540", "199290"}


class Test묶음_호가:
    def test_예상_EPS_와_최근_EPS_배당(self):
        q = {"symbol": "KO", "regularMarketPrice": 70.0, "epsForward": 3.2, "epsTrailingTwelveMonths": 2.9,
             "dividendYield": 2.91, "trailingAnnualDividendYield": 0.0285}
        assert quotes.호가_읽기(q) == {"dividend_yield": 2.91, "forward_eps": 3.2, "eps": 2.9}

    def test_주가보다_몇_배_큰_EPS_는_틀린_값이다(self):
        """주식을 수백 대 1 로 합친 작은 회사 — 야후가 옛 주식 수로 센 EPS(주가 1.2달러에 −880달러)를 준다"""
        assert quotes.호가_읽기({"regularMarketPrice": 1.2, "epsTrailingTwelveMonths": -880.0, "epsForward": -0.4}) \
            == {"dividend_yield": 0.0, "forward_eps": -0.4}

    @pytest.mark.parametrize("돈, 예상, 지난, 남는것", [
        ("KZT", 6803.44, 11.25, {"eps": 11.25}),                              # 카스피 — 예상만 텡게로 온다
        ("TRY", 4.31, -0.47, {"eps": -0.47}),
        ("TWD", 23.42, 15.43, {"forward_eps": 23.42, "eps": 15.43}),          # TSMC — 달러로 온다
        ("USD", 60.0, 50.0, {"forward_eps": 60.0, "eps": 50.0}),              # 미국 회사는 PER 이 두 배 밑이어도 그대로
        (None, 60.0, 50.0, {"forward_eps": 60.0, "eps": 50.0})])
    def test_장부가_달러가_아닌_회사의_그_나라_돈_EPS_는_버린다(self, 돈, 예상, 지난, 남는것):
        주가 = 89.75 if 돈 != "TRY" else 1.7
        q = {"regularMarketPrice": 주가, "epsForward": 예상, "epsTrailingTwelveMonths": 지난, "financialCurrency": 돈}
        assert quotes.호가_읽기(q) == {"dividend_yield": 0.0, **남는것}
        assert "financialCurrency" in quotes._주식칸.split(","), "묻지 않으면 안 온다"

    def test_배당은_앞으로_1년_없으면_지난_1년_둘_다_없으면_0(self):
        assert quotes._배당률({"dividendYield": 0, "trailingAnnualDividendYield": 0.0312}) == 3.12
        assert quotes._배당률({"trailingAnnualDividendYield": 0.0}) == 0.0
        assert quotes._배당률({}) == 0.0

    def test_열쇠가_막히면_받은_데까지만(self, monkeypatch):
        부름: list = []

        def 가짜(심볼들, 칸들):
            부름.append(len(심볼들))
            return None if len(부름) > 1 else [{"symbol": s, "regularMarketPrice": 10.0, "epsForward": 1.0} for s in 심볼들]
        monkeypatch.setattr("app.services.market.price_fetcher.yahoo_quotes._fetch_yf_quotes_authed_sync", 가짜)
        받음 = quotes.미국_묶음호가([f"S{i}" for i in range(150)])
        assert 부름 == [60, 60] and len(받음) == 60, "60종목에 요청 하나, 막히면 그만 묻는다"
        assert 받음["S0"]["forward_eps"] == 1.0 and 받음["S0"]["at"] > 0
        assert isinstance(받음, quotes.덜받음), "나머지는 못 물어본 것이다"
        부름[:] = [0] * 5
        monkeypatch.setattr("app.services.market.price_fetcher.yahoo_quotes._fetch_yf_quotes_authed_sync", lambda 심볼들, 칸들: [])
        assert not isinstance(quotes.미국_묶음호가(["S1"]), quotes.덜받음), "답은 왔는데 그 종목이 없는 것이다"

    def test_ETF_의_PER_총보수_순자산(self):
        q = {"symbol": "SPY", "trailingPE": 27.123, "netExpenseRatio": 0.0945, "netAssets": 6.7e11, "dividendYield": 1.12}
        assert quotes.ETF호가_읽기(q) == {"dividend_yield": 1.12, "per": 27.12, "expense_ratio": 0.0945, "net_assets": 6.7e11}
        assert quotes.ETF호가_읽기({"symbol": "GLD", "trailingPE": None, "netExpenseRatio": 0.4}) \
            == {"dividend_yield": 0.0, "expense_ratio": 0.4}, "금 ETF 는 이익이 없어 PER 도 없다"

    def test_국내_ETF_의_총보수와_분배율(self):
        assert quotes.국내ETF정보_읽기({"etfKeyIndicator": {"totalFee": 0.0068, "dividendYieldTtm": 1.234}}) \
            == {"expense_ratio": 0.0068, "dividend_yield": 1.23}
        assert quotes.국내ETF정보_읽기({"etfKeyIndicator": {"totalFee": "0.15", "dividendYieldTtm": None}}) == {"expense_ratio": 0.15}
        assert quotes.국내ETF정보_읽기({"etfKeyIndicator": None}) == {} == quotes.국내ETF정보_읽기(None)

    def test_업종은_바로_그_종목의_것만(self):
        j = {"quotes": [{"symbol": "ABCD", "sector": "Energy"}, {"symbol": "ABC", "sector": "Technology", "industry": "Semiconductors"}]}
        assert quotes.업종_읽기(j, "ABC") == {"sector": "Technology", "industry": "Semiconductors"}
        assert quotes.업종_읽기(j, "ABCE") == {} == quotes.업종_읽기({"quotes": [{"symbol": "ABC"}]}, "ABC")


class 가짜야후목록:
    """httpx.Client 자리에 — {목록: 종목들}. 거기 없는 목록은 404. 몇째 — 이만큼 답한 뒤부터 429"""

    def __init__(self, 목록들: dict[str, list[dict]], 몇째: int = 10 ** 6):
        self.목록들, self.몇째, self.물음 = 목록들, 몇째, []

    def __call__(self, **kw):
        assert "Mozilla" in kw["headers"]["User-Agent"]
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url, params):
        assert url == quotes._목록길 and params["count"] == 250
        목록, 앞 = params["scrIds"], params["start"]
        self.물음.append((목록, 앞))
        전부 = self.목록들.get(목록)
        코드 = 429 if len(self.물음) > self.몇째 else 404 if 전부 is None else 200
        몸 = {"finance": {"result": [{"total": len(전부 or ()), "quotes": (전부 or [])[앞:앞 + 250]}]}}
        return SimpleNamespace(status_code=코드, json=lambda: 몸)


def _목록종목(이름: str, 몇: int, 갈래: str = "EQUITY") -> list[dict]:
    return [{"symbol": f"{이름}{i}", "quoteType": 갈래, "regularMarketPrice": 10.0, "epsForward": 1.0, "trailingPE": 9.0} for i in range(몇)]


class Test분류별_목록:
    """야후가 열쇠 없이 주는 목록 — 열쇠가 막힌 동안에도 해외 예상 PER 과 ETF 의 PER·총보수가 온다"""

    @pytest.fixture(autouse=True)
    def _틈없이(self, monkeypatch):
        monkeypatch.setattr(quotes, "_목록틈", 0)

    def _놓기(self, monkeypatch, *a) -> 가짜야후목록:
        가짜 = 가짜야후목록(*a)
        monkeypatch.setattr("httpx.Client", 가짜)
        return 가짜

    def test_쪽마다_끝까지_갈래에_맞는_것만(self, monkeypatch):
        가짜 = self._놓기(monkeypatch, {"ms_technology": _목록종목("T", 600), "small_cap_stocks": _목록종목("S", 3) + _목록종목("F", 2, "ETF")})
        받음 = quotes.미국_목록호가()
        assert [앞 for 목록, 앞 in 가짜.물음 if 목록 == "ms_technology"] == [0, 250, 500]
        assert len(받음) == 603 and "F0" not in 받음, "주식 목록에 섞인 ETF 는 뺀다"
        assert {k: v for k, v in 받음["T599"].items() if k != "at"} == {"forward_eps": 1.0, "dividend_yield": 0.0} and 받음["T599"]["at"] > 0
        assert not isinstance(받음, quotes.덜받음) and {목록 for 목록, _ in 가짜.물음} == set(quotes._주식목록), "없어진 목록은 건너뛴다"

    def test_ETF_목록에서는_PER_과_총보수(self, monkeypatch):
        가짜 = self._놓기(monkeypatch, {"etf": [{"symbol": "VGT", "quoteType": "ETF", "trailingPE": 25.571, "netExpenseRatio": 0.09},
                                            {"symbol": "BND", "quoteType": "ETF", "netExpenseRatio": 0.03}, {"symbol": "KO", "quoteType": "EQUITY"}]})
        받음 = quotes.미국_ETF목록()
        assert (받음["VGT"]["per"], 받음["VGT"]["expense_ratio"]) == (25.57, 0.09) and "per" not in 받음["BND"] and "KO" not in 받음
        assert {목록 for 목록, _ in 가짜.물음} == set(quotes._ETF목록)

    def test_막히면_거기서_그치고_받은_것은_쓴다(self, monkeypatch):
        from app.core import health
        가짜 = self._놓기(monkeypatch, {목록: _목록종목(목록, 300) for 목록 in quotes._주식목록}, 3)
        받음 = quotes.미국_목록호가()
        assert len(가짜.물음) == 4 and len(받음) == 550 and isinstance(받음, quotes.덜받음)
        assert "429" in {s["name"]: s for s in health.snapshot()}[quotes.이름_주식목록]["detail"]
        self._놓기(monkeypatch, {}, 0)
        assert quotes.미국_목록호가() == {} and isinstance(quotes.미국_목록호가(), quotes.덜받음)

    def test_모양이_다르면_빈_것(self):
        for j in (None, [], {}, {"finance": None}, {"finance": {"result": None}}, {"finance": {"result": [None]}}):
            assert quotes.목록_읽기(j) == ([], 0)


class Test핀허브_예상PER:
    @pytest.fixture
    def 핀허브(self, monkeypatch):
        from app.core.cache import cache
        from app.core.config import settings
        from app.services.market.finnhub_service import FinnhubService
        답들, 물음 = {}, []

        def 가짜(self, 길, params=None):
            물음.append((길, params["symbol"]))
            if 길 == "/stock/profile2":
                return 200, {"DDS": {"country": "US", "name": "Dillard's"}}.get(params["symbol"], {})
            답 = 답들.get(params["symbol"], (200, {"metric": {}}))
            return 답 if isinstance(답, tuple) else (200, {"metric": {"forwardPE": 답}})
        cache.clear()
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "시험키")
        monkeypatch.setattr(FinnhubService, "_get_상태", 가짜)
        yield 답들, 물음
        cache.clear()

    def test_예상_PER_을_시세로_나눠_예상_EPS_로(self, 핀허브):
        """EPS 로 들고 있어야 시세가 움직일 때 PER 도 따라간다"""
        답들, 물음 = 핀허브
        답들.update(INTC=36.93, NEWCO=-12.0, ODD=0.01)
        받음 = quotes.미국_예상PER({"INTC": 57.07, "NEWCO": 24.0, "ODD": 9.0, "NOBODY": 5.0})
        assert (받음["INTC"]["forward_eps"], 받음["NEWCO"]["forward_eps"]) == (1.5454, -2.0)
        assert "forward_eps" not in 받음["ODD"], "한 주 이익이 주가의 100배일 수는 없다"
        assert 받음["NOBODY"].keys() == {"at"}, "추정이 없다는 것도 답이다 — 다시 안 묻게 적어 둔다"
        assert len(물음) == 4 and not isinstance(받음, quotes.덜받음)

    @pytest.mark.parametrize("답", [(429, {"error": "API limit reached."}), (0, {}), (200, {"error": "x"}), (200, [])])
    def test_한도에_걸리면_그치고_나머지는_못_물은_것으로(self, 핀허브, 답):
        답들, 물음 = 핀허브
        답들.update(A1=10.0, A2=답)
        받음 = quotes.미국_예상PER({"A1": 20.0, "A2": 20.0, "A3": 20.0})
        assert list(받음) == ["A1"] and [s for _길, s in 물음] == ["A1", "A2"]
        assert isinstance(받음, quotes.덜받음)

    def test_나라를_모르는_종목은_나라도_같이(self, 핀허브):
        """나스닥 목록에 나라가 없는 종목(운영에서 4%)은 '국가: 미국' 으로 거르면 안 나왔다"""
        답들, 물음 = 핀허브
        답들.update(DDS=20.0, BAM=25.0, AAPL=30.0)
        받음 = quotes.미국_예상PER({"DDS": 600.0, "BAM": 50.0, "AAPL": 300.0}, {"DDS", "BAM"})
        assert (받음["DDS"]["country"], 받음["DDS"]["forward_eps"]) == ("US", 30.0)
        assert "country" not in 받음["BAM"] and "country" not in 받음["AAPL"]
        assert [s for 길, s in 물음 if 길 == "/stock/profile2"] == ["DDS", "BAM"], "아는 종목은 안 묻는다"

    def test_종목_상세가_방금_받아_둔_것은_다시_안_묻는다(self, 핀허브):
        from app.core.cache import cache
        cache.set("fh:metrics:AAPL", {"forward_per": 32.0}, 3600)
        assert quotes.미국_예상PER({"AAPL": 320.0})["AAPL"]["forward_eps"] == 10.0 and 핀허브[1] == []

    def test_키가_없으면_안_묻는다(self, 핀허브, monkeypatch):
        from app.core.config import settings
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "")
        assert quotes.미국_예상PER({"AAPL": 320.0}) == {} and 핀허브[1] == []


class Test해외_ETF_총보수:
    @pytest.fixture
    def 네이버(self, monkeypatch):
        import httpx
        답들, 받은 = {}, []

        def 처리(req):
            코드 = req.url.path.rsplit("/", 2)[-2]
            받은.append(코드)
            assert req.url.path.endswith("/operation") and req.headers["Referer"] == "https://stock.naver.com/"
            return 답들.get(코드) or httpx.Response(404, json={})
        진짜 = httpx.AsyncClient
        monkeypatch.setattr(httpx, "AsyncClient", lambda **k: 진짜(transport=httpx.MockTransport(처리), headers=k["headers"]))
        return 답들, 받은

    def test_코드의_꼬리를_짐작해_묻는다(self, 네이버):
        import httpx
        답들, 받은 = 네이버
        답들.update({"SPY": httpx.Response(200, json={"grossExpenseRatio": "0.089999900"}),
                   "QQQ.O": httpx.Response(200, json={"grossExpenseRatio": "0.186743700"}),
                   "SCHD.K": httpx.Response(200, json={"grossExpenseRatio": "0.059835600"}),
                   "ZNEW.K": httpx.Response(200, json={"grossExpenseRatio": "0.000000000"})})
        받음 = quotes.미국_ETF보수({"SPY": "NYSE ARCA", "QQQ": "NASDAQ", "SCHD": "NYSE ARCA", "ZNEW": "", "GONE": ""})
        assert {s: v.get("expense_ratio") for s, v in 받음.items()} == {
            "SPY": 0.09, "QQQ": 0.1867, "SCHD": 0.0598, "ZNEW": None, "GONE": None}, "0 은 아직 모르는 것이다"
        assert sorted(받은) == ["GONE", "GONE.K", "GONE.O", "QQQ.O", "SCHD.K", "SPY", "ZNEW.K"]
        assert not isinstance(받음, quotes.덜받음)

    def test_막히면_못_물은_것으로(self, 네이버):
        import httpx
        답들, _ = 네이버
        답들.update({"SPY": httpx.Response(200, json={"grossExpenseRatio": "0.09"}), "SCHD.K": httpx.Response(429)})
        받음 = quotes.미국_ETF보수({"SPY": "", "SCHD": ""})
        assert list(받음) == ["SPY"] and isinstance(받음, quotes.덜받음)
        assert quotes.미국_ETF보수({}) == {}


class Test남기는_꼴:
    """돌아가며 받는 원천은 줄마다 칸 이름을 되풀이하지 않게 칸별로 남긴다(같은 자료가 몇 배 작다)"""

    def test_칸별로_남긴_것을_도로_읽으면_같은_표(self):
        df = pd.DataFrame({"revenue": [3.0e11, None, 1.5], "fin_fx": [None, "TWD", None], "v": [3.0, 3.0, 3.0],
                           "없는칸": [None, None, None]}, index=["AAA", "TSM", "CCC"])
        남긴 = store.칸별로(df)
        assert 남긴["cols"]["revenue"] == [300000000000, None, 1.5] and "없는칸" not in 남긴["cols"]
        도로 = store.표로(남긴)
        assert list(도로.index) == ["AAA", "TSM", "CCC"] and 도로.loc["TSM", "fin_fx"] == "TWD"
        assert 도로["revenue"].isna().tolist() == [False, True, False] and 도로.loc["CCC", "revenue"] == 1.5

    def test_서버가_다시_떠도_칸별로_남긴_것과_예전_꼴을_다_읽는다(self, monkeypatch):
        새꼴 = {"at": 5.0, **store.칸별로(pd.DataFrame({"beta": [1.2, None], "at": [5.0, 5.0]}, index=["AAA", "BBB"]))}
        옛꼴 = {"at": 4.0, "rows": {"005930": {"beta": 0.8, "at": 4.0}}}
        남긴것 = {"US_PX": 새꼴, "KR_PX": 옛꼴}
        monkeypatch.setattr(store, "읽기", lambda 열쇠: (남긴것.get(열쇠), 1.0))
        S.비우기()
        try:
            S._원천_불러오기()
            assert S._원천["us_px"].loc["AAA", "beta"] == 1.2 and pd.isna(S._원천["us_px"].loc["BBB", "beta"])
            assert S._원천["kr_px"].loc["005930", "beta"] == 0.8
        finally:
            S.비우기()

    def test_조금씩_받은_것은_쌓였을_때만_남긴다(self, monkeypatch):
        남김: list = []
        monkeypatch.setattr(store, "남기기", lambda 열쇠, 값: 남김.append((열쇠, sorted(값), 값["idx"])))
        S.비우기()
        try:
            S._원천["us_q"] = pd.DataFrame({"eps": [1.0]}, index=["KO"])
            S._쌓임["us_q"] = [S._남길수, time.time()]
            S._남기기("us_q", {"at": 7.0, "rows": {}})
            S._쌓임["us_q"][0] = 10
            S._남기기("us_q", {"at": 8.0, "rows": {}})
            assert 남김 == [("US_Q", ["at", "cols", "idx"], ["KO"])], "쌓인 것이 적으면 다음에 남긴다"
        finally:
            S.비우기()


class Test무엇을_물을까:
    def test_국내_재무는_우선주와_거래소를_모르는_종목에_안_묻는다(self):
        표 = 만들기("KR", [{"symbol": "005930", "price": 1.0, "market_cap": 9.0, "exchange": "KOSPI"},
                         {"symbol": "005935", "price": 1.0, "market_cap": 5.0, "exchange": "KOSPI"},
                         {"symbol": "123455", "price": 1.0, "market_cap": 4.0, "exchange": "KOSDAQ"},
                         {"symbol": "199290", "price": 1.0, "market_cap": 3.0, "exchange": "KONEX"},
                         {"symbol": "888880", "price": 1.0, "market_cap": 2.0}], [], {})
        assert S._안물을것("kr_fin", 표, {}) == {"005935", "888880"}, "보통주가 표에 없는 우선주 꼴 코드(123455)는 묻는다"
        assert S._안물을것("kr_px", 표, {}) == {"888880"}, "우선주의 시세·베타는 제 것이다"
        assert S._안물을것("us_q", 표, {}) == set()

    def test_ETF_정보는_국내는_네이버_해외는_야후에(self, monkeypatch):
        물음: dict = {}
        monkeypatch.setattr(S.sources, "국내_ETF정보", lambda c: 물음.update(국내=c) or {x: {"expense_ratio": 0.1} for x in c})
        monkeypatch.setattr(S.sources, "미국_ETF정보", lambda c: 물음.update(해외=c) or {x: {"expense_ratio": 0.2} for x in c})
        표 = 만들기("ETF", [{"symbol": "SPY", "price": 600.0, "market": "ETF"}, {"symbol": "069500", "price": 4e4, "market": "KR"}], [], {})
        받음 = S._종목들_받기("etf_info", ["SPY", "069500"], 표)
        assert 물음 == {"국내": ["069500"], "해외": ["SPY"]}
        assert (받음["SPY"]["expense_ratio"], 받음["069500"]["expense_ratio"]) == (0.2, 0.1)
        monkeypatch.setattr(S.sources, "미국_ETF정보", lambda c: S.sources.덜받음())
        assert isinstance(S._종목들_받기("etf_info", ["SPY", "069500"], 표), S.sources.덜받음)

    def test_야후_열쇠가_쉬는_동안_ETF_정보는_국내_것만(self, monkeypatch):
        """안 그러면 못 받는 해외 ETF 가 차례마다 앞에 뽑혀 국내 ETF 의 총보수가 뒤에서 기다린다"""
        표 = 만들기("ETF", [{"symbol": "SPY", "price": 600.0, "market": "ETF"}, {"symbol": "069500", "price": 4e4, "market": "KR"}], [], {})
        assert S._안물을것("etf_info", 표, {}) == set()
        monkeypatch.setattr(S.yahoo_crumb, "쉬는중인가", lambda: True)
        assert S._안물을것("etf_info", 표, {}) == {"SPY"}

    @pytest.fixture
    def 큰표(self, monkeypatch):
        """원천이 다 빈 해외 표와 ETF 표(400종목씩) — 목록·묶음을 부른 것이 차례로 물음에"""
        S.비우기()
        물음: list = []
        for 시장, 앞 in (("US", "S"), ("ETF", "E")):
            S._표[시장] = 만들기(시장, [{"symbol": f"{앞}{i}", "price": 10.0, "market_cap": 1e9 - i, "market": 시장} for i in range(400)], [], {})
        for 칸, 묶음 in (("us_q", "미국_묶음호가"), ("etf_info", "미국_ETF정보")):
            monkeypatch.setattr(S.sources, 묶음, lambda 심볼들, 칸=칸: 물음.append((칸, 심볼들)) or {s: {"per": 1.0, "at": 1.0} for s in 심볼들})
        yield 물음
        S.비우기()

    @pytest.mark.parametrize("칸, 앞, 목록", [("us_q", "S", "미국_목록호가"), ("etf_info", "E", "미국_ETF목록")])
    def test_비었을_때는_분류별_목록으로_한꺼번에_나머지만_묶음으로(self, 큰표, monkeypatch, 칸, 앞, 목록):
        """묶음 300종목씩이면 해외 예상 PER 이 다 차는 데 몇 시간이고, 그것도 야후 열쇠가 있을 때의 일이다"""
        받은 = {f"{앞}{i}": {"forward_eps": 1.0, "at": 5.0} for i in range(390)} | {"OTCX": {"forward_eps": 2.0, "at": 5.0}}
        monkeypatch.setattr(S.sources, 목록, lambda: 큰표.append(목록) or dict(받은))
        r = S._돌아가며_받기(칸)
        assert 큰표 == [목록] and len(r["rows"]) == 390 and "OTCX" not in r["rows"], "우리 표에 없는 종목은 안 담는다"
        assert r["rows"][f"{앞}0"] == {"forward_eps": 1.0, "at": 5.0, "v": S._줄판들[칸]}
        assert S._쌓임[칸][0] == 390, "DB 에 남길 때를 센다"
        S._넣기(칸, r, 5.0)
        S._돌아가며_받기(칸, 빈것만=True)
        assert 큰표[1:] == [(칸, [f"{앞}{i}" for i in range(390, 400)])], "목록에 없는 종목은 '없다' 가 아니라 따로 묻는다"

    def test_목록은_하루에_한_번_막혔으면_한_시간_뒤에_다시(self, 큰표, monkeypatch):
        답들 = [S.sources.덜받음(), {"S0": {"at": 5.0}}]
        monkeypatch.setattr(S.sources, "미국_목록호가", lambda: 큰표.append("목록") or 답들.pop(0))
        assert len(S._돌아가며_받기("us_q")["rows"]) == 300 and [큰표[0], len(큰표[1][1])] == ["목록", 300], "못 받으면 묶음으로 묻는다"
        S._돌아가며_받기("us_q")
        assert 큰표.count("목록") == 1 and S.목록_쉼 - 60 < S._목록때["us_q"] - time.time() <= S.목록_쉼
        S._목록때["us_q"] = 0.0
        assert set(S._돌아가며_받기("us_q")["rows"]) == {"S0"} and S._목록때["us_q"] - time.time() > S.목록_간격 - 60

    def test_몇_곳_안_남아도_야후_열쇠가_쉬는_동안에는_목록으로(self, 큰표, monkeypatch):
        """목록은 날마다 드는 종목이 달라 남은 곳도 며칠 안에 찬다 — 묶음으로만 기다리면 야후가 열쇠를 줄 때까지 빈다"""
        def 받은(몇: int):
            return 원천표("etf_info", {f"E{i}": {"at": time.time(), "v": S._줄판들["etf_info"]} for i in range(몇)})
        monkeypatch.setattr(S.sources, "미국_ETF목록", lambda: 큰표.append("목록") or {"E399": {"per": 9.0, "at": 5.0}})
        S._원천["etf_info"] = 받은(398)
        S._돌아가며_받기("etf_info")
        assert 큰표 == [("etf_info", ["E398", "E399"])], "열쇠가 있으면 묶음으로 묻는 것이 빠르다"
        monkeypatch.setattr(S.yahoo_crumb, "쉬는중인가", lambda: True)
        assert set(S._돌아가며_받기("etf_info")["rows"]) == {"E399"} and 큰표[1:] == ["목록"]
        S._원천["etf_info"] = 받은(400)
        S._목록때.clear()
        assert S._돌아가며_받기("etf_info") is None and 큰표[1:] == ["목록"], "받을 것이 없으면 목록도 안 부른다"

    def test_전_종목이_차기_전의_표로는_목록을_안_받는다(self, 큰표, monkeypatch):
        """서버가 막 뜬 뒤의 몇백 줄짜리 표로 받으면 나중에 든 종목은 다음 날까지 빈다"""
        monkeypatch.setattr(S.sources, "미국_목록호가", lambda: 큰표.append("목록") or {})
        S._목록전_표.add("US")
        S._돌아가며_받기("us_q")
        assert [무엇 for 무엇, *_ in 큰표] == ["us_q"]

    def test_대신_묻는_원천은_야후가_안_준_곳만(self):
        """핀허브 예상 PER·네이버 총보수 — 종목마다 요청 하나라 야후가 이미 준 곳에는 안 묻는다. 제가 채운 것은 수명이 지나면 다시"""
        S.비우기()
        try:
            표 = 만들기("US", [{"symbol": s, "price": 10.0, "market_cap": 9.0, "name_en": 이름} for s, 이름 in (
                ("YHOO", "Yahoo Row"), ("QUOT", "Quote Row"), ("MINE", "Mine"), ("NONE", "None"), ("PRD", "Abc Corp 6.5% Preferred Stock"))],
                [{"symbol": "YHOO", "forward_eps": 1.0}], {"us_fh": 원천표("us_fh", {"MINE": {"forward_eps": 2.0}})})
            S._원천["us_q"] = 원천표("us_q", {"QUOT": {"forward_eps": 3.0}, "NONE": {"eps": 1.0}})
            assert S._안물을것("us_fh", 표, {"MINE": 1.0}) == {"YHOO", "QUOT", "PRD"}
            표.df["country"] = 표.df.index.map({"QUOT": "미국", "MINE": "미국"})
            assert S._안물을것("us_fh", 표, {"MINE": 1.0}) == {"QUOT", "PRD"}, "예상 PER 은 알아도 나라를 모르면 묻는다"
            표 = 만들기("ETF", [{"symbol": "SPY", "price": 600.0, "market": "ETF"}, {"symbol": "VOO", "price": 600.0, "market": "ETF"},
                              {"symbol": "069500", "price": 4e4, "market": "KR"}], [],
                     {"etf_info": 원천표("etf_info", {"SPY": {"expense_ratio": 0.0945}})})
            assert S._안물을것("etf_fee", 표, {}) == {"SPY", "069500"}
        finally:
            S.비우기()

    def test_예상_PER_은_표의_시세로_총보수는_거래소로_묻는다(self, monkeypatch):
        물음: list = []
        monkeypatch.setattr(S.sources, "미국_예상PER", lambda 시세들, 나라없음: 물음.append(시세들) or {})
        monkeypatch.setattr(S.sources, "미국_ETF보수", lambda 거래소들: 물음.append(거래소들) or {})
        S._종목들_받기("us_fh", ["AAA"], 만들기("US", [{"symbol": "AAA", "price": 12.5, "market_cap": 9.0}], [], {}))
        S._종목들_받기("etf_fee", ["QQQ", "XYZ"], 만들기("ETF", [{"symbol": "QQQ", "price": 6.0, "market": "ETF", "exchange": "NASDAQ"},
                                                             {"symbol": "XYZ", "price": 6.0, "market": "ETF"}], [], {}))
        assert 물음 == [{"AAA": 12.5}, {"QQQ": "NASDAQ", "XYZ": ""}]

    def test_한_번_안_나라는_다시_받아도_그대로(self, monkeypatch):
        물음: list = []
        monkeypatch.setattr(S.sources, "미국_예상PER", lambda 시세들, 나라없음: 물음.append(나라없음) or {s: {"at": 9.0} for s in 시세들})
        S.비우기()
        try:
            S._원천["us_fh"] = 원천표("us_fh", {"DDS": {"at": 1.0, "country": "US"}})
            기초 = [{"symbol": s, "price": 10.0, "market_cap": 9.0, "country": 나라} for s, 나라 in (("DDS", None), ("BAM", None), ("AAPL", "United States"))]
            표 = 만들기("US", 기초, [], {"us_fh": S._원천["us_fh"]})
            assert 표.보일줄("DDS")["country"] == "미국"
            받음 = S._종목들_받기("us_fh", ["DDS", "BAM", "AAPL"], 표)
            assert 물음 == [{"BAM"}] and 받음["DDS"] == {"at": 9.0, "country": "US"} and 받음["BAM"] == {"at": 9.0}
        finally:
            S.비우기()

    def test_묻다가_막히면_못_물은_종목을_물은_것으로_안_친다(self, monkeypatch):
        """예전엔 야후 열쇠가 중간에 막히면 남은 종목까지 '물었는데 없다' 로 적혀, 하루 동안 '자료 없음' 이라 보이고 다시 안 물었다"""
        S.비우기()
        try:
            S._표["US"] = 만들기("US", [{"symbol": s, "price": 1.0, "market_cap": 9.0} for s in ("AAA", "BBB")], [], {})
            온것 = {"AAA": {"forward_eps": 1.0, "at": time.time()}}
            monkeypatch.setattr(S.sources, "미국_묶음호가", lambda 심볼들: S.sources.덜받음(온것))
            assert set(S._돌아가며_받기("us_q")["rows"]) == {"AAA"}
            monkeypatch.setattr(S.sources, "미국_묶음호가", lambda 심볼들: dict(온것))
            assert set(S._돌아가며_받기("us_q")["rows"]) == {"AAA", "BBB"}, "답은 왔는데 없는 종목은 물은 것이다"
        finally:
            S.비우기()

    def test_스무_곳씩_자주_오는_원천은_모아서_표를_새로_짓게(self):
        """표 한 번 짓는 데 약한 서버로 몇 초다 — 50초마다 온 것마다 새로 지으면 네 시간 동안 표만 짓는다"""
        S.비우기()
        try:
            판 = S._원천판[0]
            for i in range(9):
                S._넣기("us_fh", {"rows": {f"S{i}{j}": {"at": 1.0} for j in range(20)}}, 1.0)
            assert S._원천판[0] == 판 and len(S._원천["us_fh"]) == 180
            S._넣기("us_fh", {"rows": {f"T{j}": {"at": 1.0} for j in range(20)}}, 1.0)
            S._넣기("us_fh", {"rows": {f"U{j}": {"at": 1.0} for j in range(20)}}, 1.0)
            assert S._원천판[0] == 판 + 1, "이백 곳이 모이면 한 번"
            S._넣기("us_q", {"rows": {"S1": {"at": 1.0}}}, 1.0)
            assert S._원천판[0] == 판 + 2, "다른 원천은 올 때마다"
        finally:
            S.비우기()

    @pytest.mark.parametrize("키, 묻나", [("", False), ("시험키", True)])
    def test_핀허브_키가_없으면_예상_PER_원천을_안_맡긴다(self, monkeypatch, 키, 묻나):
        from app.core.config import settings
        맡김: list = []
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", 키)
        monkeypatch.setattr(S, "원천_받기", True)
        monkeypatch.setattr(S, "_일_맡기기", lambda 칸, 빈것만=False: 맡김.append(칸))
        monkeypatch.setitem(S._표, "US", 만들기("US", [{"symbol": "AAA", "price": 1.0}], [], {}))
        S._원천_챙기기("US")
        assert ("us_fh" in 맡김) is 묻나 and "us_q" in 맡김

    def test_재무를_한_번_못_받은_종목은_이레가_아니라_여섯_시간_뒤에_다시(self, monkeypatch):
        """이레에 한 번 묻는 원천이다 — 한 번 못 받았다고 이레를 비워 두면 그 칸이 까닭도 없이 '—' 로 남는다"""
        monkeypatch.setattr(S.sources, "국내_연간재무", lambda 거래소: {"005930": {"revenue": 1.0, "at": time.time()}})
        S.비우기()
        try:
            S._표["KR"] = 만들기("KR", [{"symbol": s, "price": 1.0, "market_cap": 9.0, "exchange": "KOSPI"}
                                     for s in ("005930", "000660")], [], {})
            값 = S._돌아가며_받기("kr_fin")
            다시 = 값["rows"]["000660"]["at"] + S.재무_수명 - time.time()
            assert 6 * 3600 - 60 < 다시 <= 6 * 3600
            assert 값["rows"]["000660"]["v"] == statements.야후재무_판, "판도 적는다 — 안 그러면 맨 앞에 다시 뽑힌다"
        finally:
            S.비우기()


def test_원천표는_야후_재무의_네_해_흐름을_해마다_칸으로_편다():
    """줄마다 목록을 들면 7천 줄에 몇 MB 다 — 펴 두면 숫자 칸이라 작고 합칠 때 빠르다"""
    df = 원천표("kr_fin", {"005930": {"fin_years": [2024, 2025], "rev_hist": [1.0, None], "ni_hist": [3.0, 4.0], "revenue": 2.0}})
    assert {c: df.loc["005930", c] for c in df.columns} == {"revenue": 2.0, "rev@2024": 1.0, "ni@2024": 3.0, "ni@2025": 4.0}
