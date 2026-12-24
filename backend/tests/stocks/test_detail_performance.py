"""종목 상세의 속도·비용(점검 14~23) — 같은 것을 두 번 안 받기·마감 하나·눌러 둔 차트·빈손 기억·캐시부터.

여기서 못 박는 것
 14  국내 상세 — 같은 종목 네이버 조회는 한 번(겹침) · 받은 시세 15초 · 서버 루프에서는 연결을 같이 쓴다
 15  여럿을 기다려도 마감은 한 번(시한내결과들) · 야후 요청마다 시한 · DB 는 DB 전용 풀
 16  차트(/ohlcv)는 눌러 둔 gzip 바이트를 그대로 — 한 겹만, gzip 을 못 받는 쪽은 풀어서 · 못 받으면 잠시 안 묻는다
 17  분봉은 1분만 담는다 · Finnhub 캔들 권한이 없으면 6시간, 자료가 없으면 그 차트만 10분 안 묻는다
 18  지표 추이 — 못 받으면 1분, 재무제표가 없으면 3시간 빈손 · 지난 값으로 곧바로 답하고 못 받아도 안 덮는다
 19  실적 — 야후가 늦어도 빈 값으로 곧바로 · 없으면 한 시간 · DB 에 담긴 것은 야후에 안 묻는다
 20  퀀트 점수 — 지표가 비었는데 뒤에서 채우는 중이면 pending
 21  펀더멘털 DB — 한 번 읽고 나이로 가른다 · 쓰기는 한 문장(INSERT … ON CONFLICT)
 22  더 긴 일봉에서 잘라 쓴다 · 같은 차트는 한 번만 받는다 · 가치 위치는 시세를 정한 만큼만 기다린다
 23  api 풀 안에서는 그 자리에서 · 이름마다 연결 하나 · FMP 빈손 30분
 그리고 '화면이 보내는 차트 값' — 화면(frontend)이 보내는 (기간, 간격) 을 서버가 모두 받는지
바깥(야후·네이버·Finnhub·FMP …)에는 나가지 않는다 — 모두 가짜로 바꾼다.
"""
import asyncio
import concurrent.futures
import gzip
import json
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import get_args

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

from app.core.cache import cache
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def _남은초(열쇠):
    """캐시 칸이 앞으로 몇 초 더 신선한가(없으면 None)"""
    칸 = cache._store.get(열쇠)
    return None if 칸 is None else 칸[1] - time.time()


