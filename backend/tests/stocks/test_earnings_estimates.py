"""실적 예상치와 '못 받음' 을 가르는 규칙(2026-12-23).

 1  예상치의 이름 — yfinance 1.x 의 calendar 는 'Earnings Average'·'Revenue Average' 다. 예전 이름('EPS Estimate')으로
    찾아 운영에서 EPS·매출 예상이 늘 비었다(GitHub Actions 에서 야후에 물어 확인).
 2  예상치의 돈 — 야후는 회사마다, 칸마다 다른 돈으로 준다. TSMC 의 다음 분기 EPS 는 5.16 **달러**인데 매출은 1.7조 **대만
    달러**다. 지금 환율로 달러로 바꿔 보이고, 환율을 못 받은 칸은 비운다(그 빈칸을 하루 동안 굳히지 않는다).
    어느 돈인지는 야후가 예상치와 함께 적어 준 것(실적 추정의 currency)을 보고,
    그것을 못 받은 때만 스크리닝 표의 장부 돈으로 가린다 — 늘 표만 보던 때는 서버가 막 뜬 뒤 몇 분 동안 표에 없는 종목의
    예상치가 통째로 빠졌다(운영에서 확인: 뜬 지 5분 뒤에도 CAVA·CELH·DUOL).
 3  야후가 답을 안 준 것(시한·막힘)은 '없는 종목' 이 아니다 — 한 시간이 아니라 1분만 기억한다.
"""
import asyncio
import datetime
import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api.routes.stocks import analyst as A
from app.core import fetchcache as F
from app.core.cache import cache
from app.main import app
from app.services.fundamentals import fundamentals_service as FS
from app.services.market import yahoo_financials as 야후재무
from app.services.screening import service as 스크리닝

_일정 = {"Earnings Date": [datetime.date(2027, 1, 14)], "Earnings Average": 5.1641, "Revenue Average": 1711868195920}


def _추정(eps=5.1641, eps돈="USD", 매출=1711868195920, 매출돈="TWD"):
    """야후 '실적 추정' 두 표 — 이번 분기(0q)와 다음 분기(+1q). 돈을 안 적어 주면 그 칸이 아예 없다(yfinance 가 그런다)"""
    def 표(값, 돈):
        d = pd.DataFrame({"avg": [값, 99.0], "numberOfAnalysts": [9, 9]}, index=pd.Index(["0q", "+1q"], name="period"))
        return d if 돈 is None else d.assign(currency=돈)
    return 표(eps, eps돈), 표(매출, 매출돈)


@pytest.fixture
def client():
    return TestClient(app)


def _남은초(ck: str) -> float:
    """빈손 표시가 몇 초 남았나. 없으면 0"""
    칸 = cache._store.get(f"{ck}:miss")
    return 0 if 칸 is None else 칸[1] - time.time()


