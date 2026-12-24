"""야후 열쇠(crumb)를 아껴 쓰나 — app/services/market/yahoo_crumb.

운영에서 해외 종목의 실적 예상치·ETF 배당·목표주가가 늘 비었다. 야후의 '요약' 은 열쇠가 있어야 답하는데, yfinance 가 차트를
받을 때도, 없는 종목의 404 를 받을 때도 열쇠를 새로 물어 야후가 우리 서버를 계속 막았다. 여기서는 바깥에 나가지 않는 가짜
세션으로 몇 번 묻는지를 센다."""
import collections
import json
import threading
import types

import pytest
from helpers import 한몸

from app.services.market import yahoo_crumb as K

Y = 한몸("app.services.market.yf_service")

차트 = "https://query1.finance.yahoo.com/v8/finance/chart/"
요약 = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/"


@pytest.fixture
def 야후(monkeypatch):
    """가짜 야후. 야후.막힘 — getcrumb 이 429, 야후.맞는열쇠 — 요약이 받아 주는 열쇠, 야후.센 — 주소별로 받은 요청 수, 야후.맨몸거절 —
    열쇠가 필요 없던 주소도 401"""
    from curl_cffi import requests as R
    YfData = Y.yf.data.YfData                       # 이 문으로 읽어야 열쇠 아끼기가 걸린다(core/lazy_modules)
    y = types.SimpleNamespace(막힘=False, 맞는열쇠="abc123", 줄열쇠="abc123", 자료상태=200, 차트상태=[], 센=collections.Counter(),
                              받은쿠키=[], 지금=1_000_000.0, 맨몸거절=False)

    class 답:
        def __init__(self, 상태, 글, url):
            self.status_code, self.text, self.url, self.content, self.headers = 상태, 글, url, 글.encode(), {}

        def json(self):
            return json.loads(self.text)

        def raise_for_status(self):
            if self.status_code >= 400:
                from yfinance._http import HTTPError
                raise HTTPError(f"HTTP {self.status_code}", 0, self)

    class 세션(R.Session):
        def request(self, method, url, *a, params=None, **k):
            assert "yahoo.com" in url
            if "getcrumb" in url:
                y.센["열쇠"] += 1
                return 답(429, "Too Many Requests", url) if y.막힘 else 답(200, y.줄열쇠, url)
            if "fc.yahoo" in url:
                y.센["쿠키"] += 1
                self.cookies.set("A3", f"쿠키{y.센['쿠키']}", domain=".yahoo.com", path="/")
                return 답(404, "", url)
            if "guce." in url or "consent." in url:
                y.센["동의"] += 1
                return 답(200, "<html></html>", url)
            if K.열쇠드나(url):
                y.센["요약"] += 1
                y.받은쿠키.append({c.name: c.value for c in self.cookies.jar}.get("A3"))
                if (params or {}).get("crumb") != y.맞는열쇠:
                    return 답(401, '{"finance":{"error":{"description":"Invalid Crumb"}}}', url)
                if y.자료상태 != 200:
                    return 답(y.자료상태, "", url)
                return 답(200, '{"quoteSummary":{"result":[{"summaryDetail":{"marketCap":7}}],"error":null}}', url)
            y.센["맨몸"] += 1
            if y.맨몸거절:
                return 답(401, "{}", url)
            assert "crumb" not in (params or {})
            if not k.get("discard_cookies"):            # 야후는 쿠키 없이 온 손님에게 새 쿠키를 심는다
                self.cookies.set("A3", "차트쿠키", domain=".yahoo.com", path="/")
            if y.차트상태:
                return 답(y.차트상태.pop(0), "{}", url)
            if "NOPE" in url:
                return 답(404, '{"chart":{"result":null,"error":{"code":"Not Found"}}}', url)
            return 답(200, '{"timeseries":{"result":[]}}', url)

    monkeypatch.setattr(K, "time", types.SimpleNamespace(time=lambda: y.지금, sleep=lambda s: None))
    d = YfData()
    옛 = d._session
    y.새세션 = lambda: d._set_session(세션(impersonate="chrome"))
    y.새세션()
    monkeypatch.setattr(K, "_새세션", lambda: 세션(impersonate="chrome"))
    y.d = d
    y.묻기 = lambda s="AAPL": d.get_raw_json(요약 + s, params={"modules": "calendarEvents"})
    yield y
    d._set_session(옛)


