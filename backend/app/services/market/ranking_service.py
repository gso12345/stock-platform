"""
주식 순위 서비스
- 한국: 네이버 증권 순위 목록(JSON) — 못 받으면 DB 에 남긴 마지막 순위, 그것도 없으면 전일 종가(FDR)
- 미국: Yahoo Finance 캐시 기반
"""
import math
import asyncio
import logging
import os
import sys
import threading
import time
import httpx
from app.core.http import SSL, 빌린_비동기
import re
from app.core.cache import cache
from app.core import memory
from app.services.listings.ticker_service import get_kr_db, get_fdr_price
from app.services.market.yf_service import SP500_SYMBOLS

log = logging.getLogger(__name__)

# 순위 캐시 수명.
#
# 예전에는 60초였다. 그런데 이 캐시를 채우는 Naver 갱신은 장중 60초,
# 휴장 중 10분 주기다. 즉 휴장 중에는 9분 동안 캐시가 비어 있었고, 그
# 사이 들어온 요청은 전부 '전일 종가(FDR)'로 순위를 새로 만들었다.
# 한국장은 하루 6시간 반만 열리므로, 대부분의 시간 동안 화면에 뜨는
# 순위가 어제 것이었다는 뜻이다. 게다가 그 계산은 2,872 종목을 훑는
# 일이라 요청이 몇 개만 겹쳐도 눈에 띄게 느려졌다.
#
# 캐시는 갱신 주기보다 넉넉히 길어야 한다. 스케줄러가 갱신할 때마다
# 덮어쓰므로, 길다고 값이 묵지 않는다 — 갱신과 갱신 사이에 구멍이
# 생기지 않게 하는 것이 목적이다.
RANK_TTL = 900          # 15분 (휴장 중 갱신 주기 10분보다 길게)

# 전체 종목을 훑어 만든 표를 잠깐 재사용한다. 카테고리가 7개라 이걸
# 안 하면 같은 계산을 7번 한다.
ROWS_TTL = 60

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
#: 분류 → 네이버 목록 이름. 거래대금·신고가·신저가도 네이버가 따로 매긴 목록이 있다 — 예전에는 그 셋이 없어 다른
#: 넷에서 어림했다(신고가는 그냥 '오늘 오른 종목' 이었다)
NAVER_RANK_KINDS = {
    "시가총액": "marketValue",
    "상승률":   "up",
    "하락률":   "down",
    "거래량":   "quantTop",
    "거래대금": "priceTop",
    "신고가":   "high52week",
    "신저가":   "low52week",
}
#: 목록 줄의 시장(sosok) → (심볼 꼬리, 시장 이름)
_소속 = {"0": (".KS", "KOSPI"), "1": (".KQ", "KOSDAQ")}

# 허용된 순위 카테고리 — 이 목록에 없는 값은 라우트에서 거절한다.
#
# 예전에는 검증이 없었다. category 가 그대로 캐시 키(rank:kr:{category})가 되고,
# 모르는 값이면 '시가총액'으로 취급해 2,873개 종목을 전부 정렬한 뒤 그 임의
# 키로 저장했다. 인증 없이 40번만 불러도 캐시가 4.3MB → 10.2MB 로 불었고,
# 500번이면 시세·차트·뉴스 캐시가 전부 밀려난다.
ALLOWED_CATEGORIES = tuple(NAVER_RANK_KINDS)
CATEGORY_PATTERN = "^(" + "|".join(ALLOWED_CATEGORIES) + ")$"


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


def 상장주식수(symbol: str) -> int:
    """종목의 상장주식수. 모르면 0.

    KRX(또는 그 CSV 사본)가 종목 목록과 함께 주는 값이라 정확하고, 분할·
    증자 때만 바뀌므로 하루 한 번 받아도 충분하다."""
    p = get_fdr_price(symbol) or {}
    return int(p.get("shares") or 0)


def _시가총액(symbol: str, price: float, p: dict) -> int:
    """시가총액 = 현재가 × 상장주식수.

    남이 만든 숫자를 받아 쓰는 대신 직접 계산한다. 이유가 둘 있다.

    1) 정확하다. 예전에는 Naver 시세 HTML 의 표에서 '몇 번째 칸'인지로
       시총을 읽었다. 네이버가 컬럼을 하나 끼워 넣으면 옆 칸(액면가 같은
       것)을 시총으로 읽게 되는데, 숫자가 나오긴 하므로 아무도 눈치채지
       못한다. 실제로 시가총액 순위에서 삼성전자가 사라지는 일이 있었다.
       거래대금 순위는 다른 페이지라 멀쩡했던 것이 단서였다.

    2) 최신이다. 주식수는 거의 안 변하고 가격만 변하므로, 실시간 가격을
       곱하면 시총도 실시간이 된다. 받아온 시총 값은 전일 종가 기준이다.

    주식수를 모르는 종목만 받아온 값을 쓴다 (신규 상장 직후 등)."""
    n = int(p.get("shares") or 0) or 상장주식수(symbol)
    if n > 0 and price > 0:
        return int(price * n)

    # 여기까지 오면 계산을 못 한 것이다. 넘겨받은 p 에만 시총이 있는지
    # 보면 안 된다 — p 가 실시간 시세면 거기엔 시총 칸이 아예 없다.
    #
    # 그래서 실제로 이런 일이 났다. 사람이 많이 보는 종목일수록 실시간
    # 시세가 채워져 있는데, 그 종목들만 시총이 0 이 되어 순위에서 통째로
    # 빠졌다. 시가총액 1위인 삼성전자가 가장 먼저 사라졌다.
    #
    # 목록과 함께 받아 둔 값이 있으면 그걸 쓴다. 전일 종가 기준이라
    # 정확하진 않지만, 0 으로 만들어 순위에서 지워 버리는 것보다는 낫다.
    if 받아둔것 := int(p.get("market_cap") or 0):
        return 받아둔것
    from app.services.listings.ticker_service import get_fdr_price
    return int((get_fdr_price(symbol) or {}).get("market_cap") or 0)


# ── FDR 전체 종목 기반 순위 ────────────────────────────────
def _build_all_kr_rows() -> list[dict]:
    """FDR 캐시에서 전체 KRX 종목 데이터 구성.

    2,872 종목을 훑는다. 카테고리마다 새로 만들면 같은 일을 7번 하므로
    결과를 짧게 캐시해 둔다."""
    if cached := cache.get("rank:kr:_rows"):
        return cached
    kr_db = get_kr_db()
    rows = []
    for item in kr_db:
        sym = item["s"]
        fdr = get_fdr_price(sym)
        live = cache.get(f"price:{sym}") or cache.get_stale(f"price:{sym}")
        # 실시간 캐시 우선, 없으면 FDR 일봉 데이터
        p = (live if live and live.get("price") and not live.get("_demo") else None) or fdr
        if not p or not p.get("price"):
            continue
        price  = p.get("price") or 0
        volume = p.get("volume") or 0
        rows.append({
            "symbol":      sym,
            "name":        item["n"],
            "market":      item["x"],
            "price":       price,
            "change":      p.get("change") or 0,
            "change_rate": p.get("change_rate") or 0,
            "volume":      volume,
            "amount":      (price * volume) if price and volume else 0,
            "market_cap":  _시가총액(sym, price, p),
            "high":        p.get("high") or 0,
            "low":         p.get("low") or 0,
        })
    if rows:
        cache.set("rank:kr:_rows", rows, ROWS_TTL)
    return rows


def _sort_kr(rows: list[dict], category: str) -> list[dict]:
    # 가격을 모르는 종목은 순위표에 넣지 않는다. 예전에는 뒤에 붙여
    # 100위 안을 채웠는데, '거래량 순위'인데 거래량을 모르는 종목이
    # 43위에 앉아 있으면 그 표는 순위표가 아니다.
    sortable = [r for r in rows if r.get("price")]

    if category == "상승률":
        sortable.sort(key=lambda x: x.get("change_rate") or -9999, reverse=True)
    elif category == "하락률":
        sortable.sort(key=lambda x: x.get("change_rate") or 9999)
    elif category == "거래대금":
        sortable.sort(key=lambda x: x.get("amount") or 0, reverse=True)
    elif category == "거래량":
        sortable.sort(key=lambda x: x.get("volume") or 0, reverse=True)
    elif category == "신고가":
        # 당일 등락률 상위 (신고가 근접)
        sortable = [r for r in sortable if (r.get("change_rate") or 0) > 0]
        sortable.sort(key=lambda x: x.get("change_rate") or 0, reverse=True)
    elif category == "신저가":
        # 당일 등락률 하위 (신저가 근접)
        sortable = [r for r in sortable if (r.get("change_rate") or 0) < 0]
        sortable.sort(key=lambda x: x.get("change_rate") or 0)
    else:  # 시가총액
        sortable.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)

    # 번호는 복사본에 매긴다(_sort_us 와 같은 이유) — 내보낼 100줄만
    return [dict(r, rank=i + 1) for i, r in enumerate(sortable[:100])]


# 미국 순위표 자체를 담아 둔다.
#
# 화면에 다섯 종목만 나오던 원인이 여기 있었다. _build_us_rows 는 캐시에
# 이미 있는 종목만 주워 담을 뿐 아무것도 새로 받지 않는다. 그런데
#   · price:{sym} 수명이 120초이고
#   · 이를 채우는 refresh_us_stocks 는 미국장이 열렸을 때만 도는데
#     (한국 낮에는 미국장이 닫혀 있다)
#   · 지난 값 보관함은 전체 400칸뿐이라 미국 종목 335개가 금방 밀려난다
# 그래서 한국 낮에 들어오면 주울 것이 거의 없었다.
#
# 종목별 시세 대신 '완성된 순위표'를 따로 담는다. 한 번 만들어 두면
# 장이 닫혀 있는 동안에도 화면이 비지 않는다.
US_ROWS_CK = "rank:us:rows"
US_ROWS_TTL = 900        # 15분
#: 표를 꺼내 고쳐 담는 일은 한 번에 하나만 — 이제 그 일을 워커 스레드에서 한다(_회차_담기). 둘이 같은 표를 읽고 따로
#: 담으면 뒤에 담은 쪽이 앞의 것을 지운다
_표_잠금 = threading.Lock()

#: 이보다 적으면 '제대로 못 만든 표' 로 보고 다시 채운다
US_MIN_ROWS = 50

#: 전종목 갱신이 겹치지 않게 하는 표시
_us_rows_refreshing = False


