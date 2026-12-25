"""SEC 연락 이메일 — 관리자 화면에서 넣는다.

SEC 는 '이름 + 연락받을 이메일' 이 든 User-Agent 를 요구하고, 없으면 '신고 안 된 자동화 도구' 라며 막는다.
Render 환경변수로만 넣을 수 있어 투자 대가 메뉴가 배포 뒤에도 비어 있었다(사용자: "다른 방법 없어").
저장소가 공개라 코드에는 못 넣는다 — DB 에 두고 화면에는 가려서 보인다.
"""
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from helpers import 한몸

from app.core.config import settings
from app.db.database import Base, SessionLocal, engine
from app.main import app
from app.models.admin_log import AdminLog
from app.models.app_setting import AppSetting
from app.services.fundamentals import sec_frames as S

g = 한몸("app.services.market.gurus")


def _막는응답(글="Your Request Originates from an Undeclared Automated Tool"):
    요청 = httpx.Request("GET", S.시험URL)
    return httpx.HTTPStatusError("403", request=요청, response=httpx.Response(403, request=요청, text=글))


def _치우기():
    s = SessionLocal()
    try:
        s.query(AppSetting).filter(AppSetting.key == S.연락처열쇠).delete(synchronize_session=False)
        s.query(AdminLog).filter(AdminLog.target_id == "sec_contact").delete(synchronize_session=False)
        s.commit()
    finally:
        s.close()


@pytest.fixture
def 깨끗(monkeypatch):
    Base.metadata.create_all(bind=engine)
    _치우기()
    monkeypatch.setattr(settings, "SEC_USER_AGENT", "")
    monkeypatch.setattr(S, "_연락처", {"값": "", "때": float("-inf")})
    monkeypatch.setattr(g, "_상태", {"reason": "", "failed": [], "at": None, "needs_contact": False})
    yield
    _치우기()


class Test이메일:
    def test_받을_수_있는_주소만(self):
        # 누구의 것도 아닌 주소만 쓴다 — 지메일 이름은 여섯 글자부터고, 셋째·넷째 글자가 '--' 인 도메인은 등록할 수 없다
        assert S.연락처_고르기("  a.b+sec@gmail.com ") == "a.b+sec@gmail.com"
        assert S.연락처_고르기("ops@my--shop.co.kr") == "ops@my--shop.co.kr"
        for 틀림 in ("", "   ", "abc", "a@b", "a b@gmail.com", "me@gmail.com\r\nX: y", "x" * 95 + "@gmail.com"):
            with pytest.raises(ValueError, match="이메일"):
                S.연락처_고르기(틀림)
        # SEC 가 연락할 수 없는 주소 — 깃헙 noreply 는 SEC 가 실제로 막고, example.com 은 가짜다
        for 가짜 in ("a--b@users.noreply.github.com", "no-reply@gmail.com", "admin@example.com", "a@site.test"):
            with pytest.raises(ValueError, match="받을 수 있는 주소"):
                S.연락처_고르기(가짜)

    def test_머리는_환경변수_다음_관리자_이메일_다음_기본값(self, 깨끗, monkeypatch):
        assert S._머리()["User-Agent"] == S._HEADERS["User-Agent"]
        S._연락처.update(값="me@gmail.com", 때=time.monotonic())
        assert S._머리()["User-Agent"] == "StockPlatform me@gmail.com"
        monkeypatch.setattr(settings, "SEC_USER_AGENT", "Env ops@example.com")
        assert S._머리()["User-Agent"] == "Env ops@example.com"

    def test_저장하면_다음_요청부터_그_머리로_묻는다(self, 깨끗):
        s = SessionLocal()
        try:
            S.연락처_바꾸기(s, "me@gmail.com")
        finally:
            s.close()
        S._연락처.update(값="", 때=float("-inf"))          # 다른 프로세스처럼 — DB 에서 읽는다
        assert S._머리()["User-Agent"] == "StockPlatform me@gmail.com"
        s = SessionLocal()
        try:
            S.연락처_바꾸기(s, "")
        finally:
            s.close()
        assert S.저장된_연락처(새로=True) == "" and S._머리()["User-Agent"] == S._HEADERS["User-Agent"]

    def test_DB를_못_읽으면_들고_있던_값(self, 깨끗, monkeypatch):
        import app.db.database as D
        S._연락처.update(값="me@gmail.com", 때=float("-inf"))

        def 고장():
            raise RuntimeError("db down")
        monkeypatch.setattr(D, "SessionLocal", 고장)
        assert S.저장된_연락처() == "me@gmail.com"


