"""글 사진 — 여러 장, 고치기, 지우기, 예전 글.

사진은 글 본문 밖의 표(stock_post_images)에 있고 목록에는 주소만 싣는다. 사진이 본문(base64)에 들어 있던 때는 글 스무 개를
부르면 사진 스무 장이 통째로 따라와 목록 하나에 수 MB 가 오갔다.

  1) 목록에는 주소만 — 사진 자체가 섞이면 다시 느려진다
  2) 고친 대로 — 뺀 사진·바꾼 사진은 자료까지 비우고, 순서도 고친 대로
  3) 지우거나 가린 글의 사진은 주소를 알아도 안 나온다
  4) 사진 표가 생기기 전의 글도 그대로 보이고, 고치면 새 표로 옮긴다"""
import json

import pytest
from community_lab import 사진, 사진속
from helpers import 한몸
from sqlalchemy import text

from app.core import community_cache
from app.models.community import StockPost, StockPostImage

C = 한몸("app.api.routes.community")


@pytest.fixture
def 가(마당):
    return 마당.사람("개미왕")


def _바이트(누구, 주소: str, 기대: int = 200) -> bytes:
    답 = 누구.부르기("GET", "/api/v1" + 주소)
    assert 답.status_code == 기대, f"{주소} → {답.status_code}"
    return 답.content


def _남은사진수(마당, 글: int) -> int:
    with 마당.db() as s:
        return s.query(StockPostImage).filter(StockPostImage.post_id == 글).count()


def _옛글(마당, 누구, 칸에: bytes = b"", 본문에: str = "") -> dict:
    """사진 표가 생기기 전의 글 — 사진이 글 표의 칸이나 본문 안에 하나 있다."""
    with 마당.db() as s:
        p = StockPost(symbol="005930", market="KR", user_id=누구.번호, content=C.encode_content("제목", "본문", 본문에),
                      has_image=bool(칸에), image_mime="image/jpeg" if 칸에 else None, image_data=칸에 or None)
        s.add(p)
        s.commit()
        번호 = p.id
    return 누구.받기(f"/posts/{번호}")


class Test올리기:
    def test_여러_장을_올린_차례대로_보여_준다(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("하나"), 사진("둘", "png"), 사진("셋", "webp")])
        assert len(글["images"]) == 3 and 글["has_image"] is True
        assert [_바이트(마당.손님, u) for u in 글["images"]] == [
            사진속("하나"), 사진속("둘", "png"), 사진속("셋", "webp")]
        답 = 마당.손님.부르기("GET", "/api/v1" + 글["images"][1])
        assert 답.headers["content-type"] == "image/png"
        # 주소에 사진마다 다른 글자가 있어 내용이 안 바뀐다 — 기기가 다시 안 묻는다. 중간 서버에는 안 남긴다
        보관 = 답.headers["cache-control"]
        assert "max-age=604800" in 보관 and "immutable" in 보관 and "private" in 보관
        # 이미 눌러 담은 것이라 gzip 이 또 누르지 않게
        assert 답.headers["content-encoding"] == "identity"

    def test_목록에는_주소만_싣는다(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("무거운사진")])
        for 길 in ("/feed", "/KR/005930/posts", f"/posts/{글['id']}"):
            본문 = 마당.손님.부르기("GET", 길).text
            assert "base64" not in 본문, 길
            assert 글["images"][0] in 본문, 길

    def test_목록을_읽을_때_사진을_안_읽는다(self, 마당, 가, 왕복):
        가.글쓰기(images=[사진()])
        왕복.clear()
        마당.손님.피드()
        마당.손님.받기("/KR/005930/posts")
        assert 왕복 and not any("image_data" in q or "stock_post_images" in q for q in 왕복), 왕복

    def test_본문에는_사진_이름만_적는다(self, 마당, 가):
        글 = 가.글쓰기(images=[사진()])
        with 마당.db() as s:
            담긴글 = json.loads(s.get(StockPost, 글["id"]).content)
        assert 담긴글["image"] == "" and len(담긴글["images"]) == 1 and len(담긴글["images"][0]) < 40

    def test_네_장까지(self, 가):
        assert len(가.글쓰기(images=[사진(c) for c in "가나다라"])["images"]) == 4
        가.글쓰기(images=[사진(c) for c in "가나다라마"], 기대=422)

    @pytest.mark.parametrize("값", [
        "https://example.com/a.jpg",                              # 바깥 주소 — 보는 사람의 접속 정보가 그리로 간다
        "data:text/html;base64,PGI+",
        "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=",             # 스크립트를 품을 수 있다
        "data:image/png;base64,PGh0bWw+PC9odG1sPg==",             # 이름만 png
        "data:image/jpeg;base64,!!!깨짐!!!",
        사진(형식="png").replace("image/png", "image/jpeg"),       # 적힌 형식과 내용이 다르다
    ])
    def test_사진이_아니면_안_받는다(self, 마당, 가, 값):
        가.글쓰기(images=[값], 기대=422)
        가.글쓰기(image=값, 기대=422)
        assert 마당.손님.피드() == []

    def test_예전_화면은_하나를_image_로_보낸다(self, 마당, 가):
        글 = 가.글쓰기(image=사진("옛화면"))
        assert len(글["images"]) == 1 and _바이트(마당.손님, 글["images"][0]) == 사진속("옛화면")
        # 예전 화면이 사진을 부르는 주소
        답 = 마당.손님.부르기("GET", f"/posts/{글['id']}/image")
        assert 답.content == 사진속("옛화면") and "max-age=300" in 답.headers["cache-control"]


