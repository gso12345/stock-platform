"""
대시보드 전체 점검 — 사용자: "대시보드 전체코드를 보고 개선할 점과 추가할 점, 성능 및 보안점검을 해줘.
또 디자인개선과 통일 등에 대해서도 점검해줘."

점검에서 찾아 고친 것을 그대로 지킨다(서버 쪽).
"""
import asyncio
import contextlib
import signal

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.websocket import price_stream as P
from app.core.cache import cache
from app.main import app


@pytest.fixture
def 빈_자리(monkeypatch):
    P._ws_connections.clear()
    P._ws_total[0] = 0
    yield
    P._ws_connections.clear()
    P._ws_total[0] = 0


# ── 웹소켓 ─────────────────────────────────────────────────────

@contextlib.contextmanager
def _시한(초: float):
    """그 안이 초 안에 안 끝나면 실패로 — 서버가 안 닫으면 받기(receive)가 영영 기다려, 시험이 실패 대신 멈췄다"""
    def 끝(*_):
        raise TimeoutError(f"{초}초 안에 안 끝났다")
    옛 = signal.signal(signal.SIGALRM, 끝)
    signal.setitimer(signal.ITIMER_REAL, 초)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, 옛)


class Test웹소켓:
    def test_받는_메시지가_오면_닫는다(self, 빈_자리):
        """화면은 아무것도 안 보낸다 — 예전엔 받은 것을 안 읽어 서버가 쌓아 두었다(16MiB × 32개, 압축으로 적은 바이트)"""
        with TestClient(app).websocket_connect("/ws/indices") as ws:
            assert ws.receive_json()["type"] == "indices"
            ws.send_text("x" * 100)
            with pytest.raises(WebSocketDisconnect) as 닫힘, _시한(10):
                ws.receive_json()
            assert 닫힘.value.code == 1008
        assert P._ws_connections == {} and P._ws_total[0] == 0, "닫힌 연결의 자리를 안 비웠다"

    def test_주소는_앞단이_덮어쓰는_칸으로_센다(self, 빈_자리, monkeypatch):
        """예전엔 X-Forwarded-For 맨 앞(접속하는 쪽이 적는 칸)으로 세어, 연결마다 다른 값을 적으면 상한이 없었다"""
        monkeypatch.setattr(P, "MAX_WS_PER_IP", 1)
        c = TestClient(app)
        with c.websocket_connect("/ws/indices", headers={"true-client-ip": "1.2.3.4",
                                                         "x-forwarded-for": "9.9.9.1"}) as ws:
            ws.receive_json()
            with pytest.raises(WebSocketDisconnect):
                with c.websocket_connect("/ws/indices", headers={"true-client-ip": "1.2.3.4",
                                                                 "x-forwarded-for": "9.9.9.2"}) as 둘째:
                    둘째.receive_json()
            with c.websocket_connect("/ws/indices", headers={"true-client-ip": "5.6.7.8"}) as 남:
                assert 남.receive_json()["type"] == "indices"
            assert P._ws_connections == {"1.2.3.4": 1}, "거절한 주소나 닫힌 주소의 칸이 남았다"
        assert P._ws_connections == {}

    def test_서버_전체_상한(self, 빈_자리, monkeypatch):
        monkeypatch.setattr(P, "MAX_WS_TOTAL", 1)
        c = TestClient(app)
        with c.websocket_connect("/ws/indices", headers={"true-client-ip": "1.2.3.4"}) as ws:
            ws.receive_json()
            with pytest.raises(WebSocketDisconnect):
                with c.websocket_connect("/ws/indices", headers={"true-client-ip": "5.6.7.8"}) as 둘째:
                    둘째.receive_json()
        assert P._ws_total[0] == 0

    def test_주소_꼴이_아니면_하나로_묶는다(self):
        class 소켓:
            headers = {"true-client-ip": "x" * 5000}
            client = None
        # 주소 꼴이 아닌 머리는 믿지 않는다(제한열쇠) — 글자를 바꿔 가며 보내도 새 칸이 안 생긴다(한 칸으로 묶인다)
        묶음 = P._접속주소(소켓())
        소켓.headers = {"true-client-ip": "y" * 5000}
        assert P._접속주소(소켓()) == 묶음 and len(묶음) < 40
        소켓.client = type("C", (), {"host": "10.1.2.3"})()
        assert P._접속주소(소켓()) == "10.1.2.3", "주소 꼴이 아닌 머리 대신 연결 주소를 써야 한다"
        소켓.client = None
        소켓.headers = {"true-client-ip": " 2001:db8::1 "}
        assert P._접속주소(소켓()) == "2001:db8::1"
        assert P._접속주소(object()) == "unknown"

    def test_금리를_금으로_안_보낸다(self):
        """미국 금리 목록에 금은 없다 — '금' 이 든 이름을 찾으면 '미국 단기금리(3M)' 가 금으로 나갔다"""
        cache.set("extra:us_rates", [{"name": "미국 단기금리(3M)", "value": 4.2}, {"name": "VIX 공포지수", "value": 15}], 60)
        try:
            assert "gold" not in P._cached_forex()
        finally:
            cache.delete("extra:us_rates")


