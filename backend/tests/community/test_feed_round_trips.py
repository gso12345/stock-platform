"""피드 속도 — DB 까지 오가는 횟수(사용자: "피드 성능 개선해줘(글 불러오는 속도가 너무 느려)" · "피드 글 불러오는 속도가 느려").

DB 는 멀리 있어 한 번 오가는 데 0.1초쯤 든다. 글이 늦게 뜨던 까닭의 거의 전부가 이것이었다. 횟수를 하나하나 못 박는다 —
늘리려면 까닭이 있어야 한다. 프로필 사진 원본(base64)은 목록에서 읽지 않는다 — 주소만 싣는다."""
import pytest
from community_lab import 사진
from helpers import 가입동의, 한몸

from app.core import user_memory
from app.models import community as M

C = 한몸("app.api.routes.community")


@pytest.fixture
def 자리(마당):
    """사람 셋(가: 사진·별명, 나: 사진 칸이 빈 글자, 다: 프로필 없음), 글 넷(하나는 투표), 댓글 둘(하나는 지움)"""
    가, 나, 다 = 마당.사람("개미왕"), 마당.사람(), 마당.사람()
    가.하기("/profile/me", {"avatar_url": 사진("얼굴"), "avatar_color": 3}, 200, "PUT")
    with 마당.db() as s:
        s.add(M.UserProfile(user_id=나.번호, avatar_url=""))          # 사진을 지운 사람 — 빈 글자
        s.commit()
    글들 = [가.글쓰기(title="첫 글"), 나.글쓰기(종목="AAPL", 시장="US", title="둘째"),
          가.글쓰기(종목="SCHD", 시장="ETF", title="투표", poll={"question": "뭐 살까", "options": ["가", "나"]}),
          다.글쓰기(종목="TSLA", 시장="US", title="넷째")]
    나.댓글쓰기(글들[0]["id"], "댓글")
    나.하기(f"/comments/{나.댓글쓰기(글들[0]['id'], '지움')['id']}", 방법="DELETE", 기대=204)
    나.하기(f"/posts/{글들[2]['id']}/poll/vote", {"option_index": 1})
    user_memory.잊기()         # 막 가입한 뒤 3초는 사람을 안 들고 있는다(core/user_memory) — 그 시간이 지난 것으로 친다
    return 가, 나, 다, [g["id"] for g in 글들]


class Test왕복:
    """기대하는 수 — (서버가 들고 있지 않을 때, 들고 있을 때). 로그인한 사람은 users 를 한 번 묻는다(1분에 한 번)."""

    @pytest.mark.parametrize("길, 처음, 다음", [
        ("/feed", 2, 0),                           # 글(글쓴이·댓글 수·전체 수까지) + 투표
        ("/KR/005930/posts", 1, 0),                # 투표가 달린 글이 없다
        ("/TSLA없음", None, None),
    ])
    def test_손님(self, 마당, 자리, 왕복, 길, 처음, 다음):
        if 처음 is None:
            길, 처음, 다음 = "/US/ZZZZ/posts", 1, 0      # 글이 없는 종목(대부분)도 담아 둔다
        마당.손님.받기(길)
        assert len(왕복) <= 처음, [q[:80] for q in 왕복]
        왕복.clear()
        마당.손님.받기(길)
        assert len(왕복) == 다음, [q[:80] for q in 왕복]

    def test_로그인한_사람은_덧칠_둘을_더한다(self, 마당, 자리, 왕복):
        _, 나, *_ = 자리
        마당.손님.피드()
        왕복.clear()
        나.피드()
        assert len(왕복) <= 3, "사람 확인 + 좋아요·저장·차단·숫자 + 투표"
        왕복.clear()
        나.피드()
        assert len(왕복) <= 2 and not any(" users" in q for q in 왕복), "1분 안에 또 물었다"
        왕복.clear()
        나.받기("/KR/005930/posts")
        assert len(왕복) <= 2, "글 + 덧칠(투표 글이 없다)"

    def test_글_하나와_댓글(self, 마당, 자리, 왕복):
        가, 나, _, 글 = 자리
        나.피드()                                            # 사람을 들고 있게 한 뒤
        왕복.clear()
        나.받기(f"/posts/{글[0]}")
        assert len(왕복) == 1, "글·좋아요·저장·팔로우를 한 번에"
        왕복.clear()
        나.받기(f"/posts/{글[2]}")
        assert len(왕복) == 2, "투표가 달린 글만 하나 더"
        왕복.clear()
        나.받기(f"/posts/{글[0]}/comments")
        assert len(왕복) == 2, "댓글 + 내 것"
        왕복.clear()
        가.받기(f"/posts/{글[0]}/comments")
        assert len(왕복) == 2, "사람 확인 + 내 것 — 댓글은 들고 있던 것"

    @pytest.mark.parametrize("길, 수", [
        ("/users/{가}/profile", 1), ("/users/{가}/followers", 1), ("/users/{가}/following", 1), ("/users/{가}/activity", 2),
        ("/notifications", 1), ("/notifications/unread-count", 1), ("/notifications/settings", 1), ("/profile/me", 1),
        ("/me/posts", 1), ("/me/likes", 1), ("/me/saved", 1), ("/feed?following=true", 1), ("/feed/latest?after=0", 3),
    ])
    def test_나머지_화면(self, 자리, 왕복, 길, 수):
        가, 나, *_ = 자리
        나.받기("/notifications/unread-count")                # 사람을 들고 있게 한 뒤
        왕복.clear()
        나.받기(길.format(가=가.번호))
        assert len(왕복) <= 수, [q[:90] for q in 왕복]

    def test_쓰는_길은_늘_DB_에_묻는다(self, 자리, 왕복):
        """정지된 계정이 1분 동안 글을 더 쓸 수 있으면 안 된다."""
        _, 나, _, 글 = 자리
        나.피드()
        왕복.clear()
        나.하기(f"/posts/{글[0]}/like")
        assert any("FROM users" in q for q in 왕복)

    def test_응답을_한_칸씩_다시_훑지_않는다(self, 마당, 자리, monkeypatch):
        """돌려준 사전을 FastAPI 가 jsonable_encoder 로 다시 훑던 값 — 들고 있던 것을 보낼 때 CPU 의 절반 가까이"""
        import fastapi.routing as 길
        불림: list = []
        진짜 = 길.jsonable_encoder
        monkeypatch.setattr(길, "jsonable_encoder", lambda *a, **k: 불림.append(1) or 진짜(*a, **k))
        마당.손님.피드(); 마당.손님.피드(); 마당.손님.받기("/KR/005930/posts"); 마당.손님.받기(f"/posts/{자리[3][0]}/comments")
        assert 불림 == []

    def test_프로필_사진_원본을_안_읽는다(self, 마당, 자리, 왕복):
        마당.손님.피드()
        마당.손님.받기(f"/posts/{자리[3][0]}/comments")
        for q in 왕복:
            앞 = q.split("FROM")[0]
            assert "user_profiles.avatar_url" not in 앞 or "CASE" in 앞, f"사진 원본을 읽었다: {q[:200]}"


