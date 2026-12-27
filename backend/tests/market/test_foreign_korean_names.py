"""해외(미국·ETF) 종목 한글 이름 — 사용자: "해외종목들 회사이름 모두 한국어로 나오도록 해줘".

네이버 해외주식의 전 종목 한글 이름(스크리닝 원천 us_ko)을 스크리닝·대시보드만 쓰고, 검색·종목 상세·관심종목·내 자산·
알림·투자 대가는 주요 159곳(KO_NAME_MAP)만 써서 나머지가 영어로 나왔다. 이름을 정하는 곳을 ticker_service.ko_name
하나로 모았다(별칭 → 네이버 → 없음)."""
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

from app.main import app

ts = 한몸("app.services.listings.ticker_service")


@pytest.fixture
def 네이버(monkeypatch):
    """네이버 해외주식 한글 이름을 이 검사만 쓰게(DB 는 읽지 않는다)"""
    monkeypatch.setattr(ts, "_ko_names", {})
    monkeypatch.setattr(ts, "_ko_검색", ts._한글_검색표({}))
    monkeypatch.setattr(ts, "_ko_판", [0])
    monkeypatch.setattr(ts, "_ko_읽음", [True])
    ts.set_ko_names({"KHC": "크래프트 하인즈", "AAPL": "애플 주식회사", "kvue": " 켄뷰 ", "ZZZE": "", "": "빈칸"})
    return ts


