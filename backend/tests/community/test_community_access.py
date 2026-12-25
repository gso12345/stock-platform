"""커뮤니티 쓰기 요청 제한 — 자동으로 되풀이해 보내는 것을 막되, 사람이 손으로 쓰는 속도는 걸리지 않게.

가린 글·댓글에 닿는 길이 모두 막혔는지는 test_delete_and_hide.py 가 실제로 눌러 본다."""
import inspect

import pytest
from helpers import 한몸

C = 한몸("app.api.routes.community")


def test_블라인드_조건은_한곳에서_온다():
    # 경로마다 조건을 따로 쓰면 한 곳만 빠뜨려도 조용히 뚫린다
    assert len(C._POST_VISIBLE) == 2 and len(C._COMMENT_VISIBLE) == 2


# ── 쓰기 요청 제한 ────────────────────────────────────────────
_제한_대상 = {
    "create_post": "10/minute", "update_post": "20/minute", "delete_post": "20/minute",
    "toggle_post_like": "60/minute", "save_post": "60/minute", "create_comment": "20/minute",
    "update_comment": "20/minute", "delete_comment": "20/minute",
    "toggle_comment_like": "60/minute", "vote_poll": "30/minute",
    "toggle_follow": "30/minute", "update_my_profile": "10/minute",
    "report_post": "20/hour", "report_comment": "20/hour",
}


@pytest.mark.parametrize("함수명, 제한", sorted(_제한_대상.items()))
def test_모든_쓰기_엔드포인트에_요청_제한이_걸려_있다(함수명, 제한):
    등록 = C.limiter._route_limits.get(f"{getattr(C, 함수명).__module__}.{함수명}")
    assert 등록, f"{함수명}에 요청 제한이 없다"
    횟수, 단위 = 제한.split("/")
    assert str(등록[0].limit) == f"{횟수} per 1 {단위}", \
        f"{함수명}의 제한이 '{등록[0].limit}' 로 바뀌었다"
    # slowapi는 요청 객체에서 제한 키를 뽑는다. request 파라미터가 빠지면
    # 오류 없이 제한만 조용히 사라진다
    assert "request" in inspect.signature(getattr(C, 함수명)).parameters, \
        f"{함수명}에 request 파라미터가 없어 요청 제한이 동작하지 않는다"


def test_요청_제한은_계정_기준이다():
    # IP 기준이면 회사·학교·모바일망처럼 IP를 공유하는 사용자끼리 서로를 막는다.
    # 반대로 IP만 바꾸면 제한이 그냥 풀린다
    from app.core.security import create_access_token

    class _Req:
        def __init__(self, token=None):
            self.headers = {"authorization": f"Bearer {token}"} if token else {}
            self.client = type("c", (), {"host": "10.0.0.1"})()

    a = C._account_key(_Req(create_access_token({"sub": "7"})))
    b = C._account_key(_Req(create_access_token({"sub": "8"})))
    assert a != b, "계정이 달라도 같은 한도를 나눠 쓰고 있다"
    assert a == C._account_key(_Req(create_access_token({"sub": "7"}))), \
        "같은 계정인데 한도가 따로 잡힌다"


def test_토큰이_없으면_IP로_되돌린다():
    class _Req:
        headers = {}
        client = type("c", (), {"host": "10.0.0.1"})()
    assert C._account_key(_Req()) == "10.0.0.1"


@pytest.mark.parametrize("헤더", ["", "Basic abc", "Bearer ", "Bearer 망가진토큰"])
def test_이상한_인증_헤더에도_터지지_않는다(헤더):
    class _Req:
        headers = {"authorization": 헤더}
        client = type("c", (), {"host": "10.0.0.1"})()
    assert C._account_key(_Req()) == "10.0.0.1"


def test_쓰는_길에는_모두_제한이_있다():
    """새로 만든 길에 제한을 빠뜨리지 않게 — 위 표에 없는 쓰기 길이 있으면 여기서 걸린다."""
    없는것 = [f"{sorted(r.methods)} {r.path}" for r in C.router.routes
            if {"POST", "PUT", "PATCH", "DELETE"} & set(getattr(r, "methods", ()))
            and not C.limiter._route_limits.get(f"{r.endpoint.__module__}.{r.endpoint.__name__}")]
    assert 없는것 == []


def test_읽기_엔드포인트에는_제한을_걸지_않는다():
    # 비로그인 읽기는 계정 키가 없어 IP로 떨어진다. Render처럼 프록시 뒤에서는
    # 모든 방문자가 한 IP로 보일 수 있어, 읽기에 제한을 걸면 서비스가 통째로 막힌다
    for 함수명 in ("get_feed", "count_new_posts", "list_posts", "list_comments", "get_post", "list_my_posts", "get_post_photo"):
        assert "request" not in inspect.signature(getattr(C, 함수명)).parameters, \
            f"{함수명}(읽기)에 요청 제한이 걸렸다"