# ── 지수 차트 ─────────────────────────────────────────────────

@pytest.fixture
def 차트(monkeypatch):
    """지수 차트 원천을 가짜로 — 야후·KRX 를 몇 번 불렀나 센다"""
    from app.api.routes import dashboard as D
    from app.services.market.yf_service import yf_service
    부름 = {"야후": 0, "krx": 0, "네이버": 0}
    상태 = {"야후": lambda name, period, interval: [], "krx": lambda name, period: [],
            "네이버": lambda name, period: []}
    네이버기간: list = []

    def 야후(name, period, interval):
        부름["야후"] += 1
        return 상태["야후"](name, period, interval)

    def krx(name, period):
        부름["krx"] += 1
        return 상태["krx"](name, period)

    def 네이버(name, period):
        부름["네이버"] += 1
        네이버기간.append((name, period))
        return 상태["네이버"](name, period)
    monkeypatch.setattr(yf_service, "get_index_ohlcv", 야후)
    monkeypatch.setattr(D, "fetch_pykrx_index_ohlcv", krx)
    monkeypatch.setattr(D, "fetch_naver_index_ohlcv", 네이버)
    상태["네이버기간"] = 네이버기간
    for k in list(cache._store.keys()) if hasattr(cache, "_store") else []:
        if str(k).startswith(("idx_ohlcv", "idx_ohlcv_gz")):
            cache.delete(k)
    D.limiter._storage.reset()
    D._차트_잠금.clear()
    yield 부름, 상태
    D.limiter._storage.reset()


def _봉(n, 시작="2024-01-01"):
    import pandas as pd
    날 = pd.bdate_range(시작, periods=n)
    return [{"date": d.strftime("%Y-%m-%d"), "open": 100.0 + i, "high": 101.0 + i, "low": 99.0 + i,
             "close": 100.5 + i, "volume": 10} for i, d in enumerate(날)]


