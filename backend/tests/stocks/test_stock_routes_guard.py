"""종목 화면을 지키는 것들(점검 1~13) — 요청 제한·캐시 열쇠·입력 꼴·알림 상한·실시간 구독·소셜 로그인.

여기서 못 박는 것
  1  제한은 '길' 단위로 센다(종목 기호만 바꿔 가며 부르면 새로 시작하던 것) · 한 사람 전체 상한 분당 600번 ·
     바깥에 나갈 때만 세는 예산(core/external_budget)
  2  True-Client-IP 가 주소 꼴이 아니면 믿지 않는다
  3  차트 기간·간격은 정한 값만, 별칭은 한 열쇠로 · 캐시 몸집에 열쇠 길이도 센다
  4  캐시 열쇠에 시장이 들어간다 · 빈 결과가 좋은 값을 덮지 않는다
  5  상장 목록에 없는 종목은 바깥에 안 묻는다
  6  실시간 구독 — (종목, 시장) 짝으로 세고, 순위는 서로 다른 주소 수로, 주소마다 구독 상한
  7  가격 알림 상한 — 켤 때·고칠 때도 · 확인은 사람마다 고르게
  8  미국 뉴스의 링크·그림도 http(s) 만
  9  크기가 끝없이 늘던 사전에 상한
 10  종목 꼴 — 글자·숫자로 시작
 11  서명 키가 어디서 왔는지 관리자 화면에
 12  소셜 로그인 state 를 브라우저에 묶는다
 13  CORS 사전 요청은 길게 기억하게
바깥(야후·네이버·DART …)에는 나가지 않는다 — 모두 가짜로 바꾼다.
"""
import asyncio
import re
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

from app.core.cache import cache
from app.main import app


class _요청:
    """slowapi·외부예산이 보는 만큼만 흉내 낸 요청"""
    def __init__(self, 주소="10.0.0.1", 머리=None):
        self.client = type("C", (), {"host": 주소})()
        self.headers = dict(머리 or {})
        self.scope = {"type": "http"}


@pytest.fixture
def client():
    return TestClient(app)


class _빈종목:
    """yfinance.Ticker 대역 — 무엇을 물어도 없다(바깥에 안 나간다)"""
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        return None


# ── 1) 요청 제한의 범위 ─────────────────────────────────────────
class Test제한_범위:
    def test_모든_제한기가_길_단위로_센다(self):
        import sys

        from slowapi import Limiter

        import app.api.routes.stocks  # noqa: F401  — 종목 길을 다 올린다
        제한기들 = {}
        for 이름, 모듈 in sys.modules.copy().items():
            if 이름.startswith("app.") and isinstance(getattr(모듈, "limiter", None), Limiter):
                제한기들[id(모듈.limiter)] = (이름, 모듈.limiter)
        assert len(제한기들) >= 13, sorted(n for n, _ in 제한기들.values())
        url단위 = [n for n, l in 제한기들.values() if l._key_style != "endpoint"]
        assert not url단위, f"주소 단위로 세는 제한기가 남았다 — 기호만 바꾸면 새로 시작한다: {url단위}"

    def test_종목을_바꿔도_한_길로_센다(self, client):
        """예전(url)에는 종목마다 따로 60번이었다 — 기호만 바꿔 가며 부르면 제한이 없는 것과 같았다"""
        for i in range(60):
            assert client.get(f"/api/v1/stocks/US/ZQ{i}/disclosures").status_code == 200
        assert client.get("/api/v1/stocks/US/ZQNEW/disclosures").status_code == 429

    def test_20종목을_넘겨_봐도_길마다_넉넉하다(self, client):
        """1분에 20종목을 넘겨 보며 탭마다 한두 번씩 열어도 안 막힌다(길마다 60번 이상, 시세·차트·퀀트는 120번)"""
        from app.api.routes.stocks import _common as _공용
        한도 = {}
        for 열쇠, 제한들 in _공용.limiter._route_limits.items():
            for 제한 in 제한들:
                if 제한.limit.get_expiry() == 60:
                    한도[열쇠.rsplit(".", 1)[-1]] = 제한.limit.amount
        for 길 in ("get_stock_price", "get_stock_ohlcv", "get_quant_score"):
            assert 한도.get(길, 0) >= 120, (길, 한도.get(길))
        for 길 in ("get_stock_detail", "get_stock_nxt", "get_earnings", "get_analyst", "get_forecasts",
                   "get_metrics_history", "get_stock_news", "get_stock_dividends", "get_fundamentals",
                   "get_financials", "get_disclosures", "valuation_position"):
            assert 한도.get(길, 0) >= 60, (길, 한도.get(길))
        for 길 in ("get_supply_demand", "get_etf_holdings"):
            assert 한도.get(길, 0) >= 30, (길, 한도.get(길))
        # 실제로도 — 20종목 × 3번
        for i in range(20):
            for _ in range(3):
                assert client.get(f"/api/v1/stocks/US/ZR{i}/disclosures").status_code == 200

    def test_한_사람_전체는_분당_600번까지(self, client):
        """길마다 기본 300번이라 길을 바꿔 가며 부르면 끝이 없었다 — 한 사람(IP) 전체에 600번 상한"""
        길들 = ["/", "/health", "/api/v1/auth/oauth/providers"]
        for i in range(600):
            r = client.get(길들[i % 3])
            assert r.status_code == 200, (i, r.status_code)
        r = client.get("/api/v1/auth/oauth/providers")
        assert r.status_code == 429, "601번째도 받았다 — 전체 상한이 없다"

    def test_전체_상한은_사람마다_따로(self, client):
        for i in range(600):
            client.get(["/", "/health"][i % 2], headers={"True-Client-IP": "203.0.113.7"})
        assert client.get("/health", headers={"True-Client-IP": "203.0.113.8"}).status_code == 200


