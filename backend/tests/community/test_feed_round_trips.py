"""피드 속도 2 — DB 왕복 수(점검 2026-12, 사용자: "피드 성능 개선해줘(글 불러오는 속도가 너무 느려)").

DB 는 원격이라 왕복 한 번마다 지연이 붙는다. 캐시가 빈 첫 사람은 예전에 전체 개수·글·작성자·프로필·댓글 수·
투표를 하나씩 물어 여섯 번, 로그인했으면 덧칠(좋아요·팔로우·투표)까지 아홉 번을 오갔다. 지금은

  · 캐시가 빈 때: 글(전체 개수·댓글 수를 같이) 1 + 작성자·프로필 1 + 투표 1(투표 글이 있을 때만)
  · 덧칠: 좋아요·숫자 1 + 투표 1(투표 글이 있을 때만). 팔로우 여부는 피드 화면이 안 써서 안 묻는다

그리고 프로필 사진 원본(base64)은 목록에서 읽지 않는다 — 주소만 싣는다.
"""
import uuid

import pytest
from fastapi.testclient import TestClient
from helpers import 가입동의, 한몸
from sqlalchemy import event

from app.core.cache import cache
from app.core.security import create_access_token
from app.db.database import SessionLocal, engine
from app.main import app
from app.models.community import StockComment, StockPost, StockPostPollVote, UserProfile
from app.models.user import User

C = 한몸("app.api.routes.community")

사진 = "data:image/png;base64," + "A" * 4000


@pytest.fixture
def 자리():
    """사람 셋(가: 사진·별명, 나: 사진 칸이 빈 글자, 다: 프로필 없음), 글 넷(하나는 투표), 댓글 둘(하나는 지움)"""
    db = SessionLocal()
    꼬리 = uuid.uuid4().hex[:8]
    가 = User(email=f"rt가{꼬리}@t", username=f"rt가{꼬리}", hashed_password="x")
    나 = User(email=f"rt나{꼬리}@t", username=f"rt나{꼬리}", hashed_password="x")
    다 = User(email=f"rt다{꼬리}@t", username=f"rt다{꼬리}", hashed_password="x")
    db.add_all([가, 나, 다]); db.commit(); db.refresh(가); db.refresh(나); db.refresh(다)
    db.add(UserProfile(user_id=가.id, nickname=f"별명{꼬리}", avatar_color=3, avatar_url=사진))
    db.add(UserProfile(user_id=나.id, avatar_color=0, avatar_url=""))          # 사진을 지운 사람 — 빈 글자
    글들 = [StockPost(symbol="005930", market="KR", user_id=가.id, content=C.encode_content(f"첫 글 {꼬리}", "본문")),
            StockPost(symbol="AAPL", market="US", user_id=나.id, content=C.encode_content(f"둘째 {꼬리}", "본문")),
            StockPost(symbol="SCHD", market="US", user_id=가.id,
                      content=C.encode_content(f"투표 {꼬리}", "본문",
                                               poll={"question": "뭐 살까", "options": ["가", "나"]})),
            StockPost(symbol="TSLA", market="US", user_id=다.id, content=C.encode_content(f"넷째 {꼬리}", "본문"))]
    for g in 글들:
        g.search_text = C.글에서_검색문장(g)        # 글쓰기 길이 채우는 검색용 사본
    db.add_all(글들); db.commit()
    for g in 글들:
        db.refresh(g)
    db.add_all([StockComment(post_id=글들[0].id, user_id=나.id, content="댓글"),
                StockComment(post_id=글들[0].id, user_id=나.id, content="지움", is_deleted=True),
                StockPostPollVote(post_id=글들[2].id, user_id=나.id, option_index=1)])
    db.commit()
    ids = {"가": 가.id, "나": 나.id, "다": 다.id, "글": [g.id for g in 글들], "꼬리": 꼬리}
    db.close()
    cache.delete_pattern("feed:")
    yield ids
    cache.delete_pattern("feed:")
    db = SessionLocal()
    db.query(StockPostPollVote).filter(StockPostPollVote.post_id.in_(ids["글"])).delete(synchronize_session=False)
    db.query(StockComment).filter(StockComment.post_id.in_(ids["글"])).delete(synchronize_session=False)
    db.query(StockPost).filter(StockPost.id.in_(ids["글"])).delete(synchronize_session=False)
    사람들 = [ids["가"], ids["나"], ids["다"]]
    db.query(UserProfile).filter(UserProfile.user_id.in_(사람들)).delete(synchronize_session=False)
    db.query(User).filter(User.id.in_(사람들)).delete(synchronize_session=False)
    db.commit(); db.close()


