"""남에게 보이는 것과 안 보이는 것 — 로그인 아이디, 공유한 포트폴리오의 금액.

아이디는 로그인에 쓰는 것이라 본인 화면에만 나온다. 다른 사람에게는 별명, 별명이 없으면 '투자자 12'.
공유한 포트폴리오는 비중만 담는다. 수량과 평균단가는 글쓴이가 함께 보이기로 고른 글에만."""
import json

import pytest
from sqlalchemy import text

from app.api.routes.community import shared_portfolio as P
from app.core.names import 번호이름_꼴인가, 보이는이름
from app.models import community as M


class Test이름:
    def test_별명_없으면_투자자_번호(self):
        assert 보이는이름(12, "개미왕") == "개미왕"
        assert 보이는이름(12, None) == 보이는이름(12, "  ") == "투자자 12"
        assert 보이는이름(None, None) == "알 수 없음"

    def test_어디에도_아이디가_없다(self, 마당):
        """다른 사람과 손님이 부를 수 있는 길을 모두 불러 답을 통째로 뒤진다."""
        가, 나, 다 = 마당.사람(), 마당.사람(), 마당.사람("다다")
        글 = 가.글쓰기()
        댓글 = 나.댓글쓰기(글["id"])
        가.댓글쓰기(글["id"], 부모=댓글["id"])
        나.하기(f"/posts/{글['id']}/like")
        가.하기(f"/comments/{댓글['id']}/like")
        나.하기(f"/users/{가.번호}/follow"); 가.하기(f"/users/{나.번호}/follow"); 다.하기(f"/users/{가.번호}/follow")
        방 = 나.하기("/dm/threads", {"user_id": 가.번호})["id"]
        나.하기(f"/dm/threads/{방}/messages", {"body": "안녕"}, 201)
        다.하기(f"/users/{나.번호}/block")
        길들 = ["/feed", "/feed?following=true", "/KR/005930/posts", f"/posts/{글['id']}", f"/posts/{글['id']}/comments",
              "/notifications", "/dm/threads", f"/dm/threads/{방}", f"/dm/threads/{방}/messages", "/blocks", "/me/likes",
              *(f"{길}/{u.번호}{뒤}" for u in (가, 나) for 길, 뒤 in (
                  ("/profile", ""), ("/users", "/profile"), ("/users", "/activity"),
                  ("/users", "/followers"), ("/users", "/following")))]
        for 누구 in (가, 나, 다, 마당.손님):
            for 길 in 길들:
                본문 = 누구.부르기("GET", 길).text
                assert 가.아이디 not in 본문 and 나.아이디 not in 본문, 길
        assert [n["actor_name"] for n in 가.받기("/notifications")["items"]][0] == "다다"
        assert 마당.손님.피드()[0]["username"] == f"투자자 {가.번호}"
        assert 마당.손님.받기(f"/users/{가.번호}/profile")["username"] == f"투자자 {가.번호}"

    def test_내_화면에는_아이디가_나온다(self, 마당):
        가, 다 = 마당.사람(), 마당.사람("다다")
        assert 가.받기("/profile/me")["username"] == 가.아이디
        assert 가.받기("/profile/me")["display_name"] == f"투자자 {가.번호}"
        assert 다.받기("/profile/me")["display_name"] == "다다"
        마당.손님.받기("/profile/me", 기대=401)

    def test_남의_번호_이름은_별명으로_못_쓴다(self, 마당):
        """'투자자 3' 이라고 적으면 별명이 없는 3번 회원인 척할 수 있다."""
        가 = 마당.사람("원래별명")
        for 이름 in ("투자자 3", "투자자3", "  투자자  12 "):
            assert 번호이름_꼴인가(이름), 이름
            가.하기("/profile/me", {"nickname": 이름}, 422, "PUT")
        for 이름 in ("투자자", "성실한 투자자 3호", "투자자 삼"):
            assert not 번호이름_꼴인가(이름), 이름
            assert 가.하기("/profile/me", {"nickname": 이름}, 200, "PUT")["display_name"] == 이름

    def test_이미_그런_별명이면_다른_칸은_고칠_수_있다(self, 마당):
        가 = 마당.사람("투자자 7")
        assert 가.하기("/profile/me", {"nickname": "투자자 7", "bio": "안녕하세요"}, 200, "PUT")["bio"] == "안녕하세요"

    def test_별명을_바꾸면_글과_댓글에_바로(self, 마당):
        가 = 마당.사람("옛이름")
        글 = 가.글쓰기()
        가.댓글쓰기(글["id"])
        마당.손님.피드(); 마당.손님.받기(f"/posts/{글['id']}/comments")
        가.하기("/profile/me", {"nickname": "새이름"}, 200, "PUT")
        assert 마당.손님.피드()[0]["username"] == "새이름"
        assert 마당.손님.받기(f"/posts/{글['id']}/comments")[0]["username"] == "새이름"

    def test_보기만_해서는_프로필이_안_생긴다(self, 마당):
        가 = 마당.사람()
        가.받기("/profile/me"); 마당.손님.받기(f"/profile/{가.번호}"); 마당.손님.받기(f"/users/{가.번호}/profile")
        with 마당.db() as s:
            assert s.query(M.UserProfile).filter(M.UserProfile.user_id == 가.번호).count() == 0