class Test외부예산:
    def test_정한_만큼만_쓰고_다_쓰면_거짓(self):
        from app.core import external_budget as B
        나 = _요청("10.1.1.1")
        assert all(B.쓰기(나, "metrics-history") for _ in range(6))
        assert B.쓰기(나, "metrics-history") is False
        assert B.남은수(나, "metrics-history") == 0
        assert B.쓰기(_요청("10.1.1.2"), "metrics-history") is True, "다른 사람 몫까지 썼다"

    def test_다_쓰면_429_와_다시_될_때(self):
        from app.core import external_budget as B
        나 = _요청("10.1.1.3")
        for _ in range(6):
            B.쓰기(나, "metrics-history")
        e = B.다씀(나, "metrics-history")
        assert e.status_code == 429 and 1 <= int(e.headers["Retry-After"]) <= 60

    def test_요청이_없는_배경_일은_안_센다(self):
        from app.core import external_budget as B
        assert all(B.쓰기(None, "metrics-history") for _ in range(20))

    def test_지난_값이_있으면_429_대신_지난_값(self):
        from app.api.routes.stocks._common import 예산_쓰기
        나 = _요청("10.1.1.4")
        for _ in range(6):
            assert 예산_쓰기(나, "metrics-history") is None
        assert 예산_쓰기(나, "metrics-history", {"지난": 1}) == {"지난": 1}
        with pytest.raises(Exception) as e:
            예산_쓰기(나, "metrics-history")
        assert getattr(e.value, "status_code", None) == 429


class Test예산은_바깥에_나갈_때만:
    def test_지표추이는_새로_받을_때만_센다(self, client, monkeypatch):
        """재무지표 추이는 6/분이었다(종목을 넘겨 보는 사람도 막혔다). 이제 길은 60/분, 바깥 조회만 6/분"""
        from app.api.routes.stocks.metrics import 지표추이열쇠
        monkeypatch.setattr("yfinance.Ticker", _빈종목)
        담긴 = {"annual": [{"period": "2025"}], "quarterly": []}
        cache.set(지표추이열쇠("ZMCACHED", "US"), 담긴, 60)
        for i in range(6):
            assert client.get(f"/api/v1/stocks/US/ZM{i}/metrics-history").status_code == 200
        r = client.get("/api/v1/stocks/US/ZM9/metrics-history")
        assert r.status_code == 429 and "retry-after" in r.headers, "바깥 조회 예산이 없다"
        # 캐시에 있는 것은 예산을 다 써도 준다
        for _ in range(10):
            r = client.get("/api/v1/stocks/US/ZMCACHED/metrics-history")
            assert r.status_code == 200 and r.json() == 담긴
        # 방금 못 받은 종목(빈손 표시)도 바깥에 안 나가니 준다
        assert client.get("/api/v1/stocks/US/ZM0/metrics-history").status_code == 200


# ── 2) 손님 주소 ──────────────────────────────────────────────
class Test제한열쇠:
    @pytest.mark.parametrize("머리, 기대", [
        ("203.0.113.9", "203.0.113.9"),
        (" 2001:db8::1 ", "2001:db8::1"),
        ("not-an-ip", "10.9.9.9"),
        ("203.0.113.9, 10.0.0.1", "10.9.9.9"),
        ("x" * 300, "10.9.9.9"),
        ("", "10.9.9.9"),
    ])
    def test_주소_꼴이_아니면_믿지_않는다(self, 머리, 기대):
        """앞단(Cloudflare)이 덮어쓰는 칸이지만, 주소 꼴이 아닌 값은 손님이 적은 것 — 그대로 열쇠로 쓰면 글자를
        바꿀 때마다 새 사람이 되고(제한 우회) 긴 글자가 열쇠로 쌓인다"""
        from app.core.rate_limit_key import 제한열쇠
        assert 제한열쇠(_요청("10.9.9.9", {"true-client-ip": 머리})) == 기대