class Test지수_차트:
    def test_연봉을_받고_분봉_ytd_는_막는다(self, 차트):
        """화면의 '연봉' 탭(interval=1y)이 422 였다 — 빈 차트라며 4초마다 다시 물었다"""
        부름, 상태 = 차트
        상태["야후"] = lambda n, p, i: _봉(3)
        c = TestClient(app)
        assert c.get("/api/v1/dashboard/index/SP500/ohlcv", params={"period": "max", "interval": "1y"}).status_code == 200
        for 나쁜 in ({"interval": "5m"}, {"interval": "1h"}, {"period": "ytd"}):
            assert c.get("/api/v1/dashboard/index/SP500/ohlcv", params=나쁜).status_code == 422, 나쁜

    def test_코스피100_은_야후를_안_묻고_네이버_일봉을_묶는다(self, 차트):
        """사용자: "코스피 100은 네이버 지수 자료로 채워줘" — KRX 는 로그인을 요구해 늘 비었다"""
        부름, 상태 = 차트
        상태["네이버"] = lambda n, p: _봉(15, "2024-01-01")     # 1월 1일(월)부터 3주
        r = TestClient(app).get("/api/v1/dashboard/index/KOSPI100/ohlcv", params={"period": "1y", "interval": "1wk"})
        assert r.status_code == 200 and 부름 == {"야후": 0, "krx": 0, "네이버": 1}, 부름
        주봉 = r.json()
        assert [b["date"] for b in 주봉] == ["2024-01-01", "2024-01-08", "2024-01-15"]
        assert 주봉[0]["open"] == 100.0 and 주봉[0]["close"] == 104.5 and 주봉[0]["volume"] == 50

    def test_연봉은_네이버의_처음부터(self, 차트):
        부름, 상태 = 차트
        상태["네이버"] = lambda n, p: _봉(600, "2022-01-03")
        r = TestClient(app).get("/api/v1/dashboard/index/KOSPI100/ohlcv", params={"period": "max", "interval": "1y"})
        assert r.status_code == 200 and [b["date"][:4] for b in r.json()] == ["2022", "2023", "2024"]
        assert 상태["네이버기간"] == [("KOSPI100", "max")]

    def test_네이버가_못_주면_KRX_일봉을_묶는다(self, 차트):
        부름, 상태 = 차트
        상태["krx"] = lambda n, p: _봉(15, "2024-01-01")       # 1월 1일(월)부터 3주
        r = TestClient(app).get("/api/v1/dashboard/index/KOSPI100/ohlcv", params={"period": "1y", "interval": "1wk"})
        assert r.status_code == 200 and 부름 == {"야후": 0, "krx": 1, "네이버": 1}, "야후에 없는 지수를 야후에 물었다"
        주봉 = r.json()
        assert [b["date"] for b in 주봉] == ["2024-01-01", "2024-01-08", "2024-01-15"]
        assert 주봉[0]["open"] == 100.0 and 주봉[0]["close"] == 104.5 and 주봉[0]["high"] == 105.0
        assert 주봉[0]["low"] == 99.0 and 주봉[0]["volume"] == 50

    def test_못_받으면_잠깐_기억해서_다시_안_묻는다(self, 차트):
        부름, 상태 = 차트
        c = TestClient(app)
        for _ in range(4):
            assert c.get("/api/v1/dashboard/index/NASDAQ/ohlcv", params={"period": "5y"}).json() == []
        assert 부름["야후"] == 1, "못 받은 차트를 요청마다 다시 물었다"

    def test_같은_차트는_한_번만_받는다(self, 차트):
        from app.api.routes import dashboard as D
        부름, 상태 = 차트
        import time as _t

        def 느린야후(n, p, i):
            _t.sleep(0.2)
            return _봉(5)
        상태["야후"] = 느린야후

        async def 여럿():
            return await asyncio.gather(*[D._지수봉("DOW", "1y", "1d") for _ in range(5)])
        결과 = asyncio.run(여럿())
        assert all(len(x) == 5 for x in 결과) and 부름["야후"] == 1, "동시에 온 같은 차트를 따로따로 받았다"

    def test_눌러_둔_바이트로_답하고_NaN_봉은_뺀다(self, 차트):
        import gzip, json as _json
        부름, 상태 = 차트
        봉 = _봉(4)
        봉[1]["open"] = float("nan")
        상태["야후"] = lambda n, p, i: 봉
        c = TestClient(app)
        r = c.get("/api/v1/dashboard/index/SOX/ohlcv", params={"period": "1y"})
        assert r.headers.get("content-encoding") == "gzip" and len(r.json()) == 3, "NaN 봉이 섞였다"
        r2 = c.get("/api/v1/dashboard/index/SOX/ohlcv", params={"period": "1y"}, headers={"accept-encoding": "identity"})
        assert "content-encoding" not in r2.headers and len(_json.loads(r2.content)) == 3
        assert 부름["야후"] == 1, "캐시가 있는데 또 받았다"

    def test_연봉은_KRX_전체_기간을_받아_해마다_묶는다(self, 차트):
        """연봉은 기간과 상관없이 전체를 받아 묶는다 — 고른 기간(1년)만 받아 묶으면 연봉이 한두 개뿐이다"""
        부름, 상태 = 차트
        받은기간 = []
        상태["krx"] = lambda n, p: 받은기간.append(p) or _봉(300, "2015-01-01")
        r = TestClient(app).get("/api/v1/dashboard/index/KOSPI100/ohlcv", params={"period": "1y", "interval": "1y"})
        assert r.status_code == 200 and 받은기간 == ["max"]
        assert [b["date"][:4] for b in r.json()] == ["2015", "2016"]

    def test_빈_차트는_바이트로_담지_않는다(self, 차트):
        """못 받은 것은 '없음' 표시(5분)로만 기억한다 — 빈 바이트를 10분 담아 두면, 원천이 살아나 '없음' 이 지난
        뒤에도 빈 차트가 나갔다"""
        from app.core.cache import cache
        부름, 상태 = 차트
        c = TestClient(app)
        for k in ("idx_ohlcv:DOW:2y:1wk", "idx_ohlcv:DOW:2y:1wk:없음", "idx_ohlcv_gz:DOW:2y:1wk"):
            cache.delete(k)
        assert c.get("/api/v1/dashboard/index/DOW/ohlcv", params={"period": "2y", "interval": "1wk"}).json() == []
        상태["야후"] = lambda n, p, i: _봉(3)
        cache.delete("idx_ohlcv:DOW:2y:1wk:없음")                  # '없음' 표시가 지났다
        assert len(c.get("/api/v1/dashboard/index/DOW/ohlcv", params={"period": "2y", "interval": "1wk"}).json()) == 3

    def test_요청_제한(self, 차트):
        부름, 상태 = 차트
        상태["야후"] = lambda n, p, i: _봉(2)
        c = TestClient(app)
        # 60/분 — 길 전체를 한 칸으로 센다(지수·기간을 바꿔도 같은 칸). 예전 30/분은 주소마다 따로였다
        이름들 = ["RUSSELL", "DOW"]
        코드 = [c.get(f"/api/v1/dashboard/index/{이름들[i % 2]}/ohlcv", params={"period": "1y"}).status_code
              for i in range(61)]
        assert 코드[:60] == [200] * 60 and 코드[60] == 429


# ── 안 쓰는 공개 길 · 새는 칸 ──────────────────────────────────

