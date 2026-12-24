"""
뉴스 사진 — 사용자: "뉴스 사진 모두 나오도록 해줘".

종목 뉴스의 구글 기사에는 사진이 없다. 서버가 구글이 돌려보내는 주소를 언론사 주소로 풀고, 기사면의 og:image 를
읽어 준다(services/news_images). 서버가 바깥 주소를 대신 받는 일이라 막는 것들(SSRF)을 같이 본다.
"""
import asyncio
import json
from urllib.parse import unquote

import httpx
import pytest
from fastapi.testclient import TestClient

from app.services import news_images as S

구글링크 = "https://news.google.com/rss/articles/CBMiWkFVX3lxTE5hYmNkZWZnaGlqa2xtbm9w?oc=5"
언론사 = "https://www.example-news.co.kr/article/123"


@pytest.fixture(autouse=True)
def 새로():
    S.비우기()
    yield
    S.비우기()
    S._운반 = None


def _공인으로(monkeypatch, 막을=("10.0.0.5", "internal.example")):
    """이름 풀기를 흉내 — 막을 것만 사설로 본다(시험 망에는 DNS 가 없다)"""
    async def 가짜(주소):
        from urllib.parse import urlparse
        p = urlparse(주소)
        if p.scheme not in ("http", "https") or p.port not in (None, 80, 443) or p.username:
            return False
        return p.hostname not in 막을
    monkeypatch.setattr(S, "_공인주소인가", 가짜)


def _구글답(주소=언론사):
    안 = json.dumps(["garturlres", 주소, 1])
    return ")]}'\n\n" + json.dumps([["wrb.fr", "Fbv4je", 안, None, None, None, "generic"], ["di", 10], ["af.httprm", 9, "x", 1]])


def _기사면(사진='<meta property="og:image" content="https://img.example-news.co.kr/p/1.jpg">'):
    return f"<html><head><title>t</title>{사진}</head><body>{'본문' * 10}</body></html>"


class Test주소검사:
    @pytest.mark.parametrize("ip, 기대", [
        ("8.8.8.8", True), ("2606:4700::1111", True),
        ("10.0.0.1", False), ("192.168.1.1", False), ("172.16.0.1", False), ("127.0.0.1", False),
        ("169.254.169.254", False), ("100.64.0.1", False), ("0.0.0.0", False), ("224.0.0.1", False),
        ("::1", False), ("fe80::1", False), ("fc00::1", False), ("::ffff:127.0.0.1", False),
        ("::ffff:10.0.0.1", False), ("240.0.0.1", False), ("아님", False),
    ])
    def test_공인_ip(self, ip, 기대):
        assert S._공인ip(ip) is 기대

    @pytest.mark.parametrize("주소, 기대", [
        ("https://8.8.8.8/a", True), ("http://8.8.8.8:80/a", True),
        ("https://127.0.0.1/a", False), ("http://169.254.169.254/latest/meta-data", False),
        ("https://8.8.8.8:8443/a", False), ("https://user:pw@8.8.8.8/a", False),
        ("ftp://8.8.8.8/a", False), ("file:///etc/passwd", False), ("https://[::1]/a", False),
        ("https://8.8.8.8:99999/a", False),
    ])
    def test_주소_꼴(self, 주소, 기대):
        assert asyncio.run(S._공인주소인가(주소)) is 기대

    def test_구글_기사_주소만_구글로_푼다(self):
        assert S.구글기사인가(구글링크)
        assert S.구글기사인가("https://news.google.com/articles/CBMiWkFVX3lxTE5hYmNk")
        assert not S.구글기사인가("http://news.google.com/rss/articles/CBMiWkFVX3lxTE5hYmNk")
        assert not S.구글기사인가("https://news.google.com.evil.example/rss/articles/CBMiWkFVX3lxTE5hYmNk")
        assert not S.구글기사인가("https://news.google.com/rss/search?q=x")


