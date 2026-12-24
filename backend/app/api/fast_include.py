"""조각 라우터의 길을 앱에 옮겨 적는다 — 길마다 APIRoute 를 다시 짓지 않고.

FastAPI 의 include_router 는 길을 옮길 때마다 처음부터 다시 짓는다(함수 머리를 읽어 인자 검증기를 만드는 일). 종목 길은
조각 → /stocks → 앱으로 두 번 옮겨 세 번 지었고, 길 223개에 453번이었다 — 서버가 뜰 때 읽어 들이는 시간의 넷 중 하나가
이 되풀이였다(0.15 CPU 에서 1초 넘게). 바뀌는 것은 주소 머리와 꼬리표뿐이라, 이미 지은 길을 베껴 그 둘만 고친다.

FastAPI 의 속을 조금 안다(버전은 requirements.txt 가 붙잡는다). 표준 include_router 로 붙인 앱과 주소·차례·문서
(openapi)가 똑같은지 tests/server/test_fast_startup.py 가 본다. 여기서 모르는 꾸밈(공통 의존성·응답 등)이 붙은 라우터는
표준 방법으로 넘긴다."""
from __future__ import annotations

import copy

from fastapi import APIRouter
from fastapi.routing import APIRoute, request_response
from fastapi.utils import generate_unique_id, get_value_or_default
from starlette.routing import compile_path


def _베껴도_되나(받는: APIRouter, 주는: APIRouter) -> bool:
    return not (받는.dependencies or 받는.responses or 받는.callbacks or 받는.deprecated or not 받는.include_in_schema
                or 주는.on_startup or 주는.on_shutdown
                or any(type(길) is not APIRoute or 길.operation_id for 길 in 주는.routes))


def 길_붙이기(받는: APIRouter, 주는: APIRouter, prefix: str = "") -> None:
    """받는.include_router(주는, prefix=prefix) 와 같은 결과."""
    if not _베껴도_되나(받는, 주는):
        받는.include_router(주는, prefix=prefix)
        return
    for 길 in 주는.routes:
        새 = copy.copy(길)
        새.path = 받는.prefix + prefix + 길.path
        새.path_regex, 새.path_format, 새.param_convertors = compile_path(새.path)
        새.tags = [*받는.tags, *길.tags]
        새.response_class = get_value_or_default(길.response_class, 주는.default_response_class, 받는.default_response_class)
        새.dependency_overrides_provider = 받는.dependency_overrides_provider
        새.unique_id = generate_unique_id(새)
        새.app = request_response(새.get_route_handler())
        받는.routes.append(새)