def us_universe() -> list[str]:
    """순위를 매길 대상 — 미국에 상장된 모든 종목.

    예전에는 코드에 적어 둔 335개(인기 20 + S&P500 발췌 315)가 전부였다.
    그러면 'S&P500 안에서의 순위' 이지 미국 시장 순위가 아니다. 러셀
    소형주도, 나스닥 중소형도, ETF 도 아예 후보에 없었다.

    목록은 이미 갖고 있다. us_tickers 가 NASDAQ Trader 의 심볼 디렉터리를
    받아 두는데(나스닥 + NYSE·AMEX·ARCA·BATS·IEX), 우선주·워런트·유닛 같은
    조회 안 되는 것은 그쪽에서 이미 걸러진다. 약 8~9천 종목이다.

    차례가 중요하다. 인기종목과 S&P500 을 앞에 둔다 —
    전종목을 한 번에 다 받을 수는 없어서 나눠 훑는데(refresh_us_rows),
    앞에서부터 채워지므로 아직 절반만 받은 상태에서도 시가총액 상위는
    제대로 나온다. 알파벳 순으로 훑으면 A 로 시작하는 종목만 있는
    엉뚱한 순위가 한동안 뜬다.

    목록을 못 받았으면(내장 182개로 떨어진 상태) 예전처럼 335개로 돈다 —
    적은 목록으로 도는 것과 아예 안 나오는 것 중에는 전자가 낫다.
    """
    from app.services.scheduler import POPULAR_US

    """대표 ETF 를 앞줄에 함께 둔다.

    미국 목록을 GitHub 거울에서 받게 했는데(NASDAQ Trader 가 막힐 때),
    그 거울에는 NYSE Arca 가 없다. SPY·QQQ 같은 대표 ETF 가 거기 있어서
    거울로만 돌면 순위에서 통째로 빠진다 — 6,813 종목을 받아 놓고
    정작 거래대금 1위를 잃는 셈이다.

    앞줄에 박아 두면 어느 목록이 오든 안 잃는다. 순위표는 시세를 받은
    것만 담으므로, 거래소가 어디든 값만 오면 제자리를 찾아간다."""
    대표ETF = ["SPY", "QQQ", "IWM", "DIA", "VOO", "VTI", "GLD", "SLV",
               "TQQQ", "SQQQ", "SOXL", "SOXS", "ARKK", "XLK", "XLF", "XLE"]

    앞줄 = list(dict.fromkeys(POPULAR_US + 대표ETF + SP500_SYMBOLS))
    try:
        from app.services.listings.ticker_service import get_us_db
        전체 = [t["s"] for t in get_us_db() if t.get("s")]
    except Exception as e:
        log.debug("미국 종목 목록을 못 읽음: %s", type(e).__name__)
        전체 = []

    # 목록을 못 받았어도(내장 182개로 떨어진 상태) 그냥 이어 붙이면 된다.
    # 앞줄이 늘 먼저 오므로 결과는 '앞줄 + 조금' 이고, 예전 335개보다
    # 나쁠 수 없다. 따로 막을 것이 없어서 가드를 두지 않는다.
    본것 = set(앞줄)
    return 앞줄 + [s for s in 전체 if s not in 본것]


def _미국ETF들() -> set:
    """나스닥 목록에서 ETF 인 종목 — 순위 줄에 'ETF' 라고 적는다(화면이 ETF 화면으로 연다). 못 읽으면 빈 것"""
    try:
        from app.services.listings.ticker_service import get_us_db
        return {t["s"] for t in get_us_db() if t.get("s") and t.get("m") == "ETF"}
    except Exception:
        return set()


def _us_rows_from_cache() -> list[dict]:
    """지금 캐시에 있는 것만 주워 담는다 (새로 받지 않는다)."""
    rows = []
    #: ETF 는 줄에 kind='ETF' 를 단다 — 예전엔 순위에서 QQQ·SPY 를 누르면 /stocks/US/QQQ 로 열려, 종목 상세가 ETF 를
    #  못 알아보고 재무제표·투자의견 탭을 그렸다(검색·스크리닝은 ETF 로 연다, 점검)
    ETF들 = _미국ETF들()
    for sym in us_universe():
        p = cache.get(f"price:{sym}") or cache.get_stale(f"price:{sym}")
        if not p:
            continue
        price  = p.get("price") or 0
        volume = p.get("volume") or 0
        rows.append({
            "symbol":      sym,
            "name":        p.get("name", sym),
            "price":       price,
            "change":      p.get("change") or 0,
            "change_rate": p.get("change_rate") or 0,
            "volume":      volume,
            "amount":      price * volume if price and volume else 0,
            "market_cap":  p.get("market_cap") or _주식수로_시총(sym, price),
            "regular_time": p.get("regular_time") or 0,
            "_demo":       p.get("_demo", False),
            **({"kind": "ETF"} if sym in ETF들 else {}),
        })
    return rows


# ── 전종목 — 나스닥 종목 목록 ──────────────────────────────────
# 해외 순위표는 미국 상장 전종목(약 6,800)을 기준으로 해야 한다. 그런데 표를
# 채우는 길이 야후뿐이었고, 프로덕션에서는 야후 일괄 시세(v7/quote, 인증 토큰
# 필요)가 막혀 spark 로만 받는다(관리자 화면 '해외 순위표 · 야후 spark(v7)').
#   · spark 는 시가총액을 안 준다 — 해외 순위의 첫 탭 '시가총액' 이 서지 못했다
#   · 서버가 뜨면 300종목만 훑고(메모리) 나머지는 30분마다 1,500개씩 이어 훑어,
#     전종목이 차기까지 두 시간이 넘었다. 재배포·재시작마다 300 부터 다시였다
#     — 관리자 화면에 '279/300종목 · 표 352줄' 로 찍힌 것이 그 상태다
#
# 나스닥 종목 목록(screener)은 요청 한 번에 전종목의 가격·등락·거래량·시가총액을
# 준다. 서버가 뜰 때와 장이 하나 끝날 때마다 받아 표를 전종목으로 채운다.
# 같은 응답에서 '주식 수'(시가총액 ÷ 가격)도 구해 두고, 야후 spark 로 받은 지금
# 가격에 곱해 시가총액을 낸다.
#
# 장중에는 이 목록이 오늘 값인지 어제 마감 값인지 여기서 가릴 수 없다. 그래서
# '마지막으로 끝난 장' 의 값으로 넣는다 — 오늘 등락률 순위(한 장끼리만 견준다)
# 에는 야후로 방금 받은 종목만 들어가고, 이 줄들은 장이 끝나 다시 받을 때 든다.
NASDAQ_SCREENER = "https://api.nasdaq.com/api/screener/stocks"
_나스닥_H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.nasdaq.com",
    "Referer": "https://www.nasdaq.com/",
}
#: 못 받았으면 다시 묻기까지(초). 처음 두 번은 나스닥_첫실패쉼 뒤에 다시 묻는다 — 서버가 막 떠 바쁠 때(0.15 CPU) 끊긴
#: 것일 수 있는데, 한 번 끊겼다고 한 시간을 쉬면 그동안 전 종목 표가 안 찬다
나스닥_실패쉼 = int(os.getenv("US_NASDAQ_RETRY_SEC", 3600))
나스닥_첫실패쉼 = 600
#: 장이 끝나고 이만큼 지나서 받는다(분) — 마감 직후에는 목록이 덜 고쳐져 있을 수 있다
나스닥_마감여유분 = 30
_주식수: dict = {}
_나스닥_장 = None            # 이 프로세스가 표에 넣은 나스닥 목록이 어느 장의 것인지
_나스닥_줄수 = 0
_나스닥_시도때 = 0.0
_나스닥_실패수 = 0           # 잇달아 못 받은 수(받으면 0)
_주식수_불러옴 = False
_나스닥_자물쇠 = threading.Lock()
#: 훑기가 전종목을 다 채웠나 — 목록의 모든 종목을 확인했다(_확인한것)
_한바퀴 = False
#: 다 차기 전까지 — 시세가 온 종목과, 없는종목_물음 번 물어도 안 온 종목(야후가 모르는 것). 하루 안에 남긴 표에서 깐 종목도 든다
_확인한것: set = set()
_안온수: dict = {}
없는종목_물음 = 2


def _주식수로_시총(sym: str, 가격) -> float:
    n = _주식수.get(sym)
    return n * 가격 if n and 가격 else 0


def 나스닥_주식수() -> dict:
    """{심볼: 주식 수(나스닥 목록의 시가총액 ÷ 가격)} — 스크리닝이 해외 회사 시가총액의 닻으로 쓴다(못 받았으면 빈 것)"""
    return _주식수


def 전종목_채움() -> bool:
    """순위표가 전종목을 담았나 — 나스닥 전종목을 넣었거나 훑기가 목록의 모든 종목을 확인했다.

    아직이면 스케줄러가 장이 닫혀 있어도, 아무도 안 쓰는 동안에도 10분마다 마저 채운다(나스닥이 막혔을 때)."""
    return _나스닥_장 is not None or _한바퀴


def _나스닥수(v) -> "float | None":
    """'$227.52' · '3,456,789,000,000.00' · '-0.537%' → 수. 'NA'·빈칸은 None."""
    글 = str(v or "").replace("$", "").replace(",", "").replace("%", "").strip()
    try:
        return float(글)
    except ValueError:
        return None


_이름꼬리 = re.compile(
    r"\s+(?:Class [A-Z]\s+)?(?:Common Stock|Common Shares|Ordinary Shares?|"
    r"American Depositary Shares?|American Depository Shares?|Depositary Shares?)\b.*$", re.I)


def 나스닥_목록_읽기(j) -> list:
    """나스닥 종목 목록 응답 → 표의 줄 모양(가격이 있는 것만).

    download=true 면 data.rows, 아니면 data.table.rows 에 줄이 온다. 우선주·
    클래스는 'BRK/B' 처럼 오는데 우리(야후) 꼴은 'BRK-B' 다. 이름 끝의
    'Common Stock' 같은 꼬리는 뗀다."""
    if not isinstance(j, dict):
        return []
    data = j.get("data") or {}
    줄들 = data.get("rows") or (data.get("table") or {}).get("rows") or []
    out = []
    for z in 줄들:
        if not isinstance(z, dict):
            continue
        sym = str(z.get("symbol") or "").strip().upper().replace("/", "-").replace("^", "-")
        가격 = _나스닥수(z.get("lastsale"))
        if not sym or not 가격 or 가격 <= 0:
            continue
        cap = _나스닥수(z.get("marketCap"))
        거래량 = _나스닥수(z.get("volume")) or 0
        이름 = _이름꼬리.sub("", str(z.get("name") or "")).strip() or sym
        out.append({
            "symbol": sym, "name": 이름, "price": 가격,
            "change": _나스닥수(z.get("netchange")) or 0,
            "change_rate": _나스닥수(z.get("pctchange")) or 0,
            "volume": int(거래량), "amount": 가격 * 거래량,
            "market_cap": cap if cap and cap > 0 else 0,
        })
    return out


def 나스닥_주식수_읽기(j) -> dict:
    """나스닥 종목 목록 응답 → {심볼: 주식 수(시가총액 ÷ 가격)}."""
    return {r["symbol"]: r["market_cap"] / r["price"] for r in 나스닥_목록_읽기(j) if r["market_cap"]}


def 나스닥_분류_읽기(j) -> dict:
    """나스닥 종목 목록 응답 → {심볼: (업종, 산업, 국가)} — 스크리닝의 섹터·산업·국가 칸.

    순위표의 줄에는 넣지 않는다. 표의 줄은 야후 시세로 자주 덮이는데(_아는값_지키기 는 시가총액·
    이름만 지킨다) 그때 이 칸들이 사라진다. 그래서 따로 둔다(나스닥_분류)."""
    if not isinstance(j, dict):
        return {}
    data = j.get("data") or {}
    줄들 = data.get("rows") or (data.get("table") or {}).get("rows") or []
    out = {}
    for z in 줄들:
        if not isinstance(z, dict):
            continue
        sym = str(z.get("symbol") or "").strip().upper().replace("/", "-").replace("^", "-")
        칸 = tuple(sys.intern(str(z.get(k) or "").strip()) for k in ("sector", "industry", "country"))
        if sym and any(칸):
            out[sym] = 칸
    return out


