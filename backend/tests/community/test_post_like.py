"""좋아요·투표·저장 — 두 번 눌려도, 여럿이 동시에 눌러도 수가 맞게.

"로그아웃하고 다시 로그인하면 중복으로 좋아요 누를 수 있어" — 좋아요는 뒤집기라, 화면이 들고 있는 '지금 눌려 있나' 가 틀리면
누르는 순간 뜻과 반대로 움직인다. 그래서 화면은 켤지 끌지(liked)를 함께 보내고 서버는 그대로 맞춘다.

수는 읽어서 1을 더해 다시 적지 않는다. 셋이 동시에 누르면 셋 다 같은 수를 읽어 1만 는다 — DB 안에서 더한다."""
import pytest
from sqlalchemy import text

from app.api.routes.community import reactions


@pytest.fixture
def 판(마당):
    가, 나 = 마당.사람("가"), 마당.사람("나")
    글 = 가.글쓰기(poll={"question": "뭐 살까", "options": ["가", "나", "다"]})
    댓글 = 가.댓글쓰기(글["id"])
    return 가, 나, 글, 댓글


def _길(무엇: str, 판) -> str:
    _, _, 글, 댓글 = 판
    return f"/posts/{글['id']}/like" if 무엇 == "글" else f"/comments/{댓글['id']}/like"


@pytest.mark.parametrize("무엇", ["글", "댓글"])
class Test좋아요:
    def test_누르고_끄고(self, 판, 무엇):
        가, 나, *_ = 판
        길 = _길(무엇, 판)
        assert 나.하기(길) == {"liked": True, "like_count": 1}
        assert 가.하기(길) == {"liked": True, "like_count": 2}
        assert 나.하기(길) == {"liked": False, "like_count": 1}

    def test_켤지_끌지를_보내면_몇_번을_눌러도_그대로(self, 판, 무엇):
        _, 나, *_ = 판
        길 = _길(무엇, 판)
        assert [나.하기(길, {"liked": True}) for _ in range(3)] == [{"liked": True, "like_count": 1}] * 3
        assert [나.하기(길, {"liked": False}) for _ in range(3)] == [{"liked": False, "like_count": 0}] * 3

    def test_수는_DB_안에서_더한다(self, 판, 무엇, 왕복):
        """읽은 수에 1을 더해 적으면(UPDATE … SET like_count = 3) 동시에 누른 것이 사라진다."""
        판[1].하기(_길(무엇, 판))
        고침 = [q for q in 왕복 if q.startswith("UPDATE stock_")]
        assert len(고침) == 1 and "COALESCE(like_count, 0) + " in 고침[0], 고침

    def test_이미_있는_줄은_다시_안_들어간다(self, 마당, 판, 무엇):
        """화면이 '안 눌렀다' 고 알고 있어도, 같은 순간에 두 번 와도 한 사람에 한 줄."""
        _, 나, 글, 댓글 = 판
        표, 칸, 번호 = (("stock_post_likes", "post_id", 글["id"]) if 무엇 == "글"
                    else ("stock_comment_likes", "comment_id", 댓글["id"]))
        나.하기(_길(무엇, 판), {"liked": True})
        with 마당.db() as s:
            assert s.execute(text(f"INSERT INTO {표} ({칸}, user_id) VALUES (:t, :u) ON CONFLICT DO NOTHING"),
                             {"t": 번호, "u": 나.번호}).rowcount == 0

    def test_수가_음수로_안_내려간다(self, 마당, 판, 무엇):
        _, 나, 글, 댓글 = 판
        나.하기(_길(무엇, 판))
        with 마당.db() as s:                                  # 예전에 어긋난 수
            s.execute(text(f"UPDATE {'stock_posts' if 무엇 == '글' else 'stock_comments'} SET like_count = 0"))
            s.commit()
        assert 나.하기(_길(무엇, 판)) == {"liked": False, "like_count": 0}

    def test_어긋난_수를_서버가_뜰_때_맞춘다(self, 마당, 판, 무엇):
        가, 나, 글, 댓글 = 판
        가.하기(_길(무엇, 판)); 나.하기(_길(무엇, 판))
        표, 번호 = ("stock_posts", 글["id"]) if 무엇 == "글" else ("stock_comments", 댓글["id"])
        with 마당.db() as s:
            s.execute(text(f"UPDATE {표} SET like_count = 1"))
            s.commit()
        assert reactions.좋아요수_맞추기() == 1
        with 마당.db() as s:
            assert s.execute(text(f"SELECT like_count FROM {표} WHERE id = :i"), {"i": 번호}).scalar() == 2
        assert reactions.좋아요수_맞추기() == 0, "맞는 줄은 안 건드린다"

    def test_알림은_새로_누른_때만(self, 판, 무엇):
        가, 나, *_ = 판
        길 = _길(무엇, 판)
        종류 = "post_like" if 무엇 == "글" else "comment_like"
        for _ in range(5):
            나.하기(길)
        assert [n["kind"] for n in 가.받기("/notifications")["items"]] == [종류], "껐다 켤 때마다 쌓였다"
        가.하기(길)
        assert len(가.받기("/notifications")["items"]) == 1, "내가 누른 것을 나에게 알렸다"

    def test_없는_것은_404(self, 판, 무엇):
        _, 나, *_ = 판
        길 = "/posts/99999999/like" if 무엇 == "글" else "/comments/99999999/like"
        나.하기(길, 기대=404)
        나.하기(길, {"liked": False}, 404)

    def test_로그인해야_한다(self, 마당, 판, 무엇):
        마당.손님.하기(_길(무엇, 판), 기대=401)


