"""소셜 로그인 버튼은 **끝까지 로그인할 수 있을 때만** 켠다.

버튼만 있고 설정이 덜 됐으면 누른 사람은 오류 화면으로 간다:
  · client_id 없음 → 404
  · 비밀키 없음 → 공급자 화면까지 갔다가 돌아와서 토큰 교환 실패
  · 돌아올 주소가 localhost → 배포 서버에서 누르면 자기 컴퓨터로 튕김
"""
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.core import oauth
from app.core.config import settings
from app.core.security import hash_password
from app.db.database import Base, SessionLocal, engine
from app.main import app
from app.models.user import User


@pytest.fixture
def client():
    return TestClient(app, base_url="https://api.example.com")


@pytest.fixture
def 설정(monkeypatch):
    def 바꾸기(공급자, id="", secret="", 돌아올곳="https://api.example.com"):
        monkeypatch.setitem(oauth.PROVIDERS[공급자], "client_id", id)
        monkeypatch.setitem(oauth.PROVIDERS[공급자], "client_secret", secret)
        monkeypatch.setattr(settings, "OAUTH_REDIRECT_BASE", 돌아올곳)
    for p in oauth.PROVIDERS:
        monkeypatch.setitem(oauth.PROVIDERS[p], "client_id", "")
        monkeypatch.setitem(oauth.PROVIDERS[p], "client_secret", "")
    return 바꾸기


def _켜진것(client):
    r = client.get("/api/v1/auth/oauth/providers")
    assert r.status_code == 200
    return r.json()["providers"]


def test_아무것도_설정_안하면_하나도_안_켜진다(client, 설정):
    assert _켜진것(client) == []


def test_열쇠와_비밀키가_다_있으면_켜진다(client, 설정):
    설정("google", id="g", secret="s")
    assert _켜진것(client) == ["google"]


def test_비밀키가_없으면_안_켜진다__카카오만_예외(client, 설정):
    설정("naver", id="n")
    설정("kakao", id="k")
    assert _켜진것(client) == ["kakao"]


def test_돌아올_주소가_localhost면_배포서버에서는_안_켜진다(client, 설정):
    설정("google", id="g", secret="s", 돌아올곳="http://localhost:8000")
    assert _켜진것(client) == []


def test_내_컴퓨터에서_돌릴때는_localhost여도_켜진다(설정):
    설정("google", id="g", secret="s", 돌아올곳="http://localhost:8000")
    로컬 = TestClient(app, base_url="http://localhost:8000")
    assert _켜진것(로컬) == ["google"]


def test_안_켜진_공급자로_로그인을_시작하면_404(client, 설정):
    설정("naver", id="n")      # 비밀키 없음
    r = client.get("/api/v1/auth/oauth/naver/login", follow_redirects=False)
    assert r.status_code == 404


def test_켜진_공급자는_공급자_화면으로_보낸다(client, 설정):
    설정("google", id="g", secret="s")
    r = client.get("/api/v1/auth/oauth/google/login", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert r.headers["location"].startswith("https://accounts.google.com/")
    assert "redirect_uri=https%3A%2F%2Fapi.example.com%2Fapi%2Fv1%2Fauth%2Foauth%2Fgoogle%2Fcallback" in r.headers["location"]


# ── 처음 오는 사람 — 만 14세 이상·약관 동의를 확인한 뒤에만 계정이 생긴다 ──
class _구글답:
    """구글 흉내 — 토큰과 회원 정보"""
    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    class _답:
        def __init__(self, j):
            self._j = j

        def raise_for_status(self):
            pass

        def json(self):
            return self._j

    def post(self, *a, **k):
        return self._답({"access_token": "t"})

    def get(self, *a, **k):
        return self._답({"id": "social-agree-1", "name": "social agree"})


@pytest.fixture
def 구글(client, 설정, monkeypatch):
    from app.api.routes import auth as A
    Base.metadata.create_all(bind=engine)
    설정("google", id="g", secret="s")
    monkeypatch.setattr(A.httpx, "Client", _구글답)
    A.limiter._storage.reset()

    def 치우기():
        with SessionLocal() as s:
            s.query(User).filter(User.oauth_id == "social-agree-1").delete()
            s.commit()
    치우기()
    yield client
    치우기()


def _다녀오기(c, 길="") -> str:
    """시작 → 구글 화면 → 콜백. 마지막에 보내는 화면 주소를 준다"""
    r = c.get(f"/api/v1/auth/oauth/google/login{길}", follow_redirects=False)
    state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
    r = c.get(f"/api/v1/auth/oauth/google/callback?code=c&state={state}", follow_redirects=False)
    return r.headers["location"]


def _계정수() -> int:
    with SessionLocal() as s:
        return s.query(User).filter(User.oauth_id == "social-agree-1").count()


def test_로그인_화면에서_처음_누르면_가입_화면으로_보내_먼저_확인받는다(구글):
    갈곳 = _다녀오기(구글)
    assert 갈곳.endswith("/register?oauth_error=need_agree") and _계정수() == 0


def test_확인하고_누르면_계정이_생기고_로그인된다(구글):
    assert "/oauth/callback?code=" in _다녀오기(구글, "?agree=1") and _계정수() == 1
    # 이미 가입한 사람은 로그인 화면에서 바로 눌러도 된다
    assert "/oauth/callback?code=" in _다녀오기(구글) and _계정수() == 1


def test_이미_있는_소셜_계정은_다시_묻지_않는다(구글):
    with SessionLocal() as s:
        s.add(User(username="social_agree_old", hashed_password=hash_password("x"), oauth_provider="google",
                   oauth_id="social-agree-1"))
        s.commit()
    assert "/oauth/callback?code=" in _다녀오기(구글)


def test_다른_호스트로_옮겨_시작해도_확인한_것을_잃지_않는다(설정):
    설정("google", id="g", secret="s")
    앞 = TestClient(app, base_url="https://front.example.com")
    r = 앞.get("/api/v1/auth/oauth/google/login?agree=1", follow_redirects=False)
    assert r.headers["location"] == "https://api.example.com/api/v1/auth/oauth/google/login?hop=1&agree=1"