@pytest.fixture
def 야후(monkeypatch):
    """야후가 준다고 치는 것. 예외를 넣으면 그 자리에서 터진다"""
    답 = {"일정": _일정, "의견": pd.DataFrame(), "목표": {}, "리포트": pd.DataFrame(), "줄": None, "부른수": 0,
         "추정": RuntimeError("막힘"), "추정부른수": 0, "표본수": 0}

    def 주기(칸):
        def 꺼내기(self):
            답["부른수"] += 1
            if isinstance(답[칸], Exception):
                raise 답[칸]
            return 답[칸]
        return property(꺼내기)

    def 추정주기(몇째):
        def 꺼내기(self):
            답["추정부른수"] += 1
            if isinstance(답["추정"], Exception):
                raise 답["추정"]
            return 답["추정"][몇째]
        return property(꺼내기)

    def 표에서(시장, 종목):
        답["표본수"] += 1
        return 답["줄"]

    종목 = type("종목", (), {
        "__init__": lambda self, *a, **k: None, "earnings": None, "calendar": 주기("일정"),
        "earnings_estimate": 추정주기(0), "revenue_estimate": 추정주기(1),
        "analyst_price_targets": 주기("목표"), "recommendations_summary": 주기("의견"), "upgrades_downgrades": 주기("리포트")})
    monkeypatch.setattr("yfinance.Ticker", 종목)
    monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (None, None))
    monkeypatch.setattr(FS, "_db_set", lambda *a, **k: None)
    monkeypatch.setattr(스크리닝, "한종목", 표에서)
    from app.services.market.finnhub_service import finnhub_service
    from app.services.market.yf_service.screening_scan import yf_service
    monkeypatch.setattr(yf_service, "get_fundamentals", lambda *a, **k: {})
    monkeypatch.setattr(finnhub_service, "get_price_target", lambda *a, **k: None)
    monkeypatch.setattr(finnhub_service, "get_recommendation_trends", lambda *a, **k: None)
    monkeypatch.setattr(finnhub_service, "get_next_earnings", lambda *a, **k: 답.get("핀허브") or {})
    monkeypatch.setattr(A, "해외_목표주가", lambda s: 답.get("네이버") or {})

    def 비우기():
        for s, m in (("ZES", "US"), ("005930", "KR")):
            for ck in (A.실적열쇠(s, m), A.투자의견열쇠(s, m)):
                cache.delete(ck)
                F.잊기(ck)
    비우기()
    yield 답
    비우기()