class Test누른_것이_화면마다_같다:
    def test_글(self, 마당, 판):
        가, 나, 글, _ = 판
        for 누구 in (가, 나, 마당.손님):
            누구.피드()                                       # 서버가 들고 있게 한 뒤에 누른다
        나.하기(f"/posts/{글['id']}/like")
        for 길 in ("/feed", "/KR/005930/posts"):
            assert [(g["liked"], g["like_count"]) for g in 나.받기(길)["items"]] == [(True, 1)], 길
            assert [(g["liked"], g["like_count"]) for g in 가.받기(길)["items"]] == [(False, 1)], 길
            assert [g["liked"] for g in 마당.손님.받기(길)["items"]] == [False], 길
        assert 나.받기(f"/posts/{글['id']}")["liked"] is True and 가.받기(f"/posts/{글['id']}")["liked"] is False

    def test_댓글(self, 마당, 판):
        가, 나, 글, 댓글 = 판
        길 = f"/posts/{글['id']}/comments"
        답글 = 나.댓글쓰기(글["id"], "답글", 부모=댓글["id"])
        마당.손님.받기(길)
        나.하기(f"/comments/{댓글['id']}/like")
        나.하기(f"/comments/{답글['id']}/like")
        for 누구, 눌렀나 in ((나, True), (가, False), (마당.손님, False)):
            (c,) = 누구.받기(길)
            assert (c["liked"], c["like_count"], c["replies"][0]["liked"], c["replies"][0]["like_count"]) == (눌렀나, 1, 눌렀나, 1)
        assert (나.받기(길)[0]["is_mine"], 나.받기(길)[0]["replies"][0]["is_mine"]) == (False, True)

    def test_인기순은_좋아요가_많은_댓글부터(self, 마당, 판):
        가, 나, 글, 첫 = 판
        둘 = 가.댓글쓰기(글["id"], "둘째")
        셋 = 가.댓글쓰기(글["id"], "셋째")
        길 = f"/posts/{글['id']}/comments"
        가.하기(f"/comments/{셋['id']}/like"); 나.하기(f"/comments/{셋['id']}/like"); 나.하기(f"/comments/{둘['id']}/like")
        assert [c["id"] for c in 마당.손님.받기(길, sort="popular")] == [셋["id"], 둘["id"], 첫["id"]]
        assert [c["id"] for c in 마당.손님.받기(길)] == [첫["id"], 둘["id"], 셋["id"]]