def _갈기_기다림():
    """뒤에서 열쇠를 가는 일이 끝날 때까지"""
    for t in threading.enumerate():
        if t.name == "yahoo-key":
            t.join(10)


def _막혔다():
    from yfinance.exceptions import YFRateLimitError
    return pytest.raises(YFRateLimitError)


class Test안_물어도_될_때:
    def test_차트는_열쇠를_안_묻는다(self, 야후):
        for _ in range(5):
            야후.d.get(차트 + "AAPL", params={"range": "1y"})
        assert dict(야후.센) == {"맨몸": 5}

    def test_없는_종목_때문에_열쇠를_버리지_않는다(self, 야후):
        """예전엔 404 하나에 멀쩡한 열쇠를 버리고 새로 물었다(20번에 열쇠 21번 · 요청 40번)"""
        야후.묻기()
        for i in range(20):
            assert 야후.d.get(차트 + f"NOPE{i}").status_code == 404
        야후.묻기()
        assert dict(야후.센) == {"쿠키": 1, "열쇠": 1, "요약": 2, "맨몸": 20}

    def test_열쇠_하나로_여러_종목(self, 야후):
        import yfinance as yf
        for i in range(10):
            assert yf.Ticker(f"T{i}").info["marketCap"] == 7
        assert 야후.센["열쇠"] == 1

    def test_한꺼번에_처음_물어도_한_번만_받는다(self, 야후):
        문 = threading.Barrier(8)
        오류 = []

        def 일():
            문.wait()
            try:
                야후.묻기()
            except Exception as e:
                오류.append(e)
        들 = [threading.Thread(target=일) for _ in range(8)]
        [t.start() for t in 들]
        [t.join(10) for t in 들]
        assert 오류 == [] and 야후.센["열쇠"] == 1 and 야후.센["요약"] == 8

    def test_차트의_잠깐_장애는_한_번만_더(self, 야후):
        야후.차트상태 = [502]
        assert 야후.d.get(차트 + "AAPL").status_code == 200 and 야후.센["맨몸"] == 2
        야후.차트상태 = [429]
        with _막혔다():
            야후.d.get(차트 + "AAPL")
        assert 야후.센["맨몸"] == 3


class Test막혔을_때:
    def test_한_번_묻고_쉰다(self, 야후):
        """예전엔 막힌 채로 20종목을 훑으면 열쇠를 41번 물었다. 요약은 열쇠 없이 보내 봐야 거절이라 아예 안 보낸다"""
        import yfinance as yf
        야후.막힘 = True
        for i in range(20):
            with _막혔다():                                     # '자료 없음'(빈 dict)이 아니라 '못 받음'
                yf.Ticker(f"T{i}").info
        assert 야후.센["열쇠"] == 2 and 야후.센["요약"] == 0       # 두 주소에 한 번씩
        assert K.쉬는중인가() and K.상태() == {"key": False, "rest": 300, "asked": 2, "refused": 1, "why": 429, "age": None, "lost": None}

    def test_쉬는_시간은_두_배씩_반_시간까지(self, 야후):
        야후.막힘 = True
        쉼들 = []
        for _ in range(5):
            with _막혔다():
                야후.묻기()
            쉼들.append(K.상태()["rest"])
            야후.지금 += 쉼들[-1] + 1
        assert 쉼들 == [300, 600, 1200, 1800, 1800] and 야후.센["열쇠"] == 10
        야후.막힘 = False                                       # 풀렸다 — 다음에 묻는 사람부터 된다
        assert 야후.묻기()["quoteSummary"]["result"]
        assert K.상태() == {"key": True, "rest": 0, "asked": 11, "refused": 5, "why": None, "age": 0.0, "lost": None}
        assert not K.쉬는중인가()

    def test_막혔다는_글을_열쇠로_들고_다니지_않는다(self, 야후):
        for 글 in ("Too Many Requests", "<html>동의</html>", "", '{"finance":{"error":"x"}}'):
            K.다시()
            야후.줄열쇠 = 글                                     # 상태는 200 인데 열쇠가 아닌 글
            with _막혔다():
                야후.묻기()
            assert K._지금.짝 is None
        assert 야후.센["요약"] == 0

    def test_막힌_동안에도_차트는_된다(self, 야후):
        야후.막힘 = True
        with _막혔다():
            야후.묻기()
        assert 야후.d.get(차트 + "AAPL").status_code == 200

    def test_자료가_막히면_열쇠는_두고_잠깐_쉰다(self, 야후):
        야후.자료상태 = 429
        with _막혔다():
            야후.묻기()
        with _막혔다():
            야후.묻기()
        assert 야후.센["요약"] == 1 and 야후.센["열쇠"] == 1 and K.쉬는중인가()
        야후.지금 += K.자료_첫쉼 + 1
        야후.자료상태 = 200
        assert 야후.묻기()["quoteSummary"]["result"] and 야후.센["열쇠"] == 1

    def test_야후_장애는_자료_없음이_아니다(self, 야후):
        import yfinance as yf
        야후.자료상태 = 502
        with pytest.raises(OSError):
            yf.Ticker("AAPL").info


