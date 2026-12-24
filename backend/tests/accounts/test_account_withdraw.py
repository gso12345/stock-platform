"""본인 탈퇴와 관리자 삭제 — 어느 길로 나가든 계정과 기록을 남김없이 지우고, 남의 것은 그대로 둔다.

외래키 검사를 켜고 돌린다. SQLite 는 기본으로 외래키를 안 봐서, 순서가
틀려도 로컬에서는 통과하고 PostgreSQL(실서비스)에서만 500 이 난다.
켜 두면 여기서도 똑같이 막힌다.
"""
import pytest
from fastapi.testclient import TestClient
from helpers import 가입동의, 한몸
from sqlalchemy import event

from app.core.cache import cache
from app.core.security import create_access_token, hash_password
from app.db.database import Base, SessionLocal, engine
from app.main import app
from app.models import community as C
from app.models import stock as S
from app.models.admin_log import AdminLog
from app.models.user import User
from app.services.account_delete import 회원지우기

이름들 = ["wd_me_x", "wd_other_x", "wd_social_x", "wd_admin_x"]


def _외래키켜기(conn, _):
    conn.execute("PRAGMA foreign_keys=ON")


@pytest.fixture
def 외래키():
    if engine.dialect.name != "sqlite":
        yield
        return
    event.listen(engine, "connect", _외래키켜기)
    engine.dispose()
    yield
    event.remove(engine, "connect", _외래키켜기)
    engine.dispose()


def _사람치우기():
    s = SessionLocal()
    try:
        for u in s.query(User).filter(User.username.in_(이름들)).all():
            s.query(AdminLog).filter(AdminLog.actor_id == u.id).delete()
            회원지우기(s, u)
        s.commit()
    finally:
        s.close()


@pytest.fixture
def 사람들(외래키):
    Base.metadata.create_all(bind=engine)
    _사람치우기()
    s = SessionLocal()
    나 = User(username="wd_me_x", hashed_password=hash_password("Passw0rd!"))
    남 = User(username="wd_other_x", hashed_password=hash_password("Passw0rd!"))
    소셜 = User(username="wd_social_x", hashed_password=hash_password("random"),
                oauth_provider="kakao", oauth_id="k-wd-1")
    관리자 = User(username="wd_admin_x", hashed_password=hash_password("Passw0rd!"), is_admin=True)
    s.add_all([나, 남, 소셜, 관리자]); s.commit()

    # 내 글 하나 — 남이 댓글·답글·좋아요·투표·신고를 달았다
    글 = C.StockPost(symbol="SPY", market="US", user_id=나.id, content="내 글")
    남의글 = C.StockPost(symbol="QQQ", market="US", user_id=남.id, content="남의 글")
    s.add_all([글, 남의글]); s.commit()
    남댓글 = C.StockComment(post_id=글.id, user_id=남.id, content="남이 단 댓글")
    s.add(남댓글); s.commit()
    내답글 = C.StockComment(post_id=글.id, user_id=나.id, content="내 답글", parent_id=남댓글.id)
    내댓글_남의글 = C.StockComment(post_id=남의글.id, user_id=나.id, content="남의 글에 단 내 댓글")
    s.add_all([내답글, 내댓글_남의글]); s.commit()
    남답글 = C.StockComment(post_id=남의글.id, user_id=남.id, content="내 댓글에 남이 단 답글",
                            parent_id=내댓글_남의글.id)
    s.add(남답글); s.commit()
    s.add_all([
        C.StockPostLike(post_id=글.id, user_id=남.id),
        C.StockPostLike(post_id=남의글.id, user_id=나.id),
        C.StockCommentLike(comment_id=내답글.id, user_id=남.id),
        C.StockPostPollVote(post_id=글.id, user_id=남.id, option_index=0),
        C.UserFollow(follower_id=남.id, following_id=나.id),
        C.Report(reporter_id=남.id, post_id=글.id, reason="신고"),
        C.Notification(user_id=나.id, actor_id=남.id, kind="comment", post_id=글.id),
        C.Notification(user_id=남.id, actor_id=나.id, kind="comment", comment_id=내댓글_남의글.id),
        C.UserProfile(user_id=나.id, nickname="나"),
        S.Watchlist(user_id=나.id, name="내 목록"),
        S.WatchlistFolder(user_id=나.id, name="내 폴더"),
        S.Strategy(name="전략", user_id=나.id),
        S.PriceAlert(user_id=나.id, symbol="SPY", market="US", direction="above", target=1),
        S.Portfolio(user_id=나.id, name="공개 포트폴리오", is_public=True),
        S.PortfolioExperiment(user_id=나.id, name="e", initial_amount=1,
                              start_date="2020-01-01", end_date="2021-01-01", assets=[]),
    ])
    s.commit()
    목록 = s.query(S.Watchlist).filter(S.Watchlist.user_id == 나.id).first()
    폴더 = s.query(S.WatchlistFolder).filter(S.WatchlistFolder.user_id == 나.id).first()
    종목 = S.WatchlistItem(watchlist_id=목록.id, folder_id=폴더.id, symbol="SPY", market="US")
    #: 폴더 없이 목록에만 든 종목 — 목록을 거쳐야만 찾을 수 있다
    폴더없는종목 = S.WatchlistItem(watchlist_id=목록.id, folder_id=None, symbol="QQQ", market="US")
    s.add_all([종목, 폴더없는종목])
    # 1:1 대화 — 둘이 주고받은 방 하나
    방 = C.DmThread(user_a_id=min(나.id, 남.id), user_b_id=max(나.id, 남.id))
    s.add(방); s.commit()
    s.add_all([C.DmMessage(thread_id=방.id, sender_id=나.id, body="안녕하세요"),
               C.DmMessage(thread_id=방.id, sender_id=남.id, body="네, 안녕하세요")])
    # 관리자가 나를 정지했다 푼 기록 — 아이디가 적혀 있다
    s.add(AdminLog(actor_id=관리자.id, actor_name="wd_admin_x", action="user.active", target_type="user",
                   target_id=str(나.id), detail="wd_me_x → 정지"))
    s.commit()
    ids = {"종목": 종목.id, "폴더없는종목": 폴더없는종목.id, "나": 나.id, "남": 남.id, "소셜": 소셜.id, "관리자": 관리자.id,
           "글": 글.id, "남의글": 남의글.id, "남댓글": 남댓글.id, "남답글": 남답글.id, "방": 방.id}
    s.close()
    yield ids
    _사람치우기()


