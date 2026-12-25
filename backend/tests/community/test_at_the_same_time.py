"""같은 순간에 누르기 — 여럿이 한 글을, 한 사람이 두 번, 지우는 것과 쓰는 것이 겹칠 때.

PostgreSQL 에서만 뜻이 있다(SQLite 는 쓰기를 하나씩 세운다). LAB_DATABASE_URL 이 있을 때만 돈다(community_lab.마당DB).
요청마다 다른 실에서 서버를 부르므로 DB 안에서 정말로 겹친다."""
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest
from community_lab import 사진
from sqlalchemy import text

from app.models import community as M

pytestmark = pytest.mark.skipif(not os.getenv("LAB_DATABASE_URL"), reason="PostgreSQL 이 있어야 한다")

판수 = int(os.getenv("LAB_ROUNDS", 12))            # 한 번으로는 안 겹칠 수 있다


def _한꺼번에(*일들) -> list:
    """모두 준비된 뒤에 같이 시작한다."""
    문 = threading.Barrier(len(일들))

    def 하나(일):
        문.wait()
        return 일()
    with ThreadPoolExecutor(len(일들)) as 풀:
        return list(풀.map(하나, 일들))


def _코드들(답들) -> Counter:
    return Counter(r.status_code for r in 답들)


@pytest.fixture(autouse=True)
def _제한_끄기(monkeypatch):
    """1분에 몇 번까지라는 제한은 여기서 볼 것이 아니다."""
    from app.api.routes.community._common import limiter
    from app.main import app
    for 제한 in (limiter, app.state.limiter):
        monkeypatch.setattr(제한, "enabled", False)


@pytest.fixture
def 셋(마당):
    return [마당.사람(x) for x in "가나다"]


def _센것(마당, 표: str, 칸: str, 번호: int) -> int:
    with 마당.db() as s:
        return s.execute(text(f"SELECT COUNT(*) FROM {표} WHERE {칸} = :i"), {"i": 번호}).scalar()


class Test좋아요:
    @pytest.mark.parametrize("무엇", ["글", "댓글"])
    def test_셋이_같이_누르면_셋(self, 마당, 셋, 무엇):
        for _ in range(판수):
            글 = 셋[0].글쓰기()
            번호, 길 = 글["id"], f"/posts/{글['id']}/like"
            if 무엇 == "댓글":
                번호 = 셋[0].댓글쓰기(글["id"])["id"]
                길 = f"/comments/{번호}/like"
            답들 = _한꺼번에(*[lambda u=u: u.부르기("POST", 길, json={"liked": True}) for u in 셋])
            assert _코드들(답들) == {200: 3}
            모델 = M.StockPost if 무엇 == "글" else M.StockComment
            with 마당.db() as s:
                assert s.get(모델, 번호).like_count == 3
            assert max(r.json()["like_count"] for r in 답들) == 3

    @pytest.mark.parametrize("무엇", ["글", "댓글"])
    def test_한_사람이_두_번(self, 마당, 셋, 무엇):
        가, 나, _ = 셋
        for _ in range(판수):
            글 = 가.글쓰기()
            번호 = 글["id"] if 무엇 == "글" else 가.댓글쓰기(글["id"])["id"]
            길 = f"/{'posts' if 무엇 == '글' else 'comments'}/{번호}/like"
            표, 칸 = ("stock_post_likes", "post_id") if 무엇 == "글" else ("stock_comment_likes", "comment_id")
            답들 = _한꺼번에(*[lambda: 나.부르기("POST", 길, json={"liked": True})] * 4)
            assert _코드들(답들) == {200: 4} and {r.json()["liked"] for r in 답들} == {True}
            assert _센것(마당, 표, 칸, 번호) == 1
            assert 나.부르기("POST", 길, json={"liked": True}).json()["like_count"] == 1
            # 켜고 끄는 것이 겹쳐도 수와 줄이 어긋나지 않는다
            답들 = _한꺼번에(*[lambda 켬=켬: 나.부르기("POST", 길, json={"liked": 켬}) for 켬 in (True, False, True, False)])
            assert _코드들(답들) == {200: 4}
            남은 = _센것(마당, 표, 칸, 번호)
            assert 나.부르기("POST", 길, json={"liked": bool(남은)}).json()["like_count"] == 남은


def test_투표를_두_번(마당, 셋):
    가, 나, 다 = 셋
    for _ in range(판수):
        글 = 가.글쓰기(poll={"question": "뭐", "options": ["가", "나"]})
        길 = f"/posts/{글['id']}/poll/vote"
        답들 = _한꺼번에(*[lambda u=u, i=i: u.부르기("POST", 길, json={"option_index": i})
                        for u, i in ((나, 0), (나, 1), (나, 0), (다, 1))])
        assert _코드들(답들) == {200: 4}
        assert _센것(마당, "stock_post_poll_votes", "post_id", 글["id"]) == 2


@pytest.mark.parametrize("길, 몸, 표", [
    ("/posts/{글}/save", {"saved": True}, "stock_post_saves"),
    ("/users/{사람}/follow", None, "user_follows"),
    ("/users/{사람}/block", None, "user_blocks"),
])
def test_저장_팔로우_차단을_두_번(마당, 길, 몸, 표):
    for _ in range(판수):
        가, 나 = 마당.사람(), 마당.사람()
        글 = 가.글쓰기()
        주소 = 길.format(글=글["id"], 사람=가.번호)
        답들 = _한꺼번에(*[lambda: 나.부르기("POST", 주소, **({"json": 몸} if 몸 else {}))] * 3)
        assert _코드들(답들) == {200: 3}, [r.text[:120] for r in 답들]
        with 마당.db() as s:
            assert s.execute(text(f"SELECT COUNT(*) FROM {표}")).scalar() <= 1
            s.execute(text(f"DELETE FROM {표}"))
            s.commit()