class Test예상치의_돈:
    """야후가 예상치와 함께 적어 준 돈으로 가린다"""

    def _받기(self, client, 시장="US", 종목="ZES"):
        return client.get(f"/api/v1/stocks/{시장}/{종목}/earnings").json()

    def test_서버가_막_떠_스크리닝_표가_없어도_보인다(self, client, 야후):
        야후["추정"] = _추정(2.91, "USD", 156576228620, "USD")
        답 = self._받기(client)
        assert (답["eps_estimate"], 답["revenue_estimate"]) == (2.91, 156576228620), "표를 기다리느라 예상치를 뺐다"
        assert 야후["표본수"] == 0, "야후가 돈을 적어 줬는데 표까지 봤다"
        assert set(답) == {"history", "upcoming", "eps_estimate", "revenue_estimate"}, "담는 쪽의 표시가 답에 샜다"

    def test_환율을_못_받은_칸만_뺀다(self, client, 야후):
        """TSMC — EPS 는 달러라 보이고, 매출은 대만 달러인데 바꿀 환율이 없어 뺀다"""
        야후["추정"] = _추정()
        야후["줄"] = {"fin_currency": "USD", "fin_fx": "TWD"}
        답 = self._받기(client)
        assert 답["eps_estimate"] == 5.1641 and 답["revenue_estimate"] is None
        assert 답["upcoming"] == ["2027-01-14"]

    @pytest.mark.parametrize("돈", ["EUR", "CHF", "CNY", "KRW"])
    def test_바꿀_환율이_없으면_표가_달러라고_해도_뺀다(self, client, 야후, 돈):
        야후["추정"] = _추정(0.29, 돈, 900772740, 돈)
        야후["줄"] = {"fin_currency": "USD"}
        답 = self._받기(client)
        assert 답["eps_estimate"] is None and 답["revenue_estimate"] is None
        assert 답["upcoming"] == ["2027-01-14"], "예상치를 빼면서 발표일까지 버렸다"

    def test_국내는_원화만(self, client, 야후):
        야후["추정"] = _추정(16346.678, "KRW", 221790976300000, "KRW")
        답 = self._받기(client, "KR", "005930")
        assert (답["eps_estimate"], 답["revenue_estimate"]) == (16346.678, 221790976300000)

    def test_국내에_상장한_해외_회사(self, client, 야후):
        야후["추정"] = _추정(0.5, "CNY", 900772740, "CNY")
        답 = self._받기(client, "KR", "005930")
        assert 답["eps_estimate"] is None and 답["revenue_estimate"] is None, "위안에 '₩' 를 붙이게 된다"

    def test_값은_추정_쪽이_먼저이고_빈_칸은_일정으로(self, client, 야후):
        """소니 — 일정의 EPS 는 비었는데 추정에는 있다. 두 값이 다르면 재무제표 탭의 예상 분기와 같은 추정 쪽을 쓴다"""
        야후["일정"] = {**_일정, "Earnings Average": None, "Revenue Average": 282485980}
        야후["추정"] = _추정(0.39418, "USD", None, "USD")
        답 = self._받기(client)
        assert 답["eps_estimate"] == 0.39418, "추정에만 있는 EPS 를 버렸다"
        assert 답["revenue_estimate"] == 282485980, "추정이 비었다고 일정에 있던 매출까지 버렸다"

    def test_이번_분기가_없는_추정은_모르는_것(self, client, 야후):
        야후["추정"] = (pd.DataFrame(), pd.DataFrame())
        assert self._받기(client)["eps_estimate"] is None, "어느 돈인지 모르는데 '$' 를 붙였다"

    def test_돈을_안_적어_줬으면_표로(self, client, 야후):
        야후["추정"] = _추정(2.9, None, 1.0e9, None)
        야후["줄"] = {"fin_currency": "USD"}
        답 = self._받기(client)
        assert (답["eps_estimate"], 답["revenue_estimate"]) == (2.9, 1.0e9)

    def test_일정도_예상치도_없는_종목에는_추정을_안_묻는다(self, client, 야후):
        야후["일정"] = {}
        assert self._받기(client)["upcoming"] == []
        assert 야후["추정부른수"] == 0, "실적이 없는 종목에 한 번 더 물었다"

    def test_다른_돈은_지금_환율로_바꿔_담는다(self, client, 야후, monkeypatch):
        """TSMC — 매출 1.7조 대만 달러 → 513억 달러"""
        담김 = []
        monkeypatch.setattr(FS, "_db_set", lambda 표, 종목, 시장, 값: 담김.append(값))
        monkeypatch.setattr(야후재무, "환율_달마다", lambda 돈, 바꿀: {("TWD", "USD"): [("2026-11-01", 0.031), ("2026-12-01", 0.03)],
                                                                  ("EUR", "USD"): [("2026-12-01", 1.07)]}[돈, 바꿀])
        야후["추정"] = _추정()
        답 = self._받기(client)
        assert (답["eps_estimate"], 답["revenue_estimate"]) == (5.1641, round(1711868195920 * 0.03)), "달러인 EPS 는 그대로"
        assert 담김[-1]["_판"] == A.실적판
        assert (담김[-1]["eps_currency"], 담김[-1]["revenue_currency"]) == ("USD", "USD"), "바꾼 뒤의 돈을 적는다"
        cache.delete(A.실적열쇠("ZES", "US"))
        야후["추정"] = _추정(6.1234, "EUR", 9_000_000_000, "EUR")
        답 = self._받기(client)
        assert (답["eps_estimate"], 답["revenue_estimate"]) == (round(6.1234 * 1.07, 4), 9_630_000_000)

    def test_환율이나_돈을_못_받은_기록은_다음에_다시_받는다(self, client, 야후, monkeypatch):
        담김 = []
        monkeypatch.setattr(FS, "_db_set", lambda 표, 종목, 시장, 값: 담김.append(값))
        야후["추정"] = _추정()                                       # 매출이 대만 달러인데 환율을 못 받는다(준비물이 막아 둔 채)
        assert self._받기(client)["revenue_estimate"] is None
        assert 담김[-1]["revenue_estimate"] == 1711868195920 and 담김[-1]["revenue_currency"] == "TWD", "받은 것은 버리지 않는다"
        assert 담김[-1]["_판"] < A.실적판, "환율을 못 받은 빈칸이 하루 동안 굳는다"
        야후["추정"] = RuntimeError("Too Many Requests")
        cache.delete(A.실적열쇠("ZES", "US"))
        self._받기(client)
        assert 담김[-1]["_판"] < A.실적판, "어느 돈인지 못 물은 기록을 다 받은 것으로 담았다"
        야후["추정"] = _추정(2.9, "USD", 1.0e9, "USD")
        cache.delete(A.실적열쇠("ZES", "US"))
        self._받기(client)
        assert 담김[-1]["_판"] == A.실적판

    def test_담긴_기록에_돈이_있으면_야후도_표도_안_본다(self, client, 야후, monkeypatch):
        """서버가 다시 뜬 뒤 — DB 에 남은 기록만으로 곧바로"""
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (
            {"history": [], "upcoming": ["2027-01-14"], "eps_estimate": 5.1641, "revenue_estimate": 1711868195920,
             "eps_currency": "USD", "revenue_currency": "TWD", "_판": A.실적판}, 2.0))
        답 = self._받기(client)
        assert 답 == {"history": [], "upcoming": ["2027-01-14"], "eps_estimate": 5.1641, "revenue_estimate": None}
        assert (야후["부른수"], 야후["추정부른수"], 야후["표본수"]) == (0, 0, 0)

    def test_돈을_모르던_옛_기록은_하루_안이라도_다시_받는다(self, client, 야후, monkeypatch):
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (
            {"history": [], "upcoming": ["2027-01-14"], "eps_estimate": 0.02, "revenue_estimate": 3e8, "_판": 2}, 2.0))
        야후["추정"] = _추정(0.018, "USD", 337871330, "USD")
        답 = self._받기(client)
        assert (답["eps_estimate"], 답["revenue_estimate"]) == (0.018, 337871330)