def 나스닥_상장해_읽기(j) -> dict:
    """나스닥 종목 목록 응답 → {심볼: 상장한 해}. 스크리닝이 새로 상장한 종목(첫 연간 공시 전이라 재무 칸이 빈다 —
    스페이스X·SK하이닉스 ADR)을 알린다"""
    if not isinstance(j, dict):
        return {}
    data = j.get("data") or {}
    줄들 = data.get("rows") or (data.get("table") or {}).get("rows") or []
    out = {}
    for z in 줄들:
        if not isinstance(z, dict):
            continue
        sym = str(z.get("symbol") or "").strip().upper().replace("/", "-").replace("^", "-")
        해 = str(z.get("ipoyear") or "").strip()
        if sym and len(해) == 4 and 해.isdigit():
            out[sym] = int(해)
    return out


#: {심볼: (업종, 산업, 국가)} — 나스닥 전종목을 받을 때 채운다. 비었으면 DB 에서 한 번 읽는다
_나스닥_분류: dict = {}
_나스닥_분류_읽음 = False
#: {심볼: 상장한 해} — 분류와 같이 받고 같은 줄에 남긴다
_나스닥_상장해: dict = {}
_나스닥_상장해_읽음 = False


def _분류_db(쓰기: "dict | None" = None, 상장해: "dict | None" = None, 칸: str = "classes") -> dict:
    """DB(ranking_snapshots 의 'US_CLS' 줄)에서 읽거나(칸 — 'classes' 분류, 'ipo_years' 상장한 해) 쓴다.
    실패하면 빈 것."""
    from datetime import datetime
    from app.db.database import SessionLocal
    from app.models.stock import RankingSnapshot
    db = SessionLocal()
    try:
        줄 = db.get(RankingSnapshot, "US_CLS")
        if 쓰기 is None:
            if 줄 and isinstance(줄.data, dict) and isinstance(줄.data.get(칸), dict):
                if 칸 == "ipo_years":
                    return {k: int(v) for k, v in 줄.data[칸].items() if isinstance(v, int)}
                return {k: tuple(v) for k, v in 줄.data[칸].items() if isinstance(v, list)}
            return {}
        값 = {"classes": {k: list(v) for k, v in 쓰기.items()}, "ipo_years": dict(상장해 or {}), "source": "nasdaq"}
        if 줄:
            줄.data, 줄.fetched_at = 값, datetime.utcnow()
        else:
            db.add(RankingSnapshot(market="US_CLS", data=값, fetched_at=datetime.utcnow()))
        db.commit()
        return 쓰기
    except Exception as e:
        db.rollback()
        log.debug("나스닥 분류 DB 실패: %s", type(e).__name__)
        # 읽다가 실패한 것은 '없다' 가 아니다 — None 이면 부르는 쪽이 조금 뒤에 다시 읽는다
        return None if 쓰기 is None else {}
    finally:
        db.close()


#: DB 를 못 읽었을 때 다시 읽기까지(초) — 예전엔 읽기 전에 '읽었다' 를 표시해, 서버가 뜰 때 DB 가 잠깐 안 되면 이
#: 프로세스 내내 나스닥 분류(나라 — 해외 회사 시가총액 바로잡기에 쓴다)를 다시 안 읽었다(점검)
_DB_다시읽기_초 = 60.0
#: 마지막으로 DB 읽기에 실패한 때 — 그 뒤 _DB_다시읽기_초 동안은 다시 안 읽는다(요청마다 DB 를 두드리지 않게)
_분류_실패때 = {"classes": -1e9, "ipo_years": -1e9}


def 나스닥_분류() -> dict:
    """{심볼: (업종, 산업, 국가)}. 이 프로세스에서 아직 안 받았으면 DB 에 남긴 것을 쓴다."""
    global _나스닥_분류, _나스닥_분류_읽음
    if not _나스닥_분류 and not _나스닥_분류_읽음 and time.monotonic() - _분류_실패때["classes"] >= _DB_다시읽기_초:
        값 = _분류_db()
        if 값 is None:
            _분류_실패때["classes"] = time.monotonic()
        else:
            _나스닥_분류_읽음 = True
            _나스닥_분류 = 값
    return _나스닥_분류


def 나스닥_상장해() -> dict:
    """{심볼: 상장한 해}. 이 프로세스에서 아직 안 받았으면 DB 에 남긴 것을 쓴다."""
    global _나스닥_상장해, _나스닥_상장해_읽음
    if not _나스닥_상장해 and not _나스닥_상장해_읽음 and time.monotonic() - _분류_실패때["ipo_years"] >= _DB_다시읽기_초:
        값 = _분류_db(칸="ipo_years")
        if 값 is None:
            _분류_실패때["ipo_years"] = time.monotonic()
        else:
            _나스닥_상장해_읽음 = True
            _나스닥_상장해 = 값
    return _나스닥_상장해


def 마친장(now_utc=None) -> "tuple":
    """마지막으로 끝난 미국 정규장 — (그날, 마감 시각 유닉스 초).

    마감(16:00 ET) 뒤 나스닥_마감여유분 이 지나야 그날 장이 '끝난' 것으로 본다.
    휴장일(공휴일)은 모른다 — 그날을 끝난 장으로 볼 뿐, 값은 그 전 장 그대로다."""
    from datetime import datetime as _dt, time as _t, timedelta as _td, timezone as _tz
    from app.services.market.market_hours import _et_now
    et = _et_now(now_utc or _dt.now(_tz.utc))
    날 = et.date()
    if et.weekday() >= 5 or et.time() < _t(16, 나스닥_마감여유분):
        날 -= _td(days=1)
    while 날.weekday() >= 5:
        날 -= _td(days=1)
    마감 = _dt(날.year, 날.month, 날.day, 16, 0, tzinfo=et.tzinfo)
    return 날, int(마감.timestamp())


def _나스닥_쌓기(줄들: list, 마감: int) -> int:
    """전종목 줄을 표에 넣는다. 야후로 받은 더 새 값(같은 장이나 뒤 장)이 있으면 그
    가격은 두고 모르는 시가총액만 채운다. 표의 줄 수를 돌려준다."""
    with _표_잠금:
        표 = cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or []
        모음 = {r["symbol"]: r for r in 표 if r.get("symbol")}
        for z in 줄들:
            z = {**z, "regular_time": 마감}
            옛 = 모음.get(z["symbol"])
            if 옛 and (옛.get("regular_time") or 0) >= 마감:
                if not 옛.get("market_cap") and (n := _주식수.get(z["symbol"])) and 옛.get("price"):
                    모음[z["symbol"]] = {**옛, "market_cap": n * 옛["price"]}
                continue
            모음[z["symbol"]] = _아는값_지키기(옛, z)
        cache.set(US_ROWS_CK, list(모음.values()), US_ROWS_TTL)
    return len(모음)


def _주식수_db(쓰기: "dict | None" = None) -> "tuple[dict, float]":
    """DB(ranking_snapshots 의 'US_SHARES' 줄)에서 읽거나 쓴다."""
    from datetime import datetime, timezone as _tz
    from app.db.database import SessionLocal
    from app.models.stock import RankingSnapshot
    db = SessionLocal()
    try:
        줄 = db.get(RankingSnapshot, "US_SHARES")
        if 쓰기 is None:
            if 줄 and isinstance(줄.data, dict) and 줄.data.get("shares"):
                at = 줄.fetched_at.replace(tzinfo=_tz.utc).timestamp() if 줄.fetched_at else 0.0
                return dict(줄.data["shares"]), at
            return {}, 0.0
        값 = {"shares": 쓰기, "source": "nasdaq"}
        if 줄:
            줄.data, 줄.fetched_at = 값, datetime.utcnow()
        else:
            db.add(RankingSnapshot(market="US_SHARES", data=값, fetched_at=datetime.utcnow()))
        db.commit()
        return 쓰기, time.time()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def 나스닥_챙기기() -> int:
    """전종목 목록을 준비한다. 이번에 받아 표에 넣은 줄 수(안 받았으면 0).

    · 처음 부르면 DB 의 주식 수부터 읽는다 — 받기 전에도 시가총액을 낼 수 있게
    · 이 프로세스에서 아직 안 받았거나 장이 하나 더 끝났으면 받는다. 못 받으면
      한동안(처음 두 번은 나스닥_첫실패쉼, 그 뒤로는 나스닥_실패쉼) 다시 묻지 않는다
    순위표를 쌓기 전에 부른다(뒤에서 도는 일이라 받는 동안 기다려도 된다)."""
    global _주식수, _나스닥_장, _나스닥_줄수, _나스닥_시도때, _나스닥_실패수, _주식수_불러옴, _나스닥_분류, _나스닥_상장해
    from app.core import health
    if not _나스닥_자물쇠.acquire(blocking=False):
        return 0                       # 다른 쪽이 받는 중
    try:
        if not _주식수_불러옴:
            _주식수_불러옴 = True
            try:
                있던것, _ = _주식수_db()
                if 있던것:
                    _주식수 = 있던것
            except Exception as e:
                log.debug("주식 수 읽기 실패: %s", type(e).__name__)
        장, 마감 = 마친장()
        쉼 = min(나스닥_첫실패쉼, 나스닥_실패쉼) if _나스닥_실패수 <= 2 else 나스닥_실패쉼
        if _나스닥_장 == 장 or time.time() - _나스닥_시도때 < 쉼:
            return 0
        if not memory.has_headroom("해외 전종목"):
            return 0
        _나스닥_시도때, _나스닥_실패수 = time.time(), _나스닥_실패수 + 1       # 다 받으면 아래에서 0 으로
        try:
            r = httpx.get(NASDAQ_SCREENER, params={"tableonly": "true", "download": "true"},
                          headers=_나스닥_H, timeout=30, verify=SSL)
        except Exception as e:
            health.record_fail("해외 전종목(나스닥)", f"연결 실패({type(e).__name__})")
            return 0
        if r.status_code != 200:
            health.record_fail("해외 전종목(나스닥)", f"HTTP {r.status_code}")
            return 0
        try:
            j = r.json()
            줄들 = 나스닥_목록_읽기(j)
            분류 = 나스닥_분류_읽기(j)
            상장해 = 나스닥_상장해_읽기(j)
        except Exception:
            줄들, 분류, 상장해 = [], {}, {}
        r = j = None
        if len(분류) >= 500:
            _나스닥_분류, _나스닥_상장해 = 분류, 상장해
            _분류_db(분류, 상장해)
        if len(줄들) < 500:
            health.record_fail("해외 전종목(나스닥)", f"목록이 비었거나 모양이 바뀜({len(줄들)}종목)")
            return 0
        _주식수 = {z["symbol"]: z["market_cap"] / z["price"] for z in 줄들 if z["market_cap"]}
        try:
            _주식수_db(_주식수)
        except Exception as e:
            log.debug("주식 수 남기기 실패: %s", type(e).__name__)
        표줄수 = _나스닥_쌓기(줄들, 마감)
        # 쉼은 못 받았을 때만이다 — 받았으면 다음 장이 끝나는 대로 받는다
        _나스닥_장, _나스닥_줄수, _나스닥_시도때, _나스닥_실패수 = 장, len(줄들), 0.0, 0
        health.record_ok("해외 전종목(나스닥)", None,
                         f"{len(줄들):,}종목 · {장.month}/{장.day} 장 · 순위표 {표줄수:,}줄")
        return len(줄들)
    finally:
        _나스닥_자물쇠.release()


