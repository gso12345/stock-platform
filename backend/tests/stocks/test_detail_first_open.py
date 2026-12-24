"""종목을 처음 여는 속도(2026-12-23) — 사용자: "정보 불러오는 속도 너무 느려(콜드스타트가 있는 거 같아)"

깨어 있는 운영 서버에서도 처음 여는 종목은 탭이 다 차는 데 5~27초 걸렸다. 재어서 찾은 헛일을 여기서 못 박는다.
 1  종목 뉴스 — 종합 뉴스(언론사 49곳) 훑기를 기다리지 않는다. 대신 짧게만 담아 다음에 섞는다
 2  투자의견 — 야후와 네이버를 함께 묻는다(예전엔 야후가 다 온 뒤에 네이버)
 3  국내 지표 — KRX 에 열흘치를 하루씩 묻지 않는다(이제 로그인을 요구해 언제나 403)
 4  야후 — 쿠키·시간대 저장소를 먼저 연다 · 금리·환율을 받을 때 같이 쓰는 세션을 갈아 끼우지 않는다
재무표를 가볍게 받는 것은 test_yahoo_financials, 뜨는 속도는 test_fast_startup 에 있다.
"""
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.api.routes.stocks import news as N
from app.core.cache import cache
from app.main import app
from app.services import news_service as NS

지금 = time.time()


def _기사(제목, ts=None):
    return {"title": 제목, "link": f"https://n.example/{abs(hash(제목))}", "source": "시험", "published": "",
            "published_ts": ts or 지금 - 60, "summary": "", "image": "https://i.example/1.jpg"}


@pytest.fixture
def 빈뉴스():
    from app.services import news_images as 뉴스사진
    열쇠들 = ("news:kr", "news:us", "stock_news:KR:005930", "stock_news:US:TSLA")

    def 비우기():
        for k in 열쇠들:
            cache.delete(k)
            cache.delete(k + ":miss")
        NS._refreshing.clear()
        뉴스사진.비우기()
    비우기()
    yield
    비우기()


@pytest.fixture
def 멈춘수집(monkeypatch, 빈뉴스):
    """종합 뉴스 훑기가 끝나지 않는 서버(막 깨어났다). 문을 열면 기사 하나를 담고 끝난다"""
    문, 시작 = threading.Event(), []

    def 훑기(ck, *a):
        시작.append(ck)
        문.wait(10)
        담을것 = [_기사("삼성전자 종합피드 기사" if ck == "news:kr" else "테슬라 종합피드 기사")]
        cache.set(ck, 담을것, 300)
        return 담을것
    monkeypatch.setattr(NS, "_do_refresh_news", 훑기)
    yield 문, 시작
    문.set()


def _기다리기(조건, 초=5.0):
    끝 = time.time() + 초
    while not 조건() and time.time() < 끝:
        time.sleep(0.01)
    assert 조건()


