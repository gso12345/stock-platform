"""실적 예상치와 '못 받음' 을 가르는 규칙(2026-12-23).

 1  예상치의 이름 — yfinance 1.x 의 calendar 는 'Earnings Average'·'Revenue Average' 다. 예전 이름('EPS Estimate')으로
    찾아 운영에서 EPS·매출 예상이 늘 비었다(GitHub Actions 에서 야후에 물어 확인).
 2  예상치의 돈 — 야후는 그 회사 장부 돈으로 준다. TSMC 의 다음 분기 매출은 1.7조 **대만 달러**인데 화면은 '$' 를 붙인다.
    달러로 장부를 쓴다고 아는 회사만 보인다.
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
from app.services.screening import service as 스크리닝

_일정 = {"Earnings Date": [datetime.date(2027, 1, 14)], "Earnings Average": 5.1641, "Revenue Average": 1711868195920}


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
    답 = {"일정": _일정, "의견": pd.DataFrame(), "목표": {}, "리포트": pd.DataFrame(), "줄": None, "부른수": 0}

    def 주기(칸):
        def 꺼내기(self):
            답["부른수"] += 1
            if isinstance(답[칸], Exception):
                raise 답[칸]
            return 답[칸]
        return property(꺼내기)

    종목 = type("종목", (), {
        "__init__": lambda self, *a, **k: None, "earnings": None, "calendar": 주기("일정"),
        "analyst_price_targets": 주기("목표"), "recommendations_summary": 주기("의견"), "upgrades_downgrades": 주기("리포트")})
    monkeypatch.setattr("yfinance.Ticker", 종목)
    monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (None, None))
    monkeypatch.setattr(FS, "_db_set", lambda *a, **k: None)
    monkeypatch.setattr(스크리닝, "한종목", lambda 시장, 종목: 답["줄"])
    from app.services.market.finnhub_service import finnhub_service
    from app.services.market.yf_service import yf_service
    monkeypatch.setattr(yf_service, "get_fundamentals", lambda *a, **k: {})
    monkeypatch.setattr(finnhub_service, "get_price_target", lambda *a, **k: None)
    monkeypatch.setattr(finnhub_service, "get_recommendation_trends", lambda *a, **k: None)

    def 비우기():
        for s, m in (("ZES", "US"), ("005930", "KR")):
            for ck in (A.실적열쇠(s, m), A.투자의견열쇠(s, m)):
                cache.delete(ck)
                F.잊기(ck)
    비우기()
    yield 답
    비우기()


class Test예상치:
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