def _토큰(uid):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(uid)})}"}


def _탈퇴(client, uid, **몸):
    return client.request("DELETE", "/api/v1/auth/me", headers=_토큰(uid), json=몸)


@pytest.fixture
def client():
    from app.api.routes import auth as A
    try:
        A.limiter._storage.reset()
    except Exception:
        pass
    return TestClient(app)


# ── 안전장치 ─────────────────────────────────────────────────────

def _살아있나(uid):
    s = SessionLocal()
    try:
        u = s.query(User).filter(User.id == uid).first()
        return u is not None and u.is_active is not False
    finally:
        s.close()


def test_로그인_안_하면_못_한다(client, 사람들):
    r = client.request("DELETE", "/api/v1/auth/me", json={"confirm": "탈퇴합니다"})
    assert r.status_code == 401


def test_확인_문구가_다르면_탈퇴되지_않는다(client, 사람들):
    r = _탈퇴(client, 사람들["나"], password="Passw0rd!", confirm="탈퇴")
    assert r.status_code == 400
    assert _살아있나(사람들["나"])


def test_비밀번호가_틀리면_탈퇴되지_않는다(client, 사람들):
    assert _탈퇴(client, 사람들["나"], password="wrong", confirm="탈퇴합니다").status_code == 400
    assert _탈퇴(client, 사람들["나"], confirm="탈퇴합니다").status_code == 400  # 비밀번호 없음
    assert _살아있나(사람들["나"])


def test_관리자는_탈퇴할_수_없다(client, 사람들):
    r = _탈퇴(client, 사람들["관리자"], password="Passw0rd!", confirm="탈퇴합니다")
    assert r.status_code == 400
    assert "관리자" in r.json()["detail"]
    assert _살아있나(사람들["관리자"])


def test_소셜_계정은_비밀번호_없이_확인_문구만으로(client, 사람들):
    r = _탈퇴(client, 사람들["소셜"], confirm="탈퇴합니다")
    assert r.status_code == 200, r.text
    assert not _살아있나(사람들["소셜"])


def test_내_정보에_소셜_여부가_실려_온다(client, 사람들):
    """화면이 비밀번호 칸을 보일지 정한다"""
    assert client.get("/api/v1/auth/me", headers=_토큰(사람들["소셜"])).json()["oauth_provider"] == "kakao"
    assert client.get("/api/v1/auth/me", headers=_토큰(사람들["나"])).json()["oauth_provider"] is None


# ── 어느 길로 나가든: 남김없이, 남의 것은 그대로 ─────────────────────

