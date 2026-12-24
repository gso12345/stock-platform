"""네이버 증권의 순위 목록 읽기."""
import asyncio
import logging
import math
import re

from app.core.http import 빌린_비동기

from .common import NAVER_RANK_KINDS

log = logging.getLogger(__name__)


#: 네이버 증권의 순위 목록 — 네이버 화면이 읽는 JSON 그대로다(코스피·코스닥을 합쳐 매긴 순위, 한 쪽에 100줄까지).
#:
#: 예전에는 finance.naver.com/sise/*.nhn 의 HTML 표를 읽었다. 네이버가 그 쪽들을 없애고 새 화면으로 돌리면서
#: (표가 없는 빈 껍데기가 온다) 국내 순위가 통째로 비었다(사용자: "국내순위가 안나와").
NAVER_RANK_URL = "https://m.stock.naver.com/api/stocks/{종류}/all"
NAVER_RANK_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://m.stock.naver.com/",
}
#: 목록 줄의 시장(sosok) → (심볼 꼬리, 시장 이름)
_소속 = {"0": (".KS", "KOSPI"), "1": (".KQ", "KOSDAQ")}


def _수(v) -> "float | None":
    """'178,900' · '-0.12' · '10,458,992' → 숫자. '-'(아직 거래 없음)·빈칸은 None."""
    try:
        n = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _체결때(글) -> "int | None":
    """'2026-12-22T15:30:00+09:00' → 유닉스 초."""
    from datetime import datetime
    try:
        return int(datetime.fromisoformat(str(글)).timestamp())
    except (TypeError, ValueError):
        return None


def _거래대금_원(백만원, 가격: float, 거래량: int) -> int:
    """네이버의 누적 거래대금(백만원 단위)을 원으로. 지금가 × 거래량과 두 배 넘게 다르면(단위가 바뀌었으면) 그 곱을
    쓴다 — 하루 가격 제한폭이 ±30% 라 옳은 값이면 그만큼 벌어질 수 없다."""
    어림 = 가격 * 거래량
    if not 백만원 or not 어림:
        return int(어림)
    원 = 백만원 * 1_000_000
    return int(원 if 0.5 < 원 / 어림 < 2 else 어림)


def _순위줄(x: dict) -> "dict | None":
    """네이버 목록 한 줄 → 우리 순위 줄. 가격이 없으면 None."""
    코드, 가격 = str(x.get("itemCode") or ""), _수(x.get("closePrice"))
    소속 = _소속.get(str(x.get("sosok")))
    if not 소속 or not re.fullmatch(r"[0-9A-Z]{6}", 코드) or not 가격 or 가격 <= 0:
        return None
    거래량 = int(_수(x.get("accumulatedTradingVolume")) or 0)
    등락률 = _수(x.get("fluctuationsRatio")) or 0.0
    # 변동폭은 크기만 읽고 부호는 등락률을 따른다 — 둘의 부호가 어긋난 줄이 화면에 서지 않게
    변동 = abs(_수(x.get("compareToPreviousClosePrice")) or 0.0)
    return {
        "symbol":      f"{코드}{소속[0]}",
        "name":        str(x.get("stockName") or 코드),
        "market":      소속[1],
        "price":       가격,
        "change":      round(math.copysign(변동, 등락률), 2) if 등락률 else 0,
        "change_rate": 등락률,
        "volume":      거래량,
        "amount":      _거래대금_원(_수(x.get("accumulatedTradingValue")), 가격, 거래량),
        "market_cap":  int((_수(x.get("marketValue")) or 0) * 100_000_000),     # 억원
        "_종류":       str(x.get("stockEndType") or ""),
        "_체결":       _체결때(x.get("localTradedAt")),
    }


def _목록_읽기(몸: bytes) -> "tuple[list[dict], str]":
    """네이버 순위 목록 응답 → (순위 줄들, 장 상태). 스레드에서 돈다 — 한 쪽이 190KB 라 이벤트 루프에서 풀면
    0.15 CPU 에서 그동안 모든 요청이 선다."""
    import json
    j = json.loads(몸)
    if not isinstance(j, dict):
        return [], ""
    줄들 = [r for x in j.get("stocks") or [] if isinstance(x, dict) and (r := _순위줄(x))]
    return 줄들, str(j.get("marketStatus") or "")


#: 분류마다 무엇으로 줄 세우나(값이 큰 쪽부터) — 네이버가 이미 줄 세워 주지만, 화면에 적는 값과 순서가 어긋나지 않게
#: 그 값으로 한 번 더 세운다. 신고가·신저가는 네이버가 준 차례 그대로 둔다
_줄세움 = {
    "시가총액": lambda r: r["market_cap"],
    "상승률":   lambda r: r["change_rate"],
    "하락률":   lambda r: -r["change_rate"],
    "거래량":   lambda r: r["volume"],
    "거래대금": lambda r: r["amount"],
}


async def fetch_naver_rank(category: str) -> "tuple[list[dict], str]":
    """네이버 순위 목록 하나 → (줄들, 장 상태). 못 받으면 ([], "")."""
    종류 = NAVER_RANK_KINDS.get(category)
    if not 종류:
        return [], ""
    try:
        async with 빌린_비동기("네이버순위", timeout=8, headers=NAVER_RANK_HEADERS) as cl:
            r = await cl.get(NAVER_RANK_URL.format(종류=종류), params={"page": 1, "pageSize": 100})
        if r.status_code != 200:
            log.warning("국내 순위 %s: 네이버 %s", category, r.status_code)
            return [], ""
        줄들, 장 = await asyncio.to_thread(_목록_읽기, r.content)
    except Exception as e:
        log.warning("국내 순위 %s 받기 실패: %s", category, type(e).__name__)
        return [], ""
    if category in ("신고가", "신저가"):
        # 52주 목록은 금리·채권 ETF 가 채운다(날마다 조금씩 올라 늘 신고가다) — 회사만 남긴다
        줄들 = [r for r in 줄들 if r["_종류"] == "stock"]
    if 세움 := _줄세움.get(category):
        줄들.sort(key=세움, reverse=True)
    return 줄들, 장
