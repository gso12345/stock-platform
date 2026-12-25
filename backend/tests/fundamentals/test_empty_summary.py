"""야후 요약이 빈 채로 왔을 때, 부채비율의 뜻을 하나로 맞췄을 때 — 담아 둔 기록을 어떻게 다루나.

야후가 막히면 yfinance 는 오류 대신 빈 요약을 준다. 그것으로 지은 '칸만 있고 값은 모두 빈' 기록을 '받았다' 로 쳐서, 운영에서
샌디스크와 SK하이닉스 ADR 의 투자지표가 하루(DB 는 서른 날) 동안 비거나 다른 원천의 어림값으로 나왔다.

부채비율은 재무제표 탭만 '빌린 돈 ÷ 자본' 이라 삼성전자가 재무제표에서 2.8%, 스크리닝에서 28.9% 였다. 이제 어디서나 부채총계 ÷
자본총계다. 그 앞에 담아 둔 기록은 그 칸만 고쳐 곧바로 보이고 뒤에서 새로 받는다.
"""
import asyncio

import pandas as pd
import pytest

from app.core.cache import cache
from app.services.fundamentals import fundamentals_service as FS
from app.services.market import yahoo_financials as Y
from app.services.market.yf_service import yf_service
from app.services.market.yf_service.quotes import 지표가_왔나


@pytest.fixture(autouse=True)
def _비우기():
    cache.clear()
    yield
    cache.clear()


def _야후(monkeypatch, *요약들) -> list:
    """야후가 차례로 이 요약들을 준다(마지막 것은 되풀이). 물은 종목이 담기는 목록을 돌려준다"""
    물음: list = []

    class 종목:
        def __init__(self, 심볼):
            self.심볼 = 심볼

        @property
        def info(self):
            물음.append(self.심볼)
            return dict(요약들[min(len(물음), len(요약들)) - 1])
    monkeypatch.setattr("yfinance.Ticker", 종목)
    return 물음


class Test빈_요약:
    @pytest.mark.parametrize("지표, 왔나", [
        (None, False), ({}, False), ({"per": None, "pbr": None, "sector": "기술"}, False),
        ({"peg": 1.3}, False), ({"peg": 1.3, "eps": 2.0}, True), ({"market_cap": 1e9}, True)])
    def test_값이_하나라도_있어야_온_것이다(self, 지표, 왔나):
        assert 지표가_왔나(지표) is 왔나

    @pytest.mark.parametrize("빈것", [{}, {"trailingPegRatio": 1.3}])
    def test_빈_요약은_담지_않고_다음에_다시_묻는다(self, monkeypatch, 빈것):
        물음 = _야후(monkeypatch, 빈것, 빈것, {"trailingPE": 15.0, "trailingEps": 6.0, "currentPrice": 90.0})
        assert yf_service.get_fundamentals("QZQ") == {} and cache.get("fund_yf:QZQ") is None
        assert yf_service.get_fundamentals("QZQ") == {}
        assert yf_service.get_fundamentals("QZQ")["per"] == 15.0 == yf_service.get_fundamentals("QZQ")["per"]
        assert 물음 == ["QZQ"] * 3, "제대로 온 뒤에는 캐시로 답한다"

    def test_지난_값이_있으면_빈_요약_대신_그것(self, monkeypatch):
        _야후(monkeypatch, {})
        cache.set("fund_yf:QZQ", {"per": 11.0}, -1)
        assert yf_service.get_fundamentals("QZQ") == {"per": 11.0}

    def test_담아_둔_빈_기록은_없는_것으로_치고_다시_받는다(self, monkeypatch):
        """운영의 샌디스크 — 값이 모두 빈 기록이 DB 에 '반나절 된 신선한 것' 으로 남아 하루를 갔다"""
        담김: list = []
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: ({"per": None, "pbr": None, "peg": 1.3, "fin_fx": None}, 0.5))
        monkeypatch.setattr(FS, "_db_set", lambda 표, 종목, 시장, 값: 담김.append(값))
        monkeypatch.setattr(FS, "_바깥에_물어도_되나", lambda *a: True)

        async def 받기(symbol, market):
            return {"per": 15.56, "fin_fx": None}
        monkeypatch.setattr(FS, "_fetch_fund", 받기)
        assert asyncio.run(FS._투자지표("QZQ", "US"))["per"] == 15.56
        assert 담김 == [{"per": 15.56, "fin_fx": None}]

    def test_제대로_담긴_기록은_그대로_쓰되_뜻이_다른_옛_부채비율은_뺀다(self, monkeypatch):
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: ({"per": 12.0, "debt_ratio": 2.8, "fin_fx": None}, 0.5))

        async def 또받음(symbol, market):
            raise AssertionError("신선한 기록이 있는데 또 받았다")
        monkeypatch.setattr(FS, "_fetch_fund", 또받음)
        assert asyncio.run(FS._투자지표("QZQ", "US")) == {"per": 12.0, "fin_fx": None}