def _build_us_rows() -> list[dict]:
    """순위를 만들 표를 돌려준다.

    담긴 표가 있으면 그것을, 없으면 지금 있는 시세를 지난 표 위에 쌓는다.

    여기가 '엔비디아가 순위에 안 뜬다' 의 주범이었다. 훑는 쪽
    (refresh_us_rows)은 표를 쌓게 고쳤는데, 사용자가 순위를 열 때 도는
    이 함수는 그대로 새로 만들고 있었다. 그래서 이런 일이 벌어졌다 —

      1. 훑기를 여러 회차 돌려 6,882 종목짜리 표를 쌓아 둔다. 1위 엔비디아.
      2. 15분이 지나 US_ROWS_CK 가 만료된다.
      3. 그때 사용자가 순위를 연다. 이 함수가 price:{sym} 를 주워 담는데,
         보관함이 400칸뿐이라 살아남은 건 마지막 회차 몇백 개뿐이다.
      4. 그 몇백 개가 US_MIN_ROWS(50)보다 많으니 '쓸 만한 표' 로 보고
         6,882줄짜리 표를 덮어써 버린다.
      5. 엔비디아는 한참 전 회차에 훑은 종목이라 그 몇백 개에 없다.
         시가총액 1위가 목록에서 사라진다.

    재현해 보면 그대로다 — 누적 371줄(1위 NVDA)이 60줄로 덮이고 1위가
    엉뚱한 ETF 가 된다.

    쌓기로 바꾸면 만료는 '다시 담을 때가 됐다' 는 뜻일 뿐, 표를 버리라는
    뜻이 아니게 된다. 표는 한 덩어리로 담기므로 보관함 한도와 무관하다."""
    if 담긴표 := cache.get(US_ROWS_CK):
        return 담긴표

    with _표_잠금:
        rows = _표에_쌓기(_us_rows_from_cache())
        if len(rows) >= US_MIN_ROWS:
            cache.set(US_ROWS_CK, rows, US_ROWS_TTL)
    return rows


#: 한 요청에 담는 종목 수. 주소 길이 한계가 있어 늘리기 어렵다
US_BATCH = 100

#: 한 번 돌 때 훑는 종목 수.
#
# 전종목이 8~9천이라 한 번에 다 받으면 몇 분씩 걸리고, 그동안 0.15 CPU 를
# 통째로 물고 있게 된다. 나눠서 훑고 다음 번에 이어 받는다 — 뉴스 수집이
# 언론사를 돌아가며 가져오는 것과 같은 방식이다.
# 1500개면 요청 15번, 대략 30초 안팎이다.
US_SWEEP = int(os.getenv("US_SWEEP", 1500))

#: 서버가 막 시작했을 때만 쓰는, 더 작은 양.
#
# 시작 직후는 라이브러리를 다 올린 직후라 메모리가 가장 높다. 거기서
# 1500개를 훑다가 프로덕션이 3분 만에 96%(493/512MB)까지 올라가 강제
# 재시작을 반복했다. 화면이 비지 않을 만큼만 채우고(앞쪽이 인기종목·
# S&P500 이라 300개면 상위 순위는 제대로 나온다) 나머지는 주기 갱신이
# 이어서 돈다 — 커서가 남아 있으므로 훑던 자리에서 계속된다.
US_STARTUP_SWEEP = int(os.getenv("US_STARTUP_SWEEP", 300))

#: 어디까지 훑었는지. 다음 번에 그 다음부터 이어 간다
_us_cursor = 0


#: 표를 담아 두는 자리는 US_ROWS_CK 다. 여기서는 그 표에 이번 회차 결과를
#: 덮어쓴다 — 매번 새로 만들지 않는다.
def _표에_쌓기(이번회차: list[dict], 지난표: "list[dict] | None" = None) -> list[dict]:
    """지난 표(안 주면 담아 둔 표)에 이번에 받은 것을 덮어쓴다.

    왜 새로 안 만드는가 —

    _us_rows_from_cache 는 종목마다 price:{sym} 를 캐시에서 읽는다. 그런데
    지난 값 보관함이 400칸뿐인데(STALE_MAX_ITEMS) 종목이 6,884개다. 한 바퀴를
    도는 데 다섯 회차가 걸리므로, 5회차를 훑을 때쯤이면 1회차에 받은 것은
    신선 캐시에서 만료되고 400칸에서도 밀려나 있다.

    그래서 매 회차 표를 새로 만들면 '방금 훑은 1,500개 언저리' 만 남는다.
    시가총액 순위인데 그 1,500개 안에서의 순위가 뜬다 — 종목을 372개에서
    6,884개로 늘리자 오히려 순위가 더 이상해진 이유가 이것이다.

    표 자체는 한 덩어리로 담기므로(항목 하나로 세어진다) 보관함 한도와
    상관없다. 거기에 쌓으면 한 바퀴를 다 돌았을 때 전종목이 모인다.

    오래된 줄은 그대로 둔다. 종가는 안 변하고, 장중이라도 몇십 분 전
    가격이 아예 빠지는 것보다 낫다 — 빠지면 그 종목이 순위에서 사라진다."""
    if 지난표 is None:
        지난표 = cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or []
    모음 = {r["symbol"]: r for r in 지난표 if r.get("symbol")}
    for r in 이번회차:
        sym = r.get("symbol")
        if not sym:
            continue
        옛 = 모음.get(sym)
        # 표에 더 뒤 장의 값이 있으면 지킨다 — 장이 끝나고 나스닥 전종목(마감값)을
        # 넣은 뒤, 몇 시간 묵은 시세 캐시가 그것을 덮어 되돌리지 않게
        if 옛 and (옛.get("regular_time") or 0) > (r.get("regular_time") or 0) > 0:
            continue
        모음[sym] = _아는값_지키기(옛, r)
    return list(모음.values())


#: 0 은 '0' 이 아니라 '모른다' 는 뜻인 항목들.
#
# 시가총액이 0인 회사는 없다. 거래량 0은 있을 수 있지만(거래 정지) 이름이
# 빈 것은 없다. 이런 자리에 0/빈값이 들어오면 값이 아니라 '이번엔 못 받았다'
# 는 뜻이다. 체결 시각도 그렇다 — 시각을 안 주는 곳(yfinance 단건)의 시세가 덮어도
# 알던 시각을 남긴다. 시각이 없는 줄은 DB 에 안 남는다(_전종목_싸기).
_모르면_0으로_오는것 = ("market_cap", "name", "regular_time")


def _아는값_지키기(옛줄: "dict | None", 새줄: dict) -> dict:
    """새로 받은 줄에 빠진 것이 있으면 알던 값을 남긴다.

    엔비디아가 시가총액 순위에서 통째로 사라진 두 번째 원인이 여기다.
    price:{sym} 를 쓰는 곳이 열 군데가 넘는데, 그중 몇은 시가총액을 안 담는다 —

      · 배치 조회가 안 되는 종목의 단건 폴백(_fetch_yf_quote_single_sync)은
        market_cap 을 0 으로 박아 넣는다. fast_info 에 그 값이 없어서다.
      · 종목 상세 화면을 열면 그 응답으로 price:{sym} 를 덮어쓴다. 거기엔
        시가총액이 없을 수 있다.

    그렇게 한 번 0 으로 덮이면, 시가총액 순위는 그 종목을 아예 빼 버린다
    (0 을 '시가총액 0원' 으로 보여 주는 것보다 빼는 게 맞다). 인기 종목일수록
    상세 화면이 자주 열리니, 하필 제일 큰 회사부터 사라진다.

    그래서 덮어쓸 때 이 항목들만 지킨다. 새 값이 있으면 새 값이 이긴다 —
    시가총액은 실제로 변하니까. 새 값이 0/빈값일 때만 알던 값을 남긴다."""
    if not 옛줄:
        return 새줄
    지킬것 = {k: 옛줄[k] for k in _모르면_0으로_오는것
              if not 새줄.get(k) and 옛줄.get(k)}

    # 이름은 빈값으로 안 온다 — 단건 폴백이 name 을 심볼로 채운다
    # ("NVDA"). 빈값 검사로는 안 걸리는데, 목록에는 회사 이름 대신
    # 티커만 뜨게 된다. 이름이 심볼과 같으면 '모른다' 로 본다.
    이름, 심볼 = 새줄.get("name"), 새줄.get("symbol")
    if 이름 and 심볼 and 이름 == 심볼 and 옛줄.get("name") not in (None, "", 심볼):
        지킬것["name"] = 옛줄["name"]

    return {**새줄, **지킬것} if 지킬것 else 새줄


def _회차_담기() -> list[dict]:
    """훑은 시세를 표에 쌓고 분류별 순위를 새 표로 다시 세운다.

    이벤트 루프에서 부르지 않는다. 1만 줄을 풀고 쌓고 일곱 가지로 줄 세우는 데 0.15 CPU 로 2초쯤 걸려, 거기서 하면
    그동안 모든 요청이 멈춘다(장중에는 5분마다 그랬다)."""
    with _표_잠금:
        rows = _표에_쌓기(_us_rows_from_cache())
        if rows:
            cache.set(US_ROWS_CK, rows, US_ROWS_TTL)
    if rows:
        _미국순위_모두_담기(rows)
    return rows


def _채울차례(빠진것: list[str], 아는것: str, 수: int) -> list[str]:
    """덜 찬 표를 채울 종목들 — 묶음(US_BATCH)마다 맨 앞에 늘 시세가 오는 종목(아는것)을 끼운다.

    빠진 것만 모으면 야후가 모르는 종목끼리 몰려 묶음 하나가 통째로 빌 수 있다. 야후 쪽은 그것을 '막혔다' 로 보고 그
    회차를 접으니(price_fetcher._fetch_yf_spark), 다음에도 그 묶음부터 물어 거기서 영영 못 벗어난다"""
    칸 = US_BATCH - 1
    out: list = []
    for i in range(0, len(빠진것), 칸):
        if len(out) >= 수:
            break
        out += [아는것, *빠진것[i:i + 칸]]
    return out[:수]


def _확인하기(묶음: list[str], 받음: dict) -> None:
    """답이 온 묶음의 종목을 확인한 것으로 — 시세가 안 온 것은 한 번 더 물어본 뒤에(그 묶음의 일부만 막혔을 수 있다)"""
    for s in 묶음:
        if not (받음.get(s) or {}).get("price"):
            _안온수[s] = _안온수.get(s, 0) + 1
            if _안온수[s] < 없는종목_물음:
                continue
        _확인한것.add(s)


