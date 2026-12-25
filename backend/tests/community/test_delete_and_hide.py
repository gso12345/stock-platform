"""지우기와 가리기 — 글쓴이가, 관리자가, 신고가 모여서.

외래키를 켜고 돌린다(community_lab). 가리키는 것(신고·알림·좋아요·저장·답글 …)이 하나라도 남으면 삭제가 통째로 막히는데,
SQLite 는 기본으로 외래키를 안 봐서 그냥 돌리면 드러나지 않는다.

가린 글은 목록에서만 빠지면 안 된다. 주소를 알면 읽히고 좋아요·댓글이 달리면 가려도 가려지지 않은 것이다 — 닿는 길을 모두
한곳에서 본다."""
from datetime import timedelta

import pytest
from community_lab import 사진
from sqlalchemy import text

from app.api.routes.community import reports
from app.models import community as M

관리 = "/api/v1/admin"


def _잔뜩달기(마당, 글쓴이) -> tuple[dict, dict, dict]:
    """글 하나에 달릴 수 있는 것을 모두 단다 → (글, 댓글, 답글)."""
    나, 다 = 마당.사람("나"), 마당.사람("다")
    글 = 글쓴이.글쓰기(images=[사진("가"), 사진("나")], poll={"question": "뭐 살까", "options": ["가", "나"]})
    댓글 = 나.댓글쓰기(글["id"], "댓글")
    답글 = 다.댓글쓰기(글["id"], "답글", 부모=댓글["id"])
    글쓴이.댓글쓰기(글["id"], "답글의 답글", 부모=답글["id"])
    for 누구 in (나, 다):
        누구.하기(f"/posts/{글['id']}/like")
        누구.하기(f"/posts/{글['id']}/save", {"saved": True})
        누구.하기(f"/posts/{글['id']}/poll/vote", {"option_index": 1})
        누구.하기(f"/posts/{글['id']}/report", {"reason": "광고"}, 201)
    글쓴이.하기(f"/comments/{댓글['id']}/like")
    나.하기(f"/comments/{답글['id']}/like")
    다.하기(f"/comments/{댓글['id']}/report", {"reason": "욕설"}, 201)
    나.하기(f"/comments/{답글['id']}/report", {"reason": "욕설"}, 201)
    return 글, 댓글, 답글


#: 글이나 댓글을 가리키는 표와 칸
_가리키는것 = [("stock_comments", "post_id"), ("stock_post_likes", "post_id"), ("stock_post_saves", "post_id"),
            ("stock_post_poll_votes", "post_id"), ("stock_post_images", "post_id"), ("reports", "post_id"),
            ("notifications", "post_id")]


def _남은것(마당, 글: int) -> list[str]:
    with 마당.db() as s:
        return [표 for 표, 칸 in _가리키는것
                if s.execute(text(f"SELECT COUNT(*) FROM {표} WHERE {칸} = :p"), {"p": 글}).scalar()]


def test_표에_있는_것을_모두_본다():
    """글을 가리키는 표가 새로 생기면 여기에도, 지우기(removal.py)에도 넣어야 한다."""
    from app.api.routes.community import removal
    from app.db.database import Base
    글을가리킴 = {(t.name, c.name) for t in Base.metadata.tables.values() for c in t.columns
               if any(f.target_fullname == "stock_posts.id" for f in c.foreign_keys)}
    assert 글을가리킴 == set(_가리키는것)
    댓글을가리킴 = {t.name for t in Base.metadata.tables.values() for c in t.columns
                if any(f.target_fullname == "stock_comments.id" for f in c.foreign_keys)}
    for 표 in {표 for 표, _ in 글을가리킴}:
        assert f"DELETE FROM {표} " in " ".join(removal._글_지우는문장), 표
    for 표 in 댓글을가리킴:
        assert f"DELETE FROM {표} " in " ".join(removal._댓글_지우는문장), 표