보유 = [
    {"symbol": "005930", "market": "KR", "name": "삼성전자", "shares": 10, "avg_price": 70_000, "current_price": 60_000,
     "currency": "KRW"},
    {"symbol": "AAPL", "market": "US", "name": "Apple Inc.", "shares": 3, "avg_price": 200, "current_price": 100,
     "currency": "USD", "input_exchange_rate": 1_000},
    {"symbol": "현금", "market": "KR", "name": "현금", "shares": 100_000, "avg_price": 1, "currency": "KRW",
     "asset_class": "cash"},
]


class Test포트폴리오_공유:
    def test_비중만_담는다(self, 마당):
        글 = 마당.사람().글쓰기(portfolio=보유)
        # 60만 + 30만 + 10만 = 100만
        assert [(p["symbol"], p["weight"]) for p in 글["portfolio"]] == [("005930", .6), ("AAPL", .3), ("현금", .1)]
        assert 글["portfolio_amounts"] is False
        with 마당.db() as s:
            담긴글 = json.loads(s.execute(text("SELECT content FROM stock_posts")).scalar())
        for p in 담긴글["portfolio"]:
            assert set(p) == {"symbol", "market", "name", "asset_class", "weight"}, "수량이나 단가를 DB 에 적었다"
        assert 글["portfolio"][2]["asset_class"] == "cash"

    @pytest.mark.parametrize("길", ["/feed", "/KR/005930/posts"])
    def test_남에게_수량과_단가가_안_간다(self, 마당, 길):
        마당.사람().글쓰기(portfolio=보유)
        (글,) = 마당.손님.받기(길)["items"]
        assert all(p["shares"] == 0 and p["avg_price"] == 0 and "current_price" not in p for p in 글["portfolio"])

    def test_화면이_셈한_비중을_그대로_쓴다(self, 마당):
        """화면은 지금 시세를 안다 — 사람이 쓰는 화면에서 본 비중과 올라간 비중이 같아야 한다."""
        글 = 마당.사람().글쓰기(portfolio=[{"symbol": "A", "market": "US", "weight": .7}, {"symbol": "B", "market": "US", "weight": .3}])
        assert [(p["symbol"], p["weight"]) for p in 글["portfolio"]] == [("A", .7), ("B", .3)]

    def test_함께_보이기로_고르면_수량과_단가도(self, 마당):
        마당.사람().글쓰기(portfolio=보유, portfolio_amounts=True)
        글 = 마당.손님.피드()[0]
        assert 글["portfolio_amounts"] is True
        첫 = 글["portfolio"][0]
        assert (첫["shares"], 첫["avg_price"], 첫["weight"]) == (10, 70_000, .6)

    def test_예전에_쓴_글도_비중만_보인다(self, 마당):
        """전에 올린 글에는 수량이 적혀 있다. 글쓴이가 고른 적이 없으니 비중만 보낸다."""
        가 = 마당.사람()
        옛본문 = json.dumps({"v": 1, "title": "옛 글", "body": "본문", "image": "", "poll": None, "tags": [], "portfolio": 보유},
                         ensure_ascii=False)
        with 마당.db() as s:
            s.add(M.StockPost(symbol="005930", market="KR", user_id=가.번호, content=옛본문))
            s.commit()
        (글,) = 마당.손님.피드()
        assert [(p["weight"], p["shares"], p["avg_price"]) for p in 글["portfolio"]] == [(.6, 0, 0), (.3, 0, 0), (.1, 0, 0)]
        # 글을 고치면 적혀 있던 수량도 없앤다
        가.고치기(글)
        with 마당.db() as s:
            assert "shares" not in s.execute(text("SELECT content FROM stock_posts")).scalar()

    def test_고쳐도_고른_것은_그대로(self, 마당):
        가 = 마당.사람()
        글 = 가.글쓰기(portfolio=보유, portfolio_amounts=True)
        고친글 = 가.고치기({**글, "title": "새 제목"})
        assert 고친글["portfolio_amounts"] is True and 고친글["portfolio"][0]["shares"] == 10

    def test_같은_종목은_합친다(self):
        둘 = [{"symbol": "A", "market": "US", "shares": 1, "avg_price": 10}, {"symbol": "B", "market": "US", "shares": 2, "avg_price": 10},
             {"symbol": "A", "market": "US", "shares": 1, "avg_price": 10}]
        assert [(p["symbol"], p["weight"]) for p in P.비중으로(둘, 1_000)] == [("A", .5), ("B", .5)]

    @pytest.mark.parametrize("값", [[], [{"symbol": "A", "market": "US"}], [{"symbol": "A", "market": "US", "shares": "몰라", "avg_price": None}]])
    def test_셈할_것이_없으면_비운다(self, 값):
        assert P.비중으로(값, 1_000) == [] and P.담을것(값, False) is None

    def test_금액까지_보일_때도_화면이_셈한_비중(self, 마당):
        """글쓴이가 미리 본 비중과 올라간 비중이 달라지면 안 된다 — 서버가 다시 셈하면 환율이 달라 어긋난다."""
        보낸것 = [{"symbol": "A", "market": "US", "weight": .7, "shares": 1, "avg_price": 10, "currency": "USD"},
                {"symbol": "B", "market": "US", "weight": .3, "shares": 9, "avg_price": 10, "currency": "USD"}]
        글 = 마당.사람().글쓰기(portfolio=보낸것, portfolio_amounts=True)
        assert [(p["weight"], p["shares"]) for p in 글["portfolio"]] == [(.7, 1), (.3, 9)]

    def test_해외_종목의_평균단가를_원화로_적었으면_그대로_더한다(self):
        둘 = [{"symbol": "A", "market": "US", "shares": 1, "avg_price": 100_000, "currency": "KRW"},
             {"symbol": "B", "market": "US", "shares": 1, "avg_price": 100, "currency": "USD"}]
        assert [(p["symbol"], p["weight"]) for p in P.비중으로(둘, 1_000)] == [("A", .5), ("B", .5)]


class Test종목_이름:
    def test_태그와_활동에_이름을_싣는다(self, 마당, monkeypatch):
        from app.api.routes.community import serialize
        monkeypatch.setattr(serialize, "_kr_name", lambda s: {"005930": "삼성전자"}.get(s.split(".")[0]))
        가 = 마당.사람()
        글 = 가.글쓰기(tags=[{"symbol": "005930", "market": "KR", "name": "005930"}])
        assert 글["name"] == "삼성전자" and 글["tags"][0]["name"] == "삼성전자", "코드가 이름 자리에 그대로 있다"
        가.댓글쓰기(글["id"])
        assert {a["type"]: a["name"] for a in 마당.손님.받기(f"/users/{가.번호}/activity")["items"]} == {
            "post": "삼성전자", "comment": "삼성전자"}