class Test예상치:
    """어느 돈인지 야후에게서 못 받았을 때(야후 fixture 의 기본값 — 실적 추정이 막혔다)"""

    def test_국내는_그대로(self, client, 야후):
        야후["일정"] = {**_일정, "Earnings Average": 16346.678, "Revenue Average": 221790976300000}
        답 = client.get("/api/v1/stocks/KR/005930/earnings").json()
        assert 답["upcoming"] == ["2027-01-14"]
        assert (답["eps_estimate"], 답["revenue_estimate"]) == (16346.678, 221790976300000), "예상치를 못 꺼냈다"

    def test_달러로_장부를_쓰는_미국_회사도(self, client, 야후):
        야후["줄"] = {"fin_currency": "USD"}
        답 = client.get("/api/v1/stocks/US/ZES/earnings").json()
        assert 답["eps_estimate"] == 5.1641 and 답["revenue_estimate"] == 1711868195920

    @pytest.mark.parametrize("줄", [
        {"fin_currency": "TWD"},                       # 다른 돈
        {"fin_currency": "USD", "fin_fx": "TWD"},      # 스크리닝이 달러로 바꿔 둔 줄 — 원래는 다른 돈이다
        {"fin_currency": None}, None,                  # 어느 돈인지 모른다
    ])
    def test_다른_돈이거나_모르면_뺀다(self, client, 야후, 줄):
        야후["줄"] = 줄
        답 = client.get("/api/v1/stocks/US/ZES/earnings").json()
        assert 답["upcoming"] == ["2027-01-14"], "예상치를 빼면서 발표일까지 버렸다"
        assert 답["eps_estimate"] is None and 답["revenue_estimate"] is None, "대만 달러에 '$' 를 붙이게 된다"

    def test_표가_늦게_만들어져도_곧_보인다(self, client, 야후):
        """막 뜬 서버는 스크리닝 표가 아직 없다 — 그때 물었다고 하루 동안 예상치가 빠지면 안 된다"""
        assert client.get("/api/v1/stocks/US/ZES/earnings").json()["eps_estimate"] is None
        야후["줄"] = {"fin_currency": "USD"}
        assert client.get("/api/v1/stocks/US/ZES/earnings").json()["eps_estimate"] == 5.1641
        assert 야후["부른수"] == 1, "야후에 또 물었다"

    def test_예상치가_빈_옛_기록은_하루_안이라도_다시_받는다(self, client, 야후, monkeypatch):
        """고치기 전에 담긴 기록은 예상치가 늘 비어 있다 — 그대로 믿으면 오늘 열어 본 종목은 내일에야 나온다"""
        옛것 = {"history": [], "upcoming": ["2027-01-14"], "eps_estimate": None, "revenue_estimate": None}
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (dict(옛것), 2.0))
        assert client.get("/api/v1/stocks/KR/005930/earnings").json()["eps_estimate"] == 5.1641
        # 그런데 야후가 막혔으면 옛 기록이라도 — 발표일까지 사라지면 안 된다
        cache.delete(A.실적열쇠("005930", "KR"))
        F.잊기(A.실적열쇠("005930", "KR"))
        야후["일정"] = RuntimeError("막힘")
        assert client.get("/api/v1/stocks/KR/005930/earnings").json()["upcoming"] == ["2027-01-14"]

    def test_지금_판의_기록은_하루_동안_그대로(self, client, 야후, monkeypatch):
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (
            {"history": [], "upcoming": ["2027-01-14"], "eps_estimate": 7.0, "revenue_estimate": None, "_판": A.실적판}, 2.0))
        답 = client.get("/api/v1/stocks/KR/005930/earnings").json()
        assert 답["eps_estimate"] == 7.0 and "_판" not in 답, "담는 판은 서버 안쪽 표시다"
        assert 야후["부른수"] == 0, "담긴 지 두 시간 된 기록이 있는데 야후에 물었다"

    def test_숫자가_아니면_빈칸(self, client, 야후):
        야후["줄"] = {"fin_currency": "USD"}
        야후["일정"] = {**_일정, "Earnings Average": None, "Revenue Average": float("nan")}
        답 = client.get("/api/v1/stocks/US/ZES/earnings").json()
        assert 답["eps_estimate"] is None and 답["revenue_estimate"] is None