class Test부채비율:
    날 = "2025-12-31"

    def _셈(self, market: str = "", **줄) -> float | None:
        이름 = {"부채": "Total Liabilities Net Minority Interest", "자산": "Total Assets", "주주몫": "Stockholders Equity",
               "자본총계": "Total Equity Gross Minority Interest"}
        return Y.부채비율(pd.DataFrame({self.날: {이름[k]: v for k, v in 줄.items()}}), self.날, market)

    def test_국내는_자본총계_해외는_주주_몫으로_나눈다(self):
        장부 = {"부채": 300.0, "자산": 1000.0, "주주몫": 500.0, "자본총계": 700.0}
        assert (self._셈("KR", **장부), self._셈("US", **장부)) == (42.86, 60.0)

    def test_부채총계를_안_적는_회사는_자산에서_자본을_뺀다(self):
        assert self._셈("US", 자산=1000.0, 주주몫=400.0) == 150.0
        assert self._셈("US", 자산=1000.0, 주주몫=400.0, 자본총계=500.0) == 125.0, "빼는 것은 남의 몫까지 든 자본총계다"

    def test_자본이_0_이하거나_모르면_없다(self):
        assert self._셈("US", 부채=900.0, 자산=800.0, 주주몫=-100.0) is None, "자본잠식이면 음수 배수가 된다"
        assert self._셈("US", 부채=900.0) is None and self._셈("KR", 자산=900.0) is None

    def _옛기록(self) -> dict:
        return {"_판": 3, "fin_fx": None, "quarterly": [],
                "annual": [{"period": "2024", "debt_ratio": 7.0},
                           {"period": "2025", "revenue": 9.0, "total_assets": 1000.0, "total_equity": 400.0, "debt_ratio": 5.0}]}

    def test_바로_앞_판의_기록은_그_칸만_다시_낸다(self):
        옛 = self._옛기록()
        새 = FS.부채비율_고친기록(옛, 3, 4)
        assert 새["_판"] == 4 and 새["annual"][1]["debt_ratio"] == 150.0 and 새["annual"][1]["revenue"] == 9.0
        assert "debt_ratio" not in 새["annual"][0], "장부가 없는 해는 옛 뜻의 값을 남기느니 비운다"
        assert 옛["annual"][1]["debt_ratio"] == 5.0, "받은 것은 그대로 둔다"
        추이 = {"_판": 3, "annual": [{"period": "2025", "equity": 400, "total_assets": 1000}], "quarterly": []}
        assert FS.부채비율_고친기록(추이, 3, 4)["annual"][0]["debt_ratio"] == 150.0, "지표 추이는 자본 칸의 이름이 다르다"
        assert FS.부채비율_고친기록({**옛, "_판": 2}, 3, 4) is None and FS.부채비율_고친기록(None, 3, 4) is None

    def test_앞_판의_재무제표는_고쳐서_곧바로_보이고_뒤에서_새로_받는다(self, monkeypatch):
        """판만 올리면 배포한 날 종목을 처음 여는 사람마다 야후를 기다린다"""
        뒤: list = []
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (self._옛기록(), 1.0))

        async def 뒤에서(symbol, market):
            뒤.append(symbol)

        async def 바로받음(symbol, market):
            raise AssertionError("보여 줄 것이 있는데 야후를 기다렸다")
        monkeypatch.setattr(FS, "_bg_fin", 뒤에서)
        monkeypatch.setattr(FS, "_fetch_fin", 바로받음)

        async def 열기():
            r = await FS._재무제표("QZQ", "US")
            await asyncio.sleep(0)
            return r
        r = asyncio.run(열기())
        assert r["annual"][1]["debt_ratio"] == 150.0 and r["_판"] == FS.재무판 and 뒤 == ["QZQ"]