def _남김없이_지워졌다(사람들):
    s = SessionLocal()
    try:
        나 = 사람들["나"]
        assert s.query(User).filter(User.id == 나).count() == 0
        assert s.query(C.StockPost).filter(C.StockPost.id == 사람들["글"]).count() == 0
        # 내 글에 남이 단 댓글도 같이 사라진다(글이 없으면 달릴 곳이 없다)
        assert s.query(C.StockComment).filter(C.StockComment.id == 사람들["남댓글"]).count() == 0
        # 남의 글에 단 내 댓글 → 그 밑에 남이 단 답글도 같이
        assert s.query(C.StockComment).filter(C.StockComment.id == 사람들["남답글"]).count() == 0
        assert s.query(C.StockComment).filter(C.StockComment.user_id == 나).count() == 0
        for 모델, 칸 in [(C.StockPostLike, "user_id"), (C.StockCommentLike, "user_id"),
                         (C.UserFollow, "following_id"), (C.Notification, "actor_id"),
                         (C.Notification, "user_id"), (C.UserProfile, "user_id"),
                         (S.Strategy, "user_id"), (S.PriceAlert, "user_id"),
                         (S.PortfolioExperiment, "user_id"), (S.Watchlist, "user_id"),
                         (S.WatchlistFolder, "user_id"), (S.Portfolio, "user_id")]:
            assert s.query(모델).filter(getattr(모델, 칸) == 나).count() == 0, 모델.__tablename__
        # 관심목록 종목에는 user_id 가 없다 — 목록을 거쳐 지워졌어야 한다
        assert s.query(S.WatchlistItem).filter(
            S.WatchlistItem.id.in_([사람들["종목"], 사람들["폴더없는종목"]])).count() == 0
        # 1:1 대화는 방째로
        assert s.query(C.DmThread).filter(C.DmThread.id == 사람들["방"]).count() == 0
        assert s.query(C.DmMessage).filter(C.DmMessage.thread_id == 사람들["방"]).count() == 0
        # 관리 기록 — 한 일은 남고 아이디는 없다
        기록 = s.query(AdminLog).filter(AdminLog.target_type == "user", AdminLog.target_id == str(나)).all()
        assert 기록 and not any("wd_me_x" in (r.detail or "") for r in 기록)
        # 남의 계정과 남의 글은 그대로다
        assert s.query(User).filter(User.id == 사람들["남"]).count() == 1
        assert s.query(C.StockPost).filter(C.StockPost.id == 사람들["남의글"]).count() == 1
    finally:
        s.close()


def _하나도_안_지워졌다(사람들):
    s = SessionLocal()
    try:
        assert s.query(User).filter(User.id == 사람들["나"]).count() == 1
        assert s.query(C.StockPost).filter(C.StockPost.id == 사람들["글"]).count() == 1
        assert s.query(C.StockPostLike).filter(C.StockPostLike.post_id == 사람들["글"]).count() == 1
        assert s.query(C.DmMessage).filter(C.DmMessage.thread_id == 사람들["방"]).count() == 2
    finally:
        s.close()


def _중간에_터지게(monkeypatch):
    from app.services import account_delete as D
    원래 = D._지우기

    def 중간에_터짐(db, sql, 지운수, 이름, **값):
        if 이름 == "strategies":
            raise RuntimeError("터짐")
        return 원래(db, sql, 지운수, 이름, **값)

    monkeypatch.setattr(D, "_지우기", 중간에_터짐)


# ── 본인 탈퇴 ──────────────────────────────────────────────────

def test_탈퇴하면_계정과_기록이_그_자리에서_모두_지워진다(client, 사람들):
    cache.set(f"avatar:{사람들['나']}", {"type": "image/png", "b64": ""}, 600)
    cache.set("feed:latest:1", {"items": [{"id": 사람들["글"]}]}, 60)
    r = _탈퇴(client, 사람들["나"], password="Passw0rd!", confirm="탈퇴합니다")
    assert r.status_code == 200, r.text
    _남김없이_지워졌다(사람들)
    assert cache.get(f"avatar:{사람들['나']}") is None, "프로필 사진을 서버가 몇 분 더 내준다"
    assert cache.get("feed:latest:1") is None, "지운 글이 피드 목록에 몇 분 더 보인다"


def test_탈퇴한_뒤에는_토큰도_로그인도_막히고_같은_아이디로_다시_가입할_수_있다(client, 사람들):
    _탈퇴(client, 사람들["나"], password="Passw0rd!", confirm="탈퇴합니다")
    assert client.get("/api/v1/auth/me", headers=_토큰(사람들["나"])).status_code == 401
    assert _탈퇴(client, 사람들["나"], password="Passw0rd!", confirm="탈퇴합니다").status_code == 401
    몸 = {"username": "wd_me_x", "password": "Passw0rd!"}
    assert client.post("/api/v1/auth/login", json=몸).status_code == 401
    r = client.post("/api/v1/auth/register", json={**몸, **가입동의})
    assert r.status_code == 201, r.text
    새 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/v1/community/dm/threads", headers=새).json()["items"] == [], "앞사람 것이 보인다"