class Test야후가_막히면_핀허브로:
    """운영에서 페이팔·GM·캐터필러의 발표일과 예상치가 통째로 비었다 — 야후의 실적 일정은 열쇠가 있어야 답하는 길에만 있다"""
    일정 = {"upcoming": ["2099-02-03"], "eps_estimate": 1.29, "revenue_estimate": 8.8e9}

    def test_발표일과_예상치(self, client, 야후, monkeypatch):
        담은것 = []
        monkeypatch.setattr(FS, "_db_set", lambda 표, 종목, 시장, d, **k: 담은것.append(d))
        야후.update(일정=RuntimeError("막힘"), 핀허브=self.일정, 줄={"fin_currency": "USD"})
        답 = client.get("/api/v1/stocks/US/ZES/earnings").json()
        assert (답["upcoming"], 답["eps_estimate"], 답["revenue_estimate"]) == (["2099-02-03"], 1.29, 8.8e9)
        assert 담은것[-1]["_판"] < A.실적판, "하루 동안 굳으면 야후가 풀려도 다시 안 묻는다"

    def test_달러_회사가_아니면_발표일만(self, client, 야후):
        """핀허브는 예상치가 어느 돈인지 안 적는다"""
        야후.update(일정=RuntimeError("막힘"), 핀허브=self.일정, 줄={"fin_currency": "TWD"})
        답 = client.get("/api/v1/stocks/US/ZES/earnings").json()
        assert 답["upcoming"] == ["2099-02-03"] and 답["eps_estimate"] is None and 답["revenue_estimate"] is None

    @pytest.mark.parametrize("날,나온", [("2098-01-01", "2098-01-01"), ("2020-01-01", "2099-02-03")])
    def test_아직_안_지난_야후_기록이_있으면_그것을(self, client, 야후, monkeypatch, 날, 나온):
        옛 = {"history": [], "upcoming": [날], "eps_estimate": 1.0, "eps_currency": "USD", "_판": A.실적판}
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (dict(옛), 100.0))
        야후.update(일정=RuntimeError("막힘"), 핀허브=self.일정, 줄={"fin_currency": "USD"})
        assert client.get("/api/v1/stocks/US/ZES/earnings").json()["upcoming"] == [나온]

    def test_날짜뿐인_옛_기록이면_핀허브의_예상치(self, client, 야후, monkeypatch):
        """운영의 CAVA — 예상치를 못 꺼내던 때 담은 기록의 발표일이 두 달 남아, 그동안 예상치가 안 나왔다"""
        옛 = {"history": [], "upcoming": ["2098-01-01"], "eps_estimate": None, "revenue_estimate": None}
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (dict(옛), 100.0))
        야후.update(일정=RuntimeError("막힘"), 핀허브=self.일정, 줄={"fin_currency": "USD"})
        답 = client.get("/api/v1/stocks/US/ZES/earnings").json()
        assert (답["upcoming"], 답["eps_estimate"]) == (["2099-02-03"], 1.29)

    def test_핀허브에도_없으면_날짜뿐인_옛_기록이라도(self, client, 야후, monkeypatch):
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: ({"history": [], "upcoming": ["2098-01-01"]}, 100.0))
        야후.update(일정=RuntimeError("막힘"), 핀허브={}, 줄={"fin_currency": "USD"})
        assert client.get("/api/v1/stocks/US/ZES/earnings").json()["upcoming"] == ["2098-01-01"]

    def test_국내와_야후가_답한_종목은_안_묻는다(self, client, 야후):
        야후.update(핀허브=self.일정)
        assert client.get("/api/v1/stocks/US/ZES/earnings").json()["upcoming"] == ["2027-01-14"]
        야후.update(일정=RuntimeError("막힘"))
        assert client.get("/api/v1/stocks/KR/005930/earnings").json()["upcoming"] == []