class Test지우기:
    def test_신고가_붙은_글도_글쓴이가_지운다(self, 마당):
        가 = 마당.사람("가")
        글, _, _ = _잔뜩달기(마당, 가)
        assert len(_남은것(마당, 글["id"])) == len(_가리키는것), "준비가 덜 됐다"
        가.지우기(글)
        assert _남은것(마당, 글["id"]) == []
        assert 마당.손님.부르기("GET", f"/posts/{글['id']}").status_code == 404
        assert 마당.손님.피드() == []

    def test_관리자_화면에서도(self, 마당):
        가, 관리자 = 마당.사람("가"), 마당.사람(관리자=True)
        글, _, _ = _잔뜩달기(마당, 가)
        관리자.하기(f"{관리}/community/posts/{글['id']}", 방법="DELETE", 기대=204)
        assert _남은것(마당, 글["id"]) == [] and 마당.손님.피드() == []
        관리자.하기(f"{관리}/community/posts/{글['id']}", 방법="DELETE", 기대=404)

    def test_신고가_붙은_댓글과_그_아래_답글(self, 마당):
        가 = 마당.사람("가")
        글, 댓글, 답글 = _잔뜩달기(마당, 가)
        나 = next(u for u in [마당.사람(관리자=True)])
        나.하기(f"/comments/{댓글['id']}", 방법="DELETE", 기대=204)
        assert 마당.손님.받기(f"/posts/{글['id']}/comments") == []
        with 마당.db() as s:
            assert s.query(M.StockComment).filter(M.StockComment.post_id == 글["id"]).count() == 0
            assert s.query(M.Report).filter(M.Report.comment_id.in_([댓글["id"], 답글["id"]])).count() == 0
        assert 마당.손님.받기(f"/posts/{글['id']}")["comment_count"] == 0

    def test_관리자_화면에서_댓글을_지우면_정말로_없어진다(self, 마당):
        가, 관리자 = 마당.사람("가"), 마당.사람(관리자=True)
        글, 댓글, _ = _잔뜩달기(마당, 가)
        관리자.하기(f"{관리}/community/comments/{댓글['id']}", 방법="DELETE", 기대=204)
        assert 마당.손님.받기(f"/posts/{글['id']}/comments") == []
        with 마당.db() as s:
            assert s.get(M.StockComment, 댓글["id"]) is None

    def test_남의_것은_못_지운다(self, 마당):
        가, 나 = 마당.사람("가"), 마당.사람("나")
        글 = 가.글쓰기()
        댓글 = 가.댓글쓰기(글["id"])
        나.지우기(글, 기대=403)
        나.하기(f"/comments/{댓글['id']}", 방법="DELETE", 기대=403)
        assert 마당.손님.피드글들() == [글["id"]]

    def test_다른_종목_주소로는_안_된다(self, 마당):
        가 = 마당.사람()
        글 = 가.글쓰기(종목="AAPL", 시장="US")
        가.지우기({**글, "symbol": "TSLA"}, 기대=404)
        가.고치기({**글, "market": "KR"}, 기대=404)
        가.지우기({**글, "symbol": "aapl"})                          # 대소문자는 가리지 않는다

    def test_탈퇴하면_그_사람의_좋아요도_수에서_빠진다(self, 마당):
        from app.models.user import User
        from app.services.account_delete import 회원지우기
        가, 나 = 마당.사람("가"), 마당.사람("나")
        글, 댓글, _ = _잔뜩달기(마당, 가)
        나.하기(f"/posts/{글['id']}/like")
        나.하기(f"/comments/{댓글['id']}/like")
        assert 마당.손님.받기(f"/posts/{글['id']}")["like_count"] == 3
        with 마당.db() as s:
            회원지우기(s, s.get(User, 나.번호))
            s.commit()
            assert s.get(M.StockPost, 글["id"]).like_count == 2 and s.get(M.StockComment, 댓글["id"]).like_count == 1