def test_번호를_다시_쓰지_않는다():
    """SQLite 는 맨 끝 줄을 지우면 그 번호를 다음 사람에게 준다 — 탈퇴한 사람의 토큰이 새 회원의 것이 된다.
    (이미 만들어진 시험용 표는 그대로라, 표를 만드는 문장으로 본다)"""
    from sqlalchemy.dialects import sqlite
    from sqlalchemy.schema import CreateTable
    assert "AUTOINCREMENT" in str(CreateTable(User.__table__).compile(dialect=sqlite.dialect()))


def test_관리자가_정지한_계정의_토큰도_막힌다(client, 사람들):
    s = SessionLocal()
    s.query(User).filter(User.id == 사람들["남"]).update({User.is_active: False})
    s.commit(); s.close()
    assert client.get("/api/v1/auth/me", headers=_토큰(사람들["남"])).status_code == 401


def test_예전에_탈퇴한_계정은_그대로_막혀_있다(client, 사람들):
    """2026-12 까지는 탈퇴하면 계정만 닫았다 — 그때 닫힌 줄은 관리자가 지울 때까지 남는다"""
    from datetime import datetime, timezone
    s = SessionLocal()
    s.query(User).filter(User.id == 사람들["남"]).update(
        {User.is_active: False, User.withdrawn_at: datetime.now(timezone.utc)})
    s.commit(); s.close()
    r = client.post("/api/v1/auth/login", json={"username": "wd_other_x", "password": "Passw0rd!"})
    assert r.status_code == 403 and "탈퇴" in r.json()["detail"]


def test_탈퇴가_중간에_실패하면_하나도_안_지운다(client, 사람들, monkeypatch):
    _중간에_터지게(monkeypatch)
    r = _탈퇴(client, 사람들["나"], password="Passw0rd!", confirm="탈퇴합니다")
    assert r.status_code == 500 and "다시 시도" in r.json()["detail"]
    _하나도_안_지워졌다(사람들)


def test_지우는_사이에_누가_댓글을_달아도_탈퇴된다(client, 사람들, monkeypatch):
    """글을 지우려는 순간 그 글에 새 댓글이 붙으면 외래키에 걸린다 — 처음부터 한 번만 더 한다"""
    from sqlalchemy.exc import IntegrityError

    from app.services import account_delete as D
    원래, 부른수 = D.회원지우기, []

    def 끼어듦(db, user):
        부른수.append(1)
        if len(부른수) == 1:
            원래(db, user)
            raise IntegrityError("DELETE FROM stock_posts", {}, Exception("foreign key"))
        return 원래(db, user)

    monkeypatch.setattr(D, "회원지우기", 끼어듦)
    r = _탈퇴(client, 사람들["나"], password="Passw0rd!", confirm="탈퇴합니다")
    assert r.status_code == 200 and len(부른수) == 2, r.text
    _남김없이_지워졌다(사람들)


# ── 관리자 삭제 ─────────────────────────────────────────────────

@pytest.fixture
def 관리자로():
    A = 한몸("app.api.routes.admin")
    s = SessionLocal()
    관리자id = s.query(User.id).filter(User.username == "wd_admin_x").scalar()
    s.close()

    class 흉내:
        id = 관리자id
        is_admin = True
        username = "wd_admin_x"
    app.dependency_overrides[A.require_admin] = lambda: 흉내()
    try:
        A.limiter._storage.reset()
    except Exception:
        pass
    yield
    app.dependency_overrides.pop(A.require_admin, None)


def test_관리자_삭제는_내것과_내글에_달린_것까지_지우고_남의것은_남긴다(client, 사람들, 관리자로):
    r = client.delete(f"/api/v1/admin/users/{사람들['나']}")
    assert r.status_code == 200, r.text
    _남김없이_지워졌다(사람들)
    s = SessionLocal()
    기록 = s.query(AdminLog).filter(AdminLog.action == "user.delete",
                                  AdminLog.target_id == str(사람들["나"])).one()
    assert 기록.detail.startswith("wd***"), "무엇을 지웠는지는 알아볼 수 있어야 한다"
    s.close()


def test_관리자_삭제가_중간에_실패하면_하나도_안_지운다(client, 사람들, 관리자로, monkeypatch):
    """반쯤 지워진 계정은 설명할 수 없는 상태가 된다 — 통째로 되돌린다"""
    _중간에_터지게(monkeypatch)
    assert client.delete(f"/api/v1/admin/users/{사람들['나']}").status_code == 500
    _하나도_안_지워졌다(사람들)


def test_이미_배포된_users_표에도_탈퇴일_칸을_붙인다():
    """create_all 은 기존 표의 칸을 안 건드린다. 안 붙이면 배포 직후 users 를
    읽는 모든 요청(로그인 포함)이 'no such column' 으로 깨진다."""
    import inspect as 검사

    from app import main as M
    assert '_add_col_if_missing("users", "withdrawn_at"' in 검사.getsource(M)
