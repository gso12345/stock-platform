"""따로 제한을 달지 않은 길에도 기본 요청 횟수 제한(1분 300번)이 걸린다.

SlowAPIMiddleware 는 앱의 길 목록(app.routes)에서 부르는 함수를 찾아 세는데, 못 찾으면 **조용히 그냥 통과시킨다.**
FastAPI 0.137 부터는 include_router 가 길을 펼쳐 넣지 않아 바로 그렇게 됐다(올려 보다 확인). 오류도 안 나므로
버전을 올릴 때 이 시험이 아니면 모른다.
"""
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.main import app


def test_기본_제한이_걸린다():
    c = TestClient(app, headers={"X-Forwarded-For": "203.0.113.7"})
    답들 = [c.get("/api/v1/auth/oauth/providers").status_code for _ in range(302)]
    assert 답들[0] == 200 and 답들[-1] == 429
    assert 답들.count(200) == 300


def test_모든_길이_앱에_펼쳐져_있다():
    길들 = [r for r in app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/v1/")]
    assert len(길들) > 200
    assert all(callable(r.endpoint) for r in 길들)