class Test핀허브_일정:
    @pytest.fixture
    def 핀(self, monkeypatch):
        from app.services.market import finnhub_service as FH
        monkeypatch.setattr(FH.settings, "FINNHUB_API_KEY", "시험키")
        cache.delete("fh:earnings:ZES-B")
        서비스 = FH.FinnhubService()
        서비스.답, 서비스.물음 = {}, []
        monkeypatch.setattr(FH.FinnhubService, "_get", lambda self, 길, 값={}: self.물음.append((길, 값)) or self.답)
        yield 서비스
        cache.delete("fh:earnings:ZES-B")

    def test_가장_가까운_발표일(self, 핀):
        줄 = lambda 날, 기호="ZES.B", **k: {"date": 날, "symbol": 기호, "epsEstimate": 1.29, "revenueEstimate": 8800000000, **k}
        핀.답 = {"earningsCalendar": [줄("2099-05-05", epsEstimate=9), 줄("2099-02-03"), 줄("2099-01-01", "OTHER"), 줄("2020-01-01"), None]}
        assert 핀.get_next_earnings("ZES-B") == {"upcoming": ["2099-02-03"], "eps_estimate": 1.29, "revenue_estimate": 8.8e9}
        길, 값 = 핀.물음[0]
        assert 길 == "/calendar/earnings" and 값["symbol"] == "ZES-B" and 값["from"] < 값["to"]
        핀.get_next_earnings("ZES-B")
        assert len(핀.물음) == 1, "여섯 시간은 다시 안 묻는다(분당 60번 한도를 시세와 같이 쓴다)"

    @pytest.mark.parametrize("답", [{}, [], {"earningsCalendar": None}, {"error": "You don't have access"},
                                   {"earningsCalendar": [{"date": None, "symbol": "ZES-B"}]}])
    def test_없거나_모양이_다르면_빈_것(self, 핀, 답):
        핀.답 = 답
        assert 핀.get_next_earnings("ZES-B") == {}

    def test_예상치가_빈_종목도_발표일은(self, 핀):
        핀.답 = {"earningsCalendar": [{"date": "2099-02-03", "symbol": "ZES-B", "epsEstimate": None, "revenueEstimate": None}]}
        assert 핀.get_next_earnings("ZES-B") == {"upcoming": ["2099-02-03"], "eps_estimate": None, "revenue_estimate": None}


