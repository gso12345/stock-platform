"""
종목 상세 뉴스가 너무 적게 나오던 것 — 사용자: "종목상세탭 뉴스 너무 적게 나오는 거 같아".

운영 서버에서 재 보니(2026-12-20):
  · 국내는 대부분 종목이 8건 — 그림 있는 기사만 남기고 그게 8건이 안 되면 그림 없는 구글 기사로 8건까지만
    채웠다. 구글 뉴스 RSS 에는 그림이 거의 없어 받아 온 수십 건이 버려졌다.
  · 카카오·현대차는 최신순이 500 — 종합피드(float)와 구글(ISO 글)의 발행 시각이 한 목록에 섞여 정렬이 죽었다.
  · 미국은 테슬라·팔란티어·소파이 0건, 애플 1건. 서버에서 yfinance 가 막히고, 'Tesla, Inc.' 의 쉼표가 남아
    'Tesla,' 로 맞춰 봤다. 코카콜라는 76건인데 다 상관없는 기사 — 'The Coca-Cola Company' 의 첫 낱말 'The' 로 맞췄다.
"""
import time

import pytest
from fastapi.testclient import TestClient

from app.api.routes.stocks import news as N
from app.core.cache import cache
from app.main import app

#: 기사 시각의 기준 — 30일보다 묵은 기사는 합칠 때 빠진다(뉴스_최근일). 그 안쪽 시각으로 만든다
지금 = time.time()


def 기사(제목, *, ts, 그림=None, 주소=None, 출처="언론사"):
    return {"title": 제목, "link": 주소 or f"https://news.example.com/{제목}", "source": 출처,
            "published": "", "published_ts": ts, "summary": "", "image": 그림}


class Test합치기:
    def test_그림_없는_기사도_다_싣는다(self):
        피드 = [기사(f"피드{i}", ts=지금 - 100 + i, 그림=f"https://i/{i}.jpg") for i in range(3)]
        구글 = [기사(f"구글{i}", ts=지금 - 5000 + i) for i in range(30)]
        r = N._merge_news(피드, 구글)
        assert len(r) == 33, "예전엔 그림 있는 3건 + 그림 없는 5건 = 8건에서 끊겼다"

    def test_최신순으로_자른다(self):
        많이 = [기사(f"글{i}", ts=지금 - 10_000 + i) for i in range(200)]
        r = N._merge_news([], 많이)
        assert len(r) == N.종목뉴스_최대
        assert r[0]["title"] == "글199" and r[-1]["title"] == f"글{200 - N.종목뉴스_최대}"

    def test_같은_기사는_한_번_그림_있는_쪽으로(self):
        피드 = [기사("삼성전자, HBM4 양산 앞당긴다", ts=지금, 그림="https://i/a.jpg", 주소="https://yna.co.kr/a")]
        구글 = [기사("삼성전자 HBM4 양산 앞당긴다", ts=지금, 주소="https://news.google.com/x")]
        assert [a["link"] for a in N._merge_news(피드, 구글)] == ["https://yna.co.kr/a"]
        # 그림 없는 쪽이 먼저 와도 그림 있는 쪽이 남는다
        assert [a["link"] for a in N._merge_news(구글, 피드)] == ["https://yna.co.kr/a"]

    def test_주소가_같으면_한_번(self):
        a = 기사("가", ts=지금 - 1, 주소="https://x/1")
        b = 기사("다른 제목", ts=지금, 주소="https://x/1")
        assert len(N._merge_news([a], [b])) == 1


class Test발행시각_섞여도:
    def test_float_글_비어있음이_섞여도_정렬이_안_죽는다(self):
        섞임 = [
            기사("float", ts=1_766_000_000.0),
            {**기사("ISO 글", ts=None), "published_ts": "2026-12-19T01:00:00+00:00"},
            {**기사("화면 글만", ts=None), "published": "2026/12/20 09:30"},
            기사("없음", ts=None),
        ]
        r = N._sort_and_clean_news(섞임, "latest")
        assert [a["title"] for a in r] == ["화면 글만", "ISO 글", "float", "없음"]
        assert all(isinstance(a["published_ts"], float) for a in r)
        assert N._sort_and_clean_news(섞임, "popular")      # 인기순도 죽지 않는다