async def refresh_us_rows(sweep: int | None = None) -> int:
    """미국 상장 종목의 시세를 받아 순위표를 다시 만든다.

    범위는 us_universe() — NASDAQ Trader 목록 전부다(약 8~9천). 예전에는
    코드에 적어 둔 335개뿐이라 'S&P500 안에서의 순위' 였다.

    한 번에 다 받지는 않는다. 8~9천을 한꺼번에 훑으면 몇 분이 걸리고
    그동안 서버가 다른 일을 못 한다. US_SWEEP 개씩 이어 훑어서 몇 번에
    걸쳐 한 바퀴를 돈다. 목록 앞쪽이 인기종목·S&P500 이라, 한 바퀴를 다
    돌기 전에도 시가총액 상위는 제대로 나온다.

    아직 다 못 채웠으면 자리(커서)를 따라 돌지 않고 **빠진 종목부터** 받는다.
    예전에는 훑던 자리가 목록 끝에 닿으면 다 찬 것으로 쳤다 — 그 앞쪽에서 빠진
    종목은 자리가 한 바퀴를 다시 돌 때까지(장이 닫혔으면 네 시간 반) 빠져 있었다.

    장이 닫혀 있어도 돈다 — 닫혀 있으면 종가가 안 변하므로 오히려 오래
    담아 둘 수 있다. 예전에는 장이 닫히면 아무것도 안 받아서, 한국 낮에
    들어온 사람은 순위가 거의 비어 있었다."""
    global _us_rows_refreshing, _us_cursor, _한바퀴, _이어갈곳
    if _us_rows_refreshing:
        return 0
    _us_rows_refreshing = True
    try:
        from collections import Counter
        from app.services.market.price_fetcher import fetch_yf_quotes
        from app.services.market import market_hours, price_fetcher as _pf

        # 표를 쌓기 전에 DB 에 남긴 마지막 순위부터 깐다(프로세스당 한 번).
        # 시가총액을 아는 줄이 먼저 있어야, spark(시가총액 없음)로만 받는
        # 동안에도 그 값이 지켜져 시가총액 순위가 선다
        await asyncio.to_thread(해외순위_사진_불러오기)
        # 지난 프로세스가 채워 둔 전 종목 표도(프로세스당 한 번)
        await asyncio.to_thread(해외_전종목_깔기)
        # 전종목을 먼저 표에 넣는다(나스닥 목록 한 번). 시가총액을 안 주는 spark
        # 로만 받아도 시가총액이 서게 주식 수도 같이 챙긴다
        await asyncio.to_thread(나스닥_챙기기)

        열림 = market_hours.us_session() != "closed"
        # 닫혀 있으면 종가라 값이 안 변한다. 길게 담아 둬야 한 바퀴 도는
        # 동안 앞서 받은 것이 만료되지 않는다
        시세수명 = 300 if 열림 else 21600   # 6시간

        전체 = us_universe()
        if not 전체:
            return 0
        # 다시 뜬 뒤 첫 회차(커서 0)는 앞쪽(인기종목·S&P500)을 훑고, 그다음은 지난 프로세스가 훑던 자리부터 잇는다 —
        # 뜰 때마다 앞의 1,500개부터 다시 훑으면 뒤쪽은 늘 묵는다
        if _이어갈곳 and _us_cursor:
            _us_cursor, _이어갈곳 = max(_us_cursor, _이어갈곳), 0
        시작, 수 = _us_cursor % len(전체), min(sweep or US_SWEEP, len(전체))
        빠진것 = [] if _한바퀴 or not _us_cursor else [s for s in 전체 if s not in _확인한것]
        if 빠진것:
            훑을것 = _채울차례(빠진것, 전체[0], 수)
        else:
            # 목록을 두 번 이어 붙여 놓고 잘라 낸다 — 끝에서 앞으로 넘어간다
            훑을것 = (전체 + 전체)[시작:시작 + 수]
            _us_cursor = (시작 + len(훑을것)) % len(전체)

        받은수 = 0
        길: Counter = Counter()          # 묶음마다 야후의 어느 길로 받았나
        for i in range(0, len(훑을것), US_BATCH):
            # 묶음 사이마다 여유를 본다.
            #
            # 예전에는 한 번 시작하면 끝까지 갔다. 야후 응답은 파싱 중간물이
            # 크게 잡히는데(프로덕션에서 '중간 크기 버퍼' 131.5MB), 15묶음을
            # 쉬지 않고 돌면 그 사이에 한도를 넘어 프로세스가 죽는다.
            # 죽으면 담아 둔 것까지 다 잃으므로, 받은 데까지로 표를 만들고
            # 멈추는 쪽이 낫다 — 커서는 남으니 다음 회차가 이어서 훑는다.
            if i and not memory.has_headroom("미국 시세 묶음"):
                if not 빠진것:
                    _us_cursor = (시작 + i) % len(전체)
                log.info("메모리 여유 부족 — %d개까지만 훑고 멈춥니다", i)
                break
            묶음 = 훑을것[i:i + US_BATCH]
            try:
                받음 = await asyncio.wait_for(fetch_yf_quotes(묶음), timeout=25)
            except Exception as e:
                log.debug("미국 시세 묶음 실패: %s", type(e).__name__)
                continue
            if 받음:
                길[_pf.마지막_야후경로] += 1
                if not _한바퀴:
                    _확인하기(묶음, 받음)
            for sym, q in 받음.items():
                if q.get("price"):
                    q["symbol"] = sym
                    _시세_담기(sym, q, 시세수명)
                    받은수 += 1
            받음 = None          # 다음 묶음을 받기 전에 놓아준다
            await asyncio.sleep(0.3)

        rows = await asyncio.to_thread(_회차_담기)
        if not _한바퀴 and _확인한것.issuperset(전체):
            _한바퀴 = True
            _확인한것.clear()
            _안온수.clear()
        if rows:
            await asyncio.to_thread(_전종목_남기기, rows)
        _순위표_상태_남기기(받은수, len(훑을것), len(rows), 길, len(전체))
        log.info("미국 순위표 %d종목 / 전체 %d — 이번에 %d건 갱신 (다음 시작 %d)",
                 len(rows), len(전체), 받은수, _us_cursor)
        return len(rows)
    finally:
        _us_rows_refreshing = False


#: 등락·거래 순위를 한 장(같은 날 정규장)의 값으로만 매기려면 그 장에서 이만큼은
#: 모여야 한다 — 장이 막 열려 아직 몇 종목만 받았으면 그 앞 장으로 줄 세운다
US_SESSION_MIN_ROWS = 20


def _미국_하루시작(t: int) -> int:
    """정규장 마지막 체결 시각(유닉스 초) → 그날 0시(뉴욕 기준)의 유닉스 초.

    market_hours 와 같은 동부시각 계산을 쓴다(서머타임 근사). 줄마다 날짜로
    바꾸지 않고 '하루의 시작' 하나와 견준다 — 6천 줄을 매번 변환하면 0.15
    CPU 에서 그것만으로 눈에 띄게 걸린다."""
    from datetime import datetime, timezone
    from app.services.market.market_hours import _et_now
    뉴욕 = _et_now(datetime.fromtimestamp(t, timezone.utc))
    return int(뉴욕.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def _마지막_장만(rows: list[dict]) -> list[dict]:
    """가장 최근 정규장의 값만 남긴다 (등락률·거래량·거래대금 순위용).

    표는 여러 번에 걸쳐 나눠 쌓는다. 미국장이 열려 있는 동안 인기·S&P500 은
    자주 받지만 나머지는 전날 장 마감 값 그대로였다 — 그래서 상승률 순위에
    **어제 오른 종목** 이 오늘 오른 종목과 섞여 위에 앉아 있었다.

    정규장 마지막 체결 시각(regular_time)의 날짜로 장을 가른다. 가장 최근
    장에 충분히(US_SESSION_MIN_ROWS) 모였으면 그 장 것만, 아직 덜 모였으면
    (장이 막 열려 받는 중) 그 앞 장 것만 쓴다 — 어느 쪽이든 한 장의 값끼리만
    견준다. 체결 시각을 아는 줄이 없으면(옛 캐시) 거르지 않는다."""
    남은 = [r for r in rows if (r.get("regular_time") or 0) > 0]
    while 남은:
        시작 = _미국_하루시작(max(r["regular_time"] for r in 남은))
        그날 = [r for r in 남은 if r["regular_time"] >= 시작]
        if len(그날) >= US_SESSION_MIN_ROWS:
            return 그날
        남은 = [r for r in 남은 if r["regular_time"] < 시작]
    return rows


def _시세_담기(sym: str, q: dict, 수명: int) -> None:
    """새 시세를 담되, 새 값에 시가총액이 없으면 알던 것을 남긴다.

    야후 일괄 시세가 막혀 spark 로 받으면 시가총액이 안 온다. 그대로 덮으면
    종목 시세에서 시가총액이 사라진다(순위표는 _아는값_지키기 가 지킨다)."""
    if not q.get("market_cap"):
        알던 = (cache.get_stale(f"price:{sym}") or {}).get("market_cap")
        if 알던:
            q = {**q, "market_cap": 알던}
    cache.set(f"price:{sym}", q, 수명)


def _순위표_상태_남기기(받은수: int, 물은수: int, 표줄수: int,
                     길: "dict | None" = None, 전체수: int = 0) -> None:
    """관리자 화면 '데이터 수집' 에 해외 순위표를 어떻게 채웠는지 남긴다.

    해외 순위가 통째로 비어도 왜 그런지 볼 곳이 없었다 — '야후 시세' 줄은
    보고 있는 종목 갱신만 적었고, 순위표를 채우는 일괄 조회는 아무 데도
    안 적었다."""
    try:
        from app.core import health
        # 순위가 몇 종목을 두고 매긴 것인지가 먼저다 — 예전에는 이번 회차에 받은
        # 수('279/300종목')만 앞에 있어, 그게 순위의 기준인 줄로 읽혔다
        표글 = f"순위표 {표줄수:,}종목" + (f"(전체 목록 {전체수:,})" if 전체수 else "")
        if _나스닥_장 is not None:
            표글 += f" · 나스닥 전종목 {_나스닥_줄수:,}"
        if 받은수:
            어디서 = " · ".join(f"{k} {n}묶음" for k, n in (길 or {}).items())
            health.record_ok("해외 순위표", None,
                             f"{표글} · 이번에 야후 {받은수}/{물은수}종목"
                             + (f"({어디서})" if 어디서 else ""))
        else:
            health.record_fail("해외 순위표",
                               f"{표글} · 이번에 야후 0/{물은수}종목 — 일괄 시세·spark 모두 빈손")
    except Exception:
        pass


# ── 마지막 해외 순위를 DB 에 남긴다 ─────────────────────────────
#: 이만큼은 쌓인 표로 만든 순위만 남긴다 — 재시작 직후 얇은 표로 만든 순위가
#: 좋은 사진을 덮어쓰지 않게
US_SNAPSHOT_MIN_ROWS = 300
#: 남기는 간격(초). 표는 5~10분마다 바뀐다 — 그때마다 쓸 까닭은 없다
US_SNAPSHOT_EVERY = 600
_사진_남긴때 = 0.0
_사진_불러옴 = False
_사진_실패때 = [-1e9]


def _순위사진_남기기(모두: dict) -> None:
    global _사진_남긴때
    지금 = time.time()
    # DB 에 있는 것을 읽기 전에는 쓰지 않는다 — 재시작 직후 얇은 표로 만든
    # 순위가 남겨 둔 좋은 순위를 읽히기도 전에 덮지 않게
    if not _사진_불러옴 or 지금 - _사진_남긴때 < US_SNAPSHOT_EVERY:
        return
    _사진_남긴때 = 지금
    # DB 왕복을 부르는 쪽(갱신은 async 다)의 이벤트 루프에서 하지 않는다
    threading.Thread(target=_순위사진_쓰기, args=("US", 모두), daemon=True).start()


def _순위사진_쓰기(시장: str, 모두: dict) -> None:
    try:
        import math
        from datetime import datetime
        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        깨끗 = {c: [{k: (None if isinstance(v, float) and not math.isfinite(v) else v)
                     for k, v in r.items()} for r in 줄들]
                for c, 줄들 in 모두.items() if 줄들}
        if not 깨끗:
            return
        db = SessionLocal()
        try:
            줄 = db.get(RankingSnapshot, 시장)
            if 줄:
                # 이번에 못 만든 분류는 지난 것을 둔다 — spark 로만 받는 동안은
                # 시가총액을 몰라 시가총액 순위가 안 서는데, 그걸로 남겨 둔
                # 시가총액 순위를 지우면 안 된다
                지난 = 줄.data if isinstance(줄.data, dict) else {}
                줄.data, 줄.fetched_at = {**지난, **깨끗}, datetime.utcnow()
            else:
                db.add(RankingSnapshot(market=시장, data=깨끗, fetched_at=datetime.utcnow()))
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception as e:
        log.debug("해외 순위 사진 남기기 실패: %s", type(e).__name__)


def 해외순위_사진_불러오기() -> bool:
    """DB 에 남긴 마지막 해외 순위를 캐시에 깐다(프로세스당 한 번).

    해외 순위표는 메모리에만 있어, 서버가 다시 뜨면 훑기가 표를 다시 쌓을
    때까지(그동안 야후가 막혀 있으면 계속) 해외 순위 카드가 비었다. 남겨 둔
    순위를 곧바로 보여 준다 — 줄마다 '언제 장의 값인지(as_of)' 가 실려 있어
    화면이 'M/D HH:MM 기준' 으로 알린다.

    표가 비어 있으면 그 종목들로 표도 채운다. 시가총액을 아는 줄이 생겨서,
    야후 일괄 시세가 막혀 spark(시가총액 없음)로만 받을 때도 시가총액 순위가
    선다."""
    global _사진_불러옴
    if _사진_불러옴 or time.monotonic() - _사진_실패때[0] < _DB_다시읽기_초:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(RankingSnapshot, "US")
        finally:
            db.close()
    except Exception as e:
        # 읽다가 실패한 것은 '없다' 가 아니다 — 조금 뒤에 다시 읽는다(예전엔 이 프로세스 내내 안 읽었다, 점검)
        log.debug("해외 순위 사진 읽기 실패: %s", type(e).__name__)
        _사진_실패때[0] = time.monotonic()
        return False
    _사진_불러옴 = True
    if not 줄 or not isinstance(줄.data, dict) or not 줄.data:
        return False
    for c, 줄들 in 줄.data.items():
        if c in ALLOWED_CATEGORIES and 줄들 and not cache.get(f"rank:us:{c}"):
            cache.set(f"rank:us:{c}", 줄들, US_SORTED_TTL)
    if not (cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK)):
        모음: dict = {}
        for 줄들 in 줄.data.values():
            for r in 줄들 or []:
                if r.get("symbol"):
                    모음[r["symbol"]] = {k: v for k, v in r.items() if k not in ("rank", "as_of")}
        if 모음:
            cache.set(US_ROWS_CK, list(모음.values()), US_ROWS_TTL)
    log.info("해외 순위 사진을 깔았다 (%s)", ", ".join(f"{c} {len(v)}" for c, v in 줄.data.items()))
    return True