class Test종목뉴스:
    def test_종합뉴스가_없으면_뒤에_맡기고_곧바로(self, 멈춘수집):
        문, 시작 = 멈춘수집
        때 = time.time()
        assert NS.get_kr_news(기다림=False) == [] and NS.get_kr_news(기다림=False) == []
        assert time.time() - 때 < 1
        assert not NS.종합뉴스_담겼나("kr")
        문.set()
        _기다리기(lambda: NS.종합뉴스_담겼나("kr") and not NS._refreshing)
        assert 시작 == ["news:kr"], "같은 것을 두 번 훑었다"
        assert [a["title"] for a in NS.get_kr_news(기다림=False)] == ["삼성전자 종합피드 기사"]

    def test_뉴스_화면은_예전처럼_기다린다(self, 멈춘수집):
        """종합 뉴스가 본문인 곳(뉴스 탭·대시보드)은 그대로 — 빈 목록을 주면 안 된다"""
        멈춘수집[0].set()
        assert len(NS.get_kr_news()) == 1 and len(NS.get_us_news()) == 1

    @pytest.mark.parametrize("길, 종합열쇠, 종합기사", [
        ("KR/005930", "news:kr", "삼성전자 종합피드 기사"), ("US/TSLA", "news:us", "테슬라 종합피드 기사")])
    def test_종목_뉴스는_종합뉴스를_기다리지_않고_짧게만_담는다(self, monkeypatch, 멈춘수집, 길, 종합열쇠, 종합기사):
        문, 시작 = 멈춘수집

        class 빈종목:
            news = []

            def __init__(self, *a, **k):
                pass
        monkeypatch.setattr("yfinance.Ticker", 빈종목)
        monkeypatch.setattr(N, "_네이버종목뉴스", lambda code6, **k: [_기사(f"네이버 기사 {i}", 지금 - i) for i in range(40)])
        monkeypatch.setattr(N, "_구글뉴스", lambda 말, 한국어=True, **k: [_기사(f"{'한국' if 한국어 else 'US'} 기사 {i}", 지금 - i)
                                                                  for i in range(5)])
        c = TestClient(app)
        ck = "stock_news:" + 길.replace("/", ":")
        때 = time.time()
        제목들 = [a["title"] for a in c.get(f"/api/v1/stocks/{길}/news").json()]
        assert time.time() - 때 < 3, "종합 뉴스를 다 훑을 때까지 붙들렸다"
        assert len(제목들) >= 10 and 종합기사 not in 제목들
        # 훑기는 뒤의 스레드가 한다 — 답이 먼저 나갈 수 있으니 시작할 틈을 준다(기계가 바쁘면 바로는 아니다)
        _기다리기(lambda: bool(시작))
        assert 시작 == [종합열쇠], "기다리지는 않아도 훑기는 시작해 둔다"
        assert 0 < cache._store[ck][1] - time.time() <= N.종합뉴스_없을때초 <= 60

        # 다 훑은 뒤의 다음 조회 — 종합 뉴스에서 찾은 기사도 섞이고, 여느 때처럼 5분 담는다
        문.set()
        _기다리기(lambda: cache.get(종합열쇠) and not NS._refreshing)
        cache.delete(ck)
        assert 종합기사 in [a["title"] for a in c.get(f"/api/v1/stocks/{길}/news").json()]
        assert 200 < cache._store[ck][1] - time.time() <= 300


class Test투자의견:
    @pytest.fixture(autouse=True)
    def _DB없이(self, monkeypatch):
        from app.services.fundamentals import fundamentals_service as FS
        monkeypatch.setattr(FS, "_db_읽기", lambda *a, **k: (None, None))
        monkeypatch.setattr(FS, "_db_set", lambda *a, **k: None)

    def _부르기(self):
        from app.api.routes.stocks.analyst import 투자의견열쇠
        cache.delete(투자의견열쇠("005930", "KR"))
        r = TestClient(app).get("/api/v1/stocks/KR/005930/analyst")
        cache.delete(투자의견열쇠("005930", "KR"))
        assert r.status_code == 200
        return r.json()

    def test_야후와_네이버를_함께_묻는다(self, monkeypatch):
        """둘이 서로를 기다리게 한다 — 차례로 물으면 앞사람이 뒷사람을 영영 못 만난다"""
        import httpx
        만남, 만났나 = threading.Barrier(2, timeout=4), []

        def 만나기(누구):
            try:
                만남.wait()
                만났나.append(누구)
            except threading.BrokenBarrierError:
                pass

        class 야후종목:
            첫번째 = threading.Lock()

            def __init__(self, *a, **k):
                if 야후종목.첫번째.acquire(blocking=False):
                    만나기("야후")

            def __getattr__(self, 이름):
                return None

        class 네이버답:
            status_code = 200

            @staticmethod
            def json():
                return {"totalInfos": [{"code": "x", "key": "목표주가", "value": "95,000"}]}

        def 네이버(주소, **k):
            만나기("네이버")
            return 네이버답
        monkeypatch.setattr("yfinance.Ticker", 야후종목)
        monkeypatch.setattr(httpx, "get", 네이버)
        self._부르기()
        assert sorted(만났나) == ["네이버", "야후"], "하나가 끝난 뒤에야 다른 하나를 물었다"

    def test_야후가_터져도_네이버_것은_준다(self, monkeypatch):
        import httpx

        def 터짐(*a, **k):
            raise RuntimeError("막힘")

        class 네이버답:
            status_code = 200

            @staticmethod
            def json():
                return {"totalInfos": [{"code": "o", "key": "투자의견", "value": "4.04매수"},
                                       {"code": "t", "key": "목표주가", "value": "95,000"}]}
        monkeypatch.setattr("yfinance.Ticker", 터짐)
        monkeypatch.setattr(httpx, "get", lambda *a, **k: 네이버답)
        assert self._부르기(), "야후가 막히자 네이버 투자의견까지 사라졌다"