class TestSEC시험:
    def test_막힘을_가린다(self):
        assert S.연락처로_막힘(_막는응답())
        assert not S.연락처로_막힘(_막는응답("Request Rate Threshold Exceeded"))
        assert not S.연락처로_막힘(httpx.ConnectError("x"))
        assert "관리자 화면" in S.실패_까닭(_막는응답())

    def test_시험_결과(self, monkeypatch):
        본 = []

        def 가짜(url, headers=None, **k):
            본.append(headers["User-Agent"])
            요청 = httpx.Request("GET", url)
            if "good" in headers["User-Agent"]:
                return httpx.Response(200, request=요청, text="{}")
            if "down" in headers["User-Agent"]:
                raise httpx.ConnectError("down")
            return httpx.Response(403, request=요청, text="Undeclared Automated Tool")
        monkeypatch.setattr(S.httpx, "get", 가짜)
        assert S.연락처_시험("StockPlatform good@gmail.com") == (True, "")
        받음, 까닭 = S.연락처_시험("StockPlatform bad@gmail.com")
        assert 받음 is False and 까닭.startswith("HTTP 403")
        assert S.연락처_시험("StockPlatform down@gmail.com") == (None, "ConnectError")
        assert 본[0] == "StockPlatform good@gmail.com"


class Test관리자API:
    @pytest.fixture
    def 손님(self, 깨끗, monkeypatch):
        A = 한몸("app.api.routes.admin")
        from app.services.screening import service as 스크리닝

        class 흉내:
            id = 0
            is_admin = True
            username = "sec_admin_x"
        시험결과 = {"값": (True, "")}
        불림 = {"대가": 0, "원천": []}
        monkeypatch.setattr(S, "연락처_시험", lambda ua: 시험결과["값"])
        monkeypatch.setattr(g, "다시_받게", lambda: 불림.__setitem__("대가", 불림["대가"] + 1) or True)
        monkeypatch.setattr(스크리닝, "원천_다시", lambda 칸: 불림["원천"].append(칸))
        monkeypatch.setattr(g, "_자료", {})
        app.dependency_overrides[A.require_admin] = lambda: 흉내()
        yield TestClient(app), 시험결과, 불림
        app.dependency_overrides.pop(A.require_admin, None)

    def test_관리자만(self, 깨끗):
        r = TestClient(app).put("/api/v1/admin/sec-contact", json={"email": "me@gmail.com"})
        assert r.status_code in (401, 403)

    def test_넣고_보고_지운다(self, 손님):
        c, _, 불림 = 손님
        r = c.get("/api/v1/admin/sec-contact")
        assert r.status_code == 200 and r.json()["source"] == "none" and r.json()["masked"] is None
        assert r.json()["gurus"]["total"] == len(g.대가들)

        r = c.put("/api/v1/admin/sec-contact", json={"email": " tests@gmail.com "})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["source"] == "admin" and j["masked"] == "te•••@gmail.com" and j["checked"] is True
        assert "tests@gmail.com" not in r.text                     # 응답에는 가린 것만
        assert S._머리()["User-Agent"] == "StockPlatform tests@gmail.com"
        assert 불림 == {"대가": 1, "원천": ["us_sec"]}            # 쉬던 것을 풀고 바로 다시 받는다
        s = SessionLocal()
        try:
            기록 = s.query(AdminLog).filter(AdminLog.target_id == "sec_contact").all()
        finally:
            s.close()
        assert [(x.action, x.detail) for x in 기록] == [("sec.contact", "te•••@gmail.com")]

        r = c.delete("/api/v1/admin/sec-contact")
        assert r.status_code == 200 and r.json()["source"] == "none"
        assert S._머리()["User-Agent"] == S._HEADERS["User-Agent"]

    def test_틀린_이메일과_SEC가_막는_이메일은_저장하지_않는다(self, 손님):
        c, 시험결과, 불림 = 손님
        r = c.put("/api/v1/admin/sec-contact", json={"email": "not-an-email"})
        assert r.status_code == 400 and "이메일 모양" in r.json()["detail"]
        시험결과["값"] = (False, "HTTP 403 · 신고 안 된 자동화 도구라며 막음")
        r = c.put("/api/v1/admin/sec-contact", json={"email": "me@gmail.com"})
        assert r.status_code == 400 and "받아 주지 않았어요" in r.json()["detail"]
        assert c.get("/api/v1/admin/sec-contact").json()["source"] == "none" and 불림["대가"] == 0

    def test_SEC에_못_닿아도_저장은_한다(self, 손님):
        c, 시험결과, _ = 손님
        시험결과["값"] = (None, "ConnectTimeout")
        j = c.put("/api/v1/admin/sec-contact", json={"email": "me@gmail.com"}).json()
        assert j["source"] == "admin" and j["checked"] is None and j["check_reason"] == "ConnectTimeout"

    def test_환경변수가_있으면_그것이_이긴다(self, 손님, monkeypatch):
        c, _, _ = 손님
        monkeypatch.setattr(settings, "SEC_USER_AGENT", "Env ops@example.com")
        assert c.get("/api/v1/admin/sec-contact").json()["source"] == "env"


