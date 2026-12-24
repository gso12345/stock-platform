"""
자산배분·백테스트 보안 점검 — 사용자: "백테스팅 자산배분 전체코드를 보고 개선할 점과 추가할 점,성능 및 보안점검을 해줘."

  ① 진입·청산 조건 개수·크기에 상한이 없어, 조건 5,000개짜리 요청 하나가 서버를 27초 붙잡았다
  ② 날짜에 범위가 없어 0001-01-01 이 들어오면 500 이 났다
  ③ 전략·실험을 한 사람이 끝없이 저장할 수 있었고, 실험 목록은 최근 50개만 보였다. 전략 설명에 글자 수 상한이 없었다
  ④ /run 에 남의 전략 번호를 적으면 내 결과가 그 전략에 매달렸다
  ⑤ 요청 제한이 X-Forwarded-For 맨 앞(요청하는 쪽이 마음대로 적는 칸)으로 세어져, 값을 바꿔 가며 보내면 다 피했다
  ⑥ 요청 본문 크기에 상한이 없어 수십 MB JSON 하나로 서버 메모리를 넘길 수 있었다
"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from helpers import 한몸
from pydantic import ValidationError

from app.main import app

R = 한몸("app.api.routes.backtest")


def 조건(n: int, logic: str = "AND") -> dict:
    return {"logic": logic, "conditions": [{"indicator": "RSI", "operator": ">", "value": 30, "period": 14}] * n}


def 신호몸(**더) -> dict:
    몸 = {"symbol": "AAPL", "market": "US", "start_date": "2024-01-02", "end_date": "2024-12-31",
          "entry_conditions": 조건(1), "exit_conditions": 조건(1, "OR")}
    몸.update(더)
    return 몸


# ── ① 조건 ─────────────────────────────────────────────────────

class Test조건_상한:
    @pytest.mark.parametrize("모델", [R.BacktestRequest, R.UniverseBacktestRequest])
    def test_한_묶음에_스무_개까지(self, 모델):
        모델(**신호몸(entry_conditions=조건(R.조건최대)))
        with pytest.raises(ValidationError, match="20개까지"):
            모델(**신호몸(entry_conditions=조건(R.조건최대 + 1)))
        with pytest.raises(ValidationError, match="20개까지"):
            모델(**신호몸(exit_conditions=조건(R.조건최대 + 1)))

    def test_묶는_법과_모양(self):
        with pytest.raises(ValidationError, match="AND 또는 OR"):
            R.BacktestRequest(**신호몸(entry_conditions=조건(1, "XOR")))
        with pytest.raises(ValidationError, match="모양"):
            R.BacktestRequest(**신호몸(entry_conditions={"logic": "AND", "conditions": "RSI>30"}))
        with pytest.raises(ValidationError, match="모양"):
            R.BacktestRequest(**신호몸(entry_conditions={"logic": "AND", "conditions": [1, 2]}))
        # 모르는 지표는 돌리기 전에 까닭을 말한다(2026-12 점검) — 예전엔 말없이 '안 맞음' 이라 거래 0건으로 끝났다.
        # 저장한 전략을 불러오는 길(GET)은 이 검사를 안 거치므로 여전히 열리고, 돌릴 때 무엇을 고칠지 보인다.
        # 빈 묶음은 그대로 받는다(청산 조건 없이 들고 가기)
        with pytest.raises(ValidationError, match="진입 조건 1번째: 알 수 없는 지표 '옛지표'"):
            R.BacktestRequest(**신호몸(entry_conditions={"conditions": [{"indicator": "옛지표"}]}))
        R.BacktestRequest(**신호몸(exit_conditions={}))

    def test_크기(self):
        긴것 = {"logic": "AND", "conditions": [{"indicator": "RSI", "note": "가" * R.조건묶음최대}]}
        with pytest.raises(ValidationError, match="너무 커요"):
            R.BacktestRequest(**신호몸(entry_conditions=긴것))

    def test_전략_저장도_같다(self):
        몸 = {"name": "x", "market": "US", "entry_conditions": 조건(R.조건최대 + 1), "exit_conditions": 조건(1)}
        with pytest.raises(ValidationError, match="20개까지"):
            R.StrategySaveRequest(**몸)
        with pytest.raises(ValidationError):
            R.StrategySaveRequest(**{**몸, "entry_conditions": 조건(1), "description": "가" * 2001})
        R.StrategySaveRequest(**{**몸, "entry_conditions": 조건(1), "description": "가" * 2000})

    def test_라우트는_422(self):
        r = TestClient(app).post("/api/v1/backtest/run", json=신호몸(entry_conditions=조건(5000)))
        assert r.status_code == 422


# ── ② 날짜 ─────────────────────────────────────────────────────

class Test날짜:
    @pytest.mark.parametrize("날", ["0001-01-01", "1899-12-31", "2101-01-01"])
    def test_범위_밖은_막는다(self, 날):
        with pytest.raises(ValidationError, match="1900년부터 2100년"):
            R.BacktestRequest(**신호몸(start_date=날))
        with pytest.raises(ValidationError, match="1900년부터 2100년"):
            R.자산배분요청(assets=[{"symbol": "SPY", "weight": 1}], initial_amount=1, start_date=날,
                           end_date="2024-01-01")

    def test_끝은_받는다_그리고_모양을_맞춘다(self):
        assert R.BacktestRequest(**신호몸(start_date="1900-01-01")).start_date == "1900-01-01"
        assert R.BacktestRequest(**신호몸(start_date="2020-1-5")).start_date == "2020-01-05"

    def test_라우트는_500_이_아니라_422(self):
        r = TestClient(app).post("/api/v1/backtest/run", json=신호몸(start_date="0001-01-01"))
        assert r.status_code == 422


# ── ③④ 로그인한 사람 ─────────────────────────────────────────────

class _나:
    id = 765432
    email = "security@test.local"


@pytest.fixture
def 나로():
    from app.core.deps import get_current_user, require_user
    app.dependency_overrides[require_user] = lambda: _나()
    app.dependency_overrides[get_current_user] = lambda: _나()
    yield TestClient(app)
    app.dependency_overrides.pop(require_user, None)
    app.dependency_overrides.pop(get_current_user, None)
    from app.db.database import SessionLocal
    from app.models.stock import BacktestResult, PortfolioExperiment, Strategy
    s = SessionLocal()
    try:
        s.query(BacktestResult).filter(BacktestResult.user_id == _나.id).delete()
        s.query(PortfolioExperiment).filter(PortfolioExperiment.user_id == _나.id).delete()
        s.query(Strategy).filter(Strategy.user_id.in_([_나.id, _나.id + 1])).delete()
        s.commit()
    finally:
        s.close()


class Test저장_상한:
    def test_실험은_상한까지만_목록은_상한만큼(self, 나로, monkeypatch):
        monkeypatch.setattr(R, "저장최대", 3)
        몸 = {"name": "e", "assets": [{"symbol": "SPY", "market": "US", "weight": 100}], "currency": "USD",
              "initial_amount": 1000, "start_date": "2020-01-02", "end_date": "2021-01-04"}
        for _ in range(3):
            assert 나로.post("/api/v1/backtest/experiments", json=몸).status_code == 201
        r = 나로.post("/api/v1/backtest/experiments", json=몸)
        assert r.status_code == 400 and "3개까지" in r.json()["detail"]
        assert len(나로.get("/api/v1/backtest/experiments").json()) == 3

    def test_목록은_예전_50개가_아니라_상한만큼(self, 나로, monkeypatch):
        from app.db.database import SessionLocal
        from app.models.stock import PortfolioExperiment
        monkeypatch.setattr(R, "저장최대", 51)
        s = SessionLocal()
        try:
            s.add_all([PortfolioExperiment(user_id=_나.id, name=f"e{i}", currency="USD", initial_amount=1,
                                           start_date="2020-01-02", end_date="2021-01-04",
                                           assets=[{"symbol": "SPY", "market": "US", "weight": 100}])
                       for i in range(52)])
            s.commit()
        finally:
            s.close()
        assert len(나로.get("/api/v1/backtest/experiments").json()) == 51

    def test_전략은_살아_있는_것만_센다(self, 나로, monkeypatch):
        monkeypatch.setattr(R, "저장최대", 2)
        몸 = {"name": "s", "market": "US", "entry_conditions": 조건(1), "exit_conditions": 조건(1)}
        첫 = 나로.post("/api/v1/backtest/strategies", json=몸).json()["id"]
        assert 나로.post("/api/v1/backtest/strategies", json=몸).status_code == 200
        r = 나로.post("/api/v1/backtest/strategies", json=몸)
        assert r.status_code == 400 and "2개까지" in r.json()["detail"]
        assert 나로.delete(f"/api/v1/backtest/strategies/{첫}").status_code == 200
        assert 나로.post("/api/v1/backtest/strategies", json=몸).status_code == 200


@pytest.fixture
def 가짜시세(monkeypatch):
    def 시세(symbol, period, interval, market):
        나온것, d, i = [], date(2023, 6, 1), 0
        while d <= date(2024, 12, 31):
            if d.weekday() < 5:
                c = 100 + (i % 40)
                나온것.append({"date": d.isoformat(), "open": c, "high": c, "low": c, "close": c, "volume": 1})
                i += 1
            d += timedelta(days=1)
        return 나온것
    monkeypatch.setattr(R.yf_service, "get_ohlcv", 시세)


class Test남의_전략_번호:
    def _결과의_전략(self, 결과id: int):
        from app.db.database import SessionLocal
        from app.models.stock import BacktestResult
        s = SessionLocal()
        try:
            return s.query(BacktestResult).filter(BacktestResult.id == 결과id).one().strategy_id
        finally:
            s.close()

    def test_남의_것이면_안_붙이고_내_것이면_붙인다(self, 나로, 가짜시세):
        from app.db.database import SessionLocal
        from app.models.stock import Strategy
        s = SessionLocal()
        try:
            남의것 = Strategy(name="남", market="US", entry_conditions=조건(1), exit_conditions=조건(1),
                              user_id=_나.id + 1)
            내것 = Strategy(name="나", market="US", entry_conditions=조건(1), exit_conditions=조건(1), user_id=_나.id)
            s.add_all([남의것, 내것])
            s.commit()
            남id, 내id = 남의것.id, 내것.id
        finally:
            s.close()
        r = 나로.post("/api/v1/backtest/run", json=신호몸(strategy_id=남id))
        assert r.status_code == 200, r.text[:300]
        assert self._결과의_전략(r.json()["id"]) is None
        r = 나로.post("/api/v1/backtest/run", json=신호몸(strategy_id=내id))
        assert self._결과의_전략(r.json()["id"]) == 내id
        r = 나로.post("/api/v1/backtest/run", json=신호몸(strategy_id=999_999_999))
        assert self._결과의_전략(r.json()["id"]) is None


# ── ⑤ 요청 제한 열쇠 ─────────────────────────────────────────────

def _요청(헤더: dict, 주소: str = "10.0.0.9"):
    from starlette.requests import Request
    return Request({"type": "http", "method": "GET", "path": "/", "query_string": b"",
                    "headers": [(k.lower().encode(), v.encode()) for k, v in 헤더.items()],
                    "client": (주소, 1234), "server": ("t", 80), "scheme": "http"})


class Test제한열쇠:
    def test_앞단이_덮어쓰는_True_Client_IP_가_있으면_그것(self):
        from app.core.rate_limit_key import 제한열쇠
        assert 제한열쇠(_요청({"True-Client-IP": " 203.0.113.7 ", "X-Forwarded-For": "1.1.1.1"})) == "203.0.113.7"

    def test_CF_Connecting_IP_는_믿지_않는다(self):
        """운영에서 요청마다 다른 CF-Connecting-IP 를 적어 보내니 서른여섯 번이 다 통과했다 — 적은 값이 그대로 왔다"""
        from app.core.rate_limit_key import 제한열쇠
        assert 제한열쇠(_요청({"CF-Connecting-IP": "203.0.113.7"})) == "10.0.0.9"
        assert 제한열쇠(_요청({"CF-Connecting-IP": "203.0.113.7", "True-Client-IP": "198.51.100.4"})) == "198.51.100.4"

    def test_없으면_예전대로(self):
        from app.core.rate_limit_key import 제한열쇠
        assert 제한열쇠(_요청({"X-Forwarded-For": "1.1.1.1"})) == "10.0.0.9"
        assert 제한열쇠(_요청({"True-Client-IP": "  "})) == "10.0.0.9"

    def test_열두_곳이_다_이_열쇠로_센다(self):
        """하나라도 예전 열쇠로 남으면 그 문으로 다 피한다"""
        import importlib

        from app.core.rate_limit_key import 제한열쇠
        for 이름 in ["app.main", "app.api.routes.clienterr", "app.api.routes.auth", "app.api.routes.backtest._common",
                     "app.api.routes.search", "app.api.routes.admin._common", "app.api.routes.stocks._common",
                     "app.api.routes.push", "app.api.routes.ipo",
                     # 주가예측(app.api.routes.predict)은 메뉴째 지웠다 — 가치 위치는 종목 길(stocks._common 의 열쇠)로 옮겼다
                     "app.api.routes.screening", "app.api.routes.alerts"]:
            assert importlib.import_module(이름).limiter._key_func is 제한열쇠, 이름

    def test_커뮤니티는_토큰이_없을_때만_주소로(self):
        from app.api.routes.community._common import _account_key
        assert _account_key(_요청({"True-Client-IP": "203.0.113.8"})) == "203.0.113.8"

    def test_X_Forwarded_For_나_CF_Connecting_IP_를_바꿔도_같은_사람이면_막힌다(self):
        from app.api.routes import clienterr
        clienterr.limiter._storage.reset()
        try:
            c = TestClient(app)
            답들 = [c.post("/api/v1/client-errors", json={"무엇": "t"},
                           headers={"True-Client-IP": "203.0.113.9", "X-Forwarded-For": f"10.1.0.{i}",
                                    "CF-Connecting-IP": f"198.51.100.{i}"}).status_code
                    for i in range(21)]
            assert 답들[:20] == [200] * 20 and 답들[20] == 429
            # 다른 사람(다른 접속 주소)은 따로 센다
            assert c.post("/api/v1/client-errors", json={"무엇": "t"},
                          headers={"True-Client-IP": "203.0.113.10"}).status_code == 200
        finally:
            clienterr.limiter._storage.reset()


# ── ⑥ 본문 크기 ───────────────────────────────────────────────

class Test본문_크기:
    def test_길이를_밝힌_큰_본문은_413(self):
        from app.core.body_limit import 본문최대
        r = TestClient(app).post("/api/v1/client-errors", content=b"x" * (본문최대 + 1),
                                 headers={"content-type": "application/json"})
        assert r.status_code == 413

    def test_길이를_안_밝힌_큰_본문도_413(self):
        from app.core.body_limit import 본문최대

        def 조각들():
            for _ in range(본문최대 // 65536 + 2):
                yield b"x" * 65536
        r = TestClient(app).post("/api/v1/client-errors", content=조각들(),
                                 headers={"content-type": "application/json"})
        assert r.status_code == 413

    def test_길이를_안_밝힌_작은_본문은_그대로_닿는다(self):
        from app.api.routes import clienterr
        clienterr.limiter._storage.reset()

        def 조각들():
            yield b'{"\xeb\xac\xb4'
            yield '엇": "조각"}'.encode()
        r = TestClient(app).post("/api/v1/client-errors", content=조각들(),
                                 headers={"content-type": "application/json"})
        assert r.status_code == 200 and r.json() == {"ok": True}
        clienterr.limiter._storage.reset()

    def test_GET_은_안_본다(self):
        r = TestClient(app).get("/health")
        assert r.status_code == 200