# ── 전 종목 표도 DB 에 남긴다 ────────────────────────────────
# 위의 사진은 순위마다 100위까지뿐이다. 표(US_ROWS)는 메모리에만 있어 서버가 다시 뜨면 빈손에서 다시 쌓는다. 나스닥
# 목록이 오면 한 번에 차지만, 안 오면 10분마다 1,500개씩이라 1만여 종목이 차는 데 한 시간이 넘는다. 그동안 스크리닝 해외
# 탭과 관심종목 지표에는 앞쪽 종목만 있었다(운영에서 확인: 뜬 지 17분에 1,315종목 — S&P500 과 A~C 로 시작하는 종목).
# 찬 만큼 남겨 두고, 다시 뜨면 그것부터 깐다. 가격은 훑기가 이어서 새것으로 바꾼다.
전종목_열쇠 = "US_ALL"
전종목_칸 = ("symbol", "name", "price", "change", "change_rate", "volume", "market_cap", "regular_time", "kind")
#: 표가 이만큼 늘 때마다 남긴다. 그대로면 전종목_간격(초)마다 — 가격만 새것으로 바뀐다(한 번에 1MB 남짓)
전종목_늘어난수 = 300
전종목_간격 = 3 * 3600
#: 마지막 체결이 가장 새 줄보다 이만큼(초) 묵은 줄은 안 남긴다 — 상장폐지된 회사가 시가총액 순위에 계속 서지 않게
전종목_묵은줄 = 7 * 86400
#: 남긴 지 이만큼(초) 지난 표는 안 깐다 — 열흘 넘게 묵은 가격을 지금 것처럼 보이느니 다시 쌓는다
전종목_못쓸때 = 10 * 86400
#: '다 찼다(full)' 의 뜻이 바뀌면 올린다 — 옛 판의 표는 깔되 다 찬 것으로 안 믿는다(2: 훑던 자리가 목록 끝에 닿은 것이 아니라
#: 모든 종목을 확인한 것)
전종목_판 = 2
_전종목_잠금 = threading.Lock()
_전종목_읽음 = False
_전종목_실패때 = [-1e9]
#: 마지막으로 남긴(또는 깐) 때의 표 줄 수 · 남긴 때(유닉스 초) · 그때 전 종목이 다 찼었나
_전종목_남긴것 = {"수": 0, "때": 0.0, "다참": False}
#: 지난 프로세스가 훑던 자리(refresh_us_rows)
_이어갈곳 = 0


def _전종목_싸기(rows: list[dict]) -> list[list]:
    """표 → 남길 꼴. 체결 때를 모르는 줄(묵었는지 가릴 수 없다)과 보기용 줄은 뺀다"""
    import math
    산것 = [r for r in rows if r.get("symbol") and r.get("price") and not r.get("_demo") and (r.get("regular_time") or 0) > 0]
    if not 산것:
        return []
    선 = max(r["regular_time"] for r in 산것) - 전종목_묵은줄
    # NaN·무한대는 JSON 칸(Postgres)에 못 들어간다 — 한 값 때문에 통째로 못 남긴다
    return [[None if isinstance(v, float) and not math.isfinite(v) else v for v in map(r.get, 전종목_칸)]
            for r in 산것 if r["regular_time"] >= 선]


def _전종목_풀기(값) -> list[dict]:
    """남긴 꼴 → 표의 줄. 모양이 다르면 빈 것"""
    if not isinstance(값, dict) or not isinstance(값.get("rows"), list) or not isinstance(값.get("cols"), list):
        return []
    out = []
    for z in 값["rows"]:
        r = dict(zip(값["cols"], z))
        if not r.get("symbol") or not r.get("price"):
            continue
        if not r.get("kind"):
            r.pop("kind", None)
        out.append({**r, "amount": r["price"] * (r.get("volume") or 0), "_demo": False})
    return out


def 해외_전종목_깔기() -> bool:
    """DB 에 남긴 전 종목 표를 지금 표 밑에 깐다(프로세스당 한 번). 깔았으면 True.

    DB 를 읽으므로 이벤트 루프에서 부르지 않는다. 같이 부른 쪽은 다 깔 때까지 기다린다 — 덜 깔린 표로 스크리닝 표를
    짓지 않게. 메모리가 빠듯하거나 DB 를 못 읽었으면 표시하지 않는다(다음에 다시 본다)."""
    global _전종목_읽음, _한바퀴, _이어갈곳
    if _전종목_읽음:
        return False
    with _전종목_잠금:
        if _전종목_읽음 or time.monotonic() - _전종목_실패때[0] < _DB_다시읽기_초:
            return False
        if not memory.has_headroom("해외 전종목 표 깔기"):
            return False
        try:
            from app.db.database import SessionLocal
            from app.models.stock import RankingSnapshot
            db = SessionLocal()
            try:
                줄 = db.get(RankingSnapshot, 전종목_열쇠)
                값 = 줄.data if 줄 else None
            finally:
                db.close()
        except Exception as e:
            log.debug("해외 전종목 표 읽기 실패: %s", type(e).__name__)
            _전종목_실패때[0] = time.monotonic()
            return False
        줄들 = _전종목_풀기(값)
        지난초 = time.time() - float(값.get("at") or 0) if 줄들 else 0.0
        if not 줄들 or 지난초 > 전종목_못쓸때:
            _전종목_읽음 = True
            return False
        with _표_잠금:
            표 = _표에_쌓기(cache.get(US_ROWS_CK) or cache.get_stale(US_ROWS_CK) or [], 지난표=줄들)
            cache.set(US_ROWS_CK, 표, US_ROWS_TTL)
        다찬표 = bool(값.get("full")) and 값.get("v") == 전종목_판
        _전종목_남긴것.update(수=len(표), 때=float(값["at"]), 다참=다찬표)
        _이어갈곳 = int(값.get("cursor") or 0)
        if 지난초 < 86400:             # 하루 안의 표다 — 여기 든 종목은 서둘러 훑지 않고 평소 간격으로 새로 받는다
            _한바퀴 = _한바퀴 or 다찬표
            if not _한바퀴:
                _확인한것.update(r["symbol"] for r in 줄들)
        _전종목_읽음 = True
        log.info("해외 전종목 표를 깔았다 — %d종목(%.0f분 전 것), 표 %d줄", len(줄들), 지난초 / 60, len(표))
        return True


def _전종목_남기기(rows: list[dict]) -> bool:
    """전 종목 표를 DB 에 남긴다 — 표가 늘었거나 이제 다 찼으면 곧바로, 아니면 전종목_간격마다. 남겼으면 True.
    남겨 둔 것을 깔기 전에는 안 쓴다 — 막 떠 얇은 표가 다 찬 표를 덮지 않게"""
    앞, 찼나, 지금 = _전종목_남긴것, 전종목_채움(), time.time()
    if not _전종목_읽음:
        return False
    if (len(rows) < 앞["수"] + 전종목_늘어난수 and (앞["다참"] or not 찼나) and 지금 - 앞["때"] < 전종목_간격):
        return False
    줄들 = _전종목_싸기(rows)
    if len(줄들) < US_SNAPSHOT_MIN_ROWS:
        return False
    값 = {"at": 지금, "cols": list(전종목_칸), "rows": 줄들, "cursor": max(_us_cursor, _이어갈곳), "full": 찼나,
          "v": 전종목_판}
    try:
        from datetime import datetime
        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        db = SessionLocal()
        try:
            # 있던 것을 읽지 않고 바로 덮는다 — 1MB 를 헛되이 받아 오지 않게
            칸들 = {"data": 값, "fetched_at": datetime.utcnow()}
            if not db.query(RankingSnapshot).filter_by(market=전종목_열쇠).update(칸들, synchronize_session=False):
                db.add(RankingSnapshot(market=전종목_열쇠, **칸들))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    except Exception as e:
        log.debug("해외 전종목 표 남기기 실패: %s", type(e).__name__)      # 다음 회차에 다시 남긴다
        return False
    앞.update(수=len(rows), 때=지금, 다참=찼나)
    return True


