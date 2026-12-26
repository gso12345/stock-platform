"""미리 지어 눌러 둔 JSON — 큰 답을 요청마다 다시 쓰고 누르지 않는다.

답(dict)을 담아 두면 요청마다 JSON 으로 쓰고 GZip 미들웨어가 또 누른다. 종목이 천구백 개인 답은 그 일만 0.15 CPU 로 0.3초
넘게 걸렸다(그동안 이벤트 루프도 멈춘다). 그래서 gzip 으로 누른 바이트를 담아 두고 그대로 내보낸다. 메모리도 열 배쯤 아낀다.

지문(ETag)을 함께 보내, 브라우저가 같은 것을 이미 가졌으면 본문 없이 304 로 답한다(Cache-Control: no-cache — 쓰기 전에
늘 물어보라는 뜻이라 묵은 값을 보이지 않는다)."""
from __future__ import annotations

import gzip
import hashlib
import json
from typing import Any, NamedTuple

from fastapi import Request, Response


class 눌린글(NamedTuple):
    """지문은 누르기 전 글의 해시 — 같은 값이면 언제 지어도 같다"""
    지문: str
    눌린: bytes

    def 값(self) -> Any:
        """도로 풀어 읽은 값"""
        return json.loads(gzip.decompress(self.눌린))


def 누르기(값: Any) -> 눌린글:
    글 = json.dumps(값, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    # mtime 을 못 박아 같은 글이면 누른 것도 같게
    return 눌린글(hashlib.blake2b(글, digest_size=10).hexdigest(), gzip.compress(글, 6, mtime=0))


def 답하기(request: Request, 글: 눌린글) -> Response:
    """눌러 둔 것 그대로 — gzip 을 못 받는 쪽에만 풀어서, 이미 가진 쪽에는 304"""
    머리 = {"ETag": f'W/"{글.지문}"', "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
    if f'"{글.지문}"' in (request.headers.get("if-none-match") or ""):
        return Response(status_code=304, headers=머리)
    if "gzip" in (request.headers.get("accept-encoding") or "").lower():
        return Response(글.눌린, media_type="application/json", headers={**머리, "Content-Encoding": "gzip"})
    return Response(gzip.decompress(글.눌린), media_type="application/json", headers=머리)