class Test공개_길:
    def test_화면이_안_쓰는_비싼_길은_없앴다(self):
        c = TestClient(app)
        assert c.get("/api/v1/dashboard/news/summary").status_code == 404, "누구나 유료 AI 호출을 일으켰다"
        assert c.get("/api/v1/dashboard/top-movers").status_code == 404

    def test_국내_묶음에_KIS_설정_여부를_안_싣는다(self, monkeypatch):
        from app.api.routes import dashboard as D

        async def 빈것(*a, **k):
            return {}
        monkeypatch.setattr(D, "_get_kr_index_with_fallback", lambda n: 빈것())
        monkeypatch.setattr(D, "_get_exchange_rate_async", lambda: 빈것())
        monkeypatch.setattr(D, "get_kr_futures", lambda: 빈것())
        D.limiter._storage.reset()
        d = TestClient(app).get("/api/v1/dashboard/kr").json()
        assert "_has_kis" not in d

    def test_뉴스를_못_받아_지난_것으로_채워도_내부_칸을_벗긴다(self, monkeypatch):
        from app.api.routes import dashboard as D

        async def 빈것(*a, **k):
            return {}

        def 터짐():
            raise TimeoutError
        monkeypatch.setattr(D, "_get_kr_index_with_fallback", lambda n: 빈것())
        monkeypatch.setattr(D, "_get_exchange_rate_async", lambda: 빈것())
        monkeypatch.setattr(D, "get_kr_futures", lambda: 빈것())
        monkeypatch.setattr(D, "get_kr_news", 터짐)
        monkeypatch.setattr(D, "get_us_news", 터짐)
        cache.set("news:kr", [{"title": "a", "image": "https://x/i.png", "_ts": 1, "_trend_score": 9}], 60)
        cache.set("news:us", [{"title": "b", "_ts": 1, "_trend_score": 9}], 60)
        D.limiter._storage.reset()
        try:
            c = TestClient(app)
            for 길 in ("/api/v1/dashboard/kr", "/api/v1/dashboard/us"):
                기사 = c.get(길, params={"include_news": "true"}).json()["news"]
                assert 기사 and all(not k.startswith("_") for a in 기사 for k in a), (길, 기사)
        finally:
            cache.delete("news:kr")
            cache.delete("news:us")

    def test_묶음_카드의_VKOSPI_는_캐시만_읽는다(self, monkeypatch):
        """요청을 처리하는 자리에서 네이버·KRX 를 동기로 물어 서버 전체가 몇 초씩 멈췄다"""
        from app.services.market import market_extras as M
        from app.api.routes import dashboard as D
        monkeypatch.setattr(M, "_fetch_vkospi_naver", lambda: (_ for _ in ()).throw(AssertionError("네이버를 물었다")))
        monkeypatch.setattr(M, "_fetch_vkospi_pykrx", lambda: (_ for _ in ()).throw(AssertionError("KRX 를 물었다")))
        cache.delete(M._VKOSPI_CK)
        assert D.카드_vkospi() is None
        cache.set(M._VKOSPI_CK, {"name": "VKOSPI", "value": 18.0}, 60)
        try:
            assert D.카드_vkospi()["value"] == 18.0
        finally:
            cache.delete(M._VKOSPI_CK)


# ── 서버 오류 ───────────────────────────────────────────────────

def _네이버표(줄들):
    머리 = ["N", "종목명", "현재가", "전일비", "등락률", "거래량", "매수호가", "매도호가", "매수총잔량", "매도총잔량",
            "PER", "ROE"]
    th = "".join(f"<th>{h}</th>" for h in 머리)
    본문 = "".join(f'<tr><td>1</td><td><a href="/item/main.naver?code={코드}">{코드}</a></td>'
                 + "".join(f"<td>{v}</td>" for v in 값) + "</tr>" for 코드, *값 in 줄들)
    return f'<table class="type_2"><thead><tr>{th}</tr></thead><tbody>{본문}</tbody></table>'