class Test국내지표:
    def test_PER_이_없어도_KRX_에_안_묻는다(self, monkeypatch):
        import sys
        from app.core import pykrx_light
        from app.services.market.yf_service import yf_service

        class 종목:
            info = {"sector": "Technology", "marketCap": 1e12, "totalDebt": 1e11, "bookValue": 1000, "currentPrice": 900}

            def __init__(self, *a, **k):
                pass

        def 부르면안됨(*a, **k):
            pytest.fail("KRX 에 물었다 — 로그인을 요구해 언제나 403 이다")
        monkeypatch.setattr("yfinance.Ticker", 종목)
        monkeypatch.setattr(pykrx_light, "stock", 부르면안됨)
        monkeypatch.setitem(sys.modules, "pykrx", None)         # import 하면 ImportError
        cache.delete("fund_yf:214450.KQ")
        r = yf_service.get_fundamentals("214450.KQ", "KR")
        cache.delete("fund_yf:214450.KQ")
        assert r["market_cap"] == 1e12 and r.get("per") is None


class Test야후저장소:
    @pytest.fixture
    def 새디스크(self, tmp_path):
        """yfinance 가 아직 아무것도 안 만든 디스크"""
        from yfinance import cache as C
        자리 = tmp_path / "없는" / "py-yfinance"
        관리들 = (C._TzDBManager, C._CookieDBManager, C._ISINDBManager)
        묶음 = ((C._TzCacheManager, "_tz_cache"), (C._CookieCacheManager, "_Cookie_cache"))
        원래 = [(m, m._cache_dir, m._db) for m in 관리들], [(m, k, getattr(m, k)) for m, k in 묶음]
        for m in 관리들:
            m._db, m._cache_dir = None, str(자리)
        for m, k in 묶음:
            setattr(m, k, None)
        yield 자리
        for m in 관리들:
            m.close_db()
        for m, 폴더, db in 원래[0]:
            m._cache_dir, m._db = 폴더, db
        for m, k, v in 원래[1]:
            setattr(m, k, v)

    def test_먼저_열어_둔다(self, 새디스크):
        """여러 스레드가 한꺼번에 처음 쓰면 폴더 만들기에서 진 쪽이 저장소를 영영 안 쓴다(실측 12번 중 8~11번)"""
        from yfinance import cache as C
        from app.services.market.yf_service import 야후저장소_준비
        assert 야후저장소_준비() and 새디스크.is_dir()
        쿠키, 시간대 = C.get_cookie_cache(), C.get_tz_cache()
        assert not getattr(쿠키, "dummy", False) and not getattr(시간대, "dummy", False)
        시간대.store("AAA", "America/New_York")
        assert 시간대.lookup("AAA") == "America/New_York", "시간대 저장소가 꺼져 있다"
        쿠키.store("basic", "시험쿠키")
        assert 쿠키.lookup("basic")["cookie"] == "시험쿠키", "쿠키 저장소가 꺼져 있다 — 야후 요청마다 쿠키를 새로 받는다"

    def test_yfinance_를_읽자마자_한다(self):
        """누가 쓰기 전에 — 늦게 열면 이미 제비뽑기가 끝났다"""
        import inspect
        from app.services.market import yf_service as Y
        assert "\nyf.읽은뒤(야후저장소_준비)\n" in inspect.getsource(Y)

    def test_못_열어도_조용히_예전처럼(self, monkeypatch):
        import os
        from app.services.market.yf_service import 야후저장소_준비

        def 못만듦(*a, **k):
            raise PermissionError("읽기 전용 디스크")
        monkeypatch.setattr(os, "makedirs", 못만듦)
        assert 야후저장소_준비() is False

    def test_금리를_받아도_세션을_갈아_끼우지_않는다(self, monkeypatch):
        """yf.download 는 session 을 안 넘기면 새 세션을 지어 같이 쓰는 자리에 끼운다 — 쿠키가 사라져 그다음 야후
        요청들이 401 을 받고 처음부터 다시 받았다"""
        import pandas as pd
        import yfinance
        from yfinance.data import YfData
        from app.services.market import market_extras as M
        받은 = []
        monkeypatch.setattr(yfinance, "download", lambda *a, **k: 받은.append(k) or pd.DataFrame())
        M._batch_close(["^TNX", "KRW=X"])
        assert 받은[0]["session"] is YfData()._session is not None