class Test투자대가:
    def test_연락처로_막히면_알린다(self, 깨끗, monkeypatch):
        def 막힘(대가, 전값=None, 흐름=None):
            raise _막는응답()
        monkeypatch.setattr(g, "_자료", {})
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}})
        monkeypatch.setattr(g, "_시도한때", {})
        monkeypatch.setattr(g, "한사람받기", 막힘)
        monkeypatch.setattr(g, "_db_쓰기", lambda *a: None)
        monkeypatch.setattr(g, "_뒤에서_받기", lambda: False)
        monkeypatch.setattr(g, "_미국표", lambda: {"syms": {}, "strip": {}, "names": {}, "etf": set(), "full": False})
        assert g.새로받기()["needs_contact"] is True
        목록 = g.목록()
        assert 목록["failed"] and 목록["needs_contact"]
        assert g.상세("buffett")["needs_contact"] is True
        assert g.받기상태()["needs_contact"] is True and g.받기상태()["loaded"] == 0

    def test_다른_까닭이면_연락처_탓이_아니다(self, 깨끗, monkeypatch):
        def 막힘(대가, 전값=None, 흐름=None):
            raise _막는응답("Request Rate Threshold Exceeded")
        monkeypatch.setattr(g, "_자료", {})
        monkeypatch.setattr(g, "_티커표", {"ftd": {}, "miss": {}})
        monkeypatch.setattr(g, "_시도한때", {})
        monkeypatch.setattr(g, "한사람받기", 막힘)
        monkeypatch.setattr(g, "_db_쓰기", lambda *a: None)
        상태 = g.새로받기()
        assert 상태["failed"] and 상태["needs_contact"] is False

    def test_다시_받게_하면_쉬던_것을_푼다(self, 깨끗, monkeypatch):
        monkeypatch.setattr(g, "_시도때", time.time())
        monkeypatch.setattr(g, "_시도한때", {"buffett": time.time()})
        g._상태.update(failed=["buffett"], needs_contact=True, reason="HTTP 403")
        불림 = []
        monkeypatch.setattr(g, "_뒤에서_받기", lambda: 불림.append(1) or True)
        assert g.다시_받게() is True
        assert 불림 == [1] and g._시도때 == 0.0 and g._시도한때 == {}
        assert g._상태["failed"] == [] and g._상태["needs_contact"] is False
