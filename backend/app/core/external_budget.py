"""바깥(야후·네이버·DART·FMP·Finnhub)에 묻는 횟수 — 접속 주소마다 따로 센다.

요청 제한(slowapi)은 '요청' 을 센다. 그런데 요청의 값은 고르지 않다 — 캐시에서 바로 내주는 요청은 거의 공짜고,
비싼 것은 **캐시에 없어 바깥에 묻는** 요청이다. 형식만 맞는 가짜 종목을 줄줄이 물으면 요청마다 바깥에 나가고,
그 횟수가 그대로 야후의 차단·FMP 의 하루 250회·DART 의 일일 한도를 깎는다(점검: 국내 재무 미스 한 번에 DART 22번).

그래서 '바깥에 묻는 요청' 만 따로 센다.
  · 캐시(또는 지난 값)에서 내주는 요청은 안 센다 — 같은 종목을 몇 번을 열어도 예산을 안 쓴다.
  · 다 쓰면: 지난 값이 있으면 429 대신 지난 값을 준다(부른 쪽이 고른다). 없으면 429 + Retry-After.
  · 창은 '움직이는 1분'(limits 의 moving window) — 1분 경계에서 두 배로 몰아 쓰지 못하게.

값(분당, 주소마다) — 정상 사용자가 1분에 종목 20개를 처음 열어도 남는 선:
  detail 40 · ohlcv 80(차트 기간 칩을 넘겨 보면 종목당 서너 번) · earnings 40 · fundamentals 40 · quant 40 ·
  news 20 · valuation 20 · disclosures 40 · financials 10(국내 미스 한 번이 DART 수십 번이라 좁게) · analyst 10 · forecasts 10 ·
  metrics-history 6(야후 재무제표 6종 — 예전 분당 6회 요청 제한을 그대로 '바깥에 물을 때만' 으로 옮겼다) ·
  news-image 60(그림 없는 기사의 대표 사진 — 화면이 보이는 기사마다 하나씩 묻는다. 종목 뉴스 세 쪽 남짓)

메모리에만 센다 — 서버가 하나라 충분하고, 다시 뜨면 비는 것도 괜찮다(분 단위 창이다).
"""
from __future__ import annotations

import math
import time

from fastapi import HTTPException
from limits import parse
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter

from app.core.rate_limit_key import 제한열쇠

예산표: dict[str, str] = {
    "detail": "40/minute",
    "ohlcv": "80/minute",
    "earnings": "40/minute",
    "fundamentals": "40/minute",
    "quant": "40/minute",
    "news": "20/minute",
    "news-image": "60/minute",
    "valuation": "20/minute",
    "disclosures": "40/minute",
    "financials": "10/minute",
    "analyst": "10/minute",
    "forecasts": "10/minute",
    "metrics-history": "6/minute",
}

_저장 = MemoryStorage()
_세기 = MovingWindowRateLimiter(_저장)
_한도 = {이름: parse(값) for 이름, 값 in 예산표.items()}


def _누구(request) -> str | None:
    if request is None:
        return None
    try:
        return 제한열쇠(request)
    except Exception:
        return None


def 쓰기(request, 이름: str) -> bool:
    """바깥에 한 번 묻겠다. 예산이 남았으면 한 칸 쓰고 True, 다 썼으면 False(이번 것은 안 센다).

    요청 없이 부르는 쪽(배경 갱신·시험의 내부 호출)은 세지 않는다 — 사람의 요청이 아니다."""
    누구 = _누구(request)
    if not 누구:
        return True
    return _세기.hit(_한도[이름], 이름, 누구)


def 남은수(request, 이름: str) -> int:
    누구 = _누구(request)
    if not 누구:
        return _한도[이름].amount
    return _세기.get_window_stats(_한도[이름], 이름, 누구).remaining


class 예산다씀(HTTPException):
    """바깥 조회 예산을 다 썼다 — 429. 언제 다시 되는지(Retry-After)를 같이 싣는다.
    HTTPException 이라 라우트 안 어디서 나든 FastAPI 가 그대로 429 로 내보낸다."""

    def __init__(self, 뒤초: int = 60):
        super().__init__(
            status_code=429,
            detail="잠깐 사이에 너무 많은 종목을 새로 불러왔어요. 잠시 뒤 다시 해 주세요.",
            headers={"Retry-After": str(max(1, int(뒤초)))},
        )


def 다씀(request, 이름: str) -> 예산다씀:
    """예산을 다 썼을 때 낼 429 — 창이 언제 비는지로 Retry-After 를 잡는다."""
    뒤 = 60
    누구 = _누구(request)
    if 누구:
        try:
            창 = _세기.get_window_stats(_한도[이름], 이름, 누구)
            뒤 = max(1, int(math.ceil(창.reset_time - time.time())))
        except Exception:
            pass
    return 예산다씀(뒤)


class 허락:
    """서비스에 넘기는 '바깥에 물어도 되나' — 부를 때마다 그 요청의 예산 한 칸을 쓴다.

    캐시가 어디까지 있는지는 서비스만 안다(메모리 → DB → 바깥). 그래서 라우트가 미리 세지 않고, 서비스가
    정말 바깥에 나가려는 순간에 이것을 부른다 — 캐시에서 내준 요청은 안 센다."""

    def __init__(self, request, 이름: str):
        self.request, self.이름 = request, 이름

    def __call__(self) -> bool:
        return 쓰기(self.request, self.이름)

    def 다씀(self) -> 예산다씀:
        return 다씀(self.request, self.이름)


def 비우기() -> None:
    """시험마다 새로 센다."""
    _저장.reset()
