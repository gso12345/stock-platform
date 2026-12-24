"""미국 종목 백테스트 — 환율 반영 원화(사용자: "미국종목백테스트 금액은 환율을 반영해 원화로 적어줘").

예전엔 넣은 원화(1,000만 원)를 그대로 달러로 셈해 — 1,000만 달러어치를 산 셈 — 화면은 그것을 '원' 으로 적었다(수익률은
맞고 금액만 틀렸다). 이제 넣은 원화를 시작 날 환율로 달러로 바꿔 돌리고, 자산 곡선을 그날 환율로 원화로 바꿔 수익률·낙폭을
원화로 다시 잰다 — 한국에서 미국 주식을 산 사람이 겪는 그대로 환율의 오르내림이 들어간다.
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

from app.main import app

R = 한몸("app.api.routes.backtest")


@pytest.fixture(autouse=True)
def _횟수리셋():
    for _ in range(2):
        try:
            R.limiter._storage.reset()
        except Exception:
            pass
    yield


def _날들(n: int, 끝: date | None = None) -> list[date]:
    끝 = 끝 or date.today()
    날들, d = [], 끝 - timedelta(days=int(n * 1.5) + 10)
    while len(날들) < n:
        if d.weekday() < 5:
            날들.append(d)
        d += timedelta(days=1)
    return 날들


def _봉(날들, 값들):
    return [{"date": d.isoformat(), "open": v, "high": v, "low": v, "close": v, "volume": 1000} for d, v in zip(날들, 값들)]


@pytest.fixture
def 원천(monkeypatch):
    """주가는 늘 100 달러(평평), 원/달러는 1,000 → 1,100 으로 곧게 오른다 — 원화로 보면 10% 번 셈"""
    날들 = _날들(700)
    n = len(날들)
    환율 = [1000 + 100 * i / (n - 1) for i in range(n)]
    물음: list[str] = []
    상태 = {"환율": True}

    def 시세(symbol, period, interval, market):
        물음.append(symbol)
        if symbol == "USDKRW=X":
            if not 상태["환율"]:
                raise RuntimeError("환율 막힘")
            return _봉(날들, 환율)
        return _봉(날들, [100.0] * n)
    monkeypatch.setattr(R.yf_service, "get_ohlcv", 시세)
    return 날들, 물음, 상태


늘삼 = {"logic": "AND", "conditions": [{"indicator": "PRICE", "operator": ">", "value": 0}]}
안팜 = {"logic": "AND", "conditions": []}


def _몸(날들, **더):
    몸 = {"symbol": "AAPL", "market": "US", "start_date": 날들[300].isoformat(), "end_date": 날들[-1].isoformat(),
          "initial_capital": 10_000_000, "entry_conditions": 늘삼, "exit_conditions": 안팜, "position_size": 1.0}
    몸.update(더)
    return 몸


class Test환율찾기:
    def test_그날_또는_앞의_마지막(self):
        찾기 = R._환율찾기({date(2026, 1, 2): 1400.0, date(2026, 1, 5): 1410.0})
        assert 찾기("2026-01-02") == 1400.0 and 찾기("2026-01-05") == 1410.0
        assert 찾기("2026-01-04") == 1400.0, "주말 — 앞의 마지막"
        assert 찾기(date(2026, 1, 9)) == 1410.0
        assert 찾기("2025-12-31") == 1400.0, "앞이 없으면 가장 이른 값"


class Test첫평가날:
    def test_시작_날이나_그_뒤의_첫_봉(self):
        봉 = [{"date": "2026-01-02", "close": 1.0}, {"date": "2026-01-05", "close": 0},
             {"date": "2026-01-06", "close": None}, {"date": "2026-01-07", "close": 2.0}]
        assert R._첫평가날(봉, "2026-01-03") == "2026-01-07", "토요일 시작 · 종가 0·빈 줄은 엔진이 빼는 줄"
        assert R._첫평가날(list(reversed(봉)), "2026-01-03") == "2026-01-07", "차례와 상관없이 가장 이른 날"
        assert R._첫평가날(봉, "2026-01-02") == "2026-01-02"
        assert R._첫평가날(봉, "2026-02-01") == "2026-02-01", "뒤에 봉이 없으면 시작 날 그대로"


class Test원화로:
    def test_곡선은_그날_환율로_수익률은_넣은_원화부터(self):
        찾기 = R._환율찾기({date(2026, 1, 2): 1000.0, date(2026, 1, 5): 1100.0})
        # 첫 칸은 산 수수료(10달러)가 이미 빠진 값 — 수익률은 곡선의 첫 칸이 아니라 넣은 원화(1,000만 원)부터 잰다
        달러 = {"equity_curve": [{"date": "2026-01-02", "value": 9_990.0}, {"date": "2026-01-05", "value": 10_000.0}],
                "trades": [{"type": "만기청산", "entry_date": "2026-01-02", "exit_date": "2026-01-05",
                            "entry_price": 100.0, "exit_price": 100.0, "pnl_rate": 0.0, "net_pnl_rate": 0.0, "shares": 100}],
                "total_return": 0.0}
        원 = R._원화로(달러, 찾기, 10_000_000, 0.001, 0.0)
        assert [p["value"] for p in 원["equity_curve"]] == [9_990_000, 11_000_000]
        assert 원["total_return"] == 10.0 and 원["currency"] == "KRW", "첫 칸(999만 원)부터 재면 10.11%"
        assert 원["fx"] == {"pair": "USD/KRW", "start": 1000.0, "end": 1100.0}
        # 수수료 — 산 값(100×100×1,000원)과 판 값(100×100×1,100원)에 0.1%
        assert 원["costs"] == pytest.approx(10_000 * 1000 * 0.001 + 10_000 * 1100 * 0.001)
        assert 원["trades"] == 달러["trades"], "거래 표는 종목 값(달러) 그대로"


class Test단일_종목:
    def test_미국_종목은_원화로_환율이_오른_만큼(self, 원천):
        날들, 물음, _ = 원천
        r = TestClient(app).post("/api/v1/backtest/run", json=_몸(날들))
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["currency"] == "KRW" and d["fx"]["pair"] == "USD/KRW"
        첫 = d["equity_curve"][0]["value"]
        assert 첫 == pytest.approx(10_000_000, rel=0.01), "첫날 자산이 넣은 원화와 맞다(달러 1,000만이 아니다)"
        # 주가는 평평 — 시작 날부터 끝까지 환율이 오른 만큼 원화로 번다
        기대 = (d["fx"]["end"] / d["fx"]["start"] - 1) * 100
        assert d["total_return"] == pytest.approx(기대, abs=0.3)
        assert d["buy_and_hold"]["total_return"] == pytest.approx(기대, abs=0.3), "그냥 들고 있기도 같은 원화로"
        assert 물음.count("USDKRW=X") == 1

    def test_시작_날이_주말이어도_첫날_자산은_넣은_돈(self, 원천):
        """운영: 시작 날(일요일)의 환율 — 금요일 환율로 바꿔, 넣은 1,000만 원이 첫날 1,002만 9,173원으로 적혔다"""
        날들, _, _ = 원천
        월 = next(d for d in 날들[300:] if d.weekday() == 0)
        d = TestClient(app).post("/api/v1/backtest/run",
                                 json=_몸(날들, start_date=(월 - timedelta(days=2)).isoformat())).json()
        첫 = d["equity_curve"][0]
        assert 첫["date"][:10] == 월.isoformat()
        assert 첫["value"] == 10_000_000, "금요일 환율로 바꾸면 1,000만 1천여 원"
        assert d["buy_and_hold"]["curve"][0] == 10_000_000, "그냥 들고 있기 곡선도(값만 실린다)"
        # 끝 칸 — 주가가 평평하니 처음 바꾼 달러 그대로를 끝날 환율(1,100)로. 1달러 단위로 자르면 500원쯤 틀어진다
        그날환율 = 1000 + 100 * 날들.index(월) / (len(날들) - 1)
        assert d["equity_curve"][-1]["value"] == round(10_000_000 / 그날환율 * 1100)

    def test_국내_종목은_그대로(self, 원천):
        날들, 물음, _ = 원천
        r = TestClient(app).post("/api/v1/backtest/run", json=_몸(날들, symbol="005930", market="KR"))
        assert r.status_code == 200
        d = r.json()
        assert "USDKRW=X" not in 물음 and "fx" not in d and d.get("currency") in (None, "KRW")
        assert d["total_return"] == pytest.approx(0.0, abs=0.01)

    def test_환율을_못_받으면_달러라고_적는다(self, 원천):
        날들, _, 상태 = 원천
        상태["환율"] = False
        d = TestClient(app).post("/api/v1/backtest/run", json=_몸(날들)).json()
        assert d["currency"] == "USD" and "fx" not in d
        assert d["total_return"] == pytest.approx(0.0, abs=0.01)


class Test유니버스:
    def test_미국_목록도_원화로(self, 원천, monkeypatch):
        날들, 물음, _ = 원천
        r = TestClient(app).post("/api/v1/backtest/universe", json={
            "universe": "CUSTOM", "custom_symbols": ["AAPL", "MSFT"], "market": "US",
            "start_date": 날들[300].isoformat(), "end_date": 날들[-1].isoformat(),
            "entry_conditions": 늘삼, "exit_conditions": {"logic": "OR", "conditions": [
                {"indicator": "PRICE", "operator": "<", "value": 0}]}, "position_size": 1.0})
        assert r.status_code == 200, r.text[:300]
        d = r.json()
        assert d["currency"] == "KRW" and d["fx"]["pair"] == "USD/KRW" and 물음.count("USDKRW=X") == 1
        기대 = (d["fx"]["end"] / d["fx"]["start"] - 1) * 100
        assert all(x["total_return"] == pytest.approx(기대, abs=0.5) for x in d["results"]), d["results"]