class Test이름:
    def test_별칭이_먼저_그다음_네이버_모르면_없음(self, 네이버):
        assert ts.ko_name("AAPL") == "애플"                  # 사람들이 부르는 이름(별칭)이 네이버 이름보다 먼저
        assert ts.ko_name("khc") == "크래프트 하인즈"
        assert ts.ko_name("KVUE") == "켄뷰"                  # 받은 코드는 대문자로, 이름은 앞뒤 빈칸을 떼고
        assert ts.ko_name("ZZZE") is None and ts.ko_name("") is None and ts.ko_name("ZZZZ") is None
        assert ts.ko_version() == 1
        assert ts.get_display_name("KHC", "US", "Kraft Heinz") == "크래프트 하인즈"
        assert ts.get_display_name("KHC", "ETF", "Kraft Heinz") == "크래프트 하인즈"
        assert ts.get_display_name("KHC", "KR", "Kraft Heinz") == "Kraft Heinz"
        assert ts.get_display_name("ZZZZ", "US", "Zzz Corp") == "Zzz Corp"

    def test_네이버에도_없으면_부르는_약자로_그것도_없으면_다른_종류의_이름으로(self, 네이버):
        ts.set_ko_names({"LEN": "레나 Class A", "HEI": "헤이코", "HP": "헬머리치 앤 페인"})
        assert ts.ko_name("HPQ") == "HP" and ts.ko_name("KKR") == "KKR" and ts.ko_name("WDFC") == "WD-40"
        assert ts.ko_name("ET") == "에너지 트랜스퍼" and ts.ko_name("PBR.A") == "페트로브라스 우선주 ADR"
        assert ts.ko_name("LEN-B") == "레나 Class B" and ts.ko_name("HEI.A") == "헤이코 Class A"
        assert ts.ko_name("BF-B") == "브라운포맨" and ts.ko_name("BF-A") == "브라운포맨 Class A"
        assert ts.ko_name("ZZ-B") is None
        # 약자는 별칭 표에 넣지 않는다(뉴스 검색어로도 쓰는 표다). 네이버가 한글 이름을 주면 그것이 먼저다
        assert not set(ts.SHORT_NAME_MAP) & set(ts.KO_NAME_MAP)
        # 네이버가 틀리게 적은 이름은 별칭으로 바로잡는다(보통주를 담은 예탁증서를 '우선주' 라 했다)
        ts.set_ko_names({"KSPI": "카스피.kz 우선주"})
        assert ts.ko_name("KSPI") == "카스피.kz" and "카스피.kz" in ts.ko_search_names("KSPI")
        ts.set_ko_names({"HPQ": "에이치피"})
        assert ts.ko_name("HPQ") == "에이치피"

    def test_네이버_이름은_처음_물을_때_DB_에서_한_번만_읽는다(self, monkeypatch):
        from app.services.screening import store
        monkeypatch.setattr(ts, "_ko_names", {})
        monkeypatch.setattr(ts, "_ko_검색", ts._한글_검색표({}))
        monkeypatch.setattr(ts, "_ko_판", [0])
        monkeypatch.setattr(ts, "_ko_읽음", [False])
        물음 = []

        def 읽기(열쇠):
            물음.append(열쇠)
            return {"at": 1, "rows": {"KHC": "크래프트 하인즈"}}, 1.0
        monkeypatch.setattr(store, "읽기", 읽기)
        assert ts.ko_name("KHC") == "크래프트 하인즈" and ts.ko_name("ZZZZ") is None
        assert ts.ko_search_names("KHC") == ("크래프트하인즈",)
        assert 물음 == ["US_KO"]

    def test_DB_를_못_읽어도_한_번만_묻는다(self, monkeypatch):
        from app.services.screening import store
        monkeypatch.setattr(ts, "_ko_names", {})
        monkeypatch.setattr(ts, "_ko_읽음", [False])
        물음 = []
        monkeypatch.setattr(store, "읽기", lambda 열쇠: (물음.append(열쇠), (None, 0.0))[1])
        assert ts.ko_name("KHC") is None and ts.ko_name("KHC") is None and ts.ko_name("AAPL") == "애플"
        assert 물음 == ["US_KO"]

    def test_한_줄_바꾸기는_새_dict_로_국내와_모르는_종목은_그대로(self, 네이버):
        원래 = {"symbol": "KHC", "name": "Kraft Heinz Co", "market": "US"}
        assert ts.with_ko_name(원래) == {"symbol": "KHC", "name": "크래프트 하인즈", "name_en": "Kraft Heinz Co",
                                        "market": "US"}
        assert 원래 == {"symbol": "KHC", "name": "Kraft Heinz Co", "market": "US"}      # 캐시에 담긴 것을 고치지 않는다
        국내 = {"symbol": "005930", "name": "삼성전자", "market": "KR"}
        모름 = {"symbol": "ZZZZ", "name": "Zzz", "market": "US"}
        assert ts.with_ko_name(국내) is 국내 and ts.with_ko_name(모름) is 모름
        # 이름 자리에 종목 코드만 왔으면 그건 영문 이름이 아니다
        assert ts.with_ko_name({"symbol": "KHC", "name": "KHC", "market": "ETF"})["name_en"] is None

    def test_스크리닝이_받은_네이버_이름이_앱_전체로(self, 네이버, monkeypatch):
        from app.services.screening import service as S
        monkeypatch.setattr(S, "_원천", dict(S._원천))
        monkeypatch.setattr(S, "_원천때", dict(S._원천때))
        monkeypatch.setattr(S, "_원천판", [S._원천판[0]])
        판 = ts.ko_version()
        S._넣기("us_ko", {"rows": {"OXY": "옥시덴탈 페트롤리움"}}, 1.0)
        assert ts.get_display_name("OXY", "US", "Occidental") == "옥시덴탈 페트롤리움" and ts.ko_version() == 판 + 1
        assert S.한글이름("OXY") == "옥시덴탈 페트롤리움" and S.한글이름("AAPL") == "애플"