def _표(n: int, 분봉: bool = False) -> pd.DataFrame:
    """야후 가격표 대역"""
    날들 = pd.date_range("2026-01-05 09:30" if 분봉 else "2026-01-05", periods=n, freq="5min" if 분봉 else "D")
    return pd.DataFrame({"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5, "Volume": 10}, index=날들)


class _빈종목:
    """yfinance.Ticker 대역 — 무엇을 물어도 없다(= 받다가 실패한 것과 같다). 만든 수를 센다"""
    만든수 = 0

    def __init__(self, *a, **k):
        type(self).만든수 += 1

    def __getattr__(self, name):
        return None


def _야후재무_답(monkeypatch, 답):
    """야후 재무 시계열의 대역 — 답이 예외면 던진다. 물은 (주소 끝, 값들)을 적어 돌려준다"""
    from app.services.market import yahoo_financials as 야후재무
    물음 = []

    def 가짜(주소, 값들):
        물음.append((주소.rsplit("/", 1)[1], 값들))
        if isinstance(답, Exception):
            raise 답
        return 답
    monkeypatch.setattr(야후재무, "_받기", 가짜)
    return 물음


#: 답은 오는데 재무제표가 없다(ETF 따위) — 항목마다 이름표만 온다
_표없는답 = {"timeseries": {"result": [{"meta": {"symbol": ["X"], "type": ["annualTotalRevenue"]}}], "error": None}}


# ── 14) 국내 상세 ─────────────────────────────────────────────
class Test국내_상세:
    @pytest.fixture
    def 네이버(self, monkeypatch):
        price_fetcher = 한몸("app.services.market.price_fetcher")
        불림 = []

        async def 가짜(code6):
            불림.append(code6)
            await asyncio.sleep(0.05)
            return {"price": 70000, "name": "시험"}
        monkeypatch.setattr(price_fetcher, "fetch_naver_stock", 가짜)
        return 불림

    def test_같은_종목을_한꺼번에_물어도_네이버는_한_번(self, 네이버):
        from app.api.routes.stocks._common import 네이버_상세

        async def 본():
            return await asyncio.gather(네이버_상세("990001"), 네이버_상세("990001"), 네이버_상세("990002"))
        a, b, c = asyncio.run(본())
        assert a == b == c == {"price": 70000, "name": "시험"}
        assert sorted(네이버) == ["990001", "990002"], "같은 종목을 동시에 두 번 받았다"

    def test_받은_시세는_15초_담아_두고_다시_안_묻는다(self, 네이버, monkeypatch):
        from app.api.routes.stocks import _common as C
        monkeypatch.setattr(C.settings, "KIS_APP_KEY", "")
        cache.delete("price:990003")
        try:
            첫 = asyncio.run(C.get_kr_price("990003"))
            둘 = asyncio.run(C.get_kr_price("990003"))
            assert 첫["price"] == 둘["price"] == 70000
            assert 네이버 == ["990003"]
            assert 10 < _남은초("price:990003") <= 15
        finally:
            cache.delete("price:990003")

    def test_서버_루프에서는_연결을_같이_쓰고_다른_루프에서는_닫는다(self):
        from app.core import http as H

        async def 서버():
            H.서버루프_정하기()
            async with H.빌린_비동기("시험") as a:
                pass
            async with H.빌린_비동기("시험") as b:
                pass
            같이 = a is b and not a.is_closed
            await H.같이쓰는것_닫기()
            return 같이, a.is_closed
        assert asyncio.run(서버()) == (True, True), "서버 루프인데 요청마다 연결을 새로 맺는다 / 끝날 때 안 닫는다"

        async def 다른():
            async with H.빌린_비동기("시험") as a:
                pass
            async with H.빌린_비동기("시험") as b:
                pass
            return a is b, a.is_closed
        assert asyncio.run(다른()) == (False, True), "다른 루프의 연결을 같이 썼다(그 루프가 끝나면 못 쓴다)"


# ── 15) 마감 하나 ─────────────────────────────────────────────
class Test마감_하나:
    def test_여럿을_기다려도_마감은_한_번(self):
        from app.api.routes.stocks._common import 시한내결과들
        풀 = concurrent.futures.ThreadPoolExecutor(8)
        try:
            futs = [풀.submit(time.sleep, 0.6) for _ in range(5)]
            futs += [풀.submit(lambda: "빠름"), 풀.submit(lambda: 1 / 0)]
            시작 = time.monotonic()
            결과 = 시한내결과들(futs, 0.2)
            걸린 = time.monotonic() - 시작
        finally:
            풀.shutdown(wait=False)
        assert 결과 == [None] * 5 + ["빠름", None]
        assert 걸린 < 0.5, f"{걸린:.2f}초 — 마감이 작업마다 새로 시작한다"

    def test_야후_요청마다_시한(self):
        Y = 한몸("app.services.market.yf_service")
        YfData = Y.yf.data.YfData          # 처음 쓸 때 읽고, 읽은 바로 뒤 시한을 건다(core/lazy_modules)
        assert Y._시한_줄이기(None) == Y.YF_요청시한
        assert Y._시한_줄이기(Y.YF_요청시한 + 20) == Y.YF_요청시한
        assert Y._시한_줄이기(1) == 1                       # 더 짧게 부른 것은 그대로
        assert Y._시한_줄이기((1, Y.YF_요청시한 + 20)) == (1, Y.YF_요청시한)
        assert getattr(getattr(YfData(), "_session", None), "_시한걸림", False), "yfinance 세션에 시한을 못 걸었다"

    def test_나중에_끼운_세션에도_시한(self):
        """yf.download 는 부를 때마다 새 세션을 지어 YfData 에 끼운다 — 그 세션에도 시한이 붙어야 한다"""
        from yfinance._http import new_session
        Y = 한몸("app.services.market.yf_service")
        YfData = Y.yf.data.YfData
        옛세션 = YfData()._session
        새 = new_session()
        받은 = {}
        새.request = lambda *a, **kw: 받은.update(kw) or "응답"      # 바깥에 안 나간다
        try:
            YfData(session=새)                                    # yf.download 가 하는 일
            assert YfData()._session is 새 and getattr(새, "_시한걸림", False), "새로 끼운 세션에 시한이 없다"
            assert 새.get("https://example.invalid/", timeout=30) == "응답"
            assert 받은["timeout"] == Y.YF_요청시한
        finally:
            YfData(session=옛세션)

    def test_DB_는_DB_전용_풀에서(self):
        from app.api.routes.stocks._common import DB에서
        from app.services.fundamentals import fundamentals_service as FS
        assert asyncio.run(DB에서(lambda: threading.current_thread().name)).startswith("db")
        assert asyncio.run(FS._DB(lambda: threading.current_thread().name)).startswith("db")


# ── 16) 눌러 둔 차트 ──────────────────────────────────────────
class Test눌러_둔_차트:
    @pytest.fixture
    def 봉(self, monkeypatch):
        from app.api.routes.stocks import price as P
        불림 = []

        async def 가짜(market, symbol, period, interval):
            불림.append((market, symbol, period, interval))
            return [{"date": f"2020-01-{i % 28 + 1:02d}", "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5,
                     "volume": i} for i in range(3000)]
        monkeypatch.setattr(P, "_ohlcv", 가짜)
        return 불림

    def test_눌러_둔_바이트를_그대로_한_겹만(self, client, 봉):
        from app.api.routes.stocks.price import 봉열쇠
        길 = "/api/v1/stocks/US/ZGZ1/ohlcv?period=max&interval=1d"
        r = client.get(길, headers={"Accept-Encoding": "gzip"})
        assert r.status_code == 200 and r.headers["content-encoding"] == "gzip"
        assert "Accept-Encoding" in r.headers["vary"]
        assert len(r.json()) == 3000                     # 한 겹만 눌렸다(두 겹이면 한 번 풀어서는 JSON 이 아니다)
        담긴 = cache.get(봉열쇠("US", "ZGZ1", "max", "1d"))
        assert isinstance(담긴, bytes), "눌러 둔 바이트가 아니라 목록을 담았다"
        assert json.loads(gzip.decompress(담긴))[1]["volume"] == 1
        r2 = client.get(길, headers={"Accept-Encoding": "gzip"})
        assert r2.content == r.content and len(봉) == 1, "담긴 차트를 또 받았다"

    def test_gzip_을_못_받으면_풀어서(self, client, 봉):
        r = client.get("/api/v1/stocks/US/ZGZ2/ohlcv?period=max&interval=1d", headers={"Accept-Encoding": "identity"})
        assert r.status_code == 200 and "content-encoding" not in r.headers
        assert len(json.loads(r.content)) == 3000

    def test_못_받으면_예시로_답하고_잠시_다시_안_묻는다(self, client, monkeypatch):
        from app.api.routes.stocks import price as P
        불림 = []

        async def 빈손(*a):
            불림.append(a)
            return []
        monkeypatch.setattr(P, "_ohlcv", 빈손)
        for _ in range(3):
            r = client.get("/api/v1/stocks/US/ZGZ3/ohlcv?period=1y&interval=1d")
            assert r.status_code == 200 and isinstance(r.json(), list)
        assert len(불림) == 1, "못 받은 차트를 요청마다 또 물었다"
        assert cache.get(P.봉열쇠("US", "ZGZ3", "1y", "1d")) is None, "빈손을 좋은 값 자리에 담았다"


# ── 17) 분봉 · Finnhub 캔들 ───────────────────────────────────
class Test분봉과_핀허브:
    def test_분봉은_1분만_담는다(self, monkeypatch):
        Y = 한몸("app.services.market.yf_service")
        분봉들 = ("1m", "2m", "5m", "15m", "30m", "60m", "90m")
        monkeypatch.setattr(Y, "_야후일봉", lambda s, **k: _표(5, k.get("interval") in 분봉들))
        for 열쇠 in ("ohlcv:ZIN1:60d:5m", "ohlcv:ZIN1:6mo:1wk"):
            cache.delete(열쇠)
        assert Y.yf_service.get_ohlcv("ZIN1", "60d", "5m", "US")
        assert Y.yf_service.get_ohlcv("ZIN1", "6mo", "1wk", "US")
        assert Y.분봉_TTL <= 60 and _남은초("ohlcv:ZIN1:60d:5m") <= 60, "분봉을 몇 시간씩 들고 있다"
        assert _남은초("ohlcv:ZIN1:6mo:1wk") > 3600

    @pytest.fixture
    def 핀허브(self, monkeypatch):
        from app.core.config import settings
        from app.services.market import finnhub_service as F
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "시험키")
        monkeypatch.setattr(F, "_캔들_막힌때", [0.0])
        답 = {"상태": 200, "본문": {"s": "no_data"}}
        불림 = []

        def 가짜(self, endpoint, params={}):
            불림.append(params.get("symbol"))
            return 답["상태"], 답["본문"]
        monkeypatch.setattr(F.FinnhubService, "_get_상태", 가짜)
        return F, 답, 불림

    def test_캔들_권한이_없으면_6시간_안_묻는다(self, 핀허브):
        F, 답, 불림 = 핀허브
        답["상태"], 답["본문"] = 403, {"error": "You don't have access to this resource."}
        assert F.finnhub_service.get_candles("ZFH1", "1y", "D") == []
        assert F.finnhub_service.get_candles("ZFH2", "1y", "D") == []
        assert 불림 == ["ZFH1"], "권한이 없는데 다른 종목으로 또 물었다"
        assert F.캔들_막힘초 >= 6 * 3600

    def test_자료가_없으면_그_차트만_10분(self, 핀허브):
        F, 답, 불림 = 핀허브
        for 종목 in ("ZFH3", "ZFH3", "ZFH4"):
            assert F.finnhub_service.get_candles(종목, "1y", "D") == []
        assert 불림 == ["ZFH3", "ZFH4"]
        assert 0 < _남은초("fh:candle:ZFH3:1y:D:miss") <= 600


# ── 18) 지표 추이 ─────────────────────────────────────────────
class Test지표추이:
    @pytest.fixture
    def 빈손기록(self, monkeypatch):
        from app.core import fetchcache
        기록 = []
        원래 = fetchcache.빈손_표시

        def 기록하며(ck, ttl=None):
            기록.append((ck, ttl))
            return 원래(ck, ttl)
        monkeypatch.setattr(fetchcache, "빈손_표시", 기록하며)
        return 기록

    def test_못_받으면_1분_재무제표가_없으면_3시간(self, client, monkeypatch, 빈손기록):
        from app.api.routes.stocks.metrics import 지표추이_빈손초, 지표추이_실패초, 지표추이열쇠
        monkeypatch.setattr("yfinance.Ticker", _빈종목)
        _빈종목.만든수 = 0
        물음 = _야후재무_답(monkeypatch, OSError("막힘"))
        assert client.get("/api/v1/stocks/US/ZMH1/metrics-history").json() == {"annual": [], "quarterly": []}
        assert len(물음) == 3, "재무표·주식 수·월별 종가를 한 번씩 묻는다"
        assert client.get("/api/v1/stocks/US/ZMH1/metrics-history").status_code == 200
        assert len(물음) == 3, "방금 못 받은 종목을 또 물었다"
        _야후재무_답(monkeypatch, _표없는답)
        assert client.get("/api/v1/stocks/US/ZMH2/metrics-history").json() == {"annual": [], "quarterly": []}
        assert _빈종목.만든수 == 0, "재무제표를 못 받았거나 없는데 주식 수를 다른 길로 찾았다"
        assert 빈손기록 == [(지표추이열쇠("ZMH1", "US"), 지표추이_실패초), (지표추이열쇠("ZMH2", "US"), 지표추이_빈손초)]
        assert 지표추이_실패초 <= 60 and 지표추이_빈손초 >= 3 * 3600

    def test_지난_값으로_곧바로_답하고_못_받아도_안_덮는다(self, monkeypatch, 빈손기록):
        import app.main as M
        from app.api.routes.stocks.metrics import 지표추이열쇠
        ck = 지표추이열쇠("ZMH3", "US")
        지난 = {"annual": [{"period": "2024-12-31", "revenue": 1.0}], "quarterly": []}
        cache.set(ck, 지난, -1)                                # 묵은 값만 남아 있다
        _야후재무_답(monkeypatch, OSError("막힘"))
        monkeypatch.setattr(M, "start_background_tasks", lambda *a, **k: None)
        with TestClient(app) as c:
            assert c.get("/api/v1/stocks/US/ZMH3/metrics-history").json() == 지난
            for _ in range(50):                                # 뒤에서 받기가 끝날 때까지
                if 빈손기록:
                    break
                time.sleep(0.05)
        assert 빈손기록 == [(ck, 60)], "뒤에서 새로 받지 않았다"
        assert cache.get_stale(ck) == 지난, "못 받았는데 지난 값을 덮었다"


# ── 19) 실적 ─────────────────────────────────────────────────
class _느린실적종목:
    """실적을 주긴 하는데 늦다"""
    def __init__(self, *a, **k):
        pass

    @property
    def earnings(self):
        time.sleep(0.8)
        return pd.DataFrame({"Revenue": [100], "Earnings": [10]}, index=["2025"])

    calendar = None


class Test실적:
    @staticmethod
    def _실적줄_지우기(종목: str):
        """DB(파일)에 남은 그 종목 실적 — 앞서 돈 시험(뒤에서 받아 담은 것)이 남겼을 수 있다"""
        from app.db.database import Base, SessionLocal, engine
        from app.models.stock import EarningsCache
        Base.metadata.create_all(engine)
        db = SessionLocal()
        db.query(EarningsCache).filter_by(symbol=종목).delete()
        db.commit()
        db.close()

    def test_야후가_늦어도_빈_값으로_곧바로(self, client, monkeypatch):
        from app.api.routes.stocks import analyst as A
        monkeypatch.setattr(A, "실적_기다림", 0.2)
        monkeypatch.setattr("yfinance.Ticker", _느린실적종목)
        self._실적줄_지우기("ZER1")
        cache.delete(A.실적열쇠("ZER1", "US"))
        try:
            r = client.get("/api/v1/stocks/US/ZER1/earnings")
            assert r.status_code == 200, "야후가 늦으면 500 이 났다"
            # 아직 뒤에서 받는 중이라고 적어 준다 — 화면이 잠시 뒤 다시 묻는다
            assert r.json() == {"history": [], "upcoming": [], "pending": True}, "정한 시간 넘게 야후를 기다렸다"
        finally:
            time.sleep(1)                                  # 뒤에서 받던 것이 끝나 담길 수 있다 — 그다음에 지운다
            self._실적줄_지우기("ZER1")
            cache.delete(A.실적열쇠("ZER1", "US"))

    def test_실적이_없으면_한_시간_다시_안_묻는다(self, client, monkeypatch):
        from app.api.routes.stocks.analyst import 실적열쇠
        monkeypatch.setattr("yfinance.Ticker", _빈종목)
        _빈종목.만든수 = 0
        for _ in range(2):
            assert client.get("/api/v1/stocks/US/ZER2/earnings").json() == {"history": [], "upcoming": []}
        assert _빈종목.만든수 == 1, "실적이 없는 종목을 또 물었다"
        assert 3000 < _남은초(f"{실적열쇠('ZER2', 'US')}:miss") <= 3600

    def test_DB_에_담긴_실적은_야후에_안_묻는다(self, client, monkeypatch):
        from app.api.routes.stocks.analyst import 실적판
        from app.db.database import Base, SessionLocal, engine
        from app.models.stock import EarningsCache
        Base.metadata.create_all(engine)
        담긴 = {"history": [{"period": "2025", "revenue": 1, "earnings": 1}], "upcoming": ["2026-02-01"], "_판": 실적판}
        db = SessionLocal()
        db.query(EarningsCache).filter_by(symbol="ZER3").delete()
        db.add(EarningsCache(symbol="ZER3", market="US", data=담긴, fetched_at=datetime.utcnow() - timedelta(hours=2)))
        db.commit()
        db.close()
        monkeypatch.setattr("yfinance.Ticker", _빈종목)
        _빈종목.만든수 = 0
        try:
            # '_판' 은 담는 쪽의 표시라 답에는 없다
            assert client.get("/api/v1/stocks/US/ZER3/earnings").json() == {k: v for k, v in 담긴.items() if k != "_판"}
            assert _빈종목.만든수 == 0, "DB 에 하루 안의 실적이 있는데 야후에 물었다"
        finally:
            db = SessionLocal()
            db.query(EarningsCache).filter_by(symbol="ZER3").delete()
            db.commit()
            db.close()

    def test_실적_표는_뜰_때_만들어진다(self):
        from app.db.database import Base
        from app.models.stock import EarningsCache
        from app.services.fundamentals.fundamentals_service import _한벌제약이_있나
        뜰때 = (Path(__file__).resolve().parents[2] / "app" / "main.py").read_text(encoding="utf-8")
        목록 = re.search(r"from app\.models\.stock import \((.*?)\)", 뜰때, re.S)
        assert 목록 and "EarningsCache" in 목록.group(1), "뜰 때 만드는 표 목록에 없다"
        assert "earnings_cache" in Base.metadata.tables
        assert _한벌제약이_있나(EarningsCache), "(종목, 시장) 한 줄 제약이 없으면 한 문장으로 못 쓴다"


# ── 20) 퀀트 점수 pending ─────────────────────────────────────
class Test퀀트_대기:
    def test_비었는데_뒤에서_채우는_중이면_pending(self, client, monkeypatch):
        from app.api.routes.stocks import _common as C
        from app.services.quant import quant_score as QS
        from app.services.quant import quant_store

        async def 모으기(symbol, market, fetch_ohlcv=True):
            return {"_v": 2}
        monkeypatch.setattr(QS, "collect_quant_metrics", 모으기)
        monkeypatch.setattr(quant_store, "여럿읽기", lambda 짝들: {})
        monkeypatch.setattr(quant_store, "저장", lambda *a: None)
        ck = "qmetrics:US:ZQP1"
        cache.delete(ck)
        C._퀀트갱신중.add(ck)
        try:
            assert client.get("/api/v1/stocks/US/ZQP1/quant-score").json()["pending"] is True
        finally:
            C._퀀트갱신중.discard(ck)
        assert client.get("/api/v1/stocks/US/ZQP1/quant-score").json()["pending"] is False, "채우는 곳이 없는데 pending"


# ── 21) 펀더멘털 DB ───────────────────────────────────────────
class Test펀더멘털_DB:
    @pytest.fixture
    def 메모리DB(self, monkeypatch):
        from sqlalchemy import create_engine, event
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from app.models.stock import EarningsCache
        from app.services.fundamentals import fundamentals_service as FS
        엔진 = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        EarningsCache.__table__.create(엔진)
        문장들 = []
        event.listen(엔진, "before_cursor_execute", lambda conn, cur, 문, *a: 문장들.append(문.split()[0].upper()))
        monkeypatch.setattr(FS, "SessionLocal", sessionmaker(bind=엔진))
        return FS, EarningsCache, 문장들

    def test_한_번_읽고_나이로_가른다(self, 메모리DB):
        FS, 표, 문장들 = 메모리DB
        FS._db_set(표, "ZDB1", "US", {"v": 1})
        문장들.clear()
        담긴, 나이 = FS._db_읽기(표, "ZDB1", "US", 24)
        assert 담긴 == {"v": 1} and 0 <= 나이 < 0.01
        assert 문장들 == ["SELECT"], f"DB 를 {len(문장들)}번 건넜다"
        assert FS._db_읽기(표, "ZDB2", "US", 24) == (None, None)

    def test_묵은_것은_정한_나이까지만(self, 메모리DB):
        FS, 표, _ = 메모리DB
        FS._db_set(표, "ZDB3", "US", {"v": 1})
        db = FS.SessionLocal()
        db.query(표).filter_by(symbol="ZDB3").update({"fetched_at": FS._now() - timedelta(hours=48)})
        db.commit()
        db.close()
        assert FS._db_읽기(표, "ZDB3", "US", 24) == (None, None)
        담긴, 나이 = FS._db_읽기(표, "ZDB3", "US", 720)
        assert 담긴 == {"v": 1} and 47.9 < 나이 < 48.1

    def test_두_번_써도_한_줄_한_문장(self, 메모리DB):
        FS, 표, 문장들 = 메모리DB
        FS._db_set(표, "ZDB4", "US", {"v": 1})
        문장들.clear()
        FS._db_set(표, "ZDB4", "US", {"v": 2})
        assert 문장들 == ["INSERT"], f"읽고 고치기로 썼다: {문장들}"
        db = FS.SessionLocal()
        줄들 = db.query(표).filter_by(symbol="ZDB4").all()
        db.close()
        assert len(줄들) == 1 and 줄들[0].data == {"v": 2}


# ── 22) 일봉 나눠 쓰기 · 한 번만 받기 · 가치 위치 시한 ─────────
class Test일봉_나눠쓰기:
    def test_더_긴_일봉에서_잘라_쓴다(self, monkeypatch):
        Y = 한몸("app.services.market.yf_service")

        def 안됨(*a, **k):
            raise AssertionError("잘라 쓸 수 있는데 야후에 물었다")
        monkeypatch.setattr(Y, "_야후일봉", 안됨)
        오늘 = pd.Timestamp.today().normalize()
        봉 = [{"date": (오늘 - pd.Timedelta(days=d)).strftime("%Y-%m-%d"), "close": d} for d in range(1500, -1, -1)]
        for 열쇠 in ("ohlcv:ZSL1:1y:1d", "ohlcv:ZSL1:5d:1d"):
            cache.delete(열쇠)
        cache.set("ohlcv:ZSL1:5y:1d", 봉, 600)
        try:
            일년 = Y.yf_service.get_ohlcv("ZSL1", "1y", "1d", "US")
            닷새 = Y.yf_service.get_ohlcv("ZSL1", "5d", "1d", "US")
        finally:
            cache.delete("ohlcv:ZSL1:5y:1d")
        assert 일년[0]["close"] == 366 and 일년[-1]["close"] == 0
        assert [b["close"] for b in 닷새] == [4, 3, 2, 1, 0]

    def test_같은_차트를_한꺼번에_받으면_야후는_한_번(self, monkeypatch):
        Y = 한몸("app.services.market.yf_service")
        불림 = []

        def 느린(symbol, **k):
            불림.append(symbol)
            time.sleep(0.3)
            return _표(10)
        monkeypatch.setattr(Y, "_야후일봉", 느린)
        cache.delete("ohlcv:ZSF1:2y:1wk")
        with concurrent.futures.ThreadPoolExecutor(4) as 풀:
            결과 = list(풀.map(lambda _: Y.yf_service.get_ohlcv("ZSF1", "2y", "1wk", "US"), range(4)))
        assert 불림 == ["ZSF1"], f"같은 차트를 {len(불림)}번 받았다"
        assert all(len(r) == 10 for r in 결과)

    def test_가치_위치는_시세를_정한_만큼만_기다린다(self, client, monkeypatch):
        from app.api.routes.stocks import valuation as V
        assert V.시세_기다림 <= 20
        monkeypatch.setattr(V, "시세_기다림", 0.1)
        monkeypatch.setattr(V.yf_service, "get_ohlcv", lambda *a, **k: time.sleep(0.6) or [])
        r = client.get("/api/v1/stocks/US/ZVP1/valuation-position")
        assert r.status_code == 503, "시세를 끝없이 기다렸다"


# ── 23) 같이 쓰는 연결과 풀 · FMP 빈손 ─────────────────────────
class Test같이_쓰는_연결:
    def test_api_풀_안에서는_그_자리에서(self):
        from app.core.executor import api_executor, api로_한꺼번에

        def 안에서():
            나 = threading.current_thread().name
            return 나, api로_한꺼번에([(lambda: threading.current_thread().name,), (lambda x: x * 2, 21)])
        나, 결과 = api_executor.submit(안에서).result(timeout=5)
        assert 결과 == [나, 42], "api 풀 안에서 같은 풀에 일을 맡겼다(꽉 차면 서로를 기다리며 멈춘다)"
        assert api로_한꺼번에([(lambda: threading.current_thread().name,)])[0].startswith("api")

    def test_이름마다_연결_하나(self, monkeypatch):
        import httpx

        from app.core import http as H
        a = H.공용_동기("시험이름", timeout=3)
        try:
            assert H.공용_동기("시험이름") is a and H.공용_동기("시험이름2") is not a

            class 가짜(httpx.Client):
                pass
            monkeypatch.setattr(httpx, "Client", 가짜)
            assert isinstance(H.공용_동기("시험이름"), 가짜), "시험이 끼운 가짜를 미리 지어 둔 진짜가 비켜 갔다"
        finally:
            for 이름 in ("시험이름", "시험이름2"):
                if (c := H._동기들.pop(이름, None)) is not None:
                    c.close()

    @pytest.mark.parametrize("모듈, 이름", [
        ("app.services.market.finnhub_service", "finnhub"),
        ("app.services.fundamentals.dart_service", "dart"),
        ("app.services.fundamentals.fmp_service", "fmp"),
    ])
    def test_바깥_서비스는_연결과_풀을_같이_쓴다(self, 모듈, 이름):
        import importlib
        import inspect
        원문 = inspect.getsource(importlib.import_module(모듈))
        assert f'공용_동기("{이름}"' in 원문, "요청마다 TLS 를 새로 맺는다"
        assert "ThreadPoolExecutor(" not in 원문, "부를 때마다 풀을 새로 짓는다"

    def test_FMP_빈손은_30분(self, monkeypatch):
        from app.core.config import settings
        from app.services.fundamentals import fmp_service as FM
        monkeypatch.setattr(settings, "FMP_API_KEY", "시험키")
        답 = {"본문": []}
        불림 = []
        monkeypatch.setattr(FM.FMPService, "_get", lambda self, ep, params={}: 불림.append(ep) or 답["본문"])
        for _ in range(2):
            assert FM.fmp_service.get_income_statement("ZFM1") == []
        assert len(불림) == 1, "다루지 않는 종목을 또 물었다"
        assert 1700 < _남은초("fmp:income:ZFM1:annual:5:miss") <= 1800
        답["본문"] = {"Error Message": "Limit Reach"}             # 한도 초과 같은 오류 본문도
        for _ in range(2):
            assert FM.fmp_service.get_balance_sheet("ZFM2") == []
        assert len(불림) == 2


# ── 화면이 보내는 차트 값 ─────────────────────────────────────
_화면 = Path(__file__).resolve().parents[3] / "frontend" / "src"


def _읽기(상대: str) -> str:
    p = _화면 / 상대
    if not p.exists():
        pytest.skip(f"화면 파일이 없다: {상대}")
    return p.read_text(encoding="utf-8")


def _화면이_부르는_짝들() -> set:
    """화면이 /ohlcv 에 보내는 (기간, 간격) — 화면 모양이 바뀌어 못 읽으면 조용히 넘어가지 않고 실패한다"""
    짝 = set()
    추세 = _읽기("components/stock/PriceTrend.tsx")
    표짝 = re.findall(r'기간:\s*"([^"]+)",\s*간격:\s*"([^"]+)"', 추세)
    assert len(표짝) >= 5, "기간표를 못 읽었다 — 화면 모양이 바뀌었으면 이 시험의 정규식도 고친다"
    짝 |= set(표짝)

    일별 = _읽기("components/stock/DailyTab.tsx")
    사다리 = re.search(r"일별사다리\s*=\s*\[(.*?)\]", 일별, re.S)
    간격 = re.search(r'getOHLCV\([^()]*단계\.기간,\s*"([^"]+)"\)', 일별)
    assert 사다리 and 간격, "일별 사다리를 못 읽었다"
    짝 |= {(p, 간격.group(1)) for p in re.findall(r'기간:\s*"([^"]+)"', 사다리.group(1))}

    캔들 = _읽기("components/chart/candles.ts")
    최대 = dict(re.findall(r'"(\w+)"\s*:\s*"(\w+)"', re.search(r"CANDLE_MAX_PERIOD[^{]*\{(.*?)\}", 캔들, re.S).group(1)))
    봉들 = re.findall(r'value:\s*"([^"]+)"', re.search(r"CANDLE_GROUPS\s*=\s*\[(.*?)\n\]", 캔들, re.S).group(1))
    assert len(봉들) >= 10 and 최대, "캔들 봉 목록을 못 읽었다"
    짝 |= {(최대.get(b, "max"), b) for b in 봉들}
    차트 = _읽기("components/stock/ChartTab.tsx")
    캔들기간 = re.search(r"function 캔들기간\(.*?\n\}", 차트, re.S)
    assert 캔들기간, "캔들기간 을 못 읽었다"
    짝 |= {(기간, 봉) for 봉, 기간 in re.findall(r'봉 === "([^"]+)"[^)]*\)\s*return "([^"]+)"', 캔들기간.group(0))}

    미리 = _읽기("hooks/usePortfolioPreview.ts")
    짝.add((re.search(r'미리보기_기간\s*=\s*"([^"]+)"', 미리).group(1),
           re.search(r'getOHLCV\([^()]*미리보기_기간,\s*"([^"]+)"\)', 미리).group(1)))

    api = _읽기("api/stocks.ts")
    짝.add(re.search(r'getOHLCV:\s*\([^)]*period\s*=\s*"([^"]+)",\s*interval\s*=\s*"([^"]+)"', api).groups())

    for p in _화면.rglob("*"):                           # 글자 그대로 부르는 곳(종목 상세의 미리 받기 따위)
        if p.suffix in (".ts", ".tsx") and ".test." not in p.name:
            짝 |= set(re.findall(r'getOHLCV\([^()]*?,\s*"([^"]+)",\s*"([^"]+)"\)', p.read_text(encoding="utf-8")))
    return 짝


def test_화면이_보내는_차트_값(client, monkeypatch):
    """서버는 정한 기간·간격만 받는다(그 밖은 422 — 점검 3). 화면이 보내는 값이 그 목록에서 빠지면 그 차트가 통째로
    안 나온다 — 화면을 고칠 때 같이 고치도록 여기서 맞춰 본다"""
    from app.api.routes.stocks import price as P
    짝들 = _화면이_부르는_짝들()
    받는기간, 받는간격 = set(get_args(P.봉기간)), set(get_args(P.봉간격))
    못받음 = sorted((p, i) for p, i in 짝들 if p not in 받는기간 or i not in 받는간격)
    assert not 못받음, f"화면이 보내는데 서버가 422 로 거절하는 (기간, 간격): {못받음}"

    async def 가짜(*a):
        return [{"date": "2026-01-02", "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
    monkeypatch.setattr(P, "_ohlcv", 가짜)
    for p, i in sorted(짝들):                              # 실제 길로도(바깥에는 안 나간다)
        assert client.get(f"/api/v1/stocks/KR/005930/ohlcv?period={p}&interval={i}").status_code == 200, (p, i)