class Test이름으로_찾기:
    @pytest.mark.parametrize("이름, 기대", [
        ("Tesla, Inc.", "Tesla"),
        ("The Coca-Cola Company", "Coca-Cola"),
        ("Palantir Technologies Inc.", "Palantir"),
        ("SoFi Technologies, Inc.", "SoFi"),
        ("Meta Platforms, Inc.", "Meta"),
        ("American Express Company", "American Express"),
        ("Bank of America Corporation", "Bank of America"),
        ("The", None),
        (None, None),
    ])
    def test_영문_이름(self, 이름, 기대):
        assert N._영문검색이름(이름) == 기대

    def test_흔한_낱말로_맞춰_보지_않는다(self):
        말 = N._us_search_terms("KO", "The Coca-Cola Company")
        assert "The" not in 말 and "Coca-Cola" in 말 and "코카콜라" in 말
        # 영문 약자로 부르는 회사 — 'HP'·'BP' 로 맞춰 보면 'HPV 백신'·'BPM' 기사가 걸린다. 기호(세 글자부터)로 찾는다
        assert N._us_search_terms("HPQ", "HP Inc.") == ["HPQ"] and N._us_search_terms("BP", "BP p.l.c.") == []

    def test_구글_제목의_언론사_꼬리를_뗀다(self):
        assert N._제목다듬기("삼성전자 상승 - 연합뉴스", "연합뉴스") == "삼성전자 상승"
        assert N._제목다듬기("삼성전자 상승", "연합뉴스") == "삼성전자 상승"
        assert N._제목다듬기("A - B - 연합뉴스", "연합뉴스") == "A - B"