@pytest.fixture
def 왕복():
    나간것: list[str] = []

    def 적기(_c, _cur, sql, *a):
        나간것.append(sql)
    event.listen(engine, "before_cursor_execute", 적기)
    yield 나간것
    event.remove(engine, "before_cursor_execute", 적기)


def _피드(c, 머리=None, **더):
    r = c.get("/api/v1/community/feed", params={"limit": 50, **더}, headers=머리 or {})
    assert r.status_code == 200, r.text[:300]
    return r.json()


def _내것(본문, 자리):
    return {x["id"]: x for x in 본문["items"] if x["id"] in 자리["글"]}


def _글질의(나간것):
    """앱이 나간 질의 가운데 사람 확인(로그인) 것은 뺀다 — 피드가 하는 일만 센다"""
    return [q for q in 나간것 if "FROM users" not in q.split("WHERE")[0] or "user_profiles" in q]


class Test왕복:
    def test_캐시가_빈_비로그인은_세_번(self, 자리, 왕복):
        c = TestClient(app)
        본문 = _피드(c)
        assert len(왕복) <= 3, f"{len(왕복)}번 오갔다: {[q[:80] for q in 왕복]}"
        assert len(_내것(본문, 자리)) == 4

    def test_캐시가_찬_비로그인은_안_오간다(self, 자리, 왕복):
        c = TestClient(app)
        _피드(c)
        왕복.clear()
        _피드(c)
        assert 왕복 == []

    def test_로그인해도_덧칠은_두_번까지(self, 자리, 왕복):
        c = TestClient(app)
        _피드(c)                                  # 캐시를 채운다
        머리 = {"Authorization": f"Bearer {create_access_token({'sub': str(자리['나'])})}"}
        왕복.clear()
        _피드(c, 머리)
        덧칠 = _글질의(왕복)
        assert len(덧칠) <= 2, f"덧칠에 {len(덧칠)}번: {[q[:80] for q in 덧칠]}"
        assert not any("user_follows" in q for q in 왕복), "피드 화면이 안 쓰는 팔로우를 물었다"

    def test_로그인한_첫_사람도_팔로우는_안_묻는다(self, 자리, 왕복):
        """캐시가 빈 때(첫 사람)의 덧칠도 같다"""
        c = TestClient(app)
        머리 = {"Authorization": f"Bearer {create_access_token({'sub': str(자리['나'])})}"}
        _피드(c, 머리)
        assert not any("user_follows" in q for q in 왕복), "피드 화면이 안 쓰는 팔로우를 물었다"
        assert len(_글질의(왕복)) <= 5, f"글·작성자·투표 + 덧칠 둘: {[q[:80] for q in _글질의(왕복)]}"

    def test_응답을_한_칸씩_다시_훑지_않는다(self, 자리, monkeypatch):
        """돌려준 사전을 FastAPI 가 jsonable_encoder 로 다시 훑던 값 — 캐시에서 꺼낸 응답에서 CPU 의 절반 가까이"""
        import fastapi.routing as 길
        불림: list = []
        진짜 = 길.jsonable_encoder
        monkeypatch.setattr(길, "jsonable_encoder", lambda *a, **k: 불림.append(1) or 진짜(*a, **k))
        c = TestClient(app)
        _피드(c)
        _피드(c)
        assert 불림 == []

    def test_프로필_사진_원본을_안_읽는다(self, 자리, 왕복):
        c = TestClient(app)
        _피드(c)
        for q in 왕복:
            앞 = q.split("FROM")[0]
            assert "user_profiles.avatar_url" not in 앞 or "CASE" in 앞, f"사진 원본을 읽었다: {q[:200]}"


