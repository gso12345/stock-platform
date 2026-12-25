"""들고 있는 목록이 묵지 않게 — 언제 버리고, 언제 미리 만들고, 무엇을 안 담나.

DB 가 멀리 있어 목록 하나를 새로 만드는 데 1초 가까이 걸린다. 그래서 서버가 들고 있는데(core/community_cache), 들고 있는
것은 늘 두 가지로 틀릴 수 있다 — 바뀌었는데 옛것이 나오거나, 남의 것이 섞이거나."""
from datetime import datetime, timedelta, timezone

import pytest
from community_lab import 브라우저
from sqlalchemy import text

from app.api.routes.community import feed, load, views
from app.core import after_answer, community_cache
from app.core.cache import cache


def _때바꾸기(마당, 글: int, 때: datetime):
    with 마당.db() as s:
        s.execute(text("UPDATE stock_posts SET created_at = :t WHERE id = :i"),
                  {"t": 때.strftime("%Y-%m-%d %H:%M:%S"), "i": 글})
        s.commit()
    community_cache.목록_비우기()


class Test바뀌면_바로:
    def test_쓰고_고치고_지운_것이_다음_화면에(self, 마당):
        가 = 마당.사람()
        for 길 in ("/feed", "/KR/005930/posts"):
            assert 마당.손님.받기(길)["items"] == []
        글 = 가.글쓰기(title="처음")
        for 길 in ("/feed", "/KR/005930/posts"):
            assert [g["title"] for g in 마당.손님.받기(길)["items"]] == ["처음"], 길
        가.고치기({**글, "title": "고침"})
        for 길 in ("/feed", "/KR/005930/posts"):
            assert [g["title"] for g in 마당.손님.받기(길)["items"]] == ["고침"], 길
        가.지우기(글)
        for 길 in ("/feed", "/KR/005930/posts"):
            assert 마당.손님.받기(길)["items"] == [], 길

    def test_글쓰기와_고치기의_답은_목록과_꼴이_같다(self, 마당):
        """화면이 목록을 다시 받기 전에 맨 위에 끼워 보여 준다."""
        가 = 마당.사람()
        글 = 가.글쓰기()
        assert set(글) == set(가.피드()[0]) | {"is_following"} == set(가.고치기(글))
        assert 글["is_mine"] is True and 글["comment_count"] == 0

    def test_댓글도(self, 마당):
        가 = 마당.사람("가")
        글 = 가.글쓰기()
        길 = f"/posts/{글['id']}/comments"
        assert 마당.손님.받기(길) == []
        댓글 = 가.댓글쓰기(글["id"], "처음")
        assert [c["content"] for c in 마당.손님.받기(길)] == ["처음"]
        가.하기(f"/comments/{댓글['id']}", {"content": "고침"}, 200, "PUT")
        assert [c["content"] for c in 마당.손님.받기(길)] == ["고침"]
        가.하기(f"/comments/{댓글['id']}", 방법="DELETE", 기대=204)
        assert 마당.손님.받기(길) == []

    def test_댓글쓰기의_답도_목록과_꼴이_같다(self, 마당):
        가 = 마당.사람("가")
        글 = 가.글쓰기()
        댓글 = 가.댓글쓰기(글["id"], "댓글")
        assert 댓글 == 가.받기(f"/posts/{글['id']}/comments")[0]
        답글 = 가.댓글쓰기(글["id"], "답글", 부모=댓글["id"])
        assert 답글 == 가.받기(f"/posts/{글['id']}/comments")[0]["replies"][0]

    def test_한_글의_댓글이_바뀌어도_다른_글_것은_둔다(self, 마당, 왕복):
        가 = 마당.사람()
        하나, 둘 = 가.글쓰기(), 가.글쓰기()
        for 글 in (하나, 둘):
            가.댓글쓰기(글["id"]); 마당.손님.받기(f"/posts/{글['id']}/comments")
        가.댓글쓰기(하나["id"])
        왕복.clear()
        마당.손님.받기(f"/posts/{둘['id']}/comments")
        assert 왕복 == []

    def test_비우다_실패해도_글은_올라간다(self, 마당, monkeypatch):
        가 = 마당.사람()

        def 터짐(_):
            raise RuntimeError("캐시 죽음")
        monkeypatch.setattr(community_cache.cache, "delete_pattern", 터짐)
        가.글쓰기()