class Test목표주가:
    네이버 = {"mean": 57.79, "high": 81.72, "low": 36.0}

    def test_야후가_막히면_네이버의_것(self, client, 야후):
        야후.update(의견=RuntimeError("막힘"), 목표=RuntimeError("막힘"), 리포트=RuntimeError("막힘"), 네이버=self.네이버)
        cache.set("price:ZES", {"price": 44.4}, 60)
        r = client.get("/api/v1/stocks/US/ZES/analyst").json()
        assert r["price_targets"] == {"current": 44.4, **self.네이버}

    def test_야후가_준_종목과_국내는_야후의_것(self, client, 야후):
        야후.update(목표={"mean": 120.0, "high": 150.0, "low": 90.0}, 네이버=self.네이버)
        assert client.get("/api/v1/stocks/US/ZES/analyst").json()["price_targets"]["mean"] == 120.0
        야후.update(목표={})
        assert "price_targets" not in client.get("/api/v1/stocks/KR/005930/analyst").json()

    def test_야후가_빈_목표를_준_종목(self, client, 야후):
        야후.update(목표={"current": 44.4, "mean": None, "high": None, "low": None}, 네이버=self.네이버)
        assert client.get("/api/v1/stocks/US/ZES/analyst").json()["price_targets"]["mean"] == 57.79

    @pytest.mark.parametrize("담긴,나이,다시", [
        ({"consensus": {"buy": 9}}, 0.5, False), ({"consensus": {"buy": 9}}, 2.0, True),
        ({"consensus": {"buy": 9}, "consensus_history": [{"period": "0m"}]}, 20.0, False),
        ({"consensus": {"buy": 9}, "reports": [{"firm": "A"}]}, 25.0, True)])
    def test_야후가_빠진_기록은_한_시간만_새것(self, client, 야후, monkeypatch, 담긴, 나이, 다시):
        """막힌 사이 핀허브의 의견 분포만 담긴 종목이 하루 동안 목표주가·리포트 없이 굳었다"""
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (dict(담긴), 나이))
        갱신 = []
        monkeypatch.setattr(A, "예산_쓰기", lambda r, 이름, 지난=None: 갱신.append(이름))
        assert client.get("/api/v1/stocks/US/ZES/analyst").json() == 담긴, "기다리게 하지 않는다"
        assert bool(갱신) is 다시
        if not 다시:
            남은 = cache._store[A.투자의견열쇠("ZES", "US")][1] - time.time()
            assert (남은 > 3600) is ("consensus_history" in 담긴), "메모리에서도 같은 시간만"