# ── 3) 차트 값 ────────────────────────────────────────────────
class Test차트_값:
    @pytest.fixture
    def 봉(self, monkeypatch):
        from app.api.routes.stocks import price as P
        불림 = []

        async def 가짜(market, symbol, period, interval):
            불림.append((market, symbol, period, interval))
            return [{"date": "2026-01-02", "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 10}]
        monkeypatch.setattr(P, "_ohlcv", 가짜)
        return 불림

    @pytest.mark.parametrize("질의", ["period=7y", "period=ytd", "interval=4h", "interval=2wk",
                                      "period=" + "1" * 50, "interval=1d%27"])
    def test_정하지_않은_값은_422(self, client, 봉, 질의):
        assert client.get(f"/api/v1/stocks/US/ZOHA/ohlcv?{질의}").status_code == 422
        assert 봉 == [], "거를 값으로 바깥에 나갔다"

    def test_별칭은_한_열쇠(self, client, 봉):
        assert client.get("/api/v1/stocks/US/ZOHB/ohlcv?period=6m&interval=1d").status_code == 200
        assert client.get("/api/v1/stocks/US/zohb/ohlcv?period=6mo&interval=1d").status_code == 200
        assert len(봉) == 1 and 봉[0][1:] == ("ZOHB", "6mo", "1d")

    def test_분봉은_기간을_하나로(self, client, 봉):
        for 기간 in ("1y", "max", "5d"):
            assert client.get(f"/api/v1/stocks/US/ZOHC/ohlcv?period={기간}&interval=5m").status_code == 200
        assert len(봉) == 1 and 봉[0][2:] == ("60d", "5m")

    def test_정규화(self):
        from app.api.routes.stocks.price import 봉_정규화, 봉열쇠
        assert 봉_정규화("aapl", "3m", "1h") == ("AAPL", "60d", "60m")
        assert 봉_정규화("x", "max", "1m") == ("X", "5d", "1m")
        assert 봉_정규화("x", "1m", "1d") == ("X", "1mo", "1d")
        assert 봉열쇠("KR", "X", "1y", "1d") != 봉열쇠("US", "X", "1y", "1d")

    def test_캐시_몸집에_열쇠도_센다(self):
        from app.core.cache import TTLCache
        c = TTLCache()
        c.set("k", True, 60)
        c.set("k" * 2000, True, 60)
        assert c._bytes["k" * 2000] - c._bytes["k"] >= 1999, "열쇠 길이를 안 셌다"


# ── 4) 시장이 들어간 열쇠 ─────────────────────────────────────
class Test시장_열쇠:
    def test_열쇠마다_시장이_다르면_다르다(self):
        from app.api.routes.stocks.analyst import 실적열쇠, 투자의견열쇠
        from app.api.routes.stocks.metrics import 지표추이열쇠, 컨센서스열쇠
        from app.services.fundamentals.fundamentals_service import 재무열쇠, 지표열쇠
        for f in (지표열쇠, 재무열쇠, 실적열쇠, 투자의견열쇠, 지표추이열쇠, 컨센서스열쇠):
            assert f("AAPL", "US") != f("AAPL", "KR"), f.__name__
            assert "US" in f("AAPL", "US"), f.__name__

    def test_다른_시장의_빈_결과가_안_섞인다(self, client):
        from app.api.routes.stocks.analyst import 실적열쇠
        cache.set(실적열쇠("ZAAPL", "KR"), {"history": [], "upcoming": []}, 60)
        cache.set(실적열쇠("ZAAPL", "US"), {"history": [{"period": "2025Q4"}], "upcoming": []}, 60)
        assert client.get("/api/v1/stocks/US/ZAAPL/earnings").json()["history"] == [{"period": "2025Q4"}]

    def test_컨센서스를_못_받아도_지난_값을_새것처럼_다시_안_쓴다(self, monkeypatch):
        """예전엔 뒤에서 못 받아도 '지난 값과 합친 것(= 지난 값)' 을 지금 시각으로 DB 에 다시 써, 30일 된 값이
        '24시간 안의 신선한 값' 으로 둔갑했다"""
        import app.main as M
        from app.db.database import Base, SessionLocal, engine
        from app.models.stock import ForecastsCache
        Base.metadata.create_all(engine)
        옛때 = datetime.utcnow() - timedelta(days=3)
        db = SessionLocal()
        db.query(ForecastsCache).filter_by(symbol="ZFC1").delete()
        db.add(ForecastsCache(symbol="ZFC1", market="US", fetched_at=옛때,
                              data={"annual": [{"period": "2026", "eps_est": 5.0}], "quarterly": [], "fin_fx": None}))
        db.commit(); db.close()
        monkeypatch.setattr("yfinance.Ticker", _빈종목)
        monkeypatch.setattr(M, "start_background_tasks", lambda *a, **k: None)
        try:
            with TestClient(app) as c:
                r = c.get("/api/v1/stocks/US/ZFC1/forecasts")
                assert r.status_code == 200 and r.json()["annual"][0]["eps_est"] == 5.0
                time.sleep(0.5)                               # 뒤에서 받기가 끝날 시간
            db = SessionLocal()
            줄 = db.query(ForecastsCache).filter_by(symbol="ZFC1").one()
            assert abs((줄.fetched_at - 옛때).total_seconds()) < 1, "못 받았는데 지난 값을 새 시각으로 다시 썼다"
            db.close()
        finally:
            db = SessionLocal(); db.query(ForecastsCache).filter_by(symbol="ZFC1").delete(); db.commit(); db.close()


# ── 5) 상장 목록 ──────────────────────────────────────────────
class Test상장_확인:
    @pytest.fixture
    def 목록(self, monkeypatch):
        T = 한몸("app.services.listings.ticker_service")
        monkeypatch.setattr(T, "상장_확인", True)
        monkeypatch.setattr(T, "_kr_db", [{"s": f"{i:06d}.KS", "c": f"{i:06d}"} for i in range(1, 1201)]
                            + [{"s": "0193W0.KQ", "c": "0193W0"}])
        monkeypatch.setattr(T, "_us_db", [{"s": f"Z{i}"} for i in range(2100)] + [{"s": "BRK-B"}, {"s": "AAPL"}])
        T._기호모음.clear()
        from app.core.cache import cache
        cache.set("screen:kr_etf", {"069500": {}}, 60)       # 국내 ETF 목록도 받아 둔 서버
        yield T
        T._기호모음.clear()
        cache.delete("screen:kr_etf")

    def test_국내_ETF_목록을_아직_못_받았으면_모른다(self, 목록):
        """막 뜬 서버는 ETF 목록이 비어 있다 — '없는 종목' 이라고 하면 그때 연 국내 ETF 가 실시간 시세를 못 받는다"""
        from app.core.cache import cache
        assert 목록.상장됐나("069500", "KR") is None and 목록.상장됐나("999999", "KR") is False
        cache.delete("screen:kr_etf")
        assert 목록.상장됐나("069500", "KR") is None and 목록.상장됐나("000001", "KR") is True

    def test_있다_없다_모른다(self, 목록):
        T = 목록
        assert T.상장됐나("000001", "KR") is True
        assert T.상장됐나("000001.KS", "KR") is True
        assert T.상장됐나("0193w0", "KR") is True
        assert T.상장됐나("999999", "KR") is False
        assert T.상장됐나("BRK.B", "US") is True and T.상장됐나("brk-b", "US") is True
        assert T.상장됐나("ZZZZQ", "US") is False
        assert T.상장됐나("SPY", "ETF") is None, "ETF 는 이 목록으로 가리지 않는다"

    def test_목록이_덜_찼거나_꺼졌으면_모른다(self, 목록, monkeypatch):
        T = 목록
        monkeypatch.setattr(T, "_kr_db", [{"s": "005930.KS", "c": "005930"}])
        assert T.상장됐나("999999", "KR") is None
        monkeypatch.setattr(T, "상장_확인", False)
        assert T.상장됐나("ZZZZQ", "US") is None

    def test_목록에_없는_종목은_바깥에_안_묻는다(self, 목록, client, monkeypatch):
        from app.services.fundamentals import fundamentals_service as FS

        async def 묻지마(*a, **k):
            pytest.fail("상장 목록에 없는 종목인데 바깥에 물었다")

        async def DB없음(fn, *a):
            return (None, None) if getattr(fn, "__name__", "") == "_db_읽기" else None
        monkeypatch.setattr(FS, "_fetch_fund", 묻지마)
        monkeypatch.setattr(FS, "_fetch_fin", 묻지마)
        monkeypatch.setattr(FS, "_DB", DB없음)
        assert client.get("/api/v1/stocks/KR/999999/fundamentals").json() == {}
        fin = client.get("/api/v1/stocks/KR/999999/financials").json()
        assert not fin.get("annual") and not fin.get("quarterly")


# ── 6) 실시간 구독 ────────────────────────────────────────────
class Test실시간_구독:
    @pytest.fixture(autouse=True)
    def _비우기(self):
        from app.api.websocket import price_stream as PS
        from app.services.market import watched
        watched.비우기(); PS._ip_구독수.clear()
        yield
        watched.비우기(); PS._ip_구독수.clear()

    def test_같은_기호라도_시장이_다르면_따로(self):
        from app.services.market import watched
        asyncio.run(watched.subscribe([("0193W0", "KR")], "1.1.1.1"))
        asyncio.run(watched.subscribe([("0193W0", "ETF")], "2.2.2.2"))
        assert sorted(watched.snapshot()) == [("0193W0", "ETF"), ("0193W0", "KR")], "시장 칸을 덮어썼다"
        asyncio.run(watched.unsubscribe([("0193W0", "ETF")], "2.2.2.2"))
        assert watched.snapshot() == [("0193W0", "KR")]

    def test_순위는_서로_다른_주소_수로(self):
        """한 주소가 연결을 여럿 열어 같은 종목을 올려도 한 사람이다"""
        from app.services.market import watched
        for _ in range(5):
            asyncio.run(watched.subscribe([("ZONE", "US")], "9.9.9.9"))
        asyncio.run(watched.subscribe([("ZTWO", "US")], "1.1.1.1"))
        asyncio.run(watched.subscribe([("ZTWO", "US")], "2.2.2.2"))
        assert watched.snapshot()[0] == ("ZTWO", "US")
        assert watched.stats() == {"symbols": 2, "connections": 7}

    def test_주소마다_구독_종목_상한(self):
        from app.api.websocket import price_stream as PS
        assert PS.MAX_SUBS_PER_IP == 400
        assert asyncio.run(PS._구독자리_잡기("5.5.5.5", 200)) is True
        assert asyncio.run(PS._구독자리_잡기("5.5.5.5", 200)) is True
        assert asyncio.run(PS._구독자리_잡기("5.5.5.5", 1)) is False, "한 주소가 400개를 넘겨 구독했다"
        assert asyncio.run(PS._구독자리_잡기("6.6.6.6", 1)) is True, "다른 주소까지 막았다"
        asyncio.run(PS._구독자리_놓기("5.5.5.5", 200))
        assert asyncio.run(PS._구독자리_잡기("5.5.5.5", 150)) is True
        asyncio.run(PS._구독자리_놓기("5.5.5.5", 350))
        assert "5.5.5.5" not in PS._ip_구독수, "다 놓았는데 칸이 남았다"

    def test_구독할_짝을_거른다(self, monkeypatch):
        from app.api.websocket.price_stream import 구독할_짝들
        T = 한몸("app.services.listings.ticker_service")
        monkeypatch.setattr(T, "상장됐나", lambda s, m: False if s == "GONE" else None)
        짝 = 구독할_짝들(["AAPL", "AAPL", "..", "-X", "005930", "SPY", "BRK.B", "GONE", "현금", "MSFT"],
                       ["US", "US", "US", "US", "kr", "ETF", "US", "US", "KR", "JP"])
        assert 짝 == [("AAPL", "US"), ("005930", "KR"), ("SPY", "ETF"), ("BRK.B", "US")]

    def test_연결을_넘겨도_구독_상한에_걸리면_닫는다(self, client, monkeypatch):
        from starlette.websockets import WebSocketDisconnect

        from app.api.websocket import price_stream as PS
        PS._ip_구독수["testclient"] = PS.MAX_SUBS_PER_IP
        monkeypatch.setattr(PS, "_접속주소", lambda ws: "testclient")
        with pytest.raises(WebSocketDisconnect) as e:
            with client.websocket_connect("/ws/prices?symbols=AAPL&markets=US") as ws:
                ws.receive_json()
        assert e.value.code == 1008


# ── 7) 가격 알림 ──────────────────────────────────────────────
@pytest.fixture
def 알림DB(monkeypatch):
    """진짜 SQL(메모리 SQLite)로 알림 표 — 사람마다 고르게 고르는 것은 대역으로 못 본다"""
    import importlib
    import pkgutil

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    import app.db.database as D
    import app.models as 모델들
    from app.db.database import Base
    for 칸 in pkgutil.iter_modules(모델들.__path__):
        importlib.import_module(f"app.models.{칸.name}")
    엔진 = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(엔진)
    세션 = sessionmaker(bind=엔진)
    monkeypatch.setattr(D, "SessionLocal", 세션)
    from app.services import alert_checker as A
    monkeypatch.setattr(A, "_다음_사람", [0])
    return 세션


def _알림들(세션, 사람, 개수, 켜짐=True, 시작=0, 시장="US"):
    from app.models.stock import PriceAlert
    db = 세션()
    for i in range(시작, 시작 + 개수):
        db.add(PriceAlert(user_id=사람, symbol=f"Z{사람}S{i}", market=시장, name="x", direction="above",
                          target=10 ** 9, is_active=켜짐))
    db.commit(); db.close()


class Test알림_상한:
    def _나(self):
        return type("나", (), {"id": 7})()

    def test_꺼진_것을_다시_켤_때도_상한(self, 알림DB):
        from fastapi import HTTPException

        from app.api.routes import alerts as R
        from app.models.stock import PriceAlert
        _알림들(알림DB, 7, R.최대_알림수)
        db = 알림DB()
        db.add(PriceAlert(user_id=7, symbol="ZOFF", market="US", name="x", direction="above", target=1.0,
                          is_active=False))
        db.commit()
        꺼진것 = db.query(PriceAlert).filter_by(symbol="ZOFF").one()
        with pytest.raises(HTTPException) as e:
            R.켜고끄기.__wrapped__(request=None, alert_id=꺼진것.id, db=db, me=self._나())
        assert e.value.status_code == 400 and "30개" in e.value.detail
        with pytest.raises(HTTPException) as e:
            R.고치기.__wrapped__(request=None, 본문=R.고치기요청(direction="below", target=2.0),
                                alert_id=꺼진것.id, db=db, me=self._나())
        assert e.value.status_code == 400
        db.refresh(꺼진것)
        assert 꺼진것.is_active is False and 꺼진것.target == 1.0
        # 켜진 것을 끄는 것·켜진 것을 고치는 것은 된다
        켜진것 = db.query(PriceAlert).filter_by(user_id=7, is_active=True).first()
        R.고치기.__wrapped__(request=None, 본문=R.고치기요청(direction="below", target=3.0),
                            alert_id=켜진것.id, db=db, me=self._나())
        R.켜고끄기.__wrapped__(request=None, alert_id=켜진것.id, db=db, me=self._나())
        db.close()

    def test_꺼진_것이_많이_쌓여도_켜진_것을_다_센다(self, 알림DB):
        """예전엔 순서 없이 120줄만 꺼내 그 안에서 셌다 — 꺼진 것이 앞을 채우면 상한을 넘겨 걸 수 있었다"""
        from fastapi import HTTPException

        from app.api.routes import alerts as R
        _알림들(알림DB, 7, 200, 켜짐=False)
        _알림들(알림DB, 7, R.최대_알림수, 시작=500)
        db = 알림DB()
        본문 = R.알림요청(symbol="ZNEW", market="US", direction="above", target=5)
        with pytest.raises(HTTPException) as e:
            R.만들기.__wrapped__(request=None, 본문=본문, db=db, me=self._나())
        assert e.value.status_code == 400
        db.close()

    def test_같은_조건이_창_밖에_있어도_새로_안_만든다(self, 알림DB):
        from app.api.routes import alerts as R
        from app.models.stock import PriceAlert
        _알림들(알림DB, 7, 200, 켜짐=False)            # 같은 조건인 줄이 맨 뒤에 있다
        db = 알림DB()
        본문 = R.알림요청(symbol="Z7S199", market="US", direction="above", target=10 ** 9)
        나온것 = R.만들기.__wrapped__(request=None, 본문=본문, db=db, me=self._나())
        assert 나온것["is_active"] is True
        assert db.query(PriceAlert).filter_by(symbol="Z7S199").count() == 1
        db.close()


class Test알림_고르게:
    def test_한_사람이_회차를_채우지_못한다(self, 알림DB, monkeypatch):
        from app.models.stock import PriceAlert
        from app.services import alert_checker as A
        monkeypatch.setattr(A, "한회차_최대", 31)
        _알림들(알림DB, 1, 100)                       # 예전 빈틈으로 100개를 켜 둔 사람
        _알림들(알림DB, 2, 1)
        본것 = []
        monkeypatch.setattr(A, "_값", lambda s: 본것.append(s))
        A.확인하기()
        db = 알림DB()
        사람 = {s: db.query(PriceAlert.user_id).filter_by(symbol=s).scalar() for s in 본것}
        db.close()
        assert "Z2S0" in 본것, "다른 사람의 알림을 안 봤다"
        assert sum(1 for u in 사람.values() if u == 1) <= 30

    def test_회차마다_돌아가며_본다(self, 알림DB, monkeypatch):
        from app.services import alert_checker as A
        monkeypatch.setattr(A, "한회차_최대", 20)
        for 사람 in (1, 2, 3):
            _알림들(알림DB, 사람, 10)
        본것 = []
        monkeypatch.setattr(A, "_값", lambda s: 본것.append(s))
        A.확인하기()
        첫회 = set(본것)
        본것.clear()
        A.확인하기()
        assert any(s.startswith("Z3S") for s in 본것), "다 못 본 회차 다음에도 늘 같은 사람부터 봤다"
        assert 첫회 | set(본것) >= {f"Z{u}S{i}" for u in (1, 2, 3) for i in range(10)}

    def test_시세_받을_종목도_사람마다_고르게(self, 알림DB, monkeypatch):
        from app.services import alert_checker as A
        monkeypatch.setattr(A, "한회차_최대", 5)
        _알림들(알림DB, 1, 50)
        _알림들(알림DB, 2, 1)
        assert ("Z2S0", "US") in A.켜진_알림종목()

    def test_값이_안_온_종목은_10분_쉰다(self, monkeypatch):
        S = 한몸("app.services.scheduler")
        S._알림시세_쉼[("해외", "GONE")] = time.time()
        _, 해외 = S._알림_받을종목([("GONE", "US"), ("AAPL", "US")], True, True, lambda k: None)
        assert 해외 == ["AAPL"]
        S._알림시세_쉼[("해외", "GONE")] = time.time() - S.알림시세_쉼초 - 1
        _, 해외 = S._알림_받을종목([("GONE", "US")], True, True, lambda k: None)
        assert 해외 == ["GONE"]

    def test_받았는데_값이_없으면_쉬게_한다(self, monkeypatch):
        S = 한몸("app.services.scheduler")
        from app.services import alert_checker as A
        monkeypatch.setattr(S.market_hours, "kr_session", lambda *a: "closed")
        monkeypatch.setattr(S.market_hours, "us_session", lambda *a: "regular")
        monkeypatch.setattr(A, "켜진_알림종목", lambda: [("AAPL", "US"), ("GONE", "US")])

        async def 받기(syms):
            return {"AAPL": {"price": 1.0}}, None
        monkeypatch.setattr(S, "fetch_yf_quotes_with_fallback", 받기)
        monkeypatch.setattr(S, "_해외시세_담기", lambda sym, q, ttl: True)
        asyncio.run(S.알림종목_시세_받기())
        assert ("해외", "GONE") in S._알림시세_쉼 and ("해외", "AAPL") not in S._알림시세_쉼


# ── 8) 미국 뉴스 주소 ──────────────────────────────────────────
class Test미국_뉴스_주소:
    def test_javascript_주소는_싣지_않는다(self, client, monkeypatch):
        class 뉴스종목:
            def __init__(self, *a, **k):
                self.news = [
                    {"content": {"title": "나쁜 링크", "canonicalUrl": {"url": "javascript:alert(1)"}}},
                    # 발행 시각이 있어야 실린다 — 30일보다 묵었거나 시각을 모르는 기사는 뺀다(종목 뉴스 묵은 기사 빼기)
                    {"content": {"title": "좋은 기사", "canonicalUrl": {"url": "https://example.com/a"},
                                 "pubDate": __import__("datetime").datetime.now(
                                     __import__("datetime").timezone.utc).isoformat(),
                                 "thumbnail": {"originalUrl": "java\nscript:alert(2)"}}},
                ]
        monkeypatch.setattr("yfinance.Ticker", 뉴스종목)
        monkeypatch.setattr("app.services.news_service.get_us_news", lambda *a, **k: [])
        monkeypatch.setattr("app.api.routes.stocks.news._구글뉴스", lambda *a, **k: [])   # 바깥에 안 나간다
        r = client.get("/api/v1/stocks/US/ZNEWS/news")
        assert r.status_code == 200
        제목 = {n["title"]: n for n in r.json()}
        assert "나쁜 링크" not in 제목
        assert 제목["좋은 기사"]["link"] == "https://example.com/a" and not 제목["좋은 기사"].get("image")


# ── 9) 크기에 상한 ────────────────────────────────────────────
class Test상한사전:
    def test_넘치면_가장_오래된_것부터_버린다(self):
        from app.core.bounded_dict import 상한사전
        d = 상한사전(3)
        for k in "abcd":
            d[k] = 1
        assert list(d) == ["b", "c", "d"]
        d["b"] = 2                                       # 다시 쓰면 새것
        d["e"] = 1
        assert list(d) == ["d", "b", "e"]

    def test_끝없이_늘던_사전들(self):
        from app.core import backoff
        from app.core.bounded_dict import 상한사전
        from app.services.fundamentals import kr_quarterly
        assert isinstance(kr_quarterly.못쓴까닭, 상한사전) and kr_quarterly.못쓴까닭.최대 <= 5000
        b = backoff.쉼표()
        assert isinstance(b._연속실패, 상한사전)
        for i in range(backoff.이름_상한 + 50):          # 이름이 끝없이 들어와도
            b.기록(f"이름{i}", True)
        assert len(b._연속실패) <= backoff.이름_상한


# ── 10) 종목 꼴 ───────────────────────────────────────────────
class Test종목_꼴:
    @pytest.mark.parametrize("기호", ["005930", "005930.KS", "035720.KQ", "0193W0", "BRK-B", "BRK.B", "AAPL",
                                      "^KS11"[1:], "A" * 20])
    def test_받는_꼴(self, 기호):
        from app.api.routes.stocks._common import _SYMBOL_PATTERN
        assert re.match(_SYMBOL_PATTERN, 기호)

    @pytest.mark.parametrize("기호", ["..", "-", ".KS", "-BRK", "A" * 21, "AAPL$", "삼성", "", " AAPL", "A B"])
    def test_안_받는_꼴(self, 기호):
        from app.api.routes.stocks._common import _SYMBOL_PATTERN
        assert not re.match(_SYMBOL_PATTERN, 기호)

    def test_종목_길도_알림도_같은_꼴(self, client):
        from pydantic import ValidationError

        from app.api.routes import alerts as R
        assert client.get("/api/v1/stocks/US/-X/disclosures").status_code == 422
        assert client.get("/api/v1/stocks/US/BRK.B/disclosures").status_code == 200
        with pytest.raises(ValidationError):
            R.알림요청(symbol="..", market="US", direction="above", target=1)
        R.알림요청(symbol="0193W0", market="KR", direction="above", target=1)


# ── 11) 서명 키 ───────────────────────────────────────────────
class Test서명_키:
    def test_관리자_화면에_키_상태가_나온다(self):
        from app.api.routes.admin.system import get_system
        from app.core import security
        from app.core.config import settings
        d = get_system(_=None)
        assert d["secret_key_from_env"] is settings.secret_key_from_env()
        assert d["jwt_key_source"] in ("env", "db", "derived") and d["jwt_key_source"] == security.키_출처

    def test_뜰_때_DB_키를_읽으면_db(self, monkeypatch):
        import app.main as M
        from app.core import security
        monkeypatch.setattr(M, "start_background_tasks", lambda *a, **k: None)
        monkeypatch.setattr(security, "키_출처", "derived")
        원래키 = security.SECRET_KEY
        try:
            with TestClient(app):
                assert security.키_출처 == "db"
        finally:
            security.SECRET_KEY = 원래키

    def test_환경변수로_넣었나(self, monkeypatch):
        from app.core.config import _PLACEHOLDER, settings
        monkeypatch.setattr(settings, "SECRET_KEY", _PLACEHOLDER)
        assert settings.secret_key_from_env() is False
        monkeypatch.setattr(settings, "SECRET_KEY", "진짜-비밀")
        assert settings.secret_key_from_env() is True


# ── 12) 소셜 로그인 state ─────────────────────────────────────
class Test소셜로그인_표:
    @pytest.fixture
    def 구글(self, monkeypatch):
        from app.core import oauth
        from app.core.config import settings
        monkeypatch.setitem(oauth.PROVIDERS["google"], "client_id", "g")
        monkeypatch.setitem(oauth.PROVIDERS["google"], "client_secret", "s")
        monkeypatch.setattr(settings, "OAUTH_REDIRECT_BASE", "https://api.example.com")

        class 막힌손님:
            def __init__(self, *a, **k):
                pass

            def __enter__(self):
                raise RuntimeError("시험 — 공급자에 안 나간다")

            def __exit__(self, *a):
                return False
        import app.api.routes.auth as AU
        monkeypatch.setattr(AU.httpx, "Client", 막힌손님)
        return TestClient(app, base_url="https://api.example.com")

    def _시작(self, c):
        r = c.get("/api/v1/auth/oauth/google/login", follow_redirects=False)
        assert r.status_code in (302, 307)
        state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
        return r, state

    def test_시작하면_표를_쿠키와_state_에_둔다(self, 구글):
        from app.core.security import decode_token
        r, state = self._시작(구글)
        쿠키 = r.headers["set-cookie"]
        assert "oauth_nonce=" in 쿠키 and "HttpOnly" in 쿠키 and "Path=/api/v1/auth/oauth" in 쿠키
        assert "samesite=lax" in 쿠키.lower() and "Max-Age=600" in 쿠키 and "Secure" in 쿠키
        표 = re.search(r"oauth_nonce=([^;]+)", 쿠키).group(1)
        assert decode_token(state)["nonce"] == 표

    def test_다른_브라우저로_돌아오면_거절(self, 구글):
        _, state = self._시작(구글)
        남 = TestClient(app, base_url="https://api.example.com")      # 쿠키가 없다 — 공격자가 보낸 주소를 연 사람
        r = 남.get(f"/api/v1/auth/oauth/google/callback?code=c&state={state}", follow_redirects=False)
        assert "oauth_error=invalid_state" in r.headers["location"]

    def test_표가_다르면_거절(self, 구글):
        _, state = self._시작(구글)
        구글.cookies.set("oauth_nonce", "other-nonce", domain="api.example.com", path="/api/v1/auth/oauth")
        r = 구글.get(f"/api/v1/auth/oauth/google/callback?code=c&state={state}", follow_redirects=False)
        assert "oauth_error=invalid_state" in r.headers["location"]

    def test_같은_브라우저면_넘어가고_표는_한_번만(self, 구글):
        _, state = self._시작(구글)
        r = 구글.get(f"/api/v1/auth/oauth/google/callback?code=c&state={state}", follow_redirects=False)
        assert "oauth_error=provider_error" in r.headers["location"], r.headers["location"]   # 표는 통과했다
        assert "oauth_nonce=" in r.headers.get("set-cookie", "") and "Max-Age=0" in r.headers["set-cookie"]
        r = 구글.get(f"/api/v1/auth/oauth/google/callback?code=c&state={state}", follow_redirects=False)
        assert "oauth_error=invalid_state" in r.headers["location"], "쓴 표를 또 받았다"

    def test_돌아올_곳이_다른_호스트면_그쪽에서_한_번_시작한다(self, 구글):
        앞 = TestClient(app, base_url="https://front.example.com")
        r = 앞.get("/api/v1/auth/oauth/google/login", follow_redirects=False)
        assert r.headers["location"] == "https://api.example.com/api/v1/auth/oauth/google/login?hop=1"
        assert "oauth_nonce" not in r.headers.get("set-cookie", "")
        r = 앞.get("/api/v1/auth/oauth/google/login?hop=1", follow_redirects=False)
        assert r.headers["location"].startswith("https://accounts.google.com/"), "hop=1 인데 또 옮겼다"


# ── 13) CORS ─────────────────────────────────────────────────
def test_사전_요청은_10분_넘게_기억한다(client):
    """사전 요청(OPTIONS)을 자주 하면 종목 화면 요청마다 왕복이 하나씩 붙는다"""
    from app.main import _allowed_origins
    r = client.options("/api/v1/stocks/US/AAPL/price",
                       headers={"Origin": _allowed_origins[0], "Access-Control-Request-Method": "GET"})
    assert r.status_code == 200
    assert int(r.headers["access-control-max-age"]) >= 600