class Test투표:
    def test_고르고_바꾼다(self, 마당, 판):
        가, 나, 글, _ = 판
        길 = f"/posts/{글['id']}/poll/vote"
        assert 나.하기(길, {"option_index": 2}) == {"total": 1, "counts": [0, 0, 1], "my_vote": 2}
        assert 가.하기(길, {"option_index": 0}) == {"total": 2, "counts": [1, 0, 1], "my_vote": 0}
        assert 나.하기(길, {"option_index": 0}) == {"total": 2, "counts": [2, 0, 0], "my_vote": 0}
        assert 나.하기(길, {"option_index": 0})["total"] == 2, "같은 것을 또 눌렀는데 표가 늘었다"
        assert 나.피드()[0]["poll"] == {"question": "뭐 살까", "options": ["가", "나", "다"],
                                       "counts": [2, 0, 0], "total": 2, "my_vote": 0}
        assert 마당.손님.받기(f"/posts/{글['id']}")["poll"]["my_vote"] is None

    def test_같은_순간에_두_번_넣어도_한_표(self, 판, monkeypatch):
        """고칠 줄이 없어서 넣으려는 사이에 다른 요청이 먼저 넣은 경우 — 예전에는 유일 제약에 걸려 500 이었다."""
        _, 나, 글, _ = 판
        길 = f"/posts/{글['id']}/poll/vote"
        나.하기(길, {"option_index": 0})                         # 먼저 들어간 표
        진짜, 고침 = reactions.text, []

        def 첫고침은_헛돈다(sql):
            if sql.startswith("UPDATE stock_post_poll_votes"):
                고침.append(sql)
                return 진짜(sql + " AND 1 = 0")
            return 진짜(sql)
        monkeypatch.setattr(reactions, "text", 첫고침은_헛돈다)
        assert 나.하기(길, {"option_index": 1})["total"] == 1, "두 줄이 됐다"
        assert len(고침) == 1

    @pytest.mark.parametrize("몇째", [-1, 3, 99])
    def test_없는_보기는_안_된다(self, 판, 몇째):
        _, 나, 글, _ = 판
        나.하기(f"/posts/{글['id']}/poll/vote", {"option_index": 몇째}, 400)

    def test_투표가_없는_글(self, 판):
        가, 나, *_ = 판
        나.하기(f"/posts/{가.글쓰기()['id']}/poll/vote", {"option_index": 0}, 400)


class Test저장:
    def test_저장하고_푼다_나만_안다(self, 마당, 판):
        가, 나, 글, _ = 판
        길 = f"/posts/{글['id']}/save"
        assert [나.하기(길, {"saved": True}) for _ in range(2)] == [{"saved": True}] * 2
        assert 나.피드()[0]["saved"] is True and 나.받기(f"/posts/{글['id']}")["saved"] is True
        for 누구 in (가, 마당.손님):
            assert 누구.피드()[0]["saved"] is False
        assert 가.받기("/notifications")["items"] == []
        assert 나.하기(길, {"saved": False}) == {"saved": False}
        assert 나.피드()[0]["saved"] is False

    def test_없는_글과_로그인_안_한_사람(self, 마당, 판):
        _, 나, 글, _ = 판
        나.하기("/posts/99999999/save", {"saved": True}, 404)
        마당.손님.하기(f"/posts/{글['id']}/save", {"saved": True}, 401)


class Test모아_보기:
    def test_내_글_좋아요한_글_저장한_글(self, 마당):
        가, 나 = 마당.사람("가"), 마당.사람("나")
        글들 = [가.글쓰기(title=f"글{i}") for i in range(3)]
        내글 = 나.글쓰기(title="내 글")
        for i in (2, 0):                                      # 오래된 글을 나중에 눌렀다
            나.하기(f"/posts/{글들[i]['id']}/like")
            나.하기(f"/posts/{글들[i]['id']}/save", {"saved": True})
        assert [g["title"] for g in 나.받기("/me/posts")["items"]] == ["내 글"]
        for 어느것 in ("likes", "saved"):
            본것 = 나.받기(f"/me/{어느것}")
            assert [g["title"] for g in 본것["items"]] == ["글0", "글2"], "방금 누른 것이 맨 위여야 한다"
            assert 본것["total"] == 2 and all(g["liked"] and g["saved"] for g in 본것["items"])
        assert 가.받기("/me/likes")["items"] == [] and 가.받기("/me/posts")["total"] == 3
        assert 나.받기("/me/likes", limit=1, page=2)["items"][0]["title"] == "글2"
        assert 나.받기("/me/likes", limit=1, page=9) == {"total": 2, "page": 9, "items": []}
        assert set(내글) == set(나.받기("/me/posts")["items"][0]) | {"is_following"}, "피드와 꼴이 다르다"

    def test_로그인해야_본다(self, 마당):
        for 어느것 in ("posts", "likes", "saved"):
            마당.손님.받기(f"/me/{어느것}", 기대=401)
        마당.사람().받기("/me/messages", 기대=422)
