"""
피드에 공유된 포트폴리오를 관심종목·내 포트폴리오에 한 번에 담는다 — 사용자: "피드 공유 포트폴리오 관심종목이나 내
포트폴리오에 추가".

  · 관심종목: 고른 폴더(없으면 '기본 관심목록')에. 이미 있는 종목은 건너뛰고 알려 준다
  · 포트폴리오: 새 포트폴리오를 만들어(기본) 또는 고른 포트폴리오에, 공유한 그대로(수량·평단). 이미 있는 종목은 건너뛴다
  · 남의 폴더·포트폴리오에는 못 담는다. 중간에 실패하면 빈 포트폴리오가 남지 않는다
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from helpers import 가입동의

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _가입(client) -> dict:
    # 가입·로그인은 주소마다 분당 몇 번으로 막혀 있다 — 시험마다 새 사용자를 만들므로 비우고 간다
    from app.api.routes import auth as A
    A.limiter._storage.reset()
    이름 = f"feedpf_{uuid.uuid4().hex[:10]}"
    client.post("/api/v1/auth/register",
                json={"username": 이름, "password": "Passw0rd!23", "email": f"{이름}@example.com", **가입동의})
    r = client.post("/api/v1/auth/login", json={"username": 이름, "password": "Passw0rd!23"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def 나(client):
    return _가입(client)


@pytest.fixture()
def 남(client):
    return _가입(client)


def _종목(*심볼):
    return [{"symbol": s, "market": "KR" if s.isdigit() else "US", "name": s} for s in 심볼]


# ── 관심종목 ──────────────────────────────────────────────────

class Test관심종목:
    def test_기본_폴더에_한꺼번에_담고_있는_것은_건너뛴다(self, client, 나):
        r = client.post("/api/v1/watchlist/items/bulk", headers=나, json={"items": _종목("005930", "AAPL", "MSFT")})
        assert r.status_code == 200, r.text
        d = r.json()
        assert [x["symbol"] for x in d["added"]] == ["005930", "AAPL", "MSFT"] and d["skipped"] == []
        assert {x["folder_name"] for x in d["added"]} == {"기본 관심목록"}

        r = client.post("/api/v1/watchlist/items/bulk", headers=나,
                        json={"items": _종목("AAPL", "NVDA", "NVDA")})        # 이미 있는 것 · 요청 안에서 겹친 것
        d = r.json()
        assert [x["symbol"] for x in d["added"]] == ["NVDA"] and d["skipped"] == ["AAPL", "NVDA"]
        목록 = client.get("/api/v1/watchlist/items", headers=나).json()
        assert sorted(x["symbol"] for x in 목록) == ["005930", "AAPL", "MSFT", "NVDA"]

    def test_고른_폴더에_담는다_같은_종목도_다른_폴더면_담긴다(self, client, 나):
        폴더 = client.post("/api/v1/watchlist/folders", headers=나, json={"name": "피드에서"}).json()
        client.post("/api/v1/watchlist/items/bulk", headers=나, json={"items": _종목("AAPL")})
        d = client.post("/api/v1/watchlist/items/bulk", headers=나,
                        json={"folder_id": 폴더["id"], "items": _종목("AAPL", "TSLA")}).json()
        assert d["folder_id"] == 폴더["id"] and [x["symbol"] for x in d["added"]] == ["AAPL", "TSLA"]
        assert {x["folder_name"] for x in d["added"]} == {"피드에서"}

    def test_남의_폴더에는_못_담는다(self, client, 나, 남):
        남폴더 = client.post("/api/v1/watchlist/folders", headers=남, json={"name": "남의 것"}).json()
        r = client.post("/api/v1/watchlist/items/bulk", headers=나, json={"folder_id": 남폴더["id"], "items": _종목("AAPL")})
        assert r.status_code == 404
        assert client.get("/api/v1/watchlist/items", headers=나).json() == []

    def test_로그인해야_하고_모양이_틀리면_거른다(self, client, 나):
        assert client.post("/api/v1/watchlist/items/bulk", json={"items": _종목("AAPL")}).status_code == 401
        assert client.post("/api/v1/watchlist/items/bulk", headers=나, json={"items": []}).status_code == 422
        assert client.post("/api/v1/watchlist/items/bulk", headers=나,
                           json={"items": _종목(*[f"A{i}" for i in range(51)])}).status_code == 422
        assert client.post("/api/v1/watchlist/items/bulk", headers=나,
                           json={"items": [{"symbol": "A B", "market": "US"}]}).status_code == 422
        assert client.post("/api/v1/watchlist/items/bulk", headers=나,
                           json={"items": [{"symbol": "AAPL", "market": "JP"}]}).status_code == 422


# ── 포트폴리오 ────────────────────────────────────────────────

def _보유(symbol, shares, avg, **덧):
    return {"symbol": symbol, "market": "KR" if symbol.isdigit() else "US", "name": symbol,
            "shares": shares, "avg_price": avg, **덧}


class Test포트폴리오:
    def test_새_포트폴리오를_만들어_공유한_그대로_담는다(self, client, 나):
        r = client.post("/api/v1/portfolio/items/bulk", headers=나, json={
            "new_portfolio_name": "홍길동님 포트폴리오",
            "items": [_보유("005930", 10, 70000), _보유("AAPL", 2.5, 180.0, input_exchange_rate=1380.0)],
        })
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["portfolio"]["name"] == "홍길동님 포트폴리오" and d["portfolio"]["count"] == 2 and d["skipped"] == []
        줄 = {x["symbol"]: x for x in d["added"]}
        assert 줄["005930"]["shares"] == 10 and 줄["005930"]["avgPrice"] == 70000 and 줄["005930"]["currency"] == "KRW"
        assert 줄["AAPL"]["currency"] == "USD" and 줄["AAPL"]["inputExchangeRate"] == 1380.0
        목록 = client.get("/api/v1/portfolio/portfolios", headers=나).json()
        assert {p["name"]: p["count"] for p in 목록}["홍길동님 포트폴리오"] == 2

    def test_고른_포트폴리오에_담고_있는_종목은_건너뛴다(self, client, 나):
        pf = client.post("/api/v1/portfolio/portfolios", headers=나, json={"name": "내 것"}).json()
        client.post("/api/v1/portfolio/items", headers=나, json={**_보유("AAPL", 1, 150.0), "portfolio_id": pf["id"]})
        d = client.post("/api/v1/portfolio/items/bulk", headers=나, json={
            "portfolio_id": pf["id"], "items": [_보유("AAPL", 5, 180.0), _보유("MSFT", 3, 400.0), _보유("MSFT", 1, 1.0)],
        }).json()
        assert [x["symbol"] for x in d["added"]] == ["MSFT"] and d["skipped"] == ["AAPL", "MSFT"]
        aapl = [x for x in client.get("/api/v1/portfolio/items", headers=나, params={"portfolio_id": pf["id"]}).json()
                if x["symbol"] == "AAPL"]
        assert len(aapl) == 1 and aapl[0]["shares"] == 1, "있던 종목을 덮거나 두 줄로 만들었다"

    def test_둘_다_주면_거르고_남의_포트폴리오에는_못_담는다(self, client, 나, 남):
        남pf = client.post("/api/v1/portfolio/portfolios", headers=남, json={"name": "남의 것"}).json()
        assert client.post("/api/v1/portfolio/items/bulk", headers=나, json={
            "portfolio_id": 남pf["id"], "new_portfolio_name": "x", "items": [_보유("AAPL", 1, 1.0)]}).status_code == 400
        assert client.post("/api/v1/portfolio/items/bulk", headers=나, json={
            "portfolio_id": 남pf["id"], "items": [_보유("AAPL", 1, 1.0)]}).status_code == 404
        assert client.get("/api/v1/portfolio/items", headers=남, params={"portfolio_id": 남pf["id"]}).json() == []

    def test_모양이_틀리면_거른다(self, client, 나):
        assert client.post("/api/v1/portfolio/items/bulk", json={"items": [_보유("AAPL", 1, 1.0)]}).status_code == 401
        for 나쁜 in (_보유("AAPL", 0, 1.0), _보유("AAPL", 1, -1.0), _보유("AAPL", 1, 1.0, currency="JPY"),
                     _보유("AAPL", 1, 1.0, asset_class="코인")):
            assert client.post("/api/v1/portfolio/items/bulk", headers=나, json={"items": [나쁜]}).status_code == 422, 나쁜

    def test_중간에_실패하면_빈_포트폴리오가_남지_않는다(self, client, 나, monkeypatch):
        from app.api.routes import portfolio as P
        원래 = P.PortfolioItem

        def 터지는(**k):
            if k.get("symbol") == "MSFT":
                raise RuntimeError("일부러")
            return 원래(**k)
        monkeypatch.setattr(P, "PortfolioItem", 터지는)
        monkeypatch.setattr(P.PortfolioItem, "symbol", 원래.symbol, raising=False)
        monkeypatch.setattr(P.PortfolioItem, "portfolio_id", 원래.portfolio_id, raising=False)
        r = client.post("/api/v1/portfolio/items/bulk", headers=나, json={
            "new_portfolio_name": "반쪽", "items": [_보유("AAPL", 1, 1.0), _보유("MSFT", 1, 1.0)]})
        assert r.status_code == 500
        monkeypatch.setattr(P, "PortfolioItem", 원래)
        assert "반쪽" not in [p["name"] for p in client.get("/api/v1/portfolio/portfolios", headers=나).json()]