def _해외시총_바로(rows: list[dict]) -> list[dict]:
    """해외 회사(ADR)의 시가총액을 달러로 — 야후가 그 나라 돈으로 준 값(TSMC 대만 달러·SK하이닉스 ADR 원)을
    가린다(foreign_cap; 사용자: "대시보드 순위표에 SK하이닉스 TSMC 해외 시총이 달러랑 안맞아").
      · 스크리닝 표가 바로잡은 종목(나라 돈으로 온 것 · 나스닥 목록의 주식 수가 틀렸거나 빈 것) — 그 표의 주식 수 × 지금
        시세(스크리닝과 같은 값. 표가 비운 곳은 뺀다)
      · 아니면 미국 회사가 아닌 곳(나스닥 분류의 나라 · 국내 ADR)과 상한을 넘는 곳 — 나스닥 주식 수(닻)·미국 회사
        크기(상한)로 가린다(표는 매출·환율도 보지만 여기는 그것을 모른다)
    받은 줄은 그대로 둔다(스크리닝 기초 줄도 이 표를 읽는다) — 고친 줄만 새로 만든다"""
    from app.services.market import foreign_cap
    try:
        from app.services.screening.service import 해외시총_주식수
        표주식수 = 해외시총_주식수()
    except Exception as e:
        log.debug("스크리닝 표의 해외 시가총액을 못 읽음: %s", type(e).__name__)
        표주식수 = {}
    분류 = 나스닥_분류()

    def 나라(sym) -> str:
        return (분류.get(sym) or ("", "", ""))[2] or ""

    # 상한은 미국 회사로만 — 분류를 못 받았으면 크기로는 가리지 않는다(미국 회사를 해외로 잘못 보고 비울 수 있다)
    상한값 = foreign_cap.상한(r.get("market_cap") for r in rows
                          if 나라(r.get("symbol")) == "United States") if 분류 else None
    out = []
    for r in rows:
        sym, 값, 가격 = r.get("symbol"), r.get("market_cap"), r.get("price")
        새값 = 값
        if sym in 표주식수 and 가격:
            새값 = 표주식수[sym] * 가격
        elif 값 and 가격 and (sym in foreign_cap.국내_ADR or 나라(sym) != "United States" and (
                나라(sym) or 상한값 is not None and 값 > 상한값)):
            n = _주식수.get(sym)
            새값 = foreign_cap.고르기(값, 닻=n * 가격 if n else None, 상한값=상한값) or 0
        out.append(r if 새값 == 값 else {**r, "market_cap": 새값})
    return out


def _형제_묶음(rows: list[dict]) -> dict[str, list[str]]:
    """한 회사의 여러 종류 주식(알파벳 GOOGL·GOOG, 버크셔 BRK-A·BRK-B …) → {대표: [대표, 나머지 …]} — 순위에는 거래대금이
    가장 큰 종류 하나만 남긴다. 사용자: "알파벳 A와 C같은 거는 합쳐야되는 거 아닌가?" — 시가총액 순위에 알파벳이 3·4위,
    버크셔가 13·15위로 두 번씩 섰다. 스크리닝(table._종류_묶기)과 같은 규칙(market/형제주식)"""
    from app.services.market.형제주식 import 묶기
    try:
        from app.services.listings.ticker_service import get_us_db
        상장 = {t["s"]: t.get("n") for t in get_us_db() if t.get("s")}
    except Exception:
        상장 = {}
    return 묶기(rows, 상장)


def _sort_us(rows: list[dict], category: str, 장거름: bool = True, 묶음: dict | None = None) -> list[dict]:
    """미국 순위 하나. 장거름=False 면 이미 한 장으로 거른 줄을 받은 것이다
    (_미국순위_모두_담기 가 일곱 가지를 만들며 한 번만 거른다). 묶음 — 한 회사의 여러 종류(없으면 여기서 묶는다)"""
    from app.services.market.형제주식 import 숨길것, 보일이름
    if 묶음 is None:
        묶음 = _형제_묶음(rows)
    숨길 = 숨길것(묶음)
    sortable = [r for r in rows if r.get("price") and r.get("symbol") not in 숨길]
    if 장거름 and category != "시가총액":
        sortable = _마지막_장만(sortable)
    if category == "상승률":
        sortable.sort(key=lambda x: x.get("change_rate") or -9999, reverse=True)
    elif category == "하락률":
        sortable.sort(key=lambda x: x.get("change_rate") or 9999)
    elif category == "거래대금":
        # 거래량을 모르는 줄(spark v8 은 거래량을 안 준다)은 뺀다 — 시가총액과
        # 같은 규칙이다. 두면 '거래대금 0' 인 종목이 순위를 채운다
        sortable = [r for r in sortable if (r.get("amount") or 0) > 0]
        sortable.sort(key=lambda x: x.get("amount") or 0, reverse=True)
    elif category == "거래량":
        sortable = [r for r in sortable if (r.get("volume") or 0) > 0]
        sortable.sort(key=lambda x: x.get("volume") or 0, reverse=True)
    elif category in ("신고가", "신저가"):
        rev = (category == "신고가")
        sortable.sort(key=lambda x: x.get("change_rate") or 0, reverse=rev)
    else:
        """시가총액을 모르는 종목은 순위에서 뺀다.

        0 은 '0원' 이 아니라 '모른다' 는 뜻이다. 야후 v7 배치가 marketCap 을
        늘 주지는 않는다 — ETF 는 시가총액 대신 순자산(totalAssets)을 쓰고,
        배치가 실패해 단건 폴백으로 받은 것은 아예 0 으로 채운다.

        그것들을 그냥 두면 '거래량 순위인데 거래량을 모르는 종목이 43위에
        앉아 있는' 것과 같은 표가 된다. 국내 순위는 진작 이렇게 하고 있다."""
        sortable = [r for r in _해외시총_바로(sortable) if (r.get("market_cap") or 0) > 0]
        sortable.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)
    # 번호는 복사본에 매긴다 — 표의 줄에 매기면 분류마다 서로 덮어쓴다.
    # 복사는 내보낼 100줄만(6천 줄을 다 복사할 이유가 없다)
    try:
        from app.services.screening.service import 한글이름
    except Exception:
        한글이름 = None
    위 = []
    for i, r in enumerate(sortable[:100]):
        줄 = dict(r, rank=i + 1)
        # 언제 장의 값인가 — 화면이 'M/D HH:MM 기준' 으로 보여 준다
        if r.get("regular_time"):
            줄["as_of"] = r["regular_time"]
        # 스크리닝·관심종목과 같은 한글 이름(엔비디아·TSMC) — 이름(name)은 영문 그대로 둔다(스크리닝 찾기가 쓴다)
        if 한글이름 and (이름 := 한글이름(r.get("symbol") or "")):
            # 묶은 대표는 종류를 뗀 이름('알파벳 Class C' → '알파벳') — 스크리닝과 같게
            줄["name_ko"] = 보일이름(이름) if r.get("symbol") in 묶음 else 이름
        위.append(줄)
    return 위


# ── 공개 인터페이스 ────────────────────────────────────────
#: 네이버를 못 받아 전일 종가(FDR)로 만든 대체 순위의 수명.
#: 오래 담아 두면 네이버가 돌아와도 그동안 어제 순위를 낸다.
FDR_RANK_TTL = 60

#: 대체 순위를 만들 수 있는 최소 종목 수. 전일 종가 표가 비어 있으면(KRX 가 막힌 날) 방금 누가 본 몇 종목만 값이
#: 있는데, 그것으로 줄을 세우면 '국내 1위 …, 2위 …' 하고 끝나는 두 줄짜리 순위가 됐다(사용자: "국내순위가 안나와")
KR_MIN_ROWS = 100


def get_kr_rankings(category: str = "시가총액") -> list[dict]:
    """국내 순위 — 담아 둔 것이 없을 때만 쓰는 **대체 경로**(전일 종가 기준).

    평소 순위는 refresh_kr_rankings_from_naver 가 네이버 순위 목록으로 만든다."""
    ck = f"rank:kr:{category}"
    cached = cache.get(ck)
    if cached:
        return cached

    # 캐시가 막 만료됐을 뿐이라면, 몇 분 전 실시간 순위가 어제 종가로 새로
    # 만든 순위보다 훨씬 정확하다. 스케줄러가 곧 갱신해 준다.
    if stale := cache.get_stale(ck):
        return stale

    rows = _build_all_kr_rows()
    if len(rows) < KR_MIN_ROWS:
        return []
    result = _sort_kr(rows, category)
    if result:
        cache.set(ck, result, FDR_RANK_TTL)
    return result


def _시가총액_다시매기기(rows: list[dict]) -> list[dict]:
    """시가총액 순위를 현재가 × 상장주식수 로 다시 매겨 줄 세운다.

    받은 시가총액을 그대로 믿지 않는다. 예전에는 '캐시 값과 파싱
    값 중 큰 쪽' 을 골랐는데, 한쪽이 엉뚱하게 크면 그 종목이 그대로 1위가
    됐다. 실제로 시가총액 순위에서 삼성전자가 사라졌다. 현재가 × 상장주식수는
    추측이 아니다 — 계산할 수 없는 종목만 받아 온 값을 쓴다.

    가격은 방금 받은 네이버 값을 쓰고, **신선한** 실시간 시세가 있을 때만
    그것으로 바꾼다. 예전에는 지난 값(get_stale)까지 꺼내 덮었다. 그 값은
    몇 시간·며칠 묵은 것일 수 있어서, 1분 전에 받은 가격을 어제 가격으로
    바꿔 놓고 등락률은 네이버 것 그대로 두었다 — 가격과 등락률이 서로
    맞지 않는 줄이 순위에 섞였다. 실시간 값으로 바꿀 때는 등락도 같이 바꾼다."""
    for r in rows:
        sym = r["symbol"]
        실시간 = cache.get(f"price:{sym}") or {}
        if 실시간.get("price") and not 실시간.get("_demo"):
            r["price"] = 실시간["price"]
            if 실시간.get("change_rate") is not None:
                r["change_rate"] = 실시간["change_rate"]
                r["change"] = 실시간.get("change", r.get("change"))
        # 주식수를 모를 때 쓸 값 — 방금 읽은 이 줄의 시가총액이 전일 값보다 낫다
        계산 = _시가총액(sym, r.get("price") or 0, {**r, **실시간})
        if 계산 > 0:
            r["market_cap"] = 계산
    rows.sort(key=lambda x: x.get("market_cap") or 0, reverse=True)
    return rows


