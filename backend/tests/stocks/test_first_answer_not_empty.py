"""처음 여는 종목의 첫 답이 비지 않는다(2026-12-23) — 배포 뒤 운영 점검에서 찾은 것.

막 뜬 서버에서 처음 연 종목의 재무제표가 7초 만에 **빈 표**로 왔다. 야후가 답하기 전에 화면 상한(4초)이 먼저 와서
빈손으로 답했고, 화면은 그 빈 표를 15분 동안 '자료가 아직 없어요' 로 보였다. 안정된 서버에서도 처음 여는 종목은
3.5~3.8초라 늘 아슬아슬했다. 남이 이미 받는 중이면 더해서 0초 만에 빈손이었다 — 종목을 열면 상세가 뒤에서 지표를
받기 시작하고, 곧이어 화면이 같은 것을 묻는다.

여기서 못 박는 규칙:
 1  대신 보여 줄 것이 없으면 화면_기다림 까지 기다린다. 남이 받는 중이어도 같고, 원천에는 한 번만 묻는다
 2  대신 보여 줄 것(스크리닝 표 · 공시 일괄 자료)이 있으면 예전처럼 짧게 기다리고 그것을 준다
 3  덜 온 답에는 pending 을 단다(화면이 다시 묻는다). 다 온 답과 정말 없는 답에는 안 단다
 4  지난 값이 있으면 그것을 곧바로
"""
import asyncio
import time

import httpx
import pytest

from app.core import fetchcache as F
from app.core.cache import cache
from app.main import app
from app.services.fundamentals import fundamentals_service as FS

_재무 = {"annual": [{"period": "2024-12-31", "revenue": 100, "op_income": 10}],
         "quarterly": [{"period": "2025-03-31", "revenue": 30}]}
_지표 = {"per": 12.0, "eps": 3.0, "gross_margin": 41.0}
_다온것 = {"financials": {**_재무, "_판": FS.재무판, "fin_fx": None}, "fundamentals": _지표}
_열쇠 = {"financials": FS.재무열쇠, "fundamentals": FS.지표열쇠}


@pytest.fixture
def 원천(monkeypatch):
    """원천은 '늦음' 초 뒤에 답한다. 화면 상한은 0.2초, 보여 줄 것이 없을 때의 상한은 2초로 줄여 본다"""
    상태 = {"늦음": 0.6, "횟수": 0, "못받음": False, "표줄": None, "일괄": None}

    def 만들기(답):
        async def 받기(symbol, market):
            상태["횟수"] += 1
            await asyncio.sleep(상태["늦음"])
            return {} if 상태["못받음"] else dict(답)
        return 받기

    async def 스크리닝(fn, *a):
        return 상태["일괄" if fn.__name__ == "재무_원천줄" else "표줄"]

    async def DB없음(fn, *a):
        return (None, None) if getattr(fn, "__name__", "") == "_db_읽기" else None

    monkeypatch.setattr(FS, "_fetch_fin_원천", 만들기(_재무))
    monkeypatch.setattr(FS, "_fetch_fund", 만들기(_지표))
    monkeypatch.setattr(FS, "_스크리닝", 스크리닝)
    monkeypatch.setattr(FS, "_DB", DB없음)
    monkeypatch.setattr(F, "WAIT_SEC", 0.2)
    monkeypatch.setattr(FS, "화면_기다림", 2.0)
    종목들 = [f"ZF{x}" for x in "ABCDEFGH"]

    def 비우기():
        for s in 종목들:
            for 열쇠 in _열쇠.values():
                cache.delete(열쇠(s, "US"))
                F.잊기(열쇠(s, "US"))
    비우기()
    yield 상태
    비우기()


def _돌리기(일):
    """앱에 같은 이벤트 루프로 묻는다 — 여럿이 함께 묻는 것을 보려면 TestClient(부를 때마다 새 루프)로는 안 된다"""
    async def 판():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://testserver", timeout=30) as 손님:
            async def 묻기(길, 뒤=0.0):
                await asyncio.sleep(뒤)
                시작 = time.perf_counter()
                r = await 손님.get(f"/api/v1/stocks/US/{길}")
                assert r.status_code == 200, r.text
                return r.json(), time.perf_counter() - 시작
            return await 일(묻기)
    return asyncio.run(판())


길들 = pytest.mark.parametrize("길", ["financials", "fundamentals"])


class Test보여줄_것이_없으면_기다린다:
    @길들
    def test_원천이_화면_상한보다_늦어도_빈_답을_안_준다(self, 원천, 길):
        답, _ = _돌리기(lambda 묻기: 묻기(f"ZFA/{길}"))
        assert 답 == _다온것[길], "원천이 0.6초 걸렸다고 0.2초에 빈 답을 줬다"

    @길들
    def test_남이_받는_중이면_같이_기다리고_원천은_한_번만(self, 원천, 길):
        async def 둘이(묻기):
            return await asyncio.gather(묻기(f"ZFB/{길}"), 묻기(f"ZFB/{길}", 0.1))
        (첫째, _), (둘째, _) = _돌리기(둘이)
        assert 첫째 == 둘째 == _다온것[길], "뒤에 물은 쪽이 남이 받는 중이라며 빈손을 받았다"
        assert 원천["횟수"] == 1, "기다리지 않고 원천에 또 물었다"

    @길들
    def test_정말_없으면_더_안_붙잡고_pending_도_없다(self, 원천, 길):
        원천.update(늦음=0.3, 못받음=True)
        답, 걸림 = _돌리기(lambda 묻기: 묻기(f"ZFC/{길}"))
        assert "pending" not in 답, "다 물어본 뒤인데 화면에 또 물으라고 했다"
        assert not any(답.values()) and 걸림 < 1.5, f"빈손으로 끝났는데 {걸림:.1f}초를 붙잡았다"

    @길들
    def test_그래도_늦으면_받는_중이라고_적고_다음에_준다(self, 원천, monkeypatch, 길):
        monkeypatch.setattr(FS, "화면_기다림", 0.5)
        원천["늦음"] = 1.0

        async def 두번(묻기):
            첫째 = await 묻기(f"ZFD/{길}")
            return 첫째, await 묻기(f"ZFD/{길}", 0.4)
        (첫째, 걸림), (둘째, _) = _돌리기(두번)
        assert 첫째.pop("pending") is True and not any(첫째.values()), "덜 왔다는 것을 화면에 안 알렸다"
        assert 0.4 < 걸림 < 0.95, f"상한이 안 걸렸다({걸림:.2f}초)"
        assert 둘째 == _다온것[길] and 원천["횟수"] == 1, "뒤에서 받던 것을 버렸다"