class Test대표사진:
    @pytest.mark.parametrize("머리, 기대", [
        ('<meta property="og:image" content="https://a.kr/1.jpg">', "https://a.kr/1.jpg"),
        ("<meta content='https://a.kr/2.jpg' property='og:image' />", "https://a.kr/2.jpg"),
        ('<META PROPERTY="og:image" CONTENT="http://a.kr/3.jpg">', "https://a.kr/3.jpg"),
        ('<meta property="og:image" content="/img/4.jpg">', "https://www.example-news.co.kr/img/4.jpg"),
        ('<meta property="og:image" content="//cdn.a.kr/5.jpg">', "https://cdn.a.kr/5.jpg"),
        ('<meta property="og:image" content="https://a.kr/6.jpg?w=1&#x3D;2&amp;h=3">', "https://a.kr/6.jpg?w=1=2&h=3"),
        ('<meta name="twitter:image" content="https://a.kr/7.jpg">', "https://a.kr/7.jpg"),
        ('<meta name="twitter:image" content="https://a.kr/t.jpg"><meta property="og:image" content="https://a.kr/o.jpg">',
         "https://a.kr/o.jpg"),
        ('<meta property="og:image" content="javascript:alert(1)">', None),
        ('<meta property="og:image" content="data:image/png;base64,AAAA">', None),
        ('<meta property="og:title" content="https://a.kr/x.jpg">', None),
        ('<meta data-content="https://a.kr/x.jpg" property="og:image">', None),
        ("", None),
    ])
    def test_꼴이_제각각이어도(self, 머리, 기대):
        assert S.대표사진(f"<html><head>{머리}</head></html>", 언론사) == 기대


class Test찾기:
    def _운반(self, 기사면=None, 구글=None, 기록=None):
        def 처리(req: httpx.Request):
            if 기록 is not None:
                기록.append((req.method, str(req.url)))
            if req.url.host == "news.google.com" and req.url.path.startswith("/rss/articles/"):
                return httpx.Response(200, text='<div data-n-a-sg="AU_yqLsig" data-n-a-ts="1766200000"></div>')
            if req.url.host == "news.google.com" and req.url.path.endswith("/batchexecute"):
                return 구글(req) if 구글 else httpx.Response(200, text=_구글답())
            if 기사면:
                return 기사면(req)
            return httpx.Response(200, text=_기사면(), headers={"content-type": "text/html; charset=utf-8"})
        return httpx.MockTransport(처리)

    def test_구글_주소를_풀고_기사면의_og_image(self, monkeypatch):
        _공인으로(monkeypatch)
        기록, 몸 = [], []

        def 구글(req):
            몸.append(req.content.decode())
            return httpx.Response(200, text=_구글답())
        S._운반 = self._운반(구글=구글, 기록=기록)
        assert asyncio.run(S.사진찾기(구글링크)) == "https://img.example-news.co.kr/p/1.jpg"
        assert [m for m, _ in 기록] == ["GET", "POST", "GET"]
        assert 기록[0][1] == "https://news.google.com/rss/articles/CBMiWkFVX3lxTE5hYmNkZWZnaGlqa2xtbm9w"
        assert 기록[2][1] == 언론사
        assert 몸[0].startswith("f.req=")
        물음 = json.loads(json.loads(unquote(몸[0][len("f.req="):]))[0][0][1])
        assert 물음[0] == "garturlreq" and 물음[-3:] == ["CBMiWkFVX3lxTE5hYmNkZWZnaGlqa2xtbm9w", 1766200000, "AU_yqLsig"]
        # 두 번째는 기억에서 — 바깥에 안 나간다
        기록.clear()
        assert asyncio.run(S.사진찾기(구글링크)) == "https://img.example-news.co.kr/p/1.jpg"
        assert 기록 == []

    def test_못_찾은_것도_기억한다(self, monkeypatch):
        _공인으로(monkeypatch)
        기록 = []
        S._운반 = self._운반(기사면=lambda r: httpx.Response(200, text="<html><head></head></html>"), 기록=기록)
        assert asyncio.run(S.사진찾기(언론사)) is None
        assert S.기억(언론사) == ""
        n = len(기록)
        assert asyncio.run(S.사진찾기(언론사)) is None and len(기록) == n

    def test_사설_주소로_넘겨주면_따라가지_않는다(self, monkeypatch):
        _공인으로(monkeypatch)
        기록 = []

        def 기사면(req):
            if req.url.host == "www.example-news.co.kr":
                return httpx.Response(302, headers={"location": "http://10.0.0.5/admin"})
            raise AssertionError("사설 주소에 붙으면 안 된다")
        S._운반 = self._운반(기사면=기사면, 기록=기록)
        assert asyncio.run(S.사진찾기(언론사)) is None
        assert all("10.0.0.5" not in u for _, u in 기록)

    def test_넘겨주기는_3번까지(self, monkeypatch):
        _공인으로(monkeypatch)
        기록 = []
        S._운반 = self._운반(기사면=lambda r: httpx.Response(301, headers={"location": f"{언론사}?n={len(기록)}"}), 기록=기록)
        assert asyncio.run(S.사진찾기(언론사)) is None
        assert len(기록) == S.넘겨주기_최대 + 1

    def test_html_이_아니면_안_읽는다(self, monkeypatch):
        _공인으로(monkeypatch)
        S._운반 = self._운반(기사면=lambda r: httpx.Response(200, content=b"\x89PNG", headers={"content-type": "image/png"}))
        assert asyncio.run(S.사진찾기(언론사)) is None

    def test_머리_뒤는_안_받는다(self, monkeypatch):
        _공인으로(monkeypatch)
        큰몸 = ("<html><head>" + "x" * (S.최대바이트 + 1000)
               + '<meta property="og:image" content="https://a.kr/late.jpg"></head></html>')
        S._운반 = self._운반(기사면=lambda r: httpx.Response(200, text=큰몸))
        assert asyncio.run(S.사진찾기(언론사)) is None

    def test_구글이_이상한_답을_주면_못_찾은_것으로(self, monkeypatch):
        _공인으로(monkeypatch)
        S._운반 = self._운반(구글=lambda r: httpx.Response(200, text=")]}'\n\n[[\"er\"]]"))
        assert asyncio.run(S.사진찾기(구글링크)) is None