class Test서버_오류:
    def test_국내_순위_변동폭은_전일_종가_기준(self):
        """예전엔 지금가 × 률 ÷ 100 이라 +29.9% 13,000원이 3,887원이었다(맞는 값 2,992원)"""
        from app.services.market import ranking_service as rs
        html = _네이버표([["000001", "13,000", "2,992", "+29.90%", "1", "", "", "", "", "", ""],
                         ["000002", "10,000", "500", "-4.76%", "1", "", "", "", "", "", ""],
                         ["000003", "13,000", "", "+29.90%", "1", "", "", "", "", "", ""]])
        줄 = {r["symbol"].split(".")[0]: r for r in rs._시세표_읽기(html, 0, has_market_cap=False)}
        assert 줄["000001"]["change"] == 2992 and 줄["000002"]["change"] == -500
        assert 줄["000003"]["change"] == pytest.approx(2992.3, abs=0.05), "전일비가 없을 때의 식"

    def test_선물이_없다는_답도_담아_둔다(self, monkeypatch):
        """빈 목록을 '못 찾음' 으로 읽어 대시보드를 부를 때마다 다시 받았다"""
        from app.services.market import market_extras as M
        부름 = []
        monkeypatch.setattr(M, "_fetch_futures_yf", lambda: 부름.append(1) or [])
        monkeypatch.setattr(M.settings, "KIS_APP_KEY", "")
        cache.delete("extra:kr_futures")
        try:
            for _ in range(3):
                assert asyncio.run(M.get_kr_futures()) == []
            assert len(부름) == 1
        finally:
            cache.delete("extra:kr_futures")

    def test_KIS_토큰은_한_번만_받고_거절은_받아_둔_것을_안_덮는다(self, monkeypatch):
        from app.services.market import kis_service as K
        svc = K.KISService()
        monkeypatch.setattr(K.settings, "KIS_APP_KEY", "k")
        monkeypatch.setattr(K.settings, "KIS_APP_SECRET", "s")
        보냄 = []
        답들 = [{"access_token": "T1"}]

        class 가짜:
            def __init__(self, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def post(self, url, json=None):
                보냄.append(url)
                await asyncio.sleep(0.05)
                d = 답들.pop(0) if 답들 else {"error_code": "EGW00133"}

                class R:
                    def json(self):
                        return d
                return R()
        monkeypatch.setattr(K.httpx, "AsyncClient", 가짜)

        async def 동시에():
            return await asyncio.gather(*[svc._get_token() for _ in range(4)])
        assert asyncio.run(동시에()) == ["T1"] * 4 and len(보냄) == 1, "토큰을 동시에 여러 번 받으러 갔다"
        # 만료돼 다시 받으려다 거절되면 — 받아 둔 토큰을 None 으로 덮지 않고, 잠깐 다시 안 묻는다
        svc._token_exp = K.datetime.now() - K.timedelta(seconds=1)
        assert asyncio.run(svc._get_token()) is None and svc._token == "T1"
        assert asyncio.run(svc._get_token()) is None and len(보냄) == 2, "거절된 뒤 곧바로 또 물었다"

    def test_스케줄러_뉴스는_캐시가_신선해도_새로_받는다(self, monkeypatch):
        from app.services import news_service as N
        받음 = []
        monkeypatch.setattr(N, "_do_refresh_news", lambda ck, *a: 받음.append(ck) or [])
        cache.set("news:kr", [{"title": "a"}], 300)
        try:
            N.refresh_kr_news()
            assert 받음 == ["news:kr"] and not N._refreshing.get("news:kr"), "신선한 캐시에 막혀 안 받았다"
            N._refreshing["news:kr"] = True
            N.refresh_kr_news()
            assert 받음 == ["news:kr"], "이미 받는 중인데 또 받았다"
        finally:
            N._refreshing.pop("news:kr", None)
            cache.delete("news:kr")

    def test_미국_순위는_한_번에_하나만_세운다(self, monkeypatch):
        import threading, time as _t
        from app.services.market import ranking_service as rs
        세움 = []

        def 표():
            세움.append(1)
            _t.sleep(0.1)
            return [{"symbol": f"S{i}", "price": 10.0 + i, "market_cap": 1e9 + i, "change_rate": 1.0,
                     "volume": 1000 + i, "amount": 1e6 + i} for i in range(rs.US_MIN_ROWS + 5)]
        monkeypatch.setattr(rs, "_build_us_rows", 표)
        monkeypatch.setattr(rs, "_순위사진_남기기", lambda 모두: None)
        for c in rs.ALLOWED_CATEGORIES:
            cache.delete(f"rank:us:{c}")
        결과 = []
        일들 = [threading.Thread(target=lambda c=c: 결과.append(rs.get_us_rankings(c)))
               for c in list(rs.ALLOWED_CATEGORIES)[:5]]
        for t in 일들:
            t.start()
        for t in 일들:
            t.join()
        try:
            assert len(세움) == 1, "분류 다섯 요청이 각자 표를 다시 세웠다"
            assert all(결과)
        finally:
            for c in rs.ALLOWED_CATEGORIES:
                cache.delete(f"rank:us:{c}")

    def test_얇은_미국_순위는_10분에_한_번만_전_종목을_다시_훑는다(self, monkeypatch):
        from app.api.routes import dashboard as D
        from app.core import memory
        from app.services.market import ranking_service as rs
        훑음 = []

        async def 훑기():
            훑음.append(1)
        monkeypatch.setattr(rs, "refresh_us_rows", 훑기)
        monkeypatch.setattr(D, "get_us_rankings", lambda c: [{"symbol": "A"}])
        monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: True)
        monkeypatch.setattr(D, "_미국표_요청갱신", [-1e9])

        async def 세번():
            for _ in range(3):
                await D._get_us_rankings_cached("거래량")
            await asyncio.sleep(0.05)
        asyncio.run(세번())
        assert 훑음 == [1], "얇은 분류를 열 때마다 미국 전 종목을 다시 훑었다"

    def test_메모리가_빠듯하면_얇은_순위로_전_종목을_안_훑는다(self, monkeypatch):
        """1,500 종목을 훑으면 메모리가 크게 튄다 — 빠듯하면 안 하고, 다음 기회(간격)도 막지 않는다"""
        from app.api.routes import dashboard as D
        from app.core import memory
        from app.services.market import ranking_service as rs
        훑음 = []

        async def 훑기():
            훑음.append(1)
        monkeypatch.setattr(rs, "refresh_us_rows", 훑기)
        monkeypatch.setattr(D, "get_us_rankings", lambda c: [{"symbol": "A"}])
        monkeypatch.setattr(memory, "has_headroom", lambda *a, **k: False)
        monkeypatch.setattr(D, "_미국표_요청갱신", [-1e9])

        async def 한번():
            r = await D._get_us_rankings_cached("거래량")
            await asyncio.sleep(0.05)
            return r
        assert asyncio.run(한번()) == [{"symbol": "A"}]
        assert 훑음 == [] and D._미국표_요청갱신[0] == -1e9, "메모리가 빠듯한데 훑었다(또는 다음 기회를 막았다)"

    def test_미국_순위_줄에_ETF_를_적는다(self, monkeypatch):
        """예전엔 순위에서 QQQ 를 누르면 /stocks/US/QQQ 로 열려 종목 상세가 ETF 를 못 알아봤다(재무제표 탭을 그렸다)"""
        from app.services.listings import ticker_service as TS
        from app.services.market import ranking_service as rs
        monkeypatch.setattr(TS, "get_us_db", lambda: [{"s": "QQQ", "m": "ETF"}, {"s": "AAPL", "m": "Q"}])
        monkeypatch.setattr(rs, "us_universe", lambda: ["QQQ", "AAPL"])
        cache.set("price:QQQ", {"price": 500.0, "volume": 10}, 60)
        cache.set("price:AAPL", {"price": 230.0, "volume": 10}, 60)
        try:
            줄 = {r["symbol"]: r for r in rs._us_rows_from_cache()}
        finally:
            cache.delete("price:QQQ")
            cache.delete("price:AAPL")
        assert 줄["QQQ"].get("kind") == "ETF" and "kind" not in 줄["AAPL"]

    def test_분류_DB_가_터지면_읽기는_모름_쓰기는_빈_것(self, monkeypatch):
        """읽다 실패한 것은 '분류 없음' 이 아니다 — None 이라야 부르는 쪽이 조금 뒤에 다시 읽는다"""
        import app.db.database as DB
        from app.services.market import ranking_service as rs

        class 터지는:
            def get(self, *a, **k):
                raise RuntimeError("DB 잠김")

            def rollback(self):
                pass

            def close(self):
                pass
        monkeypatch.setattr(DB, "SessionLocal", lambda: 터지는())
        assert rs._분류_db() is None and rs._분류_db(칸="ipo_years") is None
        assert rs._분류_db(쓰기={"AAA": ("기술", "반도체", "미국")}) == {}

    def test_상장한_해도_못_읽으면_조금_뒤에_다시(self, monkeypatch):
        from app.services.market import ranking_service as rs
        부름 = []
        monkeypatch.setattr(rs, "_분류_db", lambda *a, **k: 부름.append(k.get("칸")) or None)
        monkeypatch.setattr(rs, "_나스닥_상장해", {})
        monkeypatch.setattr(rs, "_나스닥_상장해_읽음", False)
        monkeypatch.setattr(rs, "_분류_실패때", {"classes": -1e9, "ipo_years": -1e9})
        assert rs.나스닥_상장해() == {} and rs.나스닥_상장해() == {}
        assert 부름 == ["ipo_years"], "실패한 직후 요청마다 DB 를 다시 두드렸다"
        assert rs._나스닥_상장해_읽음 is False

    def test_지수_채우기는_방금_돌았으면_다시_안_띄운다(self, monkeypatch):
        from app.api.routes import dashboard as D
        돌림 = []

        async def 채우기():
            돌림.append(1)
        monkeypatch.setattr(D, "_refresh_indices_bg", 채우기)
        monkeypatch.setattr(D, "_지수채우기", None)
        monkeypatch.setattr(D, "_지수채우기_시작시각", -1e9)

        async def 여러번():
            for _ in range(4):
                D._지수채우기_시작()
                await asyncio.sleep(0.01)
        asyncio.run(여러번())
        assert 돌림 == [1], "바깥이 막힌 동안 요청마다 국내·해외 지수를 다시 받았다"

    def test_DB_를_못_읽으면_조금_뒤에_다시_읽는다(self, monkeypatch):
        """예전엔 읽기 전에 '읽었다' 를 표시해, 서버가 뜰 때 DB 가 잠깐 안 되면 이 프로세스 내내 나스닥 분류(해외 회사
        시가총액 바로잡기)와 해외 순위 사진을 다시 안 읽었다"""
        from app.services.market import ranking_service as rs
        부름 = []
        상태 = {"실패": True}

        def 분류db(*a, **k):
            부름.append(1)
            return None if 상태["실패"] else {"AAA": ("기술", "반도체", "미국")}
        monkeypatch.setattr(rs, "_분류_db", 분류db)
        monkeypatch.setattr(rs, "_나스닥_분류", {})
        monkeypatch.setattr(rs, "_나스닥_분류_읽음", False)
        monkeypatch.setattr(rs, "_분류_실패때", {"classes": -1e9, "ipo_years": -1e9})
        assert rs.나스닥_분류() == {} and rs.나스닥_분류() == {}
        assert len(부름) == 1, "실패한 직후 요청마다 DB 를 다시 두드렸다"
        rs._분류_실패때["classes"] = -1e9          # 다시 읽을 때가 됐다
        상태["실패"] = False
        assert rs.나스닥_분류() == {"AAA": ("기술", "반도체", "미국")} and rs._나스닥_분류_읽음

        # 해외 순위 사진도 — DB 가 터지면 표시를 안 하고, 조금 뒤에 다시 읽는다
        import app.db.database as DB
        monkeypatch.setattr(rs, "_사진_불러옴", False)
        monkeypatch.setattr(rs, "_사진_실패때", [-1e9])
        monkeypatch.setattr(DB, "SessionLocal", lambda: (_ for _ in ()).throw(RuntimeError("DB 없음")))
        assert rs.해외순위_사진_불러오기() is False and rs._사진_불러옴 is False
        assert rs._사진_실패때[0] > 0


