"""계정 — 관리자 정하기·내리기, 비밀번호 바꾸기, 다른 기기 로그아웃."""
import pytest
from fastapi.testclient import TestClient
from helpers import 가입동의

from app.core import oauth
from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.database import Base, SessionLocal, engine
from app.main import app
from app.models.admin_log import AdminLog
from app.models.user import User

옛비번, 새비번 = "Passw0rd!", "N3w-passw0rd"
길 = "/api/v1"


def _치우기():
    with SessionLocal() as s:
        for u in s.query(User).filter(User.username.ilike("acsec%")).all():
            s.query(AdminLog).filter(AdminLog.actor_id == u.id).delete()
            s.delete(u)
        s.commit()


@pytest.fixture(autouse=True)
def 사람들(monkeypatch):
    Base.metadata.create_all(bind=engine)
    _치우기()
    monkeypatch.setattr(settings, "ADMIN_USERNAME", "acsec_boss, acsec_Chief")
    yield
    _치우기()


@pytest.fixture
def c():
    return TestClient(app)


def _만들기(이름: str, **칸) -> int:
    with SessionLocal() as s:
        u = User(username=이름, hashed_password=hash_password(옛비번), **칸)
        s.add(u)
        s.commit()
        return u.id


def _토큰(uid: int, **더) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': str(uid), **더})}"}


def _로그인(c, 이름: str, 비번: str = 옛비번):
    return c.post(f"{길}/auth/login", json={"username": 이름, "password": 비번})


def _가입(c, 이름: str, **칸):
    return c.post(f"{길}/auth/register", json={"username": 이름, "password": 옛비번, **가입동의, **칸})


def _있나(이름: str) -> bool:
    with SessionLocal() as s:
        return s.query(User.id).filter(User.username == 이름).first() is not None


class Test관리자_정하기:
    @pytest.mark.parametrize("이름", ["acsec_boss", "ACSEC_BOSS", "acsec_chief"])
    def test_정해_둔_아이디로는_가입할_수_없다(self, c, 이름):
        """서버 주인이 아직 가입하지 않은 이름을 남이 먼저 차지하면 그 사람이 관리자가 된다"""
        r = _가입(c, 이름)
        assert r.status_code == 409 and r.json()["detail"] == "이미 사용 중인 아이디입니다"
        assert not _있나(이름)

    def test_먼저_가입하고_나중에_정하면_다시_로그인할_때_켜진다(self, c, monkeypatch):
        assert _가입(c, "acsec_me").json()["is_admin"] is False
        monkeypatch.setattr(settings, "ADMIN_USERNAME", "acsec_me")
        r = _로그인(c, "acsec_me")
        assert r.json()["is_admin"] is True
        머리 = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert c.get(f"{길}/admin/users", headers=머리).status_code == 200

    def test_소셜_계정은_아이디가_같아도_켜지지_않는다(self):
        from app.api.routes.auth import _make_token_response
        uid = _만들기("acsec_boss", oauth_provider="kakao", oauth_id="acsec-1")
        with SessionLocal() as s:
            assert _make_token_response(s.get(User, uid), s).is_admin is False

    def test_소셜_아이디를_지을_때도_피한다(self, monkeypatch):
        monkeypatch.setattr(settings, "ADMIN_USERNAME", "acsecboss_kakao")
        with SessionLocal() as s:
            assert oauth.make_username(s, "kakao", "acsec boss") == "acsecboss_kakao1"

    def test_대소문자만_다른_아이디도_이미_있는_것으로(self, c):
        assert _가입(c, "acsec_Case").status_code == 201
        assert _가입(c, "ACSEC_case").status_code == 409


class Test관리자_내리기:
    def _내리기(self, c, 나: int, 대상: int):
        return c.delete(f"{길}/admin/users/{대상}/admin", headers=_토큰(나))

    def test_서버_설정에_적힌_관리자가_남은_권한을_내린다(self, c):
        나, 옛사람 = _만들기("acsec_boss", is_admin=True), _만들기("acsec_old", is_admin=True)
        assert self._내리기(c, 나, 옛사람).json() == {"id": 옛사람, "is_admin": False}
        assert c.get(f"{길}/admin/users", headers=_토큰(옛사람)).status_code == 403
        with SessionLocal() as s:
            assert s.query(AdminLog).filter(AdminLog.actor_id == 나, AdminLog.action == "user.admin_off").count() == 1

    def test_설정에_적히지_않은_관리자는_못_내린다(self, c):
        나, 남 = _만들기("acsec_old", is_admin=True), _만들기("acsec_old2", is_admin=True)
        assert self._내리기(c, 나, 남).status_code == 403

    def test_설정에_적힌_사람과_자신은_못_내린다(self, c):
        나, 남 = _만들기("acsec_boss", is_admin=True), _만들기("acsec_Chief", is_admin=True)
        assert self._내리기(c, 나, 남).status_code == 400
        assert self._내리기(c, 나, 나).status_code == 400

    def test_관리자가_아닌_사람은_부를_수_없다(self, c):
        나, 남 = _만들기("acsec_a"), _만들기("acsec_boss", is_admin=True)
        assert self._내리기(c, 나, 남).status_code == 403

    def test_관리자만_골라_본다(self, c):
        나 = _만들기("acsec_boss", is_admin=True)
        _만들기("acsec_a")
        줄들 = c.get(f"{길}/admin/users", params={"status": "admin", "search": "acsec"}, headers=_토큰(나)).json()
        assert [u["username"] for u in 줄들["items"]] == ["acsec_boss"]