class Test네이버_해외목표가:
    """app/services/market/foreign_targets — 응답은 실제 모양이다(2026-12-24)"""

    def _묻기(self, 기호, 자동완성, 의견):
        import httpx

        from app.services.market import foreign_targets as 해외목표가
        self.물음 = []

        def 답(req):
            self.물음.append(str(req.url))
            if req.url.host == "ac.stock.naver.com":
                return httpx.Response(200, json={"items": 자동완성})
            return 의견(req.url.path.split("/")[2])
        with httpx.Client(transport=httpx.MockTransport(답)) as c:
            return 해외목표가.목표주가(기호, c)

    의견 = {"reutersCode": "BRKb", "createDate": "2026-12-17", "recommMean": "3.20", "priceTargetMean": "499.07",
          "priceTargetHigh": "1,628.00", "priceTargetLow": "313.22", "currencyType": {"code": "USD"}}

    def test_자동완성이_알려_준_코드로(self):
        import httpx
        r = self._묻기("BRK-B", [{"code": "BRK.B", "reutersCode": "BRKb", "nationCode": "USA"}],
                     lambda 코드: httpx.Response(200, json=self.의견) if 코드 == "BRKb" else httpx.Response(404))
        assert r == {"mean": 499.07, "high": 1628.0, "low": 313.22} and len(self.물음) == 2

    def test_자동완성이_모르면_꼴로_짐작한다(self):
        import httpx
        r = self._묻기("ZES", [], lambda 코드: httpx.Response(200, json=self.의견) if 코드 == "ZES.K" else httpx.Response(404))
        assert r["mean"] == 499.07

    @pytest.mark.parametrize("바꿈", [{"priceTargetMean": None}, {"priceTargetMean": "0.00"}, {"currencyType": {"code": "JPY"}},
                                    {"currencyType": None}])
    def test_목표가_없거나_달러가_아니면_빈_것(self, 바꿈):
        import httpx
        assert self._묻기("ZES", [{"code": "ZES", "reutersCode": "ZES", "nationCode": "USA"}],
                        lambda 코드: httpx.Response(200, json={**self.의견, **바꿈})) == {}

    def test_본문이_비거나_깨져도_안_터진다(self):
        import httpx
        for 몸 in (b"", b"<html>"):
            assert self._묻기("GM", [{"code": "GM", "reutersCode": "GM", "nationCode": "USA"}],
                            lambda 코드: httpx.Response(200, content=몸)) == {}


class Test못_받은_것과_없는_것:
    def test_실적_일정이_없는_종목은_한_시간(self, client, 야후):
        야후["일정"] = {}
        assert client.get("/api/v1/stocks/US/ZES/earnings").json()["upcoming"] == []
        assert _남은초(A.실적열쇠("ZES", "US")) > 3000

    def test_야후가_막혀_못_받은_실적은_1분(self, client, 야후):
        야후["일정"] = RuntimeError("Too Many Requests")
        r = client.get("/api/v1/stocks/US/ZES/earnings")
        assert r.status_code == 200 and r.json()["upcoming"] == []
        assert 0 < _남은초(A.실적열쇠("ZES", "US")) <= 60, "못 받은 것을 한 시간 '일정 없음' 으로 기억했다"

    def test_의견이_없는_종목은_한_시간(self, client, 야후):
        assert client.get("/api/v1/stocks/US/ZES/analyst").json() == {}
        assert _남은초(A.투자의견열쇠("ZES", "US")) > 3000

    def test_야후가_막혀_못_받은_의견은_1분(self, client, 야후):
        야후.update(의견=RuntimeError("막힘"), 목표=RuntimeError("막힘"), 리포트=RuntimeError("막힘"))
        assert client.get("/api/v1/stocks/US/ZES/analyst").json() == {}
        assert 0 < _남은초(A.투자의견열쇠("ZES", "US")) <= 60, "못 받은 것을 한 시간 '의견 없음' 으로 기억했다"

    def test_하나라도_왔으면_그것을_준다(self, client, 야후):
        야후.update(의견=RuntimeError("막힘"), 목표={"mean": 120.0, "high": 150.0, "low": 90.0}, 리포트=RuntimeError("막힘"))
        assert client.get("/api/v1/stocks/US/ZES/analyst").json()["price_targets"]["mean"] == 120.0

    def test_공통_규칙_터진_것은_miss_ttl_이_길어도_잠깐만(self):
        async def 터짐():
            raise RuntimeError("시한")

        async def 빈것():
            return None
        try:
            for 받기, 맞나 in ((터짐, lambda 초: 0 < 초 <= F.MISS_TTL), (빈것, lambda 초: 초 > 3000)):
                F.잊기("시험:못받음")
                assert asyncio.run(F.캐시_우선_비동기("시험:못받음", 받기, {}, miss_ttl=3600)) == {}
                assert 맞나(_남은초("시험:못받음")), 받기.__name__
        finally:
            F.잊기("시험:못받음")