_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>t</title>
<item><title>삼성전자, HBM4 양산 앞당긴다 - 연합뉴스</title>
<link>https://news.google.com/rss/articles/a1</link>
<pubDate>Sat, 19 Dec 2026 01:00:00 GMT</pubDate>
<description>&lt;a href="https://news.google.com/rss/articles/a1"&gt;삼성전자, HBM4 양산 앞당긴다&lt;/a&gt;&amp;nbsp;&amp;nbsp;&lt;font color="#6f6f6f"&gt;연합뉴스&lt;/font&gt;</description>
<source url="https://www.yna.co.kr">연합뉴스</source></item>
<item><title>카카오게임즈 투자 - https://www.ppss.kr</title>
<link>https://news.google.com/rss/articles/a2</link>
<pubDate>Fri, 18 Dec 2026 01:00:00 GMT</pubDate>
<description>다른 요약 글</description>
<source url="https://www.ppss.kr">https://www.ppss.kr</source></item>
<item><title>나쁜 링크 - 어딘가</title><link>javascript:alert(1)</link>
<pubDate>Fri, 18 Dec 2026 02:00:00 GMT</pubDate><source url="https://x">어딘가</source></item>
</channel></rss>"""


class Test구글뉴스:
    def test_받은_것을_화면에_맞게(self, monkeypatch):
        import httpx
        물은것 = []

        class 응답:
            status_code = 200
            content = _RSS.encode("utf-8")

        def 가짜(주소, **k):
            물은것.append(주소)
            return 응답()

        monkeypatch.setattr(httpx, "get", 가짜)
        r = N._구글뉴스("삼성전자 주식 주가")
        assert "hl=ko" in 물은것[0]
        assert [a["title"] for a in r] == ["삼성전자, HBM4 양산 앞당긴다", "카카오게임즈 투자"]
        assert r[0]["source"] == "연합뉴스" and r[0]["summary"] == "", "제목과 같은 요약은 비운다"
        assert r[0]["published"] == "2026/12/19 10:00" and isinstance(r[0]["published_ts"], float)
        assert r[1]["source"] == "ppss.kr" and r[1]["summary"] == "다른 요약 글"
        N._구글뉴스("Tesla stock", 한국어=False)
        assert "hl=en-US" in 물은것[1]


@pytest.fixture
def 빈캐시():
    from app.services import news_images as 뉴스사진
    for 열쇠 in ("stock_news:KR:005930", "stock_news:US:TSLA"):
        cache.delete(열쇠)
    뉴스사진.비우기()
    yield
    for 열쇠 in ("stock_news:KR:005930", "stock_news:US:TSLA"):
        cache.delete(열쇠)
    뉴스사진.비우기()


class Test종목뉴스_길:
    def test_국내는_네이버가_넉넉하면_구글을_안_부른다(self, monkeypatch, 빈캐시):
        피드 = [{**기사(f"삼성전자 피드{i}", ts=지금 + 60 + i, 그림=f"https://i/{i}.jpg"),
                 "published": "12/20 09:00"} for i in range(3)]
        monkeypatch.setattr("app.services.news_service.get_kr_news", lambda *a, **k: 피드)
        monkeypatch.setattr(N, "_네이버종목뉴스", lambda code6, **k: [
            기사(f"네이버{i}", ts=지금 - 600 * i, 그림=f"https://imgnews.pstatic.net/{i}.jpg") for i in range(40)])
        불림 = []
        monkeypatch.setattr(N, "_구글뉴스", lambda *a, **k: 불림.append(a) or [])
        c = TestClient(app)
        최신 = c.get("/api/v1/stocks/KR/005930/news?sort=latest")
        assert 최신.status_code == 200
        assert len(최신.json()) == 43 and 불림 == []
        assert 최신.json()[0]["title"] == "삼성전자 피드2"
        assert all(a["image"] for a in 최신.json()) and all(a["lang"] == "ko" for a in 최신.json())
        assert c.get("/api/v1/stocks/KR/005930/news?sort=popular").status_code == 200

    def test_국내는_네이버가_모자라면_구글로_보탠다_묵은_것은_뺀다(self, monkeypatch, 빈캐시):
        monkeypatch.setattr("app.services.news_service.get_kr_news", lambda *a, **k: [])
        monkeypatch.setattr(N, "_네이버종목뉴스", lambda code6, **k: [
            기사("네이버 최근", ts=지금 - 60, 그림="https://imgnews.pstatic.net/a.jpg"),
            기사("네이버 묵은 것", ts=지금 - 40 * 86400, 그림="https://imgnews.pstatic.net/b.jpg")])
        monkeypatch.setattr(N, "_구글뉴스", lambda *a, **k: [
            기사("구글 최근", ts=지금 - 120, 주소="https://news.google.com/rss/articles/CBMiAAAAAAAAAA"),
            기사("구글 몇 해 전", ts=지금 - 900 * 86400)])
        r = TestClient(app).get("/api/v1/stocks/KR/005930/news").json()
        assert [a["title"] for a in r] == ["네이버 최근", "구글 최근"]

    def test_미국은_한국_기사와_해외_기사를_둘_다(self, monkeypatch, 빈캐시):
        class 빈종목:
            news = []

            def __init__(self, *a, **k):
                pass
        monkeypatch.setattr("yfinance.Ticker", 빈종목)
        monkeypatch.setattr("app.services.news_service.get_us_news", lambda *a, **k: [])
        물은것 = []

        def 가짜구글(검색어, 한국어=True, **k):
            물은것.append((검색어, 한국어))
            if 한국어:
                return [기사(f"테슬라 기사{i}", ts=지금 - 60 * i) for i in range(12)]
            return [기사(f"Tesla story {i}", ts=지금 - 70 * i) for i in range(70)]
        monkeypatch.setattr(N, "_구글뉴스", 가짜구글)
        r = TestClient(app).get("/api/v1/stocks/US/TSLA/news")
        assert r.status_code == 200
        assert sorted(물은것) == [("Tesla stock", False), ("테슬라 주가", True)]
        말 = [a["lang"] for a in r.json()]
        # 한국 기사 12건은 다 싣고, 남는 자리를 해외 기사가 쓴다(최대 80)
        assert 말.count("ko") == 12 and 말.count("en") == N.종목뉴스_최대 - 12


class Test묵은기사_빼기:
    """사용자: "뉴스 너무 옛날꺼는 나오지 않도록 해줘" — 구글 검색은 관련도 순이라 몇 해 묵은 기사가 섞였다
    (실측 12/20: 에코프로비엠 97건 중 30일 안은 3건, 2020년 기사까지)"""

    def test_30일보다_묵은_것과_시각_모르는_것은_뺀다(self):
        목록 = [기사("어제", ts=지금 - 86400), 기사("29일 전", ts=지금 - 29 * 86400),
                기사("31일 전", ts=지금 - 31 * 86400), 기사("모름", ts=None),
                {**기사("화면 글만", ts=None), "published": "2020/01/02 09:00"}]
        assert [a["title"] for a in N._merge_news(목록, [])] == ["어제", "29일 전"]

    def test_구글에는_최근_30일만_묻고_0건이면_기간_없이_한_번_더(self, monkeypatch):
        import httpx
        물은것 = []

        class 응답:
            def __init__(self, 글):
                self.status_code, self.content = 200, 글.encode("utf-8")

        빈것 = '<?xml version="1.0"?><rss version="2.0"><channel><title>t</title></channel></rss>'

        def 가짜(주소, **k):
            물은것.append(주소)
            return 응답(빈것 if len(물은것) == 1 else _RSS)
        monkeypatch.setattr(httpx, "get", 가짜)
        r = N._구글뉴스("에코프로비엠 주식 주가")
        assert "when%3A30d" in 물은것[0] and "when" not in 물은것[1]
        assert len(r) == 2


class Test네이버종목뉴스:
    def test_네이버_답을_화면_꼴로(self, monkeypatch):
        import httpx
        물은것 = []

        class 응답:
            status_code = 200

            @staticmethod
            def json():
                return [{"total": 1, "items": [{
                    "officeName": "경향신문", "datetime": "202612202231", "title": "삼성 &quot;HBM&quot;",
                    "titleFull": "삼성전자 &quot;HBM4&quot; 앞당긴다", "body": "<b>요약</b> &amp; 글",
                    "imageOriginLink": "https://imgnews.pstatic.net/image/origin/032/2026/12/20/1.jpg?type=nf220_150",
                    "mobileNewsUrl": "https://n.news.naver.com/mnews/article/032/0003490171"}]},
                    {"total": 1, "items": [{"title": "나쁜 주소", "datetime": "202612202230",
                                            "mobileNewsUrl": "javascript:alert(1)"}]},
                    {"total": 1, "items": [{"title": "시각 없음", "mobileNewsUrl": "https://n.news.naver.com/x"}]}]

        def 가짜(주소, **k):
            물은것.append((주소, k.get("params")))
            return 응답()
        monkeypatch.setattr(httpx, "get", 가짜)
        r = N._네이버종목뉴스("005930")
        assert 물은것 == [("https://m.stock.naver.com/api/news/stock/005930", {"pageSize": 50, "page": 1})]
        assert r == [{
            "title": '삼성전자 "HBM4" 앞당긴다', "link": "https://n.news.naver.com/mnews/article/032/0003490171",
            "source": "경향신문", "published": "2026/12/20 22:31", "published_ts": r[0]["published_ts"],
            "summary": "요약 & 글",
            "image": "https://imgnews.pstatic.net/image/origin/032/2026/12/20/1.jpg?type=nf220_150"}]
        from datetime import datetime, timedelta, timezone
        assert r[0]["published_ts"] == datetime(2026, 12, 20, 22, 31, tzinfo=timezone(timedelta(hours=9))).timestamp()

    def test_코드꼴이_아니면_안_묻는다(self, monkeypatch):
        import httpx
        monkeypatch.setattr(httpx, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("물으면 안 된다")))
        assert N._네이버종목뉴스("../x") == [] and N._네이버종목뉴스("") == []


class Test말별로:
    def test_한국_해외_반씩_모자라면_남는_자리를_다른_쪽이(self):
        한 = [{**기사(f"한{i}", ts=지금 - i), "lang": "ko"} for i in range(100)]
        해 = [{**기사(f"en{i}", ts=지금 - i - 0.5), "lang": "en"} for i in range(100)]
        r = N._말별로자르기(sorted(한 + 해, key=lambda a: -a["published_ts"]), 80)
        assert sum(a["lang"] == "ko" for a in r) == 40 and len(r) == 80
        r = N._말별로자르기(한[:5] + 해, 80)
        assert sum(a["lang"] == "ko" for a in r) == 5 and len(r) == 80
        assert [a["published_ts"] for a in r] == sorted((a["published_ts"] for a in r), reverse=True)

    def test_제목에_한글이_있으면_한국_기사(self):
        r = N._말붙이기([기사("엔비디아 급등", ts=1), 기사("Nvidia jumps", ts=1), {**기사("x", ts=1), "lang": "ko"}])
        assert [a["lang"] for a in r] == ["ko", "en", "ko"]