#: 국내 순위 사진(ranking_snapshots 의 'KR' 줄) — 해외와 같은 까닭이다. 순위가 메모리에만 있어, 서버가 잠들었다 깨면
#: 네이버가 답할 때까지(장 시작 전 한 시간은 네이버도 비어 있다) 국내 순위 카드가 비었다
_국내사진 = {"불러옴": False, "실패때": -1e9, "남긴때": 0.0, "남긴기준": 0}


def _국내사진_남기기(모두: dict, 기준: int) -> None:
    지금 = time.time()
    # 읽기 전에는 쓰지 않고, 마지막 체결이 그대로면(장이 끝났다) 같은 것을 또 쓰지 않는다
    if (not _국내사진["불러옴"] or 지금 - _국내사진["남긴때"] < US_SNAPSHOT_EVERY
            or 기준 == _국내사진["남긴기준"]):
        return
    _국내사진.update(남긴때=지금, 남긴기준=기준)
    threading.Thread(target=_순위사진_쓰기, args=("KR", 모두), daemon=True).start()


def 국내순위_사진_불러오기() -> bool:
    """DB 에 남긴 마지막 국내 순위를 '지난 순위' 로 깐다(프로세스당 한 번). DB 를 읽으므로 스레드에서 부른다.

    1초만 신선한 값으로 담는다 — 부르는 쪽(_get_kr_rankings)이 지난 순위로 다룬다: 장이 닫혀 있으면 곧바로 보여 주고
    뒤에서 새로 받고, 장중이면 새로 받는 동안만 기다린다. 줄마다 언제 값인지(as_of) 실려 있다."""
    if _국내사진["불러옴"] or time.monotonic() - _국내사진["실패때"] < _DB_다시읽기_초:
        return False
    try:
        from app.db.database import SessionLocal
        from app.models.stock import RankingSnapshot
        db = SessionLocal()
        try:
            줄 = db.get(RankingSnapshot, "KR")
        finally:
            db.close()
    except Exception as e:
        log.debug("국내 순위 사진 읽기 실패: %s", type(e).__name__)
        _국내사진["실패때"] = time.monotonic()
        return False
    _국내사진["불러옴"] = True
    깐것 = {}
    for c, 줄들 in (줄.data if 줄 and isinstance(줄.data, dict) else {}).items():
        ck = f"rank:kr:{c}"
        if c in ALLOWED_CATEGORIES and 줄들 and not (cache.get(ck) or cache.get_stale(ck)):
            cache.set(ck, 줄들, 1)
            깐것[c] = len(줄들)
    if 깐것:
        log.info("국내 순위 사진을 깔았다 (%s)", ", ".join(f"{c} {n}" for c, n in 깐것.items()))
    return bool(깐것)


async def _국내순위_만들기() -> bool:
    """네이버 순위 목록 일곱 가지를 한꺼번에 받아 담는다 — 차례로 받으면 일곱 배가 걸려, 순위를 처음 여는 사람이 그동안
    기다린다. 못 받은 분류는 지난 것을 그대로 둔다."""
    global _국내갱신_실패
    if not _국내사진["불러옴"]:
        await asyncio.to_thread(국내순위_사진_불러오기)
    분류들 = list(NAVER_RANK_KINDS)
    받은것 = await asyncio.gather(*(fetch_naver_rank(c) for c in 분류들), return_exceptions=True)
    답 = {c: r for c, r in zip(분류들, 받은것) if isinstance(r, tuple)}
    표 = {c: 줄들 for c, (줄들, _장) in 답.items() if 줄들}
    장전 = any(장 == "PREOPEN" for _줄들, 장 in 답.values())
    if not 표 and not 장전:
        _국내갱신_실패 = time.time()
        log.warning("국내 순위: 네이버 순위 목록을 하나도 못 받았다")
        return False
    _국내갱신_실패 = 0.0
    if 장전:
        # 장 시작 전(08~09시) — 네이버가 하루치를 비운다(상승·하락·거래량·거래대금은 0줄, 시가총액은 등락이 모두 0).
        # 지난 장의 순위가 아직 맞는 순위다 — 그대로 두고 수명만 늘린다. 아직 없는 분류만 받은 것으로 채운다
        for c in 분류들:
            ck = f"rank:kr:{c}"
            if 지난 := (cache.get(ck) or cache.get_stale(ck)):
                cache.set(ck, 지난, RANK_TTL)
                표.pop(c, None)
    if "시가총액" in 표:
        _시가총액_다시매기기(표["시가총액"])

    지금 = int(time.time())
    담은것 = {}
    for 분류, 줄들 in 표.items():
        # 언제의 순위인가 — 마지막 체결 때. 쉬는 날에 받아도 '지금 기준' 이라고 적지 않는다(화면이 'M/D HH:MM 기준')
        때 = max((r.get("_체결") or 0 for r in 줄들), default=0)
        기준 = min(때, 지금) if 때 else 지금
        담은것[분류] = [{**{k: v for k, v in r.items() if not k.startswith("_")}, "rank": i + 1, "as_of": 기준}
                     for i, r in enumerate(줄들[:100])]
        cache.set(f"rank:kr:{분류}", 담은것[분류], RANK_TTL)
    if 담은것:
        log.info("국내 순위 갱신: %s", ", ".join(f"{k} {len(v)}" for k, v in 담은것.items()))
        if not 장전:
            _국내사진_남기기(담은것, max(v[0]["as_of"] for v in 담은것.values()))
    return True


#: 지금 돌고 있는 국내 순위 갱신 (refresh_kr_rankings_from_naver 참고)
_국내갱신: "asyncio.Task | None" = None

#: 마지막으로 네이버에서 하나도 못 받은 시각. 막혀 있는 동안 순위를 여는
#: 사람마다 새로 받기를 기다리게(최대 6초) 하지 않으려고 둔다
_국내갱신_실패: float = 0.0
국내갱신_쉬는초 = 60


def 국내갱신_막힘() -> bool:
    """방금(국내갱신_쉬는초 안에) 네이버에서 하나도 못 받았는가."""
    return time.time() - _국내갱신_실패 < 국내갱신_쉬는초


async def refresh_kr_rankings_from_naver() -> bool:
    """국내 순위를 새로 만든다. 이미 만드는 중이면 그 결과를 같이 기다린다.

    스케줄러·시작 프리페치·순위를 여는 사람이 같은 순간에 부를 수 있다.
    따로 돌면 네이버에 같은 목록 일곱을 겹쳐 묻는다. 기다리던 쪽이 시간
    상한으로 그만둬도(wait_for) 갱신 자체는 끝까지 돈다(shield)."""
    global _국내갱신
    loop = asyncio.get_running_loop()
    작업 = _국내갱신
    if 작업 is None or 작업.done() or 작업.get_loop() is not loop:
        작업 = _국내갱신 = loop.create_task(_국내순위_만들기())
    return await asyncio.shield(작업)


#: 정렬해 둔 미국 순위의 수명.
#:
#: 표가 바뀌면(미국표_다시쌓기·refresh_us_rows) 그 자리에서 일곱 가지를 다시
#: 만들어 담으므로, 이 수명은 그 길이 빠졌을 때를 위한 안전망이다. 예전에는
#: 15분이었고, 만료되면 지난 것을 **계속** 꺼내 줘서(get_stale) 미국장이
#: 열려 있는 동안 순위가 처음 만든 그대로 멈춰 있었다.
US_SORTED_TTL = 300


def _미국순위_모두_담기(rows: list[dict]) -> dict[str, list[dict]]:
    """표 하나로 일곱 가지 순위를 한꺼번에 만들어 담는다.

    표는 6천 줄이 넘는다. 분류마다 따로 만들면 표를 풀고(압축돼 담겨 있다)
    장을 가르는 일을 일곱 번 한다 — 해외 탭을 열면 다섯 탭을 한꺼번에 미리
    받으므로 0.15 CPU 에서 그게 겹친다. 한 번 풀고 한 번 가른다."""
    가격있는 = [r for r in rows if r.get("price")]
    한장 = _마지막_장만(가격있는)
    #: 한 회사의 다른 종류는 표 전체로 한 번만 묶는다 — 장으로 거른 줄에서 묶으면 대표가 빠진 날 남은 종류가 선다
    묶음 = _형제_묶음(가격있는)
    모두 = {}
    for c in ALLOWED_CATEGORIES:
        줄들 = (_sort_us(가격있는, c, 묶음=묶음) if c == "시가총액"
               else _sort_us(한장, c, 장거름=False, 묶음=묶음))
        if 줄들:
            cache.set(f"rank:us:{c}", 줄들, US_SORTED_TTL)
        모두[c] = 줄들
    if len(rows) >= US_SNAPSHOT_MIN_ROWS:
        _순위사진_남기기(모두)
    return 모두


#: 미국 순위를 다시 세우는 일은 한 번에 하나만 — 순위 화면이 분류 다섯을 한꺼번에 미리 받아, 순위가 만료되면
#: 다섯 요청이 각자 6천여 줄을 풀고 일곱 분류를 다시 줄 세웠다(점검: 다섯 번)
_미국순위_잠금 = threading.Lock()


def get_us_rankings(category: str = "시가총액") -> list[dict]:
    ck = f"rank:us:{category}"
    cached = cache.get(ck)
    if cached:
        return cached
    with _미국순위_잠금:
        # 기다리는 동안 앞사람이 세워 두었을 수 있다
        if cached := cache.get(ck):
            return cached
        return _미국순위_세우기(category, ck)


def _미국순위_세우기(category: str, ck: str) -> list[dict]:
    rows = _build_us_rows()
    if len(rows) >= US_MIN_ROWS:
        if result := _미국순위_모두_담기(rows).get(category):
            return result
    # 표가 얇으면(재시작 직후 등) 그걸로 새로 줄 세운 것보다 지난 순위가 낫다
    if stale := cache.get_stale(ck):
        return stale
    # 지난 순위도 없으면(재시작 직후) DB 에 남겨 둔 마지막 순위를 꺼낸다
    if 해외순위_사진_불러오기() and (깐것 := cache.get(ck)):
        return 깐것
    result = _sort_us(rows, category)
    if result:
        cache.set(ck, result, US_SORTED_TTL)
    return result


def 미국표_다시쌓기() -> int:
    """지금 캐시에 있는 미국 시세를 순위표에 쌓고, 정렬해 둔 순위를 비운다.

    미국장이 열려 있는 동안 인기·S&P500 은 5분마다 새로 받는데(refresh_us_stocks),
    그 값이 표에는 표가 만료될 때(15분)에야 들어갔다. 받는 쪽에서 바로 쌓는다.
    이벤트 루프에서 부르지 않는다(_회차_담기 와 같은 까닭)."""
    with _표_잠금:
        rows = _표에_쌓기(_us_rows_from_cache())
        if len(rows) >= US_MIN_ROWS:
            cache.set(US_ROWS_CK, rows, US_ROWS_TTL)
    if len(rows) >= US_MIN_ROWS:
        # 순위도 이 자리에서 다시 만든다 — 비워만 두면 다음에 여는 사람이
        # 표를 다시 풀어 만드는 동안 기다린다
        _미국순위_모두_담기(rows)
    return len(rows)