class Test고치기:
    def test_사진을_빼면_자료도_없다(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("가"), 사진("나"), 사진("다")])
        첫, 둘, 셋 = 글["images"]
        _바이트(마당.손님, 둘)                                     # 서버가 들고 있게 한 뒤
        고친글 = 가.고치기(글, images=[첫, 셋])
        assert 고친글["images"] == [첫, 셋]
        _바이트(마당.손님, 둘, 404)
        assert _남은사진수(마당, 글["id"]) == 2
        assert 마당.손님.받기(f"/posts/{글['id']}")["images"] == [첫, 셋]

    def test_바꾸고_더하고_차례를_바꾼다(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("가"), 사진("나")])
        첫, 둘 = 글["images"]
        고친글 = 가.고치기(글, images=[둘, 사진("새것", "gif"), 첫])
        assert [고친글["images"][0], 고친글["images"][2]] == [둘, 첫]
        assert [_바이트(마당.손님, u) for u in 고친글["images"]] == [사진속("나"), 사진속("새것", "gif"), 사진속("가")]
        # 피드에도 바로
        assert 마당.손님.피드()[0]["images"] == 고친글["images"]

    def test_모두_빼면_사진_없는_글이_된다(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("가")])
        고친글 = 가.고치기(글, images=[])
        assert 고친글["images"] == [] and 고친글["has_image"] is False
        _바이트(마당.손님, 글["images"][0], 404)
        assert 마당.손님.부르기("GET", f"/posts/{글['id']}/image").status_code == 404
        assert _남은사진수(마당, 글["id"]) == 0

    def test_글만_고치면_사진은_그대로(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("가"), 사진("나")])
        for 몸 in ({}, {"images": 글["images"]}, {"image": ""},
                   {"images": ["https://api.example.com/api/v1" + u for u in 글["images"]]}):      # 화면이 주소를 붙여 보내도
            assert 가.고치기({**글, "title": "고친 제목"}, **몸)["images"] == 글["images"], 몸
        assert _남은사진수(마당, 글["id"]) == 2

    def test_예전_화면이_사진을_바꾸면_그것으로(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("가")])
        고친글 = 가.고치기(글, image=사진("새것"))
        assert len(고친글["images"]) == 1 and _바이트(마당.손님, 고친글["images"][0]) == 사진속("새것")
        _바이트(마당.손님, 글["images"][0], 404)

    def test_남의_글_사진은_못_끌어온다(self, 마당, 가):
        남의것 = 마당.사람().글쓰기(images=[사진("남")])["images"][0]
        글 = 가.글쓰기(images=[사진("가")])
        가.고치기(글, images=[남의것], 기대=422)
        가.고치기(글, images=[남의것.replace("/images/", f"/../{글['id']}/images/")], 기대=422)
        가.고치기(글, images=["/community/posts/1/images/abcdefgh1234"], 기대=422)
        assert 마당.손님.받기(f"/posts/{글['id']}")["images"] == 글["images"], "거절했으면 그대로여야 한다"
        assert _바이트(마당.손님, 글["images"][0]) == 사진속("가")

    def test_다섯_장으로는_못_늘린다(self, 가):
        글 = 가.글쓰기(images=[사진(c) for c in "가나다라"])
        가.고치기(글, images=[*글["images"], 사진("마")], 기대=422)