class Test나오는_값:
    def test_이름_사진_댓글_투표(self, 마당, 자리):
        가, 나, 다, 번호 = 자리
        글 = {g["id"]: g for g in 마당.손님.피드()}
        첫, 둘, 투표, 넷 = (글[i] for i in 번호)
        assert 첫["username"] == "개미왕" and 첫["avatar_color"] == 3
        assert 첫["avatar_url"].startswith(f"/community/users/{가.번호}/avatar?v=")
        assert 둘["username"] == f"투자자 {나.번호}" and 둘["avatar_url"] is None and 둘["avatar_color"] == 0, \
            "사진 칸이 빈 글자면 사진이 없는 것이다"
        assert 넷["username"] == f"투자자 {다.번호}" and 넷["avatar_url"] is None, "프로필이 없는 사람도 이름으로"
        assert 첫["comment_count"] == 1, "지운 댓글까지 셌다"
        assert 투표["poll"]["counts"] == [0, 1] and 투표["poll"]["total"] == 1
        assert "is_following" not in 첫, "안 묻는 값을 False 로 실으면 거짓말이다"

    def test_로그인하면_내_것이_덧칠된다(self, 자리):
        _, 나, _, 번호 = 자리
        글 = {g["id"]: g for g in 나.피드()}
        assert 글[번호[1]]["is_mine"] is True and 글[번호[0]]["is_mine"] is False
        assert 글[번호[2]]["poll"]["my_vote"] == 1

    def test_전체_개수는_쪽과_상관없이(self, 마당, 자리):
        한쪽 = 마당.손님.받기("/feed", limit=1)
        assert 한쪽["total"] == 4 and len(한쪽["items"]) == 1
        assert 마당.손님.받기("/feed", page=100_000, limit=1) == {"total": 4, "page": 100_000, "items": []}

    def test_팔로잉만(self, 마당, 자리):
        가, 나, 다, 번호 = 자리
        assert 나.피드(following=True) == []
        나.하기(f"/users/{가.번호}/follow")
        assert 나.피드글들(following=True) == [번호[2], 번호[0]]
        assert 나.피드글들(following=True, market="KR") == [번호[0]] == 나.피드글들(following=True, q="첫 글")
        assert len(다.피드(following=True)) == 0
        assert len(마당.손님.피드(following=True)) == 4, "로그인 안 했으면 전체"
        assert 나.받기(f"/posts/{번호[0]}")["is_following"] is True
        assert 다.받기(f"/posts/{번호[0]}")["is_following"] is False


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


def test_가입하고_로그인해서_글을_쓴다(마당):
    """토큰을 손으로 만들지 않고 처음부터 끝까지."""
    from app.api.routes import auth as A
    A.limiter._storage.reset()
    가 = 마당.사람()
    가.손.request("POST", "/api/v1/auth/register", json={
        "username": 가.아이디 + "b", "password": "Passw0rd!23", "email": f"{가.아이디}@example.com", **가입동의})
    토큰 = 가.손.request("POST", "/api/v1/auth/login",
                     json={"username": 가.아이디 + "b", "password": "Passw0rd!23"}).json()["access_token"]
    r = 가.손.request("POST", "/api/v1/community/KR/005930/posts", json={"title": "글쓰기 확인", "body": "본문"},
                    headers={"Authorization": f"Bearer {토큰}"})
    assert r.status_code == 201, r.text[:200]
    assert 마당.손님.피드글들() == [r.json()["id"]]
