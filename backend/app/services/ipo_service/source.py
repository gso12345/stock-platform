"""38커뮤니케이션에서 한 쪽 받기 — https 가 안 되면 http 로 한 번 더."""
from __future__ import annotations

import os

import httpx

from app.core.http import SSL

#: 자료 원천. https 가 안 되면 http 로 한 번 더 묻는다
_바탕들 = [os.getenv("IPO_SOURCE_BASE", "https://www.38.co.kr"), "http://www.38.co.kr"]

_H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://www.38.co.kr/",
}
#: 쪽 사이에 쉬는 시간(초) — 남의 사이트를 몰아서 두드리지 않는다
쪽_쉼 = float(os.getenv("IPO_PAGE_PAUSE", 0.3))


# ── 받기 ──────────────────────────────────────────────────
_좋은바탕: "str | None" = None


def _글로(r) -> str:
    """38 은 EUC-KR(cp949) 이다. 알려 주는 것이 utf-8 이면 그것을 따른다."""
    본 = r.content
    알림 = (r.headers.get("content-type") or "").lower()
    머리 = 본[:2048].decode("ascii", "ignore").lower()
    if "utf-8" in 알림 or "charset=utf-8" in 머리:
        return 본.decode("utf-8", "replace")
    return 본.decode("cp949", "replace")


def _경로받기(경로: str) -> "tuple[str | None, str]":
    """원천의 한 쪽 — https 가 안 되면 http 로. (본문, 실패 이유)"""
    global _좋은바탕
    이유 = ""
    for 바탕 in ([_좋은바탕] if _좋은바탕 else []) + [b for b in _바탕들 if b != _좋은바탕]:
        try:
            r = httpx.get(f"{바탕}{경로}", headers=_H, timeout=12,
                          verify=SSL, follow_redirects=True)
        except Exception as e:
            이유 = f"연결 실패({type(e).__name__})"
            continue
        if r.status_code != 200:
            이유 = f"HTTP {r.status_code}"
            continue
        _좋은바탕 = 바탕
        return _글로(r), ""
    return None, 이유