class Test안_보이는_글의_사진:
    def test_지운_글(self, 마당, 가):
        글 = 가.글쓰기(images=[사진("가")])
        _바이트(마당.손님, 글["images"][0])                        # 서버가 들고 있게 한 뒤
        가.지우기(글)
        _바이트(마당.손님, 글["images"][0], 404)
        assert _남은사진수(마당, 글["id"]) == 0

    def test_가린_글은_다시_보일_때까지(self, 마당, 가):
        관리자 = 마당.사람(관리자=True)
        글 = 가.글쓰기(images=[사진("가")])
        _바이트(마당.손님, 글["images"][0])
        관리자.하기(f"/api/v1/admin/community/posts/{글['id']}/blind", 방법="PATCH")
        _바이트(마당.손님, 글["images"][0], 404)
        assert 마당.손님.부르기("GET", f"/posts/{글['id']}/image").status_code == 404
        관리자.하기(f"/api/v1/admin/community/posts/{글['id']}/unblind", 방법="PATCH")
        assert _바이트(마당.손님, 글["images"][0]) == 사진속("가")

    def test_다른_글_번호로는_안_나온다(self, 마당, 가):
        글, 다른글 = 가.글쓰기(images=[사진("가")]), 가.글쓰기()
        _바이트(마당.손님, 글["images"][0].replace(f"/posts/{글['id']}/", f"/posts/{다른글['id']}/"), 404)

    def test_지우는_사이에_읽던_사진은_담지_않는다(self):
        판 = community_cache.지금판(community_cache.사진)
        community_cache.사진_비우기(7)
        community_cache.사진_담기(7, "abcdefgh", "image/jpeg", b"x", 판)
        assert community_cache.사진_꺼내기(7, "abcdefgh") is None

    def test_들고_있는_사진은_넘치면_오래된_것부터_버린다(self, monkeypatch):
        monkeypatch.setattr(community_cache, "사진_상한", 25)
        판 = community_cache.지금판(community_cache.사진)
        for i in range(4):
            community_cache.사진_담기(i, "abcdefgh", "image/jpeg", b"0123456789", 판)
        assert [community_cache.사진_꺼내기(i, "abcdefgh") is not None for i in range(4)] == [False, False, True, True]


class Test사진_표가_생기기_전의_글:
    @pytest.mark.parametrize("어디", ["칸에", "본문에"])
    def test_그대로_보인다(self, 마당, 가, 어디):
        글 = _옛글(마당, 가, **{어디: 사진속("옛") if 어디 == "칸에" else 사진("옛")})
        assert 글["images"] == [f"/community/posts/{글['id']}/image"] and 글["image"] == ""
        assert _바이트(마당.손님, 글["images"][0]) == 사진속("옛")
        assert "base64" not in 마당.손님.부르기("GET", "/feed").text

    @pytest.mark.parametrize("어디", ["칸에", "본문에"])
    def test_글만_고치면_그대로_둔다(self, 마당, 가, 어디):
        글 = _옛글(마당, 가, **{어디: 사진속("옛") if 어디 == "칸에" else 사진("옛")})
        고친글 = 가.고치기({**글, "title": "고침"}, images=글["images"])
        assert 고친글["images"] == 글["images"] and _남은사진수(마당, 글["id"]) == 0
        assert _바이트(마당.손님, 글["images"][0]) == 사진속("옛")

    @pytest.mark.parametrize("어디", ["칸에", "본문에"])
    def test_사진을_더하면_모두_새_표로_옮긴다(self, 마당, 가, 어디):
        글 = _옛글(마당, 가, **{어디: 사진속("옛") if 어디 == "칸에" else 사진("옛")})
        고친글 = 가.고치기(글, images=[사진("새것"), *글["images"]])
        assert [_바이트(마당.손님, u) for u in 고친글["images"]] == [사진속("새것"), 사진속("옛")]
        with 마당.db() as s:
            칸, 본문 = s.execute(text("SELECT image_data, content FROM stock_posts WHERE id = :i"), {"i": 글["id"]}).first()
        assert 칸 is None and "base64" not in 본문, "옛 자리에 같은 사진이 남았다"

    @pytest.mark.parametrize("어디", ["칸에", "본문에"])
    def test_사진을_빼면_비운다(self, 마당, 가, 어디):
        글 = _옛글(마당, 가, **{어디: 사진속("옛") if 어디 == "칸에" else 사진("옛")})
        assert 가.고치기(글, images=[])["images"] == []
        assert 마당.손님.부르기("GET", f"/posts/{글['id']}/image").status_code == 404

    def test_예전_화면이_본문의_사진을_뺀다(self, 마당, 가):
        글 = _옛글(마당, 가, 본문에=사진("옛"))
        assert 가.고치기(글, image="")["images"] == []

    def test_깨진_사진은_404_글은_그대로(self, 마당, 가):
        """여기서 500 이 나면 그 글이 통째로 안 뜬다."""
        글 = _옛글(마당, 가, 본문에="data:image/jpeg;base64,!!!깨짐!!!")
        assert 글["title"] == "제목"
        assert 마당.손님.부르기("GET", f"/posts/{글['id']}/image").status_code == 404

    def test_JSON_이_아니던_시절의_글(self, 마당, 가):
        with 마당.db() as s:
            p = StockPost(symbol="005930", market="KR", user_id=가.번호, content="그냥 글자")
            s.add(p)
            s.commit()
            번호 = p.id
        글 = 마당.손님.받기(f"/posts/{번호}")
        assert 글["body"] == "그냥 글자" and 글["images"] == [] and 글["poll"] is None