class Test열쇠를_이어_쓴다:
    @pytest.fixture
    def 창고(self, 야후, monkeypatch):
        from app.services.screening import store
        담긴 = {}
        monkeypatch.setattr(K, "DB씀", True)
        monkeypatch.setattr(store, "읽기", lambda 칸: (json.loads(담긴[칸]) if 칸 in 담긴 else None, 야후.지금))
        monkeypatch.setattr(store, "남기기", lambda 칸, 값: 담긴.update({칸: json.dumps(값)}) or True)
        return 담긴

    def test_다시_뜬_서버가_그대로_쓴다(self, 야후, 창고):
        야후.묻기()
        assert json.loads(창고["YF_KEY"]) == {"crumb": "abc123", "cookies": [["A3", "쿠키1", ".yahoo.com", "/"]]}
        K.다시()                                                # 서버가 다시 떴다 — 세션도 새것이다
        야후.새세션()
        야후.막힘 = True                                        # 그새 getcrumb 이 막혔어도
        assert 야후.묻기()["quoteSummary"]["result"]
        assert 야후.센["열쇠"] == 1 and 야후.받은쿠키 == ["쿠키1", "쿠키1"]

    def test_남긴_것이_망가졌으면_새로_받는다(self, 야후, 창고):
        for 나쁜 in ({"crumb": "abc123"}, {"crumb": 5, "cookies": []}, {"crumb": "a b", "cookies": [["A3", "x", ".yahoo.com", "/"]]},
                   {"crumb": "abc123", "cookies": [["A3"]]}):
            K.다시()
            창고["YF_KEY"] = json.dumps(나쁜)
            assert 야후.묻기()["quoteSummary"]["result"], 나쁜
        assert 야후.센["열쇠"] == 4

    def test_거절된_열쇠는_한_번만_새로(self, 야후, 창고):
        야후.묻기()
        야후.맞는열쇠 = 야후.줄열쇠 = "새열쇠9"                   # 야후가 옛 열쇠를 안 받는다
        assert 야후.묻기()["quoteSummary"]["result"]
        assert 야후.센["열쇠"] == 2 and json.loads(창고["YF_KEY"])["crumb"] == "새열쇠9"
        야후.맞는열쇠 = "아무도_모름"                            # 새 열쇠도 거절 — 계속 묻지 않고 쉰다
        for _ in range(3):
            with _막혔다():
                야후.묻기()
        assert 야후.센["열쇠"] == 3 and K.쉬는중인가()

    def test_쿠키가_바뀌어_있으면_도로_심는다(self, 야후):
        """다른 답이 쿠키를 갈아 끼우면 열쇠와 짝이 안 맞아 거절된다"""
        야후.묻기()
        야후.d._session.cookies.set("A3", "딴쿠키", domain=".yahoo.com", path="/")
        야후.묻기()
        assert 야후.받은쿠키 == ["쿠키1", "쿠키1"]