class Test가린_글:
    @pytest.fixture
    def 판(self, 마당):
        가, 나, 관리자 = 마당.사람("가"), 마당.사람("나"), 마당.사람(관리자=True)
        글 = 가.글쓰기(poll={"question": "뭐 살까", "options": ["가", "나"]})
        댓글 = 나.댓글쓰기(글["id"], "댓글")
        나.하기(f"/posts/{글['id']}/save", {"saved": True})
        나.하기(f"/posts/{글['id']}/like")
        # 서버가 목록과 댓글을 들고 있게 한 뒤에 가린다 — 들고 있던 것에서도 바로 빠져야 한다
        for 누구 in (마당.손님, 가, 나):
            assert 누구.피드글들() == [글["id"]]
            누구.받기("/KR/005930/posts")
            누구.받기(f"/posts/{글['id']}/comments")
        return 가, 나, 관리자, 글, 댓글

    @pytest.mark.parametrize("길", ["글", "신고"])
    def test_목록에서_바로_사라지고_다시_보인다(self, 마당, 판, 길):
        가, 나, 관리자, 글, _ = 판
        if 길 == "신고":
            나.하기(f"/posts/{글['id']}/report", {"reason": "광고"}, 201)
            번호 = 관리자.받기(f"{관리}/reports")["items"][0]["id"]
            가리기, 풀기 = f"{관리}/reports/{번호}/blind", f"{관리}/reports/{번호}/unblind"
        else:
            가리기, 풀기 = (f"{관리}/community/posts/{글['id']}/{x}" for x in ("blind", "unblind"))
        관리자.하기(가리기, 방법="PATCH")
        for 누구 in (마당.손님, 가, 나):
            assert 누구.피드() == [] and 누구.받기("/KR/005930/posts")["items"] == []
        assert 가.받기("/me/posts")["items"] == [] and 나.받기("/me/saved")["items"] == [] == 나.받기("/me/likes")["items"]
        assert 마당.손님.받기(f"/users/{가.번호}/profile")["post_count"] == 0
        assert 마당.손님.받기(f"/users/{가.번호}/activity")["items"] == []
        assert 마당.손님.받기(f"/users/{나.번호}/activity")["items"] == [], "가린 글에 단 댓글이 활동에 나온다"
        관리자.하기(풀기, 방법="PATCH")
        for 누구 in (마당.손님, 가, 나):
            assert 누구.피드글들() == [글["id"]]

    def test_닿는_길이_모두_막힌다(self, 마당, 판):
        가, 나, 관리자, 글, 댓글 = 판
        관리자.하기(f"{관리}/community/posts/{글['id']}/blind", 방법="PATCH")
        p = f"/posts/{글['id']}"
        for 누구 in (가, 나):                                       # 글쓴이에게도
            assert 누구.부르기("GET", p).status_code == 404
            assert 누구.부르기("GET", p + "/comments").status_code == 404
            누구.하기(p + "/like", 기대=404)
            누구.하기(p + "/save", {"saved": True}, 404)
            누구.하기(p + "/poll/vote", {"option_index": 0}, 404)
            누구.댓글쓰기(글["id"], 기대=404)
            누구.댓글쓰기(글["id"], 부모=댓글["id"], 기대=404)
        가.고치기(글, 기대=404)

    def test_가린_댓글과_그_아래_답글(self, 마당, 판):
        가, 나, 관리자, 글, 댓글 = 판
        가.댓글쓰기(글["id"], "답글", 부모=댓글["id"])
        관리자.하기(f"{관리}/community/comments/{댓글['id']}/blind", 방법="PATCH")
        assert 마당.손님.받기(f"/posts/{글['id']}/comments") == []
        가.하기(f"/comments/{댓글['id']}/like", 기대=404)
        가.댓글쓰기(글["id"], 부모=댓글["id"], 기대=404)
        나.하기(f"/comments/{댓글['id']}", {"content": "고침"}, 404, "PUT")
        assert 마당.손님.받기(f"/users/{나.번호}/activity")["items"] == []
        관리자.하기(f"{관리}/community/comments/{댓글['id']}/unblind", 방법="PATCH")
        assert [len(c["replies"]) for c in 마당.손님.받기(f"/posts/{글['id']}/comments")] == [1]

    def test_답글만_가린다(self, 마당, 판):
        가, _, 관리자, 글, 댓글 = 판
        답글 = 가.댓글쓰기(글["id"], "답글", 부모=댓글["id"])
        관리자.하기(f"{관리}/community/comments/{답글['id']}/blind", 방법="PATCH")
        assert [(c["id"], c["replies"]) for c in 마당.손님.받기(f"/posts/{글['id']}/comments")] == [(댓글["id"], [])]
        assert 마당.손님.받기(f"/posts/{글['id']}")["comment_count"] == 1


