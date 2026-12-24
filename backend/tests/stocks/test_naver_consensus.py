"""국내 종목 컨센서스에 네이버 추정(에프앤가이드)을 더한다.

야후는 국내 종목의 영업이익·순이익·PER·PBR·ROE 추정을 주지 않아, 재무 탭 예상(E) 열이 매출·EPS 두 줄뿐이었다
(사용자: "예상 매출액나오는 건 좋은데 다른 지표는 없어서 허전해"). 응답 모양은 운영에서 받아 본 그대로다
(2026-12, m.stock.naver.com/api/stock/005930/finance/annual — 실적 세 해 + 추정 한 해, 값은 쉼표 든 글).
"""
from datetime import datetime, timedelta

import pytest

from app.services.screening import sources


def _네이버연간(열: list[tuple[str, str]], 행: dict[str, list[str]]) -> dict:
    """열 — [(key, isConsensus)], 행 — {제목: 열마다 값 글}"""
    return {
        "itemCode": "005930", "financePeriodType": "Y", "corporationSummary": None,
        "financeInfo": {
            "itemCode": "005930",
            "trTitleList": [{"isConsensus": c, "title": f"{k[:4]}.{k[4:]}.", "key": k} for k, c in 열],
            "rowList": [{"title": 제목, "columns": {k: {"value": v} for (k, _c), v in zip(열, 값들)}}
                        for 제목, 값들 in 행.items()],
        },
    }


#: 운영 응답(005930, 2026-12)에서 옮긴 것 — 마지막 열이 추정
_해 = datetime.now().year
_열 = [(f"{_해 - 3}12", "N"), (f"{_해 - 2}12", "N"), (f"{_해 - 1}12", "N"), (f"{_해}12", "Y")]
_삼성 = _네이버연간(_열, {
    "매출액": ["2,589,355", "3,008,709", "3,336,059", "7,195,552"],
    "영업이익": ["65,670", "327,260", "436,011", "3,815,918"],
    "당기순이익": ["154,871", "344,514", "452,068", "3,055,931"],
    "지배주주순이익": ["144,734", "336,214", "442,610", "-"],
    "영업이익률": ["2.54", "10.88", "13.07", "53.03"],
    "순이익률": ["5.98", "11.45", "13.55", "42.47"],
    "ROE": ["4.15", "9.03", "10.85", "53.84"],
    "부채비율": ["25.36", "27.93", "29.94", "-"],
    "EPS": ["2,131", "4,950", "6,564", "45,308"],
    "PER": ["36.84", "10.75", "18.27", "3.93"],
    "BPS": ["52,002", "57,981", "63,997", "107,255"],
    "PBR": ["1.51", "0.92", "1.87", "1.66"],
    "주당배당금": ["1,444", "1,446", "1,668", "10,098"],
})


class Test읽기:
    def test_추정_열만_한_줄로_금액은_원으로(self):
        줄들 = sources.네이버_컨센서스_읽기(_삼성)
        assert len(줄들) == 1, "실적 열(N)은 컨센서스가 아니다"
        r = 줄들[0]
        assert r["period"] == str(_해) and r["type"] == "forecast" and r["source"] == "naver"
        assert r["revenue_est"] == 7_195_552 * 1e8
        assert r["op_income_est"] == 3_815_918 * 1e8
        assert r["net_income_est"] == 3_055_931 * 1e8
        assert (r["eps_est"], r["per_est"], r["bps_est"], r["pbr_est"]) == (45308, 3.93, 107255, 1.66)
        assert (r["roe_est"], r["op_margin_est"], r["net_margin_est"], r["dps_est"]) == (53.84, 53.03, 42.47, 10098)
        assert "debt_ratio_est" not in r, "'-' 는 추정 없음 — 0 이 아니다"

    def test_추정이_없거나_모양이_다르면_빈_것(self):
        assert sources.네이버_컨센서스_읽기(None) == []
        assert sources.네이버_컨센서스_읽기({"financeInfo": None}) == []
        assert sources.네이버_컨센서스_읽기(_네이버연간([("202412", "N")], {"매출액": ["1"]})) == [], "실적뿐"
        assert sources.네이버_컨센서스_읽기(_네이버연간([("202612", "Y")], {"매출액": ["-"], "EPS": ["-"]})) == [], \
            "칸이 다 '-' 면 줄을 안 세운다"

    def test_금융사는_영업수익을_매출로(self):
        r = sources.네이버_컨센서스_읽기(_네이버연간([("202612", "Y")], {"영업수익": ["1,000"], "EPS": ["9,000"]}))[0]
        assert r["revenue_est"] == 1000 * 1e8 and r["eps_est"] == 9000

    def test_비율_행이_금액_행으로_잘못_잡히지_않는다(self):
        # '영업이익' 행이 없을 때 '영업이익률' 을 영업이익으로 읽으면 53.03 원이 된다
        r = sources.네이버_컨센서스_읽기(_네이버연간([("202612", "Y")], {"영업이익률": ["53.03"], "EPS": ["1"]}))[0]
        assert "op_income_est" not in r and r["op_margin_est"] == 53.03

    def test_실적_읽기는_그대로다(self):
        """행 찾기를 함께 쓰게 나눴다 — 실적 읽기(스크리닝)는 예전과 같은 값"""
        r = sources.네이버_연간_읽기(_삼성)
        assert r["fin_year"] == _해 - 1 and r["revenue"] == 3_336_059 * 1e8
        assert r["eps_hist"] == [2131, 4950, 6564] and r["debt_ratio"] == 29.94
        assert r["op_income_prev"] == 327_260 * 1e8
        assert (r["net_income"], r["net_income_prev"]) == (442_610 * 1e8, 336_214 * 1e8), "지배주주의 몫"