class Test검색:
    @pytest.fixture
    def 미국(self, 네이버, monkeypatch):
        monkeypatch.setattr(ts, "_us_db", ts.US_TICKERS + [
            {"s": "KHC", "n": "Kraft Heinz Company (The) - Common Stock", "x": "NASDAQ", "m": "US"}])

    def test_띄어쓰기_없이도_네이버_이름으로_찾고_한글_이름과_영문을_같이(self, 미국):
        for 검색어 in ("크래프트하인즈", "크래프트 하인즈", "하인즈", "Kraft", "KHC"):
            r = ts.search_stocks(검색어, "US")
            assert r and r[0]["symbol"] == "KHC", 검색어
            assert (r[0]["name"], r[0]["name_en"]) == ("크래프트 하인즈", "Kraft Heinz Company (The) - Common Stock")
        애플 = ts.search_stocks("AAPL", "US")[0]
        assert (애플["symbol"], 애플["name"], 애플["name_en"]) == ("AAPL", "애플", "Apple Inc.")

    def test_이름_자리에_티커만_있는_예비_목록이면_영문_이름은_없다(self, 네이버, monkeypatch):
        """NASDAQ Trader 를 못 받으면 GitHub 거울 — 이름 자리에 티커가 있다. 그걸 영문 이름이라고 또 보이지 않는다"""
        monkeypatch.setattr(ts, "_us_db", ts.US_TICKERS + [{"s": "KHC", "n": "KHC", "x": "NASDAQ", "m": "US"}])
        r = ts.search_stocks("크래프트", "US")[0]
        assert (r["symbol"], r["name"], r["name_en"]) == ("KHC", "크래프트 하인즈", None)

    def test_API_는_Finnhub_결과도_한글_이름으로(self, 미국, monkeypatch):
        from app.api.routes import search as R
        from app.core.cache import cache
        from app.core.config import settings
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "test")
        받은것 = [{"symbol": "KHC", "name": "KRAFT HEINZ CO", "market": "US", "exchange": "KHC", "type": "Common Stock"},
                {"symbol": "ZZZQ", "name": "ZZQ CORP", "market": "US", "exchange": "ZZZQ", "type": "Common Stock"}]
        monkeypatch.setattr(R.finnhub_service, "search", lambda q: 받은것)

        async def 국내없음(q):
            return []
        monkeypatch.setattr(R, "_naver_search", 국내없음)
        cache.delete("search:ALL:kraft")
        c = TestClient(app)
        r = c.get("/api/v1/search", params={"q": "kraft"}).json()["results"]
        assert [(x["symbol"], x["name"], x.get("name_en")) for x in r] == [
            ("KHC", "크래프트 하인즈", "KRAFT HEINZ CO"), ("ZZZQ", "ZZQ CORP", None)]
        assert 받은것[0]["name"] == "KRAFT HEINZ CO"                   # Finnhub 캐시에 담긴 것은 그대로
        s = c.get("/api/v1/search/suggest", params={"q": "kraft"}).json()["results"]
        assert s[0]["name"] == "크래프트 하인즈" and s[0]["name_en"] == "KRAFT HEINZ CO"
        cache.delete("search:ALL:kraft")

    def test_회사채는_찾기에_안_나온다(self, 미국, monkeypatch):
        """Finnhub 은 컴캐스트의 채권(CCZ)도 찾아 준다 — 상장 목록에 없어 눌러도 빈 화면이다. 채권 ETF 는 남긴다"""
        from app.api.routes import search as R
        from app.core.cache import cache
        from app.core.config import settings
        monkeypatch.setattr(settings, "FINNHUB_API_KEY", "test")
        monkeypatch.setattr(R.finnhub_service, "search", lambda q: [
            {"symbol": "CCZ", "name": "COMCAST HOLDINGS CORP", "market": "US"}, {"symbol": "BNDX", "name": "VANGUARD TOTAL INTL BOND", "market": "ETF"},
            {"symbol": "CMCSA", "name": "COMCAST CORP", "market": "US"}])
        이름 = {"CCZ": "컴캐스트 홀딩스 후순위 채권 2% 만기 2029년 10월", "BNDX": "뱅가드 해외 채권 ETF"}
        monkeypatch.setattr(R, "with_ko_name", lambda r: {**r, "name": 이름.get(r["symbol"], r["name"])})

        async def 국내없음(q):
            return []
        monkeypatch.setattr(R, "_naver_search", 국내없음)
        cache.delete("search:ALL:comcast")
        for 길 in ("/api/v1/search", "/api/v1/search/suggest"):
            r = TestClient(app).get(길, params={"q": "comcast"}).json()["results"]
            assert [x["symbol"] for x in r] == ["BNDX", "CMCSA"], 길
        cache.delete("search:ALL:comcast")


def test_종목_상세는_한글_이름_영문은_name_en(네이버, monkeypatch):
    from app.api.routes.stocks import price as P

    async def 상세(market, symbol):
        return {"KHC": {"symbol": "KHC", "name": "Kraft Heinz Co", "price": 30.0},
                "BRK-B": {"symbol": "BRK.B", "name": "Berkshire Hathaway Inc", "price": 500.0},
                "ZZZQ": {"symbol": "ZZZQ", "name": "Zzq Corp", "price": 1.0}}[symbol]
    monkeypatch.setattr(P, "_상세", 상세)
    monkeypatch.setattr(P, "_상세_바깥필요", lambda m, s: False)
    c = TestClient(app)
    j = c.get("/api/v1/stocks/US/KHC/detail").json()
    assert (j["name"], j["name_en"], j["price"]) == ("크래프트 하인즈", "Kraft Heinz Co", 30.0)
    # 받은 상세의 코드 꼴이 달라도(BRK.B) 주소의 코드로 찾는다
    j = c.get("/api/v1/stocks/US/BRK-B/detail").json()
    assert (j["name"], j["name_en"], j["symbol"]) == ("버크셔해서웨이", "Berkshire Hathaway Inc", "BRK.B")
    j = c.get("/api/v1/stocks/US/ZZZQ/detail").json()
    assert j["name"] == "Zzq Corp" and "name_en" not in j