class Test신고가_모이면:
    @pytest.fixture
    def 신고자들(self, 마당):
        return [마당.사람() for _ in range(reports.가리는_사람수)]

    @staticmethod
    def _신고(누구, 무엇: str, 기대: int = 201):
        누구.하기(무엇 + "/report", {"reason": "광고"}, 기대)

    def test_다섯이_모이면_가린다(self, 마당, 신고자들):
        글 = 마당.사람().글쓰기()
        for i, 누구 in enumerate(신고자들):
            assert 마당.손님.피드글들() == [글["id"]], f"{i}명 만에 가렸다"
            self._신고(누구, f"/posts/{글['id']}")
        assert 마당.손님.피드() == [] and 마당.손님.부르기("GET", f"/posts/{글['id']}").status_code == 404

    def test_댓글도(self, 마당, 신고자들):
        글쓴이 = 마당.사람()
        글 = 글쓴이.글쓰기()
        댓글 = 글쓴이.댓글쓰기(글["id"])
        assert len(마당.손님.받기(f"/posts/{글['id']}/comments")) == 1
        for 누구 in 신고자들:
            self._신고(누구, f"/comments/{댓글['id']}")
        assert 마당.손님.받기(f"/posts/{글['id']}/comments") == []
        assert 마당.손님.피드글들() == [글["id"]], "댓글이 가려졌는데 글까지 사라졌다"

    def test_같은_사람이_여러_번은_안_센다(self, 마당, 신고자들):
        글 = 마당.사람().글쓰기()
        self._신고(신고자들[0], f"/posts/{글['id']}")
        for _ in range(6):
            self._신고(신고자들[0], f"/posts/{글['id']}", 409)
        assert 마당.손님.피드글들() == [글["id"]]

    def test_막_가입한_계정은_수에_안_넣는다(self, 마당, 신고자들):
        """계정을 여럿 만들어 남의 글을 가리지 못하게. 신고는 받는다 — 관리자는 본다."""
        글, 관리자 = 마당.사람().글쓰기(), 마당.사람(관리자=True)
        for _ in range(8):
            self._신고(마당.사람(나이=timedelta(minutes=5)), f"/posts/{글['id']}")
        for 누구 in 신고자들[:-1]:
            self._신고(누구, f"/posts/{글['id']}")
        assert 마당.손님.피드글들() == [글["id"]]
        assert 관리자.받기(f"{관리}/reports")["total"] == 12
        self._신고(신고자들[-1], f"/posts/{글['id']}")
        assert 마당.손님.피드() == []

    def test_관리자가_쓴_글은_저절로_안_가린다(self, 마당, 신고자들):
        글 = 마당.사람(관리자=True).글쓰기()
        for 누구 in 신고자들:
            self._신고(누구, f"/posts/{글['id']}")
        assert 마당.손님.피드글들() == [글["id"]]

    def test_내_글은_신고할_수_없다(self, 마당):
        가 = 마당.사람()
        글 = 가.글쓰기()
        댓글 = 가.댓글쓰기(글["id"])
        self._신고(가, f"/posts/{글['id']}", 400)
        self._신고(가, f"/comments/{댓글['id']}", 400)
        self._신고(가, "/posts/99999999", 404)
        self._신고(가, "/comments/99999999", 404)

    def test_관리자가_기각하면_다시_보이고_남은_신고도_닫힌다(self, 마당, 신고자들):
        글, 관리자 = 마당.사람().글쓰기(), 마당.사람(관리자=True)
        for 누구 in 신고자들:
            self._신고(누구, f"/posts/{글['id']}")
        줄들 = 관리자.받기(f"{관리}/reports")["items"]
        assert [r["auto_hidden"] for r in 줄들] == [True] * 5
        관리자.하기(f"{관리}/reports/{줄들[0]['id']}/dismiss", 방법="PATCH")
        assert 마당.손님.피드글들() == [글["id"]]
        assert 관리자.받기(f"{관리}/reports")["total"] == 0
        # 이미 살펴본 글이다 — 한 사람이 더 신고했다고 다시 가려지지 않는다
        self._신고(마당.사람(), f"/posts/{글['id']}")
        assert 마당.손님.피드글들() == [글["id"]]

    def test_관리자가_직접_가렸으면_남은_신고를_기각해도_그대로다(self, 마당, 신고자들):
        글, 관리자 = 마당.사람().글쓰기(), 마당.사람(관리자=True)
        for 누구 in 신고자들:
            self._신고(누구, f"/posts/{글['id']}")
        첫, 둘, *_ = 관리자.받기(f"{관리}/reports")["items"]
        관리자.하기(f"{관리}/reports/{첫['id']}/blind", 방법="PATCH")
        관리자.하기(f"{관리}/reports/{둘['id']}/dismiss", 방법="PATCH")
        assert 마당.손님.피드() == []

    def test_그냥_기각은_글을_안_건드린다(self, 마당, 신고자들):
        """관리자가 전에 가려 둔 글에 신고가 들어왔다 — 신고를 기각했다고 글이 되살아나면 안 된다"""
        글, 관리자 = 마당.사람().글쓰기(), 마당.사람(관리자=True)
        self._신고(신고자들[0], f"/posts/{글['id']}")
        관리자.하기(f"{관리}/community/posts/{글['id']}/blind", 방법="PATCH")
        번호 = 관리자.받기(f"{관리}/reports")["items"][0]
        assert 번호["auto_hidden"] is False
        관리자.하기(f"{관리}/reports/{번호['id']}/dismiss", 방법="PATCH")
        assert 마당.손님.피드() == []