# ── 라우트 — 네이버가 같은 해의 야후 값보다 앞선다 ───────────────────────
class _표:
    """야후 earnings_estimate 흉내 — iterrows 와 칸 이름만 쓴다"""
    columns = ("avg", "low", "high", "numberOfAnalysts")

    def __init__(self, 줄들: dict):
        self._줄들 = 줄들
        self.empty = not 줄들

    def iterrows(self):
        return iter(self._줄들.items())


@pytest.fixture
def 손님(monkeypatch):
    from fastapi.testclient import TestClient

    import app.core.http as H
    import app.main as M
    from app.api.routes.stocks import metrics as R
    from app.core import fetchcache
    from app.core.cache import cache
    from app.db.database import Base, SessionLocal, engine
    from app.main import app
    from app.models.stock import ForecastsCache

    Base.metadata.create_all(engine)
    종목들 = ("NV0001", "NV0002", "NVUS1")

    def 비우기():
        db = SessionLocal()
        db.query(ForecastsCache).filter(ForecastsCache.symbol.in_(종목들)).delete(synchronize_session=False)
        db.commit(); db.close()
        for s in 종목들:
            for m in ("KR", "US"):
                cache.delete(R.컨센서스열쇠(s, m))
                fetchcache.잊기(R.컨센서스열쇠(s, m))
        R._컨센서스받는중.clear()

    비우기()
    불림 = {"네이버": [], "야후": []}

    class 야후:
        def __init__(self, s):
            불림["야후"].append(s)

        @property
        def earnings_estimate(self):
            # 올해(0y) EPS 는 야후도 준다 — 네이버 값이 앞서야 한다. 내년(+1y)은 야후만 준다
            return _표({"0y": {"avg": 40000.0, "low": 30000.0, "high": 50000.0, "numberOfAnalysts": 20},
                        "+1y": {"avg": 52000.0, "low": 41000.0, "high": 60000.0, "numberOfAnalysts": 18}})

        def __getattr__(self, name):
            return None

    class 가짜응답:
        status_code = 200

        def __init__(self, j):
            self._j = j

        def json(self):
            return self._j

    class 가짜네이버:
        def get(self, url, **kw):
            불림["네이버"].append(url)
            return 가짜응답(_삼성)

    monkeypatch.setattr("yfinance.Ticker", 야후)
    monkeypatch.setattr(H, "공용_동기", lambda 이름, **설정: 가짜네이버())
    monkeypatch.setattr(M, "start_background_tasks", lambda *a, **k: None)
    with TestClient(app) as c:
        yield c, 불림
    비우기()


def _줄(응답: dict, 해: int) -> dict:
    return next(r for r in 응답["annual"] if r["period"] == str(해))


class Test라우트:
    def test_국내는_네이버_추정을_더하고_같은_해는_네이버가_앞선다(self, 손님):
        c, 불림 = 손님
        r = c.get("/api/v1/stocks/KR/NV0001/forecasts")
        assert r.status_code == 200, r.text
        j = r.json()
        assert 불림["네이버"] and 불림["네이버"][0].endswith("/stock/NV0001/finance/annual")
        올해 = _줄(j, _해)
        assert 올해["source"] == "naver" and 올해["eps_est"] == 45308, "같은 해는 네이버(국내 증권사 평균)가 앞선다"
        assert 올해["op_income_est"] == 3_815_918 * 1e8 and 올해["per_est"] == 3.93 and 올해["roe_est"] == 53.84
        assert 올해["eps_low"] == 30000.0 and 올해["eps_analysts"] == 20, "네이버에 없는 칸은 야후가 채운다"
        assert _줄(j, _해 + 1)["eps_est"] == 52000.0, "네이버에 없는 해는 야후 그대로"
        assert j.get("_판") == 2

    def test_옛_판은_신선해도_다시_받고_빠진_칸은_옛것으로(self, 손님):
        from app.db.database import SessionLocal
        from app.models.stock import ForecastsCache
        c, 불림 = 손님
        db = SessionLocal()
        db.add(ForecastsCache(symbol="NV0002", market="KR", fetched_at=datetime.utcnow() - timedelta(hours=1),
                              data={"annual": [{"period": str(_해), "type": "forecast", "eps_est": 1.0,
                                                "eps_90d_ago": 777.0}], "quarterly": []}))
        db.commit(); db.close()
        j = c.get("/api/v1/stocks/KR/NV0002/forecasts").json()
        assert 불림["네이버"], "한 시간 된 옛 판(네이버 없이 받은 것)을 그대로 내줬다"
        올해 = _줄(j, _해)
        assert 올해["eps_est"] == 45308 and 올해["op_income_est"] == 3_815_918 * 1e8
        assert 올해["eps_90d_ago"] == 777.0, "이번에 안 온 칸은 옛 판으로 메운다"
        # 새 판으로 담겼다 — 다음 요청은 다시 받지 않는다
        n = len(불림["네이버"])
        from app.api.routes.stocks.metrics import 컨센서스열쇠
        from app.core.cache import cache
        cache.delete(컨센서스열쇠("NV0002", "KR"))
        assert c.get("/api/v1/stocks/KR/NV0002/forecasts").json()["_판"] == 2
        assert len(불림["네이버"]) == n

    def test_해외는_네이버에_묻지_않는다(self, 손님):
        c, 불림 = 손님
        j = c.get("/api/v1/stocks/US/NVUS1/forecasts").json()
        assert 불림["네이버"] == []
        assert _줄(j, _해)["eps_est"] == 40000.0 and "source" not in _줄(j, _해)