# ── 차트 원천 — 야후 봉의 빈 칸 · KRX(pykrx) 지수 코드 ─────────────────────────
class Test차트_원천:
    def test_야후_지수_봉에서_빈_칸은_빼고_빈_거래량은_0(self, monkeypatch):
        """시가·고가·저가가 빈 봉이 섞이면 JSON 이 깨졌고(브라우저가 못 읽는다), 거래량이 빈 봉은 int(NaN) 으로 줄
        전체를 잃었다(점검)"""
        import numpy as np
        import pandas as pd
        from app.core.cache import cache
        from app.services.market import yf_service as Y

        날 = pd.DatetimeIndex(["2026-12-01", "2026-12-02", "2026-12-03"], tz="America/New_York")
        표 = pd.DataFrame({"Open": [1.0, np.nan, 3.0], "High": [1.5, 2.5, 3.5], "Low": [0.5, 1.5, 2.5],
                          "Close": [1.2, 2.2, 3.2], "Volume": [100.0, 200.0, np.nan]}, index=날)

        class 가짜:
            def __init__(self, s):
                pass

            def history(self, **k):
                return 표.copy()

        monkeypatch.setattr(Y.yf, "Ticker", 가짜)
        cache.delete("idx_ohlcv:SP500:5y:1d")
        봉 = Y.yf_service.get_index_ohlcv("SP500", "5y", "1d")
        cache.delete("idx_ohlcv:SP500:5y:1d")
        assert [b["date"] for b in 봉] == ["2026-12-01", "2026-12-03"]      # 시가가 빈 봉은 뺀다
        assert 봉[-1]["volume"] == 0 and 봉[0]["volume"] == 100              # 빈 거래량은 0 — 줄을 잃지 않는다

    @staticmethod
    def _가짜_krx(monkeypatch, 이름표: dict, 목록: list):
        import numpy as np
        import pandas as pd
        from app.core import pykrx_light
        물음 = []

        class 가짜:
            def get_index_ticker_name(self, t):
                물음.append(("이름", t))
                return 이름표.get(t, "다른 지수")

            def get_index_ticker_list(self, market=None):
                물음.append(("목록", market))
                return list(목록)

            def get_index_ohlcv_by_date(self, a, b, t):
                물음.append(("봉", t))
                return pd.DataFrame({"시가": [10.0, 20.0], "고가": [11.0, 21.0], "저가": [9.0, 19.0],
                                     "종가": [10.5, 20.5], "거래량": [1000, np.nan]},
                                    index=pd.DatetimeIndex(["2026-12-01", "2026-12-02"]))

        monkeypatch.setattr(pykrx_light, "stock", lambda: 가짜())
        return 물음

    def test_코스피100_은_아는_코드를_이름으로_맞춰_보고_바로_쓴다(self, monkeypatch):
        from app.services.market import price_fetcher as PF
        물음 = self._가짜_krx(monkeypatch, {"1034": "코스피 100"}, ["1001", "1028", "1034"])
        봉 = PF.fetch_pykrx_index_ohlcv("KOSPI100", "1mo")
        assert [b["close"] for b in 봉] == [10.5, 20.5]
        assert 봉[-1]["volume"] == 0                         # 빈 거래량에 줄 전체를 잃지 않는다
        assert ("봉", "1034") in 물음
        assert not any(q[0] == "목록" for q in 물음)         # 코드가 맞으면 지수 목록(백여 개)을 안 훑는다

    def test_코드의_이름이_다르면_목록에서_이름으로_찾는다(self, monkeypatch):
        """코드가 다른 지수를 가리키면(표가 바뀌었다면) 그 지수의 그래프가 나간다 — 이름이 맞을 때만 코드를 쓴다"""
        from app.services.market import price_fetcher as PF
        물음 = self._가짜_krx(monkeypatch, {"1034": "코스피 50", "1099": "코스피100"}, ["1001", "1034", "1099"])
        PF.fetch_pykrx_index_ohlcv("KOSPI100", "1mo")
        assert ("봉", "1099") in 물음 and ("봉", "1034") not in 물음

    def test_띄어쓰기가_달라도_같은_이름(self, monkeypatch):
        """KRX 는 '코스피 200' 처럼 띄어 쓰기도 한다 — 예전엔 일봉을 이름으로만 찾아 띄어쓰기 하나로 못 찾았다"""
        from app.services.market import price_fetcher as PF
        물음 = self._가짜_krx(monkeypatch, {"1028": "코스피 200"}, ["1001", "1028"])
        봉 = PF.fetch_pykrx_index_ohlcv("KOSPI200", "1mo")
        assert 봉 and ("봉", "1028") in 물음
        assert not any(q[0] == "목록" for q in 물음)

    def test_못_찾으면_빈_목록(self, monkeypatch):
        from app.services.market import price_fetcher as PF
        물음 = self._가짜_krx(monkeypatch, {}, ["1001"])
        assert PF.fetch_pykrx_index_ohlcv("KOSPI100", "1mo") == []
        assert not any(q[0] == "봉" for q in 물음)