class Test보여줄_것이_있으면_짧게:
    def test_재무제표는_공시_일괄_자료를_먼저(self, 원천):
        원천["일괄"] = {"rev@2024": 77.0, "_끝해": 2024, "_출처": "SEC"}

        async def 두번(묻기):
            return await 묻기("ZFE/financials"), await 묻기("ZFE/financials", 0.5)
        (첫째, 걸림), (둘째, _) = _돌리기(두번)
        assert 첫째["source"] == "SEC" and 첫째["annual"][0]["revenue"] == 77.0
        assert 첫째["pending"] is True, "분기도 없는 표를 다 온 것처럼 줬다"
        assert 걸림 < 0.5, f"보여 줄 것이 있는데 {걸림:.2f}초를 붙잡았다"
        assert 둘째 == _다온것["financials"]

    def test_투자지표는_스크리닝_표의_값을_먼저(self, 원천):
        원천["표줄"] = {"per": 9.9, "roe": 21.0}

        async def 두번(묻기):
            return await 묻기("ZFF/fundamentals"), await 묻기("ZFF/fundamentals", 0.5)
        (첫째, 걸림), (둘째, _) = _돌리기(두번)
        assert 첫째 == {"per": 9.9, "roe": 21.0, "pending": True} and 걸림 < 0.5
        assert 둘째 == {**_지표, "roe": 21.0}, "종목별 원천의 값이 표의 값보다 앞서야 한다"

    @길들
    def test_지난_값이_있으면_남이_받는_중이어도_곧바로(self, 원천, 길):
        ck = _열쇠[길]("ZFG", "US")
        지난 = {"annual": [{"period": "2023-12-31", "revenue": 1}], "quarterly": []} if 길 == "financials" else {"per": 1.0}
        cache.set(ck, 지난, 0.05)
        time.sleep(0.1)
        F._받는중[ck] = time.time()                       # 남이 받고 있다
        답, 걸림 = _돌리기(lambda 묻기: 묻기(f"ZFG/{길}"))
        assert 답 == {**지난, "pending": True} and 걸림 < 0.15, f"지난 값이 있는데 {걸림:.2f}초를 기다렸다"


class Test실적과_투자의견도:
    """둘은 하나가 받는 동안 들어온 사람에게 곧바로 빈 것을 줬다 — 화면은 실적을 한 시간, 투자의견을 15분 믿는다"""

    @pytest.fixture
    def 느린야후(self, monkeypatch):
        import datetime

        import pandas as pd
        부른수 = []

        class 종목:
            def __init__(self, *a, **k):
                pass

            earnings = None

            @property
            def calendar(self):
                부른수.append("실적")
                time.sleep(0.5)
                return {"Earnings Date": [datetime.date(2027, 1, 28)]}

            @property
            def recommendations_summary(self):
                부른수.append("의견")
                time.sleep(0.5)
                return pd.DataFrame([{"period": "0m", "strongBuy": 3, "buy": 9, "hold": 2, "sell": 0, "strongSell": 0}])

            analyst_price_targets = None
            upgrades_downgrades = None
        monkeypatch.setattr("yfinance.Ticker", 종목)
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (None, None))
        monkeypatch.setattr(FS, "_db_set", lambda *a, **k: None)
        from app.services.market.finnhub_service import finnhub_service
        from app.services.market.yf_service.screening_scan import yf_service
        monkeypatch.setattr(yf_service, "get_fundamentals", lambda *a, **k: {})
        monkeypatch.setattr(finnhub_service, "get_price_target", lambda *a, **k: None)
        monkeypatch.setattr(finnhub_service, "get_recommendation_trends", lambda *a, **k: None)
        from app.api.routes.stocks import analyst as A
        열쇠들 = [A.실적열쇠("ZFH", "US"), A.투자의견열쇠("ZFH", "US")]
        for k in 열쇠들:
            cache.delete(k)
        yield 부른수
        for k in 열쇠들:
            cache.delete(k)

    @pytest.mark.parametrize("길, 이름, 맞나", [
        ("earnings", "실적", lambda d: d["upcoming"] == ["2027-01-28"]),
        ("analyst", "의견", lambda d: d["consensus"]["buy"] == 9),
    ])
    def test_남이_받는_중이면_그것을_기다린다(self, 느린야후, 길, 이름, 맞나):
        async def 둘이(묻기):
            return await asyncio.gather(묻기(f"ZFH/{길}"), 묻기(f"ZFH/{길}", 0.15))
        (첫째, _), (둘째, _) = _돌리기(둘이)
        assert 맞나(첫째) and 둘째 == 첫째, f"뒤에 물은 쪽이 빈 {이름}을 받았다: {둘째}"
        assert "pending" not in 둘째 and 느린야후.count(이름) == 1