class Test만드는_사이에_바뀌면:
    """목록을 읽어 담는 사이에 누가 글을 지웠다. 읽던 쪽이 옛 목록을 뒤늦게 담으면 지운 글이 15분을 더 나온다."""

    def test_담지_않는다(self):
        def 만들기():
            community_cache.목록_비우기()                      # 읽는 사이에 글이 바뀌었다
            return {"items": ["옛 목록"]}
        assert load.같이보는목록("feed:시험", 만들기, 60) == {"items": ["옛 목록"]}
        assert cache.get("feed:시험") is None

    def test_안_바뀌었으면_담는다(self):
        assert load.같이보는목록("feed:시험", lambda: {"items": [1]}, 60) == {"items": [1]}
        assert load.같이보는목록("feed:시험", lambda: pytest.fail("담겨 있는데 또 만들었다"), 60) == {"items": [1]}

    def test_여럿이_한꺼번에_와도_한_번만_만든다(self):
        import threading
        import time
        만든수, 답들 = [], []

        def 만들기():
            만든수.append(1)
            time.sleep(0.2)
            return {"items": [1]}
        일꾼들 = [threading.Thread(target=lambda: 답들.append(load.같이보는목록("feed:시험", 만들기, 60))) for _ in range(6)]
        for t in 일꾼들:
            t.start()
        for t in 일꾼들:
            t.join()
        assert len(만든수) == 1 and 답들 == [{"items": [1]}] * 6


class Test들고_있는_시간:
    def test_첫_쪽은_길게_드문_것은_짧게(self):
        assert load.목록_들고있기(1) == load.FEED_TTL and 120 <= load.FEED_TTL <= 900
        assert load.목록_들고있기(6) == load.목록_들고있기(1, "삼성") == load.FEED_TTL_드문것 <= 120

    def test_모르는_시장은_전체로(self, 마당):
        """보낸 글자마다 칸이 생기면 아무 글자나 줄줄이 보내 메모리를 채울 수 있다."""
        마당.사람().글쓰기()
        for 값 in ("XX", "아무거나", "kr", ""):
            assert len(마당.손님.피드(market=값)) == 1, 값
        assert [k["key"] for k in cache.keys_with_ttl() if k["key"].startswith("feed:")] == ["feed:latest:ALL:1:20:"]

    def test_칸이_조건마다_따로다(self, 마당):
        가 = 마당.사람()
        가.글쓰기(title="삼성 이야기"); 가.글쓰기(종목="AAPL", 시장="US", title="애플 이야기")
        assert len(마당.손님.피드()) == 2
        assert [g["title"] for g in 마당.손님.피드(market="US")] == ["애플 이야기"]
        assert [g["title"] for g in 마당.손님.피드(q="삼성")] == ["삼성 이야기"]
        assert [g["title"] for g in 마당.손님.피드(limit=1, page=2)] == ["삼성 이야기"]
        assert len(마당.손님.피드(sort="likes")) == 2


class Test오늘_인기:
    def test_하루_안의_글을_반응_많은_차례로(self, 마당):
        가, 나 = 마당.사람(), 마당.사람()
        조용한글, 좋아요글, 댓글글, 어제글 = (가.글쓰기(title=t) for t in ("조용", "좋아요", "댓글", "어제"))
        나.하기(f"/posts/{좋아요글['id']}/like")
        나.댓글쓰기(댓글글["id"]); 나.댓글쓰기(댓글글["id"])
        for 누구 in (가, 나):
            누구.하기(f"/posts/{어제글['id']}/like"); 누구.댓글쓰기(어제글["id"]); 누구.댓글쓰기(어제글["id"])
        _때바꾸기(마당, 어제글["id"], datetime.now(timezone.utc) - timedelta(hours=25))
        assert 마당.손님.피드글들(sort="hot") == [댓글글["id"], 좋아요글["id"]]
        assert 조용한글["id"] in 마당.손님.피드글들(), "반응이 없는 글은 최신순에만"

    def test_시장_검색과_함께(self, 마당):
        가 = 마당.사람()
        글 = 가.글쓰기(종목="AAPL", 시장="US", title="애플")
        가.하기(f"/posts/{글['id']}/like")
        assert 마당.손님.피드글들(sort="hot", market="US") == [글["id"]] == 마당.손님.피드글들(sort="hot", q="애플")
        assert 마당.손님.피드글들(sort="hot", market="KR") == []


class Test새_글이_있나:
    def test_몇_개인지(self, 마당):
        가, 나 = 마당.사람(), 마당.사람()
        첫 = 가.글쓰기()
        assert 마당.손님.받기("/feed/latest", after=첫["id"]) == {"count": 0, "capped": False}
        나.글쓰기(); 나.글쓰기(종목="AAPL", 시장="US")
        assert 마당.손님.받기("/feed/latest", after=첫["id"])["count"] == 2
        assert 마당.손님.받기("/feed/latest", after=첫["id"], market="US")["count"] == 1
        assert 가.받기("/feed/latest", after=첫["id"])["count"] == 2
        assert 나.받기("/feed/latest", after=첫["id"])["count"] == 0, "내가 쓴 글을 새 글이라고 했다"

    def test_한_쪽을_넘으면(self, 마당, monkeypatch):
        monkeypatch.setattr(feed, "첫쪽_크기", 3)
        가 = 마당.사람()
        for _ in range(4):
            가.글쓰기()
        assert 마당.손님.받기("/feed/latest", after=0) == {"count": 3, "capped": True}

    def test_손님은_DB_에_안_묻는다(self, 마당, 왕복):
        마당.사람().글쓰기()
        마당.손님.피드()
        왕복.clear()
        마당.손님.받기("/feed/latest", after=0)
        assert 왕복 == []