class Test등록:
    def test_등록한_주소만(self):
        S.등록([언론사, "javascript:alert(1)", None, "x" * 3000])
        assert S.등록됐나(언론사)
        assert not S.등록됐나("javascript:alert(1)") and not S.등록됐나("https://other.example/a")

    def test_뉴스_응답이_그림_없는_기사를_등록하고_찾아_둔_사진을_싣는다(self):
        from app.api.routes.stocks import news as N
        S._기억하기("https://a.example/찾은것", "https://img.example/1.jpg")
        S._기억하기("https://a.example/못찾은것", None)
        r = N._사진채우기([
            {"title": "1", "link": "https://a.example/찾은것", "image": None},
            {"title": "2", "link": "https://a.example/아직", "image": None},
            {"title": "3", "link": "https://a.example/그림있음", "image": "https://img.example/x.jpg"},
            {"title": "4", "link": "https://a.example/못찾은것", "image": None},
        ])
        assert r[0]["image"] == "https://img.example/1.jpg"
        assert S.등록됐나("https://a.example/아직") and S.등록됐나("https://a.example/못찾은것")
        assert not S.등록됐나("https://a.example/그림있음")


class Test라우트:
    def test_모르는_주소는_404(self):
        from app.main import app
        r = TestClient(app).get("/api/v1/stocks/news-image", params={"u": "https://internal.example/admin"})
        assert r.status_code == 404

    def test_등록한_주소는_사진을_찾아_준다(self, monkeypatch):
        from app.main import app
        S.등록([언론사])
        불림 = []

        async def 가짜(링크):
            불림.append(링크)
            S._기억하기(링크, "https://img.example/1.jpg")
            return "https://img.example/1.jpg"
        monkeypatch.setattr(S, "사진찾기", 가짜)
        c = TestClient(app)
        r = c.get("/api/v1/stocks/news-image", params={"u": 언론사})
        assert r.status_code == 200 and r.json() == {"image": "https://img.example/1.jpg"}
        assert "max-age=86400" in r.headers["cache-control"]
        # 두 번째는 기억에서
        assert c.get("/api/v1/stocks/news-image", params={"u": 언론사}).json() == {"image": "https://img.example/1.jpg"}
        assert 불림 == [언론사]

    def test_바깥_예산을_다_쓰면_429(self, monkeypatch):
        from app.core import external_budget as 외부예산
        from app.main import app
        monkeypatch.setattr(외부예산, "쓰기", lambda request, 이름: False)
        S.등록([언론사])
        r = TestClient(app).get("/api/v1/stocks/news-image", params={"u": 언론사})
        assert r.status_code == 429