class Test비밀번호_바꾸기:
    def _바꾸기(self, c, 머리, 지금=옛비번, 새=새비번):
        return c.post(f"{길}/auth/password", headers=머리, json={"current_password": 지금, "new_password": 새})

    def test_바꾸면_그전에_나간_토큰은_모두_못_쓴다(self, c):
        _만들기("acsec_a")
        이기기 = {"Authorization": f"Bearer {_로그인(c, 'acsec_a').json()['access_token']}"}
        다른기기 = {"Authorization": f"Bearer {_로그인(c, 'acsec_a').json()['access_token']}"}
        r = self._바꾸기(c, 이기기)
        assert r.status_code == 200
        assert c.get(f"{길}/auth/me", headers=이기기).status_code == 401
        assert c.get(f"{길}/auth/me", headers=다른기기).status_code == 401
        새머리 = {"Authorization": f"Bearer {r.json()['access_token']}"}
        assert c.get(f"{길}/auth/me", headers=새머리).status_code == 200
        assert _로그인(c, "acsec_a").status_code == 401
        assert _로그인(c, "acsec_a", 새비번).status_code == 200

    def test_판을_모르는_예전_토큰은_그대로_쓴다(self, c):
        """토큰에 판(tv)을 적기 전에 나간 것 — 새 판을 올린 날 모두가 로그아웃되면 안 된다"""
        assert c.get(f"{길}/auth/me", headers=_토큰(_만들기("acsec_a"))).status_code == 200

    @pytest.mark.parametrize("지금, 새, 답", [
        ("wrong-1!", 새비번, 400),
        (옛비번, 옛비번, 400),
        (옛비번, "short1!", 422),
        (옛비번, "onlyletters", 422),
    ])
    def test_거절(self, c, 지금, 새, 답):
        머리 = _토큰(_만들기("acsec_a"))
        assert self._바꾸기(c, 머리, 지금, 새).status_code == 답
        assert c.get(f"{길}/auth/me", headers=머리).status_code == 200, "거절했는데 로그인이 끊겼다"

    def test_소셜_계정에는_비밀번호가_없다(self, c):
        머리 = _토큰(_만들기("acsec_a", oauth_provider="google", oauth_id="acsec-2"))
        assert self._바꾸기(c, 머리).status_code == 400

    def test_로그인하지_않으면(self, c):
        assert self._바꾸기(c, {}).status_code == 401


def test_다른_기기_로그아웃(c):
    uid = _만들기("acsec_a")
    r = c.post(f"{길}/auth/logout-others", headers=_토큰(uid))
    assert r.status_code == 200
    assert c.get(f"{길}/auth/me", headers=_토큰(uid)).status_code == 401
    assert c.get(f"{길}/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).status_code == 200


@pytest.mark.parametrize("빠진것, 말", [("over_14", "만 14세 이상"), ("agree_terms", "동의해 주세요")])
def test_확인란에_표시하지_않으면_가입되지_않는다(c, 빠진것, 말):
    """만 14세 미만은 보호자 동의 없이 회원 정보를 받을 수 없다 — 화면을 거치지 않고 불러도 막는다"""
    for 몸 in ({빠진것: False}, {빠진것: None}):
        r = _가입(c, "acsec_a", **몸)
        assert r.status_code in (400, 422) and not _있나("acsec_a")
    r = c.post(f"{길}/auth/register", json={"username": "acsec_a", "password": 옛비번,
                                            **{k: v for k, v in 가입동의.items() if k != 빠진것}})
    assert r.status_code == 400 and 말 in r.json()["detail"] and not _있나("acsec_a")


def test_이메일은_꼴을_본다(c):
    assert _가입(c, "acsec_a", email="not-a-mail").status_code == 422
    assert _가입(c, "acsec_a", email="  ").json()["email"] is None


def test_로그인에_실패해도_친_글자는_기록에_남지_않는다(c, caplog):
    """아이디 칸에 비밀번호를 치는 일이 흔하다"""
    assert _로그인(c, "My-secret-pw1!").status_code == 401
    assert "My-secret-pw1!" not in caplog.text


def test_틀린_값을_보내면_받은_값을_되돌려_주지_않는다(c):
    """기본 답은 무엇을 받았는지까지 적는다 — 규칙에 안 맞는 비밀번호가 답에 그대로 실렸다"""
    r = c.post(f"{길}/auth/register", json={"username": "acsec_a", "password": "onlyletters"})
    assert r.status_code == 422 and "onlyletters" not in r.text
    assert "영문자, 숫자, 특수문자" in r.json()["detail"][0]["msg"]
