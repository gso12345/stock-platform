"""차단 — 막은 사람의 글·댓글은 내 화면에 안 나오고, 둘 사이에는 댓글·답글·팔로우가 오가지 않는다.

막힌 사람에게 '차단당했다' 고 알리지 않는다. 막기·풀기 자체와 1:1 대화는 test_direct_messages.py 가 본다."""
import pytest


@pytest.fixture
def 둘(마당):
    """가 가 나 를 막기 전 — 서로 팔로우하고, 글과 댓글이 오갔다."""
    가, 나 = 마당.사람("가가"), 마당.사람("나나")
    가.하기(f"/users/{나.번호}/follow")
    나.하기(f"/users/{가.번호}/follow")
    return 가, 나


def _막기(누가, 누구를):
    누가.하기(f"/users/{누구를.번호}/block")


class Test막은_사람의_것이_안_나온다:
    def test_피드_종목토론_모아보기(self, 마당, 둘):
        가, 나 = 둘
        글, 내글 = 나.글쓰기(), 가.글쓰기()
        가.하기(f"/posts/{글['id']}/like")
        가.하기(f"/posts/{글['id']}/save", {"saved": True})
        assert set(가.피드글들()) == {글["id"], 내글["id"]}
        _막기(가, 나)
        assert 가.피드글들() == [내글["id"]]
        assert [g["id"] for g in 가.받기("/KR/005930/posts")["items"]] == [내글["id"]]
        assert 가.받기("/me/likes")["items"] == [] == 가.받기("/me/saved")["items"]
        # 다른 사람의 화면은 그대로다 — 막힌 사람에게도 티 나지 않게 내 글이 보인다
        assert set(마당.손님.피드글들()) == set(나.피드글들()) == {글["id"], 내글["id"]}

        가.하기(f"/users/{나.번호}/block", 방법="DELETE")
        assert set(가.피드글들()) == {글["id"], 내글["id"]}

    def test_댓글과_답글(self, 마당, 둘):
        가, 나 = 둘
        다 = 마당.사람("다다")
        글 = 다.글쓰기()
        나댓글, 다댓글 = 나.댓글쓰기(글["id"], "나의 댓글"), 다.댓글쓰기(글["id"], "다의 댓글")
        나.댓글쓰기(글["id"], "나의 답글", 부모=다댓글["id"])
        가.댓글쓰기(글["id"], "가의 답글", 부모=다댓글["id"])
        _막기(가, 나)
        본것 = 가.받기(f"/posts/{글['id']}/comments")
        assert [(c["content"], [r["content"] for r in c["replies"]]) for c in 본것] == [("다의 댓글", ["가의 답글"])]
        assert len(마당.손님.받기(f"/posts/{글['id']}/comments")) == 2
        assert {c["id"] for c in 나.받기(f"/posts/{글['id']}/comments")} == {나댓글["id"], 다댓글["id"]}

    def test_새_글_알림에도_안_센다(self, 둘):
        가, 나 = 둘
        글 = 가.글쓰기()
        나.글쓰기()
        assert 가.받기("/feed/latest", after=글["id"])["count"] == 1
        _막기(가, 나)
        assert 가.받기("/feed/latest", after=글["id"])["count"] == 0


class Test오가지_않는다:
    @pytest.mark.parametrize("막은쪽", ["가", "나"])
    def test_댓글과_답글은_양쪽_다(self, 마당, 둘, 막은쪽):
        가, 나 = 둘
        다 = 마당.사람("다다")
        가글, 나글, 다글 = 가.글쓰기(), 나.글쓰기(), 다.글쓰기()
        가댓글, 나댓글 = 가.댓글쓰기(다글["id"]), 나.댓글쓰기(다글["id"])
        _막기(*((가, 나) if 막은쪽 == "가" else (나, 가)))
        가.댓글쓰기(나글["id"], 기대=403)
        나.댓글쓰기(가글["id"], 기대=403)
        가.댓글쓰기(다글["id"], 부모=나댓글["id"], 기대=403)
        나.댓글쓰기(다글["id"], 부모=가댓글["id"], 기대=403)
        답 = 나.부르기("POST", f"/posts/{가글['id']}/comments", json={"content": "왜 안 돼"})
        assert "차단" not in 답.json()["detail"], "막힌 사람에게 '차단당했다' 고 알렸다"
        # 다른 사람의 글에는 둘 다 쓸 수 있다
        가.댓글쓰기(다글["id"])
        나.댓글쓰기(다글["id"])

    def test_팔로우가_끊기고_다시_못_한다(self, 둘):
        가, 나 = 둘
        _막기(가, 나)
        for 누구 in (가, 나):
            숫자 = 누구.받기(f"/users/{누구.번호}/profile")
            assert (숫자["follower_count"], 숫자["following_count"]) == (0, 0)
        가.하기(f"/users/{나.번호}/follow", 기대=403)
        나.하기(f"/users/{가.번호}/follow", 기대=403)
        가.하기(f"/users/{나.번호}/block", 방법="DELETE")
        assert 나.하기(f"/users/{가.번호}/follow") == {"followed": True}

    def test_그_사람이_남긴_알림은_사라지고_더_안_쌓인다(self, 둘):
        가, 나 = 둘
        글 = 가.글쓰기()
        나.하기(f"/posts/{글['id']}/like")
        나.댓글쓰기(글["id"])
        assert {n["kind"] for n in 가.받기("/notifications")["items"]} == {"post_like", "comment", "follow"}
        _막기(가, 나)
        assert 가.받기("/notifications")["items"] == [] and 가.받기("/notifications/unread-count")["count"] == 0
        나.하기(f"/posts/{글['id']}/like", {"liked": False})
        나.하기(f"/posts/{글['id']}/like", {"liked": True})
        assert 가.받기("/notifications")["items"] == []

    def test_막기_전에_나눈_댓글은_남는다(self, 마당, 둘):
        가, 나 = 둘
        글 = 가.글쓰기()
        나.댓글쓰기(글["id"], "전에 단 댓글")
        _막기(가, 나)
        assert len(마당.손님.받기(f"/posts/{글['id']}/comments")) == 1