def test_점_꼴_기호도_줄표_꼴과_같은_한글_이름(네이버, monkeypatch):
    """주소를 BRK.B(점)로 열면 영문으로 나왔다(운영 확인 2026-12-19) — 우리 DB·별칭은 BRK-B(줄표)라서"""
    assert ts.ko_name("BRK.B") == ts.ko_name("brk/b") == ts.ko_name("BRK-B") == "버크셔해서웨이"
    assert ts.ko_name("BRK.A") == ts.ko_name("BRK-A")
    ts.set_ko_names({"KHC": "크래프트 하인즈", "XYZ.A": "엑스와이 A"})     # 네이버가 점 꼴로 준 이름도
    assert ts.ko_name("XYZ-A") == ts.ko_name("xyz.a") == "엑스와이 A"
    assert ts.ko_search_names("XYZ-A") == ("엑스와이a",)
    assert ts.ko_name(".") is None and ts.ko_name("-") is None

    from app.api.routes.stocks import price as P

    async def 상세(market, symbol):
        return {"symbol": symbol, "name": "Berkshire Hathaway Inc", "price": 500.0}
    monkeypatch.setattr(P, "_상세", 상세)
    monkeypatch.setattr(P, "_상세_바깥필요", lambda m, s: False)
    j = TestClient(app).get("/api/v1/stocks/US/BRK.B/detail").json()
    assert (j["name"], j["name_en"]) == ("버크셔해서웨이", "Berkshire Hathaway Inc")


def test_담아_둔_영문_이름도_읽을_때_한글로(네이버):
    from app.api.routes import portfolio
    admin = 한몸("app.api.routes.admin")
    community = 한몸("app.api.routes.community")
    t = NS(id=1, portfolio_id=1, item_id=1, symbol="KHC", market="US", name="Kraft Heinz Co", currency="USD",
           side="buy", shares=1.0, price=30.0, fx=None, fee=0, avg_cost=None, avg_fx=None, realized=None,
           trade_date=None, note=None)
    assert portfolio._매매줄(t)["name"] == "크래프트 하인즈"
    assert community._이름붙이기([{"symbol": "KHC", "market": "US", "name": "Kraft Heinz"},
                                   {"symbol": "ZZZQ", "market": "ETF", "name": "Zzq"}]) == [
        {"symbol": "KHC", "market": "US", "name": "크래프트 하인즈"}, {"symbol": "ZZZQ", "market": "ETF", "name": "Zzq"}]
    인기 = admin._인기종목_집계([("KHC", "US", "Kraft Heinz Co", 1), ("KHC", "US", "Kraft Heinz Co", 2)])
    assert 인기 == [{"symbol": "KHC", "name": "크래프트 하인즈", "market": "US", "count": 2}]


def test_배당_달력도_한글_이름(네이버, monkeypatch):
    from app.api.routes import portfolio
    from app.services.portfolio import dividend_service as DV
    받은 = []
    monkeypatch.setattr(DV, "달력", lambda 후보: 받은.extend(후보) or {"items": []})
    줄들 = [NS(symbol="KHC", market="US", name="Kraft Heinz Co", shares=2.0, asset_class="주식"),
           NS(symbol="KHC", market="US", name="Kraft Heinz Co", shares=1.0, asset_class="주식"),
           NS(symbol="005930", market="KR", name="삼성전자", shares=1.0, asset_class="주식")]

    class 질의:
        def filter(self, *a, **k):
            return self

        def all(self):
            return 줄들
    db = NS(query=lambda *a, **k: 질의())
    portfolio.배당달력(portfolio_id=None, db=db, current_user=NS(id=1))
    assert [(x["symbol"], x["name"], x["shares"]) for x in 받은] == [("KHC", "크래프트 하인즈", 3.0),
                                                                   ("005930", "삼성전자", 1.0)]