class Test네이버_지수_일봉:
    """api.stock.naver.com 의 지수 일봉(확인: 코스피100 2014-11-17 부터 한 번에) — 읽기와 주소"""

    def test_읽기(self):
        from app.services.market import price_fetcher as PF
        줄들 = [
            {"localDate": "20261209", "closePrice": 6296.72, "openPrice": 6288.14, "highPrice": 6367.29,
             "lowPrice": 6269.89, "accumulatedTradingVolume": 55909, "foreignRetentionRate": 0.0},
            {"localDate": "20261208", "closePrice": "6,405.69", "openPrice": 0, "highPrice": None, "lowPrice": 6132.07,
             "accumulatedTradingVolume": None},
            {"localDate": "20261207", "closePrice": 0},                       # 종가 없음 — 뺀다
            {"localDate": "2026-12", "closePrice": 1.0},                      # 날짜가 이상함 — 뺀다
            "글자",
        ]
        assert PF._네이버지수봉_읽기(줄들) == [
            {"date": "2026-12-08", "open": 6405.69, "high": 6405.69, "low": 6132.07, "close": 6405.69, "volume": 0},
            {"date": "2026-12-09", "open": 6288.14, "high": 6367.29, "low": 6269.89, "close": 6296.72, "volume": 55909},
        ]
        assert PF._네이버지수봉_읽기(None) == [] and PF._네이버지수봉_읽기({"x": 1}) == []

    def test_주소와_기간(self, monkeypatch):
        import datetime as dt
        from app.services.market import price_fetcher as PF
        물음: list = []

        class 가짜응답:
            status_code = 200
            def json(self):
                return [{"localDate": "20261209", "closePrice": 6296.72, "openPrice": 6288.14, "highPrice": 6367.29,
                         "lowPrice": 6269.89, "accumulatedTradingVolume": 5}]

        class 가짜손님:
            def __init__(self, **k):
                물음.append(k.get("headers", {}).get("Referer"))
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def get(self, 주소):
                물음.append(주소)
                return 가짜응답()
        monkeypatch.setattr(PF.httpx, "Client", 가짜손님)
        오늘 = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
        assert PF.fetch_naver_index_ohlcv("KOSPI100", "1y")[0]["close"] == 6296.72
        시작 = (오늘 - dt.timedelta(days=366)).strftime("%Y%m%d")
        assert 물음[-1] == (f"https://api.stock.naver.com/chart/domestic/index/KPI100/day?startDateTime={시작}0000"
                           f"&endDateTime={오늘.strftime('%Y%m%d')}2359")
        PF.fetch_naver_index_ohlcv("kospi200", "max")
        assert "/index/KPI200/day?startDateTime=199001010000" in 물음[-1]
        assert PF.fetch_naver_index_ohlcv("SP500", "1y") == [], "국내 지수만"

    def test_못_받으면_빈손(self, monkeypatch):
        from app.services.market import price_fetcher as PF

        class 막힘:
            def __init__(self, **k): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def get(self, 주소):
                class 응답:
                    status_code = 403
                return 응답()
        monkeypatch.setattr(PF.httpx, "Client", 막힘)
        assert PF.fetch_naver_index_ohlcv("KOSPI100", "1y") == []

        class 터짐(막힘):
            def get(self, 주소):
                raise PF.httpx.ConnectError("x")
        monkeypatch.setattr(PF.httpx, "Client", 터짐)
        assert PF.fetch_naver_index_ohlcv("KOSPI100", "1y") == []