class Test나오는_값은_그대로:
    def test_이름_사진_댓글_투표(self, 자리):
        c = TestClient(app)
        글 = _내것(_피드(c), 자리)
        첫, 둘, 투표, 넷 = (글[i] for i in 자리["글"])
        assert 첫["username"] == f"별명{자리['꼬리']}" and 첫["avatar_color"] == 3
        assert 첫["avatar_url"].startswith(f"/community/users/{자리['가']}/avatar?v=")
        assert 둘["username"] == f"rt나{자리['꼬리']}" and 둘["avatar_url"] is None and 둘["avatar_color"] == 0, \
            "사진 칸이 빈 글자면 사진이 없는 것이다"
        assert 넷["username"] == f"rt다{자리['꼬리']}" and 넷["avatar_url"] is None and 넷["avatar_color"] == 0, \
            "프로필이 없는 사람도 이름으로"
        assert 첫["comment_count"] == 1, "지운 댓글까지 셌다"
        assert 투표["poll"]["counts"] == [0, 1] and 투표["poll"]["total"] == 1
        assert "is_following" not in 첫, "안 묻는 값을 False 로 실으면 거짓말이다"

    def test_로그인하면_내_것이_덧칠된다(self, 자리):
        c = TestClient(app)
        머리 = {"Authorization": f"Bearer {create_access_token({'sub': str(자리['나'])})}"}
        글 = _내것(_피드(c, 머리), 자리)
        assert 글[자리["글"][1]]["is_mine"] is True and 글[자리["글"][0]]["is_mine"] is False
        assert 글[자리["글"][2]]["poll"]["my_vote"] == 1

    def test_전체_개수는_쪽과_상관없이(self, 자리):
        c = TestClient(app)
        한쪽 = _피드(c, limit=1)
        assert 한쪽["total"] >= 4 and len(한쪽["items"]) == 1
        끝너머 = _피드(c, page=100_000, limit=1)
        assert 끝너머["items"] == [] and 끝너머["total"] == 한쪽["total"], "끝을 넘긴 쪽의 개수가 틀렸다"

    def test_검색_결과도(self, 자리):
        c = TestClient(app)
        본문 = _피드(c, q=f"투표 {자리['꼬리']}")
        assert [x["id"] for x in 본문["items"]] == [자리["글"][2]] and 본문["total"] == 1


class Test이름표는_기다리지_않는다:
    def test_읽는_중이면_내장_목록으로(self, monkeypatch):
        """재시작 직후 상장 목록을 아직 못 읽었으면, 피드가 그 자리에서 DB·KRX 를 읽던 것을 안 한다"""
        ts = 한몸("app.services.listings.ticker_service")
        monkeypatch.setattr(ts, "_kr_db", [])
        monkeypatch.setattr(ts, "ensure_kr_loaded", lambda: pytest.fail("피드가 상장 목록 읽기를 기다렸다"))
        monkeypatch.setattr(C, "_kr_이름표", None)
        assert C._kr_name("005930") == "삼성전자"       # 내장 목록에 있다

    def test_다_읽으면_그_목록으로(self, monkeypatch):
        ts = 한몸("app.services.listings.ticker_service")
        monkeypatch.setattr(ts, "_kr_db", [{"s": "123450.KQ", "n": "새 종목", "c": "123450"}])
        monkeypatch.setattr(C, "_kr_이름표", None)
        assert C._kr_name("123450") == "새 종목"


def test_SQLite_에서도_글을_쓴다(monkeypatch):
    """RETURNING 줄을 읽기 전에 확정하면 SQLite 는 'SQL statements in progress' 로 막는다 — 로컬·검사에서 글쓰기가
    늘 500 이었다(화면 확인 중 발견). 운영(Postgres)은 차례와 상관없다"""
    from app.api.routes import auth as A
    A.limiter._storage.reset()
    C.limiter._storage.reset()
    c = TestClient(app)
    이름 = f"rtw{uuid.uuid4().hex[:8]}"
    c.post("/api/v1/auth/register",
           json={"username": 이름, "password": "Passw0rd!23", "email": f"{이름}@example.com", **가입동의})
    토큰 = c.post("/api/v1/auth/login", json={"username": 이름, "password": "Passw0rd!23"}).json()["access_token"]
    r = c.post("/api/v1/community/KR/005930/posts", json={"title": "글쓰기 확인", "body": "본문"},
               headers={"Authorization": f"Bearer {토큰}"})
    assert r.status_code == 201, r.text[:200]
    db = SessionLocal()
    try:
        assert db.get(StockPost, r.json()["id"]) is not None
        db.query(StockPost).filter(StockPost.id == r.json()["id"]).delete()
        db.commit()
    finally:
        db.close()