def test_신고를_두_번(마당, 셋):
    가, 나, _ = 셋
    for _ in range(판수):
        글 = 가.글쓰기()
        답들 = _한꺼번에(*[lambda: 나.부르기("POST", f"/posts/{글['id']}/report", json={"reason": "광고"})] * 3)
        assert set(_코드들(답들)) <= {201, 409}, [r.text[:120] for r in 답들]


class Test지우는_것과_겹칠_때:
    """지우는 동안 누가 좋아요를 누르거나 댓글을 단다. 어느 쪽이 먼저든 500 이 없고, 지운 글에 딸린 줄이 남지 않는다."""

    def test_글(self, 마당, 셋):
        가, 나, 다 = 셋
        for _ in range(판수):
            글 = 가.글쓰기(images=[사진()], poll={"question": "뭐", "options": ["가", "나"]})
            댓글 = 나.댓글쓰기(글["id"])
            p = f"/posts/{글['id']}"
            답들 = _한꺼번에(
                lambda: 가.부르기("DELETE", f"/KR/005930{p}"),
                lambda: 나.부르기("POST", p + "/like", json={"liked": True}),
                lambda: 나.부르기("POST", p + "/comments", json={"content": "댓글"}),
                lambda: 다.부르기("POST", p + "/save", json={"saved": True}),
                lambda: 다.부르기("POST", p + "/poll/vote", json={"option_index": 1}),
                lambda: 다.부르기("POST", p + "/report", json={"reason": "광고"}),
                lambda: 다.부르기("POST", p + "/comments", json={"content": "답글", "parent_id": 댓글["id"]}),
                lambda: 다.부르기("POST", f"/comments/{댓글['id']}/like", json={"liked": True}),
                lambda: 가.부르기("POST", f"/comments/{댓글['id']}/report", json={"reason": "욕설"}))
            assert 답들[0].status_code == 204, 답들[0].text[:200]
            assert set(_코드들(답들[1:])) <= {200, 201, 404}, [r.text[:120] for r in 답들]
            for 표 in ("stock_comments", "stock_post_likes", "stock_post_saves", "stock_post_poll_votes", "stock_post_images",
                      "reports", "notifications"):
                assert _센것(마당, 표, "post_id", 글["id"]) == 0, 표

    def test_댓글(self, 마당, 셋):
        가, 나, 다 = 셋
        for _ in range(판수):
            글 = 가.글쓰기()
            댓글 = 나.댓글쓰기(글["id"])
            답들 = _한꺼번에(
                lambda: 나.부르기("DELETE", f"/comments/{댓글['id']}"),
                lambda: 다.부르기("POST", f"/comments/{댓글['id']}/like", json={"liked": True}),
                lambda: 다.부르기("POST", f"/posts/{글['id']}/comments", json={"content": "답글", "parent_id": 댓글["id"]}),
                lambda: 다.부르기("POST", f"/comments/{댓글['id']}/report", json={"reason": "욕설"}))
            assert 답들[0].status_code == 204, 답들[0].text[:200]
            assert set(_코드들(답들[1:])) <= {200, 201, 404}, [r.text[:120] for r in 답들]
            assert _센것(마당, "stock_comments", "post_id", 글["id"]) == 0

    def test_둘이_같이_지운다(self, 마당, 셋):
        가, 관리자 = 셋[0], 마당.사람(관리자=True)
        for _ in range(판수):
            글 = 가.글쓰기()
            답들 = _한꺼번에(lambda: 가.부르기("DELETE", f"/KR/005930/posts/{글['id']}"),
                           lambda: 관리자.부르기("DELETE", f"/api/v1/admin/community/posts/{글['id']}"))
            assert set(_코드들(답들)) <= {204, 404} and _코드들(답들)[204] >= 1, [r.text[:120] for r in 답들]


def test_다섯째_신고가_둘(마당):
    """마지막 두 사람이 같이 신고해도 가려진다."""
    for _ in range(6):
        글 = 마당.사람().글쓰기()
        신고자들 = [마당.사람() for _ in range(5)]
        for u in 신고자들[:3]:
            u.하기(f"/posts/{글['id']}/report", {"reason": "광고"}, 201)
        _한꺼번에(*[lambda u=u: u.하기(f"/posts/{글['id']}/report", {"reason": "광고"}, 201) for u in 신고자들[3:]])
        with 마당.db() as s:
            assert s.get(M.StockPost, 글["id"]).is_blinded, "둘이 같이 신고했더니 서로 못 보고 지나갔다"


def test_처음_프로필을_두_번_만든다(마당):
    """프로필 줄이 없는 사람이 별명을 두 번 저장 — 한 줄만 생긴다."""
    for _ in range(판수):
        가 = 마당.사람()
        답들 = _한꺼번에(*[lambda: 가.부르기("PUT", "/profile/me", json={"nickname": "별명"})] * 3)
        assert _코드들(답들) == {200: 3}, [r.text[:150] for r in 답들]
        assert _센것(마당, "user_profiles", "user_id", 가.번호) == 1