class Test미리_만들기:
    @pytest.fixture
    def 켜고(self):
        after_answer.켜기()
        community_cache.데우기_정하기(feed.첫쪽_데우기)
        yield
        after_answer.끄기()

    def test_글이_바뀌면_첫_쪽을_다시_만들어_둔다(self, 마당, 켜고, 왕복):
        글 = 마당.사람().글쓰기()
        after_answer.끄기()                                    # 뒤에서 하던 일이 끝나기를 기다린다
        왕복.clear()
        assert 마당.손님.피드글들() == [글["id"]] and 왕복 == []

    def test_줄줄이_바뀌어도_넘긴_일은_하나씩만(self, monkeypatch):
        넘긴것 = []
        monkeypatch.setattr(after_answer, "켜졌나", lambda: True)
        monkeypatch.setattr(after_answer, "뒤에서", lambda 일, *a, **k: 넘긴것.append(일))
        community_cache.데우기_정하기(lambda: None)
        for _ in range(5):
            community_cache.목록_비우기()
        assert len(넘긴것) == 1
        넘긴것[0]()                                            # 하기 시작하면 다음 것을 다시 받는다
        community_cache.목록_비우기()
        assert len(넘긴것) == 2

    def test_끝나기_전에_새로_만든다(self, 마당, monkeypatch):
        글 = 마당.사람().글쓰기()
        부른것 = []
        monkeypatch.setattr(feed, "첫쪽_데우기", lambda 새로=False: 부른것.append(새로))
        feed.첫쪽_챙기기()
        assert 부른것 == [True], "없으면 만든다"
        마당.손님.피드()
        feed.첫쪽_챙기기()
        assert 부른것 == [True], "막 만든 것을 또 만들었다"
        monkeypatch.setattr(cache, "age", lambda k: load.FEED_TTL - 60)
        feed.첫쪽_챙기기()
        assert 부른것 == [True, True]
        assert 마당.손님.피드글들() == [글["id"]]

    def test_만들다_실패해도_조용히(self, 마당, monkeypatch):
        def 터짐(*a, **k):
            raise RuntimeError("DB 없음")
        monkeypatch.setattr(feed, "_공통피드", 터짐)
        feed.첫쪽_데우기()

    def test_1분마다_챙긴다(self):
        import inspect

        from app.services.scheduler import periodic, start
        assert "첫쪽_챙기기" in inspect.getsource(periodic) and "조회수_넣기" in inspect.getsource(periodic)
        assert "after_answer.켜기" in inspect.getsource(start) and "데우기_정하기" in inspect.getsource(start)


class Test조회수:
    def _조회수(self, 마당, 글) -> int:
        with 마당.db() as s:
            return s.execute(text("SELECT view_count FROM stock_posts WHERE id = :i"), {"i": 글["id"]}).scalar() or 0

    def test_새로고침해도_한_번(self, 마당):
        가, 나 = 마당.사람(), 마당.사람()
        글 = 가.글쓰기()
        for 누구, 기대 in ((나, 1), (나, 1), (가, 2), (마당.손님, 3), (마당.손님, 3)):
            assert 누구.받기(f"/posts/{글['id']}")["view_count"] == 기대

    def test_모아서_넣는다(self, 마당, 왕복):
        가 = 마당.사람()
        글들 = [가.글쓰기() for _ in range(3)]
        왕복.clear()
        for 글 in 글들:
            마당.손님.받기(f"/posts/{글['id']}")
        assert not any(q.startswith("UPDATE") for q in 왕복), "글을 여는 사람이 DB 에 쓰기를 기다린다"
        가.받기(f"/posts/{글들[0]['id']}")
        assert views.조회수_넣기() == 3
        assert [self._조회수(마당, 글) for 글 in 글들] == [2, 1, 1]
        assert views.조회수_넣기() == 0
        assert 마당.손님.받기(f"/posts/{글들[0]['id']}")["view_count"] == 2

    def test_로봇은_안_센다(self, 마당):
        글 = 마당.사람().글쓰기()
        for 누구 in ("", "curl/8.0", "Googlebot/2.1", 브라우저 + " deploy-check"):
            assert 마당.손님.부르기("GET", f"/posts/{글['id']}", headers={"User-Agent": 누구}).json()["view_count"] == 0, 누구

    def test_못_넣으면_다음에_다시(self, 마당, monkeypatch):
        글 = 마당.사람().글쓰기()
        마당.손님.받기(f"/posts/{글['id']}")
        with monkeypatch.context() as m:
            def 터짐(*a, **k):
                raise RuntimeError("DB 없음")
            m.setattr("app.db.database.engine", type("E", (), {"begin": 터짐})())
            assert views.조회수_넣기() == 0
        assert views.조회수_넣기() == 1 and self._조회수(마당, 글) == 1

    def test_누가_봤는지는_DB_에_안_적는다(self):
        from app.db.database import Base
        assert not any("view" in t.name for t in Base.metadata.tables.values() if t.name.startswith("stock_post"))