class Test열쇠를_잃지_않는다:
    """운영에서 어렵게 받은 열쇠를 잃으면 몇 시간씩 새것을 못 받는다(해외 예상 PER·ETF 총보수가 그동안 안 찬다)"""

    def test_자료를_받는_답은_쿠키를_못_바꾼다(self, 야후):
        """세션 하나를 여럿이 쓴다 — 차트 답이 심은 쿠키로 열쇠 요청이 나가면 멀쩡한 열쇠가 거절된다(실측)"""
        야후.d.get(차트 + "AAPL")                               # 막 뜬 서버 — 쿠키 없이 나간 요청
        assert K._쿠키들(야후.d._session) == []
        야후.묻기()
        야후.d.get(차트 + "MSFT")
        assert [값 for _이름, 값, *_ in K._쿠키들(야후.d._session)] == ["쿠키1"]

    def test_열쇠가_필요_없던_주소의_거절로는_안_버린다(self, 야후):
        야후.묻기()
        야후.맨몸거절 = True
        assert 야후.d.get(차트 + "AAPL").status_code == 401
        야후.묻기()
        assert 야후.센["열쇠"] == 1 and K.상태()["key"]

    def test_묵으면_쓰던_것으로_답하면서_뒤에서_간다(self, 야후):
        야후.묻기()
        야후.지금 += K.갈나이 - 60
        야후.묻기()
        _갈기_기다림()
        assert 야후.센["열쇠"] == 1 and K.상태()["age"] == 4.0     # 아직 안 묵었다
        야후.지금 += 120
        assert 야후.묻기()["quoteSummary"]["result"]
        _갈기_기다림()
        assert (야후.센["쿠키"], 야후.센["열쇠"], K.상태()["age"]) == (2, 2, 0.0)
        야후.묻기()
        assert 야후.받은쿠키 == ["쿠키1", "쿠키1", "쿠키1", "쿠키2"]   # 갈아 둔 짝은 다음 요청부터

    def test_못_갈면_쓰던_것을_계속_쓰고_한_시간_뒤에_다시(self, 야후):
        야후.묻기()
        야후.지금 += K.갈나이 + 1
        야후.막힘 = True
        for _ in range(5):
            assert 야후.묻기()["quoteSummary"]["result"]
            _갈기_기다림()
        assert 야후.센["열쇠"] == 2 and not K.쉬는중인가() and K.상태()["refused"] == 0
        야후.지금 += K.갈기쉼 + 1
        야후.묻기()
        _갈기_기다림()
        assert 야후.센["열쇠"] == 3 and K.상태()["key"]

    def test_거절된_열쇠가_몇_시간_살았는지_남긴다(self, 야후):
        야후.묻기()
        야후.지금 += 9.5 * 3600
        야후.맞는열쇠, 야후.막힘 = "딴열쇠", True
        with _막혔다():
            야후.묻기()
        _갈기_기다림()
        assert (K.상태()["key"], K.상태()["age"], K.상태()["lost"]) == (False, None, 9.5)


def test_다른_길로_받는_시세도_거절되면_쉰다(monkeypatch):
    """열쇠 없이 묻는 묶음 시세(맨몸 배치)는 늘 401 이다 — 묶음마다 다시 묻지 않는다"""
    import asyncio
    P = 한몸("app.services.market.price_fetcher")
    물음 = []

    class 클라이언트:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, **k):
            물음.append(url)
            return types.SimpleNamespace(status_code=401)
    monkeypatch.setattr(P.httpx, "AsyncClient", 클라이언트)
    for _ in range(3):
        assert asyncio.run(P._fetch_yf_quotes_raw(["AAPL"])) is None
    assert len(물음) == 1
    monkeypatch.setattr(P, "_맨몸_막힌때", 0.0)
    asyncio.run(P._fetch_yf_quotes_raw(["AAPL"]))
    assert len(물음) == 2


def test_장전_장후_시세는_열쇠를_들고_묻는다(monkeypatch):
    """예전엔 열쇠 없이 물어 언제나 401 이었다"""
    import asyncio
    P = 한몸("app.services.market.price_fetcher")
    받은 = []

    def 인증(심볼들, 칸들):
        받은.append((심볼들, 칸들))
        return [{"symbol": "AAPL", "marketState": "PRE", "preMarketPrice": 101.5, "preMarketChange": 1.5,
                 "preMarketChangePercent": 1.5}]
    monkeypatch.setattr(P, "_fetch_yf_quotes_authed_sync", 인증)
    r = asyncio.run(P.fetch_yf_quote_extended("AAPL"))
    assert r["pre_market_price"] == 101.5 and r["post_market_price"] is None
    assert 받은[0][0] == ["AAPL"] and "preMarketPrice" in 받은[0][1]
    monkeypatch.setattr(P, "_fetch_yf_quotes_authed_sync", lambda *a: None)
    assert asyncio.run(P.fetch_yf_quote_extended("AAPL")) is None


def test_상태를_밖에서_본다():
    from fastapi.testclient import TestClient

    from app.main import app
    r = TestClient(app).get("/health").json()
    assert r["status"] == "healthy" and set(r["yahoo"]) == {"key", "rest", "asked", "refused", "why", "age", "lost"}
