"""기록에 남는 글에서 열쇠(API 키·비밀번호)를 가린다.

바깥에 묻는 주소에 키가 실리는 곳이 있다 — Finnhub 은 token=, DART 는 crtfc_key=, FMP 는 apikey=, 한국은행은 길 안에
그대로 들어간다. 요청이 실패하면 예외 글에 그 주소가 통째로 담기고, 그 글은 서버 로그·관리자 화면의 오류 목록·원천
상태로 간다. 자리마다 조심하는 대신 남기는 문턱(로그 틀·errors·health)에서 한 번에 가린다.
"""
from __future__ import annotations

import logging
import os
import re
from functools import lru_cache
from urllib.parse import quote

가림 = "***"

#: 이름만 봐도 열쇠인 칸 — 값이 우리 것이 아니어도(남의 응답에 섞여 와도) 가린다
_칸 = re.compile(
    r"(?i)\b(token|access_token|apikey|api_key|crtfc_key|appkey|appsecret|client_secret|secret|password|passwd)"
    r"(=|%3D|\"?\s*:\s*\"?)([^&\s\"',;)}]+)")
#: 연결 주소의 비밀번호 — postgresql://이름:비밀번호@서버
_연결 = re.compile(r"(://[^:/\s@]+:)[^@\s]+(@)")
_열쇠이름 = re.compile(r"(KEY|SECRET|PW|PASSWORD|PASSPHRASE|TOKEN)$")
#: 이보다 짧은 값은 가리지 않는다 — 'sample'(한국은행 기본값) 같은 보통 낱말까지 지워진다
_짧음 = 8


@lru_cache(maxsize=1)
def _열쇠무늬() -> "re.Pattern[str] | None":
    from app.core.config import settings
    값들 = {str(v) for 이름, v in {**os.environ, **settings.model_dump()}.items() if v and _열쇠이름.search(이름.upper())}
    값들 = {v for v in 값들 if len(v) >= _짧음}
    모두 = 값들 | {quote(v, safe="") for v in 값들}
    # 긴 것부터 — 짧은 열쇠가 긴 열쇠의 앞부분이면 뒤가 남는다
    return re.compile("|".join(re.escape(v) for v in sorted(모두, key=len, reverse=True))) if 모두 else None


def 가리기(글: str) -> str:
    """글에서 열쇠를 지운다. 가리다 실패하면 원문 대신 그 사실만 남긴다 — 새는 것보다 낫다"""
    try:
        if 무늬 := _열쇠무늬():
            글 = 무늬.sub(가림, 글)
        return _연결.sub(rf"\1{가림}\2", _칸.sub(rf"\1\2{가림}", 글))
    except Exception as e:
        return f"(글을 가리지 못해 남기지 않음 — {type(e).__name__})"


class _가리는틀(logging.Formatter):
    """원래 틀이 만든 글(오류 스택까지)을 마지막에 한 번 가린다"""

    def __init__(self, 안쪽: logging.Formatter):
        super().__init__()
        self._안쪽 = 안쪽

    def format(self, record: logging.LogRecord) -> str:
        return 가리기(self._안쪽.format(record))


def 로그에_걸기() -> None:
    """지금 달려 있는 로그 출구마다 가리는 틀을 씌운다. uvicorn 은 앱을 부르기 전에 자기 출구를 단다"""
    for 이름 in (None, "uvicorn", "uvicorn.error", "uvicorn.access"):
        for 출구 in logging.getLogger(이름).handlers:
            if not isinstance(출구.formatter, _가리는틀):
                출구.setFormatter(_가리는틀(출구.formatter or logging.Formatter(logging.BASIC_FORMAT)))
