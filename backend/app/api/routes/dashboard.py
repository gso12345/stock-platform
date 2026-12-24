"""
대시보드 라우트
- 국내: KIS API (지수 + 랭킹) → demo 폴백
- 해외: Finnhub/yfinance (지수) → demo 폴백
"""
import asyncio
import gzip as _gzip
import json
import logging
import math
import os
import time

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from slowapi import Limiter

from app.core.rate_limit_key import 제한열쇠
from app.services.market.kis_service import kis_service
from app.services.market.market_extras.futures import get_kr_futures
from app.services.market.market_extras.kr_rates import get_kr_rates
from app.services.market.market_extras.us_rates import get_us_rates
from app.services.market.ranking_service import get_us_rankings
from app.services.market.yf_service import yf_service
from app.services.market.yf_service.symbols import INDEX_NAMES, INDEX_SYMBOLS
from app.services.news_service import (
    get_kr_news,
    get_us_news,
    pick_top_image_first,
    strip_internal_fields,
    같은기사빼기,
)

"""이름이 겹친다 — 별칭으로 갈라 둔다.

price_fetcher 에도 get_eurkrw 가 있고 그쪽은 **async** 다(해외 탭의
/exchange/eur 이 그걸 쓴다). 아래 import 가 나중이라 그냥 들여오면
이 이름이 덮여서, 국내 카드를 만드는 자리에서 코루틴을 dict 처럼
다루게 된다 — 'coroutine was never awaited' 와 AttributeError 로
조용히 실패한다. 실제로 그렇게 한 번 놓쳤다."""
from app.core.cache import cache
from app.core.config import settings
from app.services.market.market_extras.us_rates import get_eurkrw as 카드_원유로
from app.services.market.market_extras.us_rates import get_jpykrw_100 as 카드_원100엔
from app.services.market.market_extras.vkospi import vkospi_캐시 as 카드_vkospi
from app.services.market.price_fetcher import fetch_naver_index_ohlcv, fetch_pykrx_index_ohlcv, get_eurkrw, get_usdkrw
from app.services.market.ranking_service import CATEGORY_PATTERN, US_MIN_ROWS

log = logging.getLogger(__name__)

router = APIRouter(prefix="/dashboard", tags=["대시보드"])
#: 무거운 길에만 따로 건다(앱 전체 기본은 길마다 분당 300번). 점검: 지수 차트 한 번이 0.15 CPU 로 1초 가까이 들어,
#  한 사람이 1~2번/초로만 불러도 서버가 멈췄다 — 화면은 많아야 분당 몇 번 부른다
# 열쇠 범위는 '길(함수)' 단위 — 기본(url)은 주소마다 따로 세어, 주소 속 값(종목·글 번호 등)만 바꾸면 제한이 새로 시작됐다(core/rate_limit_key 참고)
limiter = Limiter(key_func=제한열쇠, key_style="endpoint")

#: 배경에서 채우는 중인 것 (표 → 시작한 때). 이보다 오래되면 멈춘 것으로 보고 다시 띄운다 —
#: 원천 하나가 답을 안 줘 채우기가 영영 안 끝나면, 이 표시가 남아 다시 채우지 않았다
_bg_refresh_in_flight: dict[str, float] = {}
배경채우기_상한 = float(os.getenv("DASH_BG_REFRESH_MAX_SEC", 180))

KR_INDICES = ["KOSPI", "KOSDAQ", "KOSPI200", "KOSPI100"]
US_INDICES = ["SP500", "NASDAQ", "DOW", "SOX", "RUSSELL"]

KIS_INDEX_CODES = {
    "KOSPI":    ("0001", "코스피"),
    "KOSDAQ":   ("1001", "코스닥"),
    "KOSPI200": ("2001", "코스피 200"),
}


async def _run(fn, *args):
    loop = asyncio.get_running_loop()
    return await asyncio.wait_for(loop.run_in_executor(None, fn, *args), timeout=15)


#: 지수 하나를 KIS 에서 실시간으로 받아 올 때 기다릴 최대 시간.
#:
#: 상한이 없었다. KIS 는 이 화면에서 '더 신선한 값' 을 얻으려고 부르는
#: 곳이지 없으면 안 되는 곳이 아니다(바로 아래 캐시가 30초짜리 값을
#: 들고 있다). 그런데 상한이 없어서, KIS 가 늦는 날에는 그 대안이
#: 있는데도 대시보드가 통째로 그만큼 멈췄다.
_KIS_지수_상한 = 3


# ── 국내 지수 조회 ─────────────────────────────────────────
async def _get_kr_index(name: str) -> dict:
    # 1. KIS API (실시간)
    if settings.KIS_APP_KEY and name in KIS_INDEX_CODES:
        code, display = KIS_INDEX_CODES[name]
        try:
            r = await asyncio.wait_for(
                kis_service.get_index(code, name, display), timeout=_KIS_지수_상한
            )
            if r and r.get("value", 0) > 0:
                return r
        except Exception:
            pass
    # 2. 신선한 캐시 (스케줄러가 채운 yfinance 값)
    fresh = cache.get(f"idx:{name}")
    if fresh and fresh.get("value", 0) > 0:
        return fresh
    # 3. stale 캐시
    stale = cache.get_stale(f"idx:{name}")
    if stale and stale.get("value", 0) > 0:
        return stale
    return {"index": name, "name": INDEX_NAMES.get(name, name), "value": 0, "change": 0, "change_rate": 0}


async def _refresh_indices_bg():
    """백그라운드 지수 전체 갱신 (non-blocking)"""
    from app.services.scheduler.indices import refresh_kr_indices, refresh_us_indices
    try:
        await asyncio.gather(refresh_kr_indices(), refresh_us_indices(), return_exceptions=True)
    except Exception:
        pass


#: 비어 있는 지수를 채우려고 띄운 갱신 (국내·해외를 같이 한다).
#: 예전에는 국내·해외가 따로 표시를 들고 각자 띄웠는데, 띄우는 일은 둘 다
#: 국내·해외 전체 갱신이라 같은 일이 두 번 돌았다. 하나로 묶는다.
_지수채우기: "asyncio.Task | None" = None

#: 지수가 **하나도** 없을 때(서버가 막 깼을 때) 채우기를 기다려 주는 시간.
#:
#: 서버가 포트를 먼저 열고 지수는 그 뒤에 받도록 바꿨다(scheduler.
#: STARTUP_WARM_DELAY). 그래서 깨어난 직후 들어온 사람은 지수 캐시가 빈
#: 상태를 만날 수 있다. 그대로 0 을 주면 화면에 남아 있던 어제 값이 0 으로
#: 덮인다. 잠깐 기다려 채운 것을 준다 — 지난 값이 하나라도 있으면 기다리지
#: 않는다(그건 곧바로 주고 배경에서 갱신한다).
INDEX_COLD_WAIT = float(os.getenv("INDEX_COLD_WAIT", 3))

#: 채우기가 끝났는데도 비어 있으면(바깥이 막혔다) 이만큼은 다시 안 기다린다.
#: 안 그러면 네이버·야후가 막힌 동안 대시보드 요청이 **전부** 3초씩 늦는다 —
#: 기다려 봐야 또 빈손이다.
INDEX_COLD_RETRY = float(os.getenv("INDEX_COLD_RETRY", 60))

#: 요청이 띄우는 지수 채우기 사이의 최소 간격(초). 예전엔 앞 채우기가 끝나자마자 다음 요청이 또 띄워, 바깥(네이버·
#: 야후)이 막힌 동안에도 요청이 올 때마다 국내·해외 전체를 다시 받았다(점검)
INDEX_REFILL_MIN_GAP = float(os.getenv("INDEX_REFILL_MIN_GAP", 30))

_지수채우기_시작시각 = -1e9
_지수채우기_끝난시각 = -1e9


def _채우기_끝남(_t) -> None:
    global _지수채우기_끝난시각
    _지수채우기_끝난시각 = time.monotonic()


def _지수채우기_시작() -> "asyncio.Task":
    global _지수채우기, _지수채우기_시작시각
    t = _지수채우기
    같은고리 = t is not None and t.get_loop() is asyncio.get_running_loop()
    if 같은고리 and (not t.done() or time.monotonic() - _지수채우기_시작시각 < INDEX_REFILL_MIN_GAP):
        return t                         # 돌고 있거나 방금 돌았다 — 다시 띄우지 않는다
    t = asyncio.get_running_loop().create_task(_refresh_indices_bg())
    t.add_done_callback(_채우기_끝남)
    _지수채우기 = t
    _지수채우기_시작시각 = time.monotonic()
    return t


async def _빈칸이면_잠깐기다리기() -> None:
    """기다리는 것은 한 번의 채우기에 대해 처음 몇 초뿐이다.

    · 방금 채우기가 끝났는데도 비었다 → 실패한 것이다. 또 기다리지 않는다.
    · 채우기가 이미 INDEX_COLD_WAIT 넘게 돌고 있다 → 앞사람이 이미 그만큼
      기다렸다. 뒷사람까지 또 기다리게 하지 않는다.
    """
    지금 = time.monotonic()
    if 지금 - _지수채우기_끝난시각 < INDEX_COLD_RETRY:
        _지수채우기_시작()               # 배경에서 다시 시도는 한다(기다리지는 않는다)
        return
    t = _지수채우기_시작()
    남은 = INDEX_COLD_WAIT - (time.monotonic() - _지수채우기_시작시각)
    if 남은 <= 0:
        return
    try:
        await asyncio.wait_for(asyncio.shield(t), 남은)
    except Exception:
        pass                             # 늦으면 0 으로 답한다 — 채우기는 계속 돈다


# ── 해외 지수 조회 ─────────────────────────────────────────
async def _get_us_index(name: str) -> dict:
    fresh = cache.get(f"idx:{name}")
    if fresh and fresh.get("value", 0) > 0:
        return fresh
    stale = cache.get_stale(f"idx:{name}")
    _지수채우기_시작()
    if stale and stale.get("value", 0) > 0:
        return stale
    # 지난 값조차 없다 — 서버가 막 깼다. 채우기를 잠깐 기다린다
    await _빈칸이면_잠깐기다리기()
    채운것 = cache.get(f"idx:{name}")
    if 채운것 and 채운것.get("value", 0) > 0:
        return 채운것
    return {"index": name, "name": INDEX_NAMES.get(name, name), "value": 0, "change": 0, "change_rate": 0}


def 받아둔것만(ck: str, 채우기, 표: str) -> list:
    """이미 받아 둔 것만 준다. **요청 안에서 새로 받지 않는다.**

    ── 왜 ──────────────────────────────────────────────────

    금리는 `캐시_우선` 을 쓴다 — 캐시가 비어 있으면 그 자리에서 바깥에
    물어본다. 한국은행·네이버를 차례로 도는 일이라 **찬 캐시에서 20.8초**
    가 걸린다(실측).

    라우트는 거기에 5초 상한을 걸어 뒀다. 상한은 제대로 듣는다. 그래도
    **첫 사람은 5초를 그냥 기다린다** — 그러고 받는 것은 빈 목록이다.
    상한에 걸리면 아래 stale 폴백으로 가기 때문이다. 5초를 기다려서
    빈손을 받는 셈이라, 기다림에 아무 값이 없다.

    게다가 그 스레드는 상한이 지나도 20초를 마저 돈다. 0.15 CPU 서버에서
    그 20초는 같은 시간에 들어온 다른 사람의 응답까지 늦춘다.

    지수는 이미 이 방식을 쓴다(_get_kr_index_with_fallback) — 있는 것을
    곧바로 주고, 없으면 배경에서 채운다. 금리도 같게 맞춘다. 스케줄러가
    시작할 때와 주기마다 이미 채우고 있으므로, 배경 채우기는 캐시가
    중간에 만료된 경우를 위한 안전망이다.

    돌려주는 값은 상한에 걸렸을 때와 **똑같다**(빈 목록 또는 지난 값).
    달라지는 것은 그것을 0초에 받느냐 5초에 받느냐뿐이다.
    """
    담긴것 = cache.get(ck)
    if 담긴것:
        return 담긴것
    if time.time() - _bg_refresh_in_flight.get(표, 0.0) > 배경채우기_상한:
        _bg_refresh_in_flight[표] = time.time()

        async def _배경채우기():
            try:
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, 채우기)
            except Exception as e:
                log.debug("%s 배경 채우기 실패: %s", 표, type(e).__name__)
            finally:
                _bg_refresh_in_flight.pop(표, None)

        asyncio.get_running_loop().create_task(_배경채우기())
    return cache.get_stale(ck) or []


async def _get_kr_index_with_fallback(name: str) -> dict:
    result = await _get_kr_index(name)  # KIS + fresh + stale 캐시 확인
    if result.get("value", 0) > 0:
        return result
    # 지난 값조차 없다(서버가 막 깼다) — 채우기를 띄우고 잠깐 기다린다
    await _빈칸이면_잠깐기다리기()
    채운것 = cache.get(f"idx:{name}")
    if 채운것 and 채운것.get("value", 0) > 0:
        return 채운것
    return result


# ── 전체 지수 ──────────────────────────────────────────────
@router.get("/indices")
async def get_all_indices():
    all_names = KR_INDICES + US_INDICES
    tasks = [_get_kr_index_with_fallback(n) if n in KR_INDICES else _get_us_index(n) for n in all_names]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    kr = [r if not isinstance(r, Exception) else {"index": n, "value": 0, "change": 0, "change_rate": 0} for r, n in zip(results, all_names) if n in KR_INDICES]
    us = [r if not isinstance(r, Exception) else {"index": n, "value": 0, "change": 0, "change_rate": 0} for r, n in zip(results, all_names) if n in US_INDICES]
    return {"kr": kr, "us": us}


# ── 국내 대시보드 ──────────────────────────────────────────
#
# 순위표를 여기서 뺐다. 뉴스를 뺀 것과 같은 이유다 —
# 화면은 이 응답의 rankings 를 **한 군데서도 안 읽는다**. 순위 카드는
# /dashboard/rankings/kr 로 따로 받아서 기준(시가총액·거래량…)을 바꿀 수
# 있어야 하기 때문이다.
#
# 그래서 대시보드를 한 번 열 때마다 같은 순위표를 두 번 만들고 있었다.
# 캐시가 비어 있으면 두 번 다 전 종목을 훑는다. 게다가 만든 것을 응답에
# 실어 보내니 이 응답만 23KB 였다(순위표를 빼면 3KB 남짓이다) —
# 받아서 버리는 20KB 를 매번 싱가포르에서 한국까지 나른 셈이다.
#
# category 도 같이 뺐다. 이 라우트에서 그 값이 쓰이던 곳이 순위표뿐이라,
# 남겨 두면 아무 일도 안 하는 값을 계속 받게 된다.
@router.get("/kr")
@limiter.limit("60/minute")
async def get_kr_dashboard(request: Request, include_news: bool = Query(default=False)):
    loop = asyncio.get_running_loop()
    tasks = [
        asyncio.gather(*[_get_kr_index_with_fallback(n) for n in KR_INDICES]),
        # 환율에만 상한이 없었다. 나머지 넷은 전부 wait_for 가 걸려 있는데
        # 이것만 없어서, 환율 하나가 늦으면 화면 전체가 그만큼 멈췄다
        # (실측 12초). 안쪽에서도 막지만 여기서도 한 번 더 조인다
        asyncio.wait_for(_get_exchange_rate_async(), timeout=5),
        asyncio.wait_for(get_kr_futures(), timeout=5),
    ]
    # 금리는 기다리지 않는다 — 받아둔것만() 주석에 왜인지 적혀 있다.
    # 상한(5초)에 걸렸을 때와 같은 값을 0초에 준다.
    rates = 받아둔것만("extra:kr_rates", get_kr_rates, "kr_rates")
    if include_news:
        tasks.append(asyncio.wait_for(loop.run_in_executor(None, get_kr_news), timeout=8))
        results = await asyncio.gather(*tasks, return_exceptions=True)
        idx_results, exchange, futures, news = results
        if isinstance(news, BaseException):
            news = cache.get_stale("news:kr") or []
    else:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        idx_results, exchange, futures = results
        # include_news=False 인데도 캐시에서 꺼내 최대 80건을 실어 보냈다.
        # 화면은 이 필드를 안 쓰고 /dashboard/news/kr 로 따로 받는다 — 매 갱신마다
        # 기사 80건을 만들어 보내고 버리는 셈이었다
        news = []
    # 타임아웃 등 오류 시 stale/빈 값으로 대체
    if isinstance(futures, Exception): futures = cache.get_stale("extra:kr_futures") or []
    return {
        "indices":  idx_results,
        "kospi":    idx_results[0],
        "kosdaq":   idx_results[1],
        # 화면은 /dashboard/rankings/kr 로 따로 받는다. 자리는 남겨 둔다 —
        # 배포가 엇갈려 옛 화면이 이 응답을 받을 때 없는 칸을 읽으면 터진다
        "rankings": [],
        # 못 받아 캐시(지난 것)로 채운 기사에도 내부 칸(_ts·_trend_score)이 있다 — 늘 벗긴다(점검)
        "news":     strip_internal_fields(pick_top_image_first(news, 80)) if news else [],
        "exchange": exchange,
        "futures":  futures,
        "rates":    rates,
    }


#: 순위표를 만드느라 화면을 붙잡아 둘 수 있는 최대 시간.
#:
#: 여기에는 상한이 아예 없었다. KIS 가 늦으면 늦는 만큼, 캐시가 비어
#: FDR 로 전 종목을 훑으면 훑는 만큼 화면이 멈췄다. 순위표는 '있으면
#: 좋은' 카드지, 그것 하나 때문에 대시보드가 통째로 멈출 값이 아니다.
#: 상한을 넘기면 있는 것으로 답하고 나머지는 배경에서 채운다.
_RANK_상한 = 6

#: 순위 응답에 싣는 줄 수. 화면은 많아야 50위까지 보인다(더보기) — 100줄을
#: 다 보내면 응답만 두 배가 된다.
순위_응답_수 = 50


def _뒤에서_국내순위_갱신() -> None:
    """국내 순위를 배경에서 새로 만든다(이미 만드는 중이면 그것에 합류한다)."""
    from app.services.market.ranking_service import refresh_kr_rankings_from_naver

    async def 조용히():
        try:
            await refresh_kr_rankings_from_naver()
        except Exception as e:
            log.debug("국내 순위 배경 갱신 실패: %s", type(e).__name__)
    asyncio.get_running_loop().create_task(조용히())


async def _get_kr_rankings(category: str) -> list:
    """국내 순위.

    네이버 순위 목록에서 한꺼번에 받는다(ranking_service 참고).
    예전에는 신선한 캐시가 없으면 KIS 를 먼저 불렀다. 그런데 —
      · KIS 순위는 20위까지뿐이고, 줄 모양(종목코드 접미사·등락)도 달랐다.
      · 거래량·거래대금은 KIS 의 **시가총액** 주소로 묻고 있었다(분류와 상관없이).
      · 결과를 담아 두지 않아, 그동안 매 요청이 최대 6초씩 KIS 를 기다렸다.
    그래서 순위를 열 때마다 목록이 들쭉날쭉했고 느렸다. KIS 는 이제 안 쓴다."""
    from app.services.market import market_hours
    from app.services.market.ranking_service import (
        get_kr_rankings,
        refresh_kr_rankings_from_naver,
        국내갱신_막힘,
        국내순위_사진_불러오기,
    )

    ck = f"rank:kr:{category}"
    cached = cache.get(ck)
    if cached:
        return cached

    지난것 = cache.get_stale(ck)
    if not 지난것:
        # 서버가 막 떴다 — DB 에 남긴 마지막 순위를 먼저 깐다
        try:
            await _run(국내순위_사진_불러오기)
        except Exception as e:
            log.debug("국내 순위 사진 읽기 실패: %s", type(e).__name__)
        지난것 = cache.get_stale(ck)
    # 장이 닫혀 있으면 지난 순위도 그대로 맞다(종가는 안 변한다) — 곧바로
    # 주고 뒤에서 새로 받는다. 장중이면 지난 것은 이미 틀렸다. 새로 받는
    # 동안(보통 1~2초) 기다리고, 상한을 넘기면 그때 지난 것을 준다.
    # 다만 네이버가 방금 막혔으면 기다려 봐야 또 막힌다 — 그동안 순위를
    # 여는 사람마다 6초씩 세우지 않고 곧바로 지난 것을 준다(스케줄러가 다시 받는다)
    if 지난것 and 국내갱신_막힘():
        return 지난것
    if 지난것 and market_hours.kr_session() == "closed":
        _뒤에서_국내순위_갱신()
        return 지난것
    try:
        await asyncio.wait_for(refresh_kr_rankings_from_naver(), timeout=_RANK_상한)
    except Exception:
        pass
    if 새것 := cache.get(ck):
        return 새것
    if 지난것:
        return 지난것

    # 네이버를 못 받았다 — 전일 종가로라도 만든다. 전 종목을 훑으므로 이벤트
    # 루프를 막지 않게 executor 로, 상한을 넘기면 빈 목록으로 답한다
    loop = asyncio.get_running_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(None, get_kr_rankings, category), timeout=_RANK_상한
        ) or []
    except Exception:
        return []


# ── 해외 대시보드 ──────────────────────────────────────────
# 순위표는 /dashboard/rankings/us 로 따로 받는다. 국내 쪽과 같은 이유다 —
# 화면이 이 응답의 rankings 를 안 읽는데 매번 만들어 실어 보내고 있었다.
@router.get("/us")
@limiter.limit("60/minute")
async def get_us_dashboard(request: Request, include_news: bool = Query(default=False)):
    loop = asyncio.get_running_loop()
    tasks = [
        asyncio.gather(*[_get_us_index(n) for n in US_INDICES]),
        asyncio.wait_for(_get_exchange_rate_async(), timeout=5),
    ]
    # 국내와 같은 이유로 금리를 기다리지 않는다
    us_rates_cached = 받아둔것만("extra:us_rates", get_us_rates, "us_rates")
    if include_news:
        tasks.append(asyncio.wait_for(loop.run_in_executor(None, get_us_news), timeout=8))

    gathered = await asyncio.gather(*tasks, return_exceptions=True)
    idx_results     = gathered[0] if not isinstance(gathered[0], Exception) else []
    exchange        = gathered[1] if not isinstance(gathered[1], Exception) else {}
    # KR 과 같은 이유로, 요청하지 않았으면 뉴스를 싣지 않는다.
    # 화면은 /dashboard/news/us 로 따로 받는다
    news = gathered[2] if (include_news and not isinstance(gathered[2], Exception)) else []
    if include_news and isinstance(gathered[2], BaseException):
        news = cache.get_stale("news:us") or []

    idx_map = {r["index"]: r for r in idx_results if isinstance(r, dict)}
    return {
        "indices":  idx_results,
        "sp500":    idx_map.get("SP500"),
        "nasdaq":   idx_map.get("NASDAQ"),
        "dow":      idx_map.get("DOW"),
        "sox":      idx_map.get("SOX"),
        "russell":  idx_map.get("RUSSELL"),
        "exchange": exchange,
        "rates":    us_rates_cached,
        # 옛 화면이 받아도 안 터지도록 칸만 남긴다 (국내 쪽 주석 참고)
        "rankings": [],
        "news":     strip_internal_fields(news[:80]) if news else [],
    }


@router.get("/us/rates")
async def us_rates():
    """미국 환율·금리·국채 — 원/달러, 연방금리, 2Y/10Y/30Y 국채, VIX"""
    loop = asyncio.get_running_loop()
    cached = cache.get("extra:us_rates") or cache.get_stale("extra:us_rates")
    if cached:
        return cached
    try:
        result = await asyncio.wait_for(loop.run_in_executor(None, get_us_rates), timeout=5)
    except Exception:
        # 받아 오는 일은 배경에서 계속 돈다. 여기서 더 기다리면 화면이 멈춘다
        return cache.get_stale("extra:us_rates") or []
    return result or []


async def _get_exchange_rate_async() -> dict:
    return await get_usdkrw()


#: 순위가 얇아 요청이 미국 전 종목 갱신을 띄운 때와, 다음에 또 띄울 수 있기까지(초)
_미국표_요청갱신 = [-1e9]
_미국표_요청갱신_간격 = 600


async def _get_us_rankings_cached(category: str) -> list:
    """미국 순위.

    화면에 다섯 종목만 나오던 자리다. 예전에는 모자랄 때 인기종목 20개만
    더 받았는데, 그래 봐야 20위까지밖에 안 된다. 전종목(335개)을 받아
    순위표를 다시 만든다 — 시간이 걸리므로 배경으로 돌리고, 이번 요청은
    있는 것으로 답한다."""
    # 캐시 미스 시 전체 종목을 순회/정렬하므로 이벤트 루프 블로킹 방지를 위해 executor로 실행.
    # 국내 쪽과 같은 이유로 상한을 둔다 — 순위표 하나가 화면을 멈춰 세우면 안 된다
    loop = asyncio.get_running_loop()
    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(None, get_us_rankings, category), timeout=_RANK_상한
        ) or []
    except Exception:
        result = []
    if len(result) < US_MIN_ROWS and time.monotonic() - _미국표_요청갱신[0] >= _미국표_요청갱신_간격:
        # 블로킹 없이 백그라운드에서 갱신 — cold start 시 즉시 반환.
        # 겹침 방지는 refresh_us_rows 안에서 한다. 다만 간격을 둔다 — 거래량·거래대금 순위는 원래 50줄이 안 될
        # 수 있어, 그 탭을 열어 두면 요청마다 미국 전 종목(1,500개)을 다시 훑었다. 메모리가 빠듯하면 안 한다(점검)
        from app.core import memory
        if not memory.has_headroom("미국 순위 배경 갱신(요청)"):
            return result
        _미국표_요청갱신[0] = time.monotonic()

        async def _bg_us_refresh():
            try:
                from app.services.market.ranking_service import refresh_us_rows
                await refresh_us_rows()
            except Exception as e:
                log.warning("미국 순위 배경 갱신 실패: %s", type(e).__name__)
        asyncio.get_running_loop().create_task(_bg_us_refresh())
    return result


# ── 랭킹 ───────────────────────────────────────────────────
@router.get("/rankings/kr")
async def kr_rankings(category: str = Query(default="시가총액", pattern=CATEGORY_PATTERN)):
    return (await _get_kr_rankings(category))[:순위_응답_수]


@router.get("/rankings/us")
async def us_rankings(category: str = Query(default="시가총액", pattern=CATEGORY_PATTERN)):
    return (await _get_us_rankings_cached(category))[:순위_응답_수]


# ── 뉴스 ───────────────────────────────────────────────────
NEWS_TAB_LIMIT = 100

#: 기사를 모으느라 화면을 붙잡아 둘 수 있는 최대 시간.
#:
#: 상한이 없었다. RSS 를 여덟 곳 도는 일이라 늦을 때는 한참 늦는데,
#: 그동안 뉴스 탭은 아무 말 없이 멈춰 있었다. shield 로 감싸는 이유는
#: 상한을 넘겨도 **수집 자체는 계속 돌게** 하기 위해서다 — 여기서
#: 취소해 버리면 다음 요청도, 그다음 요청도 똑같이 처음부터 돈다.
_뉴스_상한 = 8


async def _news_tab(market: str, sort: str, images_only: bool) -> list:
    """뉴스 탭 응답을 만든다.

    정렬을 서버에서 처리하는 이유: 인기도 점수(_trend_score)는 내부 계산값이라
    화면에 내보내지 않는다. 예전에는 이 값을 그대로 응답에 실어 보내 프론트가
    정렬했는데, 산식이 노출될 뿐 아니라 쓰이지도 않는 필드가 매 응답에 붙었다.

    이미지 필터도 서버에서 한다. 예전에는 100건을 보낸 뒤 프론트가 이미지 없는
    기사를 걸러내서, 국내 탭은 실제로 40~60건만 보였다. 받아놓고 버린 셈이라
    아예 조건에 맞는 기사로만 100건을 채워 보낸다.
    """
    ck = f"news:{market}"
    cached = cache.get(ck) or cache.get_stale(ck)
    if cached is None:
        # 여기에 상한이 없었다. 캐시가 비면 RSS 여덟 곳을 다 돌 때까지
        # 화면이 기다린다 — 그 시간이 곧 '뉴스 탭이 안 뜬다' 였다.
        # 상한을 넘기면 빈 목록으로 답하고, 수집은 배경에서 마저 돈다.
        # (5분마다 도는 갱신이 채워 두므로 다음 번에는 캐시에서 나온다)
        loop = asyncio.get_running_loop()
        fetch = get_kr_news if market == "kr" else get_us_news
        받아오기 = loop.run_in_executor(None, fetch)
        try:
            cached = await asyncio.wait_for(asyncio.shield(받아오기), timeout=_뉴스_상한)
        except Exception:
            cached = cache.get_stale(ck) or []

    # 같은 기사는 하나만 — 담아 둔 목록은 이제 걸러서 담지만, 걸러 담기 전의 것이 남아 있을 수 있다.
    # 겹친 기사는 화면에서 국내·미국을 오갈 때 앞 목록의 기사를 남겼다(news_service.같은기사빼기)
    articles = 같은기사빼기(list(cached or []))
    if images_only:
        """사진 있는 기사만 남긴다. 부탁받은 그대로다.

        중간에 '100건에 모자라면 사진 없는 기사를 뒤에 붙인다' 로 바꿔 본
        적이 있다. 목록이 짧아지는 게 아까웠는데, 그건 부탁을 고쳐 읽은
        것이었다 — 그래서 "이미지 안 나오는 기사가 있다" 는 말을 다시
        들었다. 몇 건이 남든 사진 있는 것만 남긴다.

        단 하나, 사진 있는 기사가 아예 없을 때는 필터를 접는다. 빈 화면은
        고장으로 보이고, 그때는 '사진 있는 기사만' 보다 '기사를 보여 주기'
        가 먼저다."""
        있는것 = [a for a in articles if a.get("image")]
        if 있는것:
            articles = 있는것
        else:
            log.info("사진 있는 기사가 하나도 없어 필터를 건너뜁니다 (%s)", market)

    def _key(a):
        if sort == "popular":
            return a.get("_trend_score", 0)
        return a.get("_ts") or a.get("published_ts") or 0

    if images_only:
        chosen = sorted(articles, key=_key, reverse=True)[:NEWS_TAB_LIMIT]
    else:
        # 어떤 기사를 보여줄지 고를 때는 이미지 있는 쪽을 우선하되(글만 있는 목록은
        # 보기 나빠서), 고른 뒤에는 사용자가 선택한 정렬을 그대로 따른다.
        # 예전에는 이미지 우선 배치가 정렬을 덮어써서, "최신순"을 눌러도 오래된
        # 이미지 기사가 최신 텍스트 기사보다 위에 오는 일이 있었다.
        chosen = pick_top_image_first(sorted(articles, key=_key, reverse=True), NEWS_TAB_LIMIT)
        chosen = sorted(chosen, key=_key, reverse=True)
    return strip_internal_fields(chosen)


@router.get("/news/kr")
@limiter.limit("30/minute")
async def kr_news(
    request: Request,
    sort: str = Query(default="latest", pattern="^(latest|popular)$"),
    images_only: bool = Query(default=True),
):
    return await _news_tab("kr", sort, images_only)


@router.get("/news/us")
@limiter.limit("30/minute")
async def us_news(
    request: Request,
    sort: str = Query(default="latest", pattern="^(latest|popular)$"),
    images_only: bool = Query(default=True),
):
    """해외 뉴스도 이미지 있는 것만.

    국내는 진작 True 였는데 여기만 False 였다. 그래서 같은 화면의 두 탭이
    서로 다르게 보였다 — 국내는 사진이 붙은 카드가 늘어서고, 해외는
    글자만 있는 줄이 섞였다.

    기사가 모자랄 걱정은 접었다. 해외는 여덟 곳에서 500건 안팎을 받는데
    화면은 100건만 쓴다. 이미지 없는 것을 빼도 채우고 남는다 —
    아래 '기사가 확 줄면 되돌린다' 가 그걸 지킨다."""
    return await _news_tab("us", sort, images_only)


# /news/summary(뉴스 헤드라인 AI 요약)는 지웠다 — 화면이 안 부르는데 로그인 없이 누구나 유료 AI 호출을 일으켰다
# (요청마다 새 클라이언트, 실패를 기억 안 함, 동시에 오면 그 수만큼 호출 — 점검)


@router.get("/exchange")
async def exchange_rate():
    return await get_usdkrw()

@router.get("/exchange/eur")
async def exchange_rate_eur():
    return await get_eurkrw()

@router.get("/kr/futures")
async def kr_futures():
    return await get_kr_futures()

@router.get("/kr/rates")
async def kr_rates():
    loop = asyncio.get_running_loop()
    try:
        return await asyncio.wait_for(loop.run_in_executor(None, get_kr_rates), timeout=5)
    except Exception:
        return cache.get_stale("extra:kr_rates") or []

@router.get("/kr/extras")
async def kr_extras():
    """선물 + 환율 + 금리 통합"""
    loop = asyncio.get_running_loop()
    exchange, rates, futures = await asyncio.gather(
        asyncio.wait_for(_get_exchange_rate_async(), timeout=5),
        asyncio.wait_for(loop.run_in_executor(None, get_kr_rates), timeout=5),
        asyncio.wait_for(get_kr_futures(), timeout=5),
        return_exceptions=True,
    )
    # 하나가 늦었다고 나머지까지 버리지 않는다. 셋을 한 번에 주려고 묶은
    # 화면이라, 통째로 실패하면 카드 세 개가 동시에 사라진다
    if isinstance(exchange, BaseException): exchange = cache.get_stale("extra:usdkrw") or {}
    if isinstance(rates,    BaseException): rates    = cache.get_stale("extra:kr_rates") or []
    if isinstance(futures,  BaseException): futures  = cache.get_stale("extra:kr_futures") or []

    """환율 카드는 금리 목록과 **따로** 붙인다.

    이게 '국내 대시보드에 원/유로·원/100엔이 안 뜬다' 의 진짜 원인이었다.
    화면을 받아 보니 환율 둘만이 아니라 **금리도 VKOSPI 도 통째로**
    없었다 — 라벨은 '환율 · 금리 · 변동성' 인데 원/달러 하나뿐이었다.
    원/달러만 살아남은 것은 그게 rates 가 아니라 exchange 로 따로 오기
    때문이다.

    재 보니 _do_fetch_kr_rates() 가 **32.8초**였다(네이버 → 시장지표 →
    ECOS 를 차례로 치고 실패할 때). 위 wait_for 상한은 5초다. 그래서
    rates 가 매번 빈 배열로 나갔다.

    환율 셋은 해외 탭이 이미 받아 둔 목록(extra:us_rates)에 있어서
    **캐시만 읽으면 즉시** 꺼낼 수 있다. 금리 원천이 느리다고 이것까지
    같이 잃을 이유가 없다. 상한을 늘리는 것은 답이 아니다 — 0.15 CPU
    서버에서 화면을 5초 넘게 붙잡는 쪽이 더 나쁘다.
    """
    try:
        있는이름 = {str(r.get("name")) for r in rates if isinstance(r, dict)}
        따로 = [c for c in (카드_원유로(), 카드_원100엔(), 카드_vkospi()) if c]
        더할것 = [c for c in 따로 if c.get("name") not in 있는이름]
        if 더할것:
            """환율은 앞에, 변동성은 뒤에.

            화면이 원/달러를 이 목록보다 먼저 그린다. 그래야 환율 셋이
            붙어 있고 금리가 그 뒤로 이어진다. VKOSPI 는 성격이 달라서
            (변동성) 맨 뒤다 — 목록 안 차례와 같은 규칙이다."""
            앞 = [c for c in 더할것 if not c.get("is_rate") and "VKOSPI" not in str(c.get("name"))]
            뒤 = [c for c in 더할것 if c not in 앞]
            rates = 앞 + list(rates) + 뒤

        """카드가 비면 **다음 번을 위해** 배경에서 받아 둔다.

        여기가 세 번째 재보고의 남은 구멍이었다. 위 카드 함수들은
        캐시만 읽는다 — 서버가 막 깨어난 직후처럼 extra:us_rates 도
        낱개 열쇠도 비어 있으면 국내 대시보드에는 환율 둘이 그냥 없다.
        같은 순간 해외 탭은 자기가 직접 받아 오므로 멀쩡히 뜬다.
        '해외엔 뜨는데 국내엔 안 뜰 때가 있다' 가 정확히 이 상태다.

        (Render 무료 인스턴스는 놀면 잠든다. 그래서 '가끔' 이 아니라
         한동안 안 들어갔다 들어오면 거의 매번이다.)

        기다리지 않는다. 이 라우트는 셋을 5초에서 끊는데, 여기서
        왕복을 하나 더 태우면 환율 카드 때문에 금리·선물까지 같이
        늦어진다. 받아 두면 다음 요청이 쓴다."""
        환율이름 = {"원/유로", "원/100엔"}
        if not [c for c in 따로 if str(c.get("name")) in 환율이름]:
            from app.core.executor import background_executor
            from app.services.market.market_extras.us_rates import get_us_rates
            background_executor.submit(get_us_rates)
    except Exception as e:
        log.debug("환율 카드 덧붙이기 건너뜀: %s", type(e).__name__)

    return {"exchange": exchange, "rates": rates, "futures": futures}


# ── 지수 상세 ──────────────────────────────────────────────
#
# 지수 이름·기간·간격을 그대로 캐시 키에 쓴다. 검증이 없으면 아무 값이나
# 새 키가 되고, 인증 없이 부를 수 있으므로 캐시를 통째로 밀어낼 수 있다.
# 순위 카테고리에서 똑같은 일을 이미 겪었다 — 40번만 불러도 캐시가
# 4.3MB → 10.2MB 로 불었고, 500번이면 시세·차트·뉴스가 전부 밀려났다.
#
# 여기는 그때 안 고쳐진 자리다. 아는 값만 받는다.
_INDEX_PATTERN = "^(" + "|".join(KR_INDICES + US_INDICES) + ")$"

#: 야후가 받는 것만. 모르는 값을 넘기면 빈 결과가 오는데, 그 빈 결과가
#: 새 캐시 키로 자리를 차지한다. ytd 는 뺐다 — 기간 표(PERIOD_MAP)에 없어 말없이 1년이 나갔다.
_PERIOD_PATTERN = "^(1d|5d|1mo|3mo|6mo|1y|2y|5y|10y|max)$"
#: 화면(지수 상세)이 쓰는 봉 — 일·주·월·연. 분 단위 봉은 화면이 안 쓰고(날짜만 붙어 같은 날 봉이 겹쳤다) 기간과의
#: 조합에 따라 야후가 거절해 매번 새로 물었다(점검). 연봉(1y)은 화면의 '연봉' 탭이 보내는데 빠져 있어 422 가 났고,
#: 화면은 빈 차트라며 4초마다 다시 물었다
_INTERVAL_PATTERN = "^(1d|1wk|1mo|1y)$"
#: 못 받은 차트를 기억하는 시간(초) — 그동안 같은 차트로 야후·KRX 를 다시 두드리지 않는다. 예전엔 못 받으면 아무것도
#: 안 남겨, 화면이 4초마다 다시 물을 때마다 야후를 새로 불렀다(점검: 5번 부르면 5번)
_차트_못받음_초 = 300
#: JSON 을 gzip 으로 눌러 둔 바이트를 두는 시간(초)
_차트바이트_초 = 600
#: 차트 열쇠마다 한 번에 한 번만 받는다 — 인기 차트가 만료되면 보던 사람 수만큼 2만 줄을 동시에 받았다(점검).
#: 열쇠는 위 패턴으로 묶여 있어(지수 9 × 기간 10 × 봉 4) 늘지 않는다
_차트_잠금: dict[str, asyncio.Lock] = {}


@router.get("/index/{name}")
@limiter.limit("60/minute")
async def get_index_detail(request: Request, name: str = Path(..., pattern=_INDEX_PATTERN)):
    name_upper = name.upper()
    if name_upper in KR_INDICES:
        info = await _get_kr_index(name_upper)
    elif name_upper in US_INDICES:
        info = await _get_us_index(name_upper)
    else:
        raise HTTPException(status_code=404, detail="지원하지 않는 지수입니다")
    return {**info, "display_name": INDEX_NAMES.get(name_upper, name_upper)}


@router.get("/index/{name}/ohlcv")
# 30/분이던 것을 60/분으로 — 열쇠가 주소 단위였을 땐 지수·기간마다 따로 30번이었다. 이제 이 길 전체를 한 칸으로
# 세므로(key_style=endpoint) 지수·기간을 바꿔 가며 보는 사람이 막히지 않게 올린다. 무거운 계산은 눌린 캐시가 맡는다
@limiter.limit("60/minute")
async def get_index_ohlcv(
    request: Request,
    name: str = Path(..., pattern=_INDEX_PATTERN),
    period: str = Query(default="1y", pattern=_PERIOD_PATTERN),
    interval: str = Query(default="1d", pattern=_INTERVAL_PATTERN),
):
    """지수 상세는 일봉 전체(S&P500 이면 2만 5천 줄)를 기본으로 연다. 캐시해 둔 **gzip 으로 눌러 둔 JSON 바이트** 를
    그대로 내보낸다 — 예전엔 캐시에서 꺼낸 목록을 요청마다 다시 JSON 으로 쓰고 gzip 으로 눌러, 캐시에 있는데도
    요청 하나에 0.15 CPU 로 1초 가까이 들었다(점검). gzip 을 못 받는 쪽에만 풀어서 준다"""
    눌린 = await _지수봉_눌린(name.upper(), period, interval)
    if "gzip" in (request.headers.get("accept-encoding") or "").lower():
        return Response(눌린, media_type="application/json",
                        headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
    return Response(_gzip.decompress(눌린), media_type="application/json")


async def _지수봉_눌린(name: str, period: str, interval: str) -> bytes:
    """그 차트의 JSON 을 gzip 으로 눌러 둔 바이트 — 캐시에서, 없으면 봉을 받아 한 번 눌러 둔다"""
    ckb = f"idx_ohlcv_gz:{name}:{period}:{interval}"
    if (b := cache.get(ckb)) is not None:
        return b
    봉 = await _지수봉(name, period, interval)
    b = _gzip.compress(json.dumps(봉, ensure_ascii=False, separators=(",", ":")).encode(), 6)
    if 봉:
        cache.set(ckb, b, _차트바이트_초)
    return b


def _유한봉(봉: list) -> list:
    """시가·고가·저가·종가가 다 숫자인 봉만 — NaN 이 든 봉이 섞이면 JSON 이 깨졌다(브라우저가 못 읽는다)"""
    return [b for b in 봉 if all(isinstance(b.get(k), (int, float)) and math.isfinite(b[k])
                                for k in ("open", "high", "low", "close"))]


def _봉묶기(봉: list, interval: str) -> list:
    """일봉 → 주·월·연봉. pykrx(KRX)는 일봉만 준다 — 야후에 없는 지수(코스피100)도 주·월·연봉을 그린다.
    묶음의 날짜는 그 묶음의 첫 거래일, 시가는 첫 날 시가, 고가·저가는 그 사이의 최고·최저, 종가는 마지막 날"""
    if interval == "1d" or not 봉:
        return 봉
    import pandas as pd
    단위 = {"1wk": "W", "1mo": "M", "1y": "Y"}[interval]
    df = pd.DataFrame(봉)
    df["_묶음"] = pd.to_datetime(df["date"]).dt.to_period(단위)
    out = []
    for _, g in df.groupby("_묶음", sort=True):
        out.append({"date": g["date"].iloc[0], "open": float(g["open"].iloc[0]), "high": float(g["high"].max()),
                    "low": float(g["low"].min()), "close": float(g["close"].iloc[-1]),
                    "volume": int(g["volume"].fillna(0).sum())})
    return out


async def _지수봉(name: str, period: str, interval: str) -> list:
    name_upper = name.upper()
    ck = f"idx_ohlcv:{name_upper}:{period}:{interval}"

    fresh = cache.get(ck)
    if fresh:
        return fresh
    if cache.get(f"{ck}:없음"):
        return cache.get_stale(ck) or []

    async with _차트_잠금.setdefault(ck, asyncio.Lock()):
        # 기다리는 동안 앞사람이 받아 왔을 수 있다
        if fresh := cache.get(ck):
            return fresh
        if cache.get(f"{ck}:없음"):
            return cache.get_stale(ck) or []

        loop = asyncio.get_running_loop()
        result = []
        # 야후에 그 지수가 있을 때만 — 코스피100 은 야후 종목이 없어 'KOSPI100' 그대로 물었다(늘 실패)
        if name_upper in INDEX_SYMBOLS:
            try:
                result = await asyncio.wait_for(
                    loop.run_in_executor(None, yf_service.get_index_ohlcv, name_upper, period, interval),
                    timeout=25,
                )
            except Exception:
                result = []

        # 야후가 못 주면 네이버 지수 일봉으로 — 주·월·연봉은 일봉을 묶는다. 코스피100 은 야후에 없고 KRX 는 이제 로그인을
        # 요구해, 차트가 늘 비었다(사용자: "코스피 100은 네이버 지수 자료로 채워줘")
        if not result and name_upper in KR_INDICES:
            try:
                일봉 = await asyncio.wait_for(
                    loop.run_in_executor(None, fetch_naver_index_ohlcv, name_upper,
                                         "max" if interval == "1y" else period),
                    timeout=15,
                )
                result = _유한봉(_봉묶기(일봉 or [], interval))
            except Exception:
                result = []

        # 네이버도 못 주면 KRX 공식 데이터(pykrx) 일봉으로 — 주·월·연봉은 일봉을 묶는다(예전엔 일봉일 때만 받았다)
        if not result and name_upper in KR_INDICES:
            try:
                일봉 = await asyncio.wait_for(
                    loop.run_in_executor(None, fetch_pykrx_index_ohlcv, name_upper,
                                         "max" if interval == "1y" else period),
                    timeout=20,
                )
                result = _유한봉(_봉묶기(일봉 or [], interval))
                if result:
                    cache.set(ck, result, 21600)
            except Exception:
                result = []

        result = _유한봉(result or [])
        if result:
            # 기다리던 요청이 이것을 쓴다 — 받는 쪽(yf_service)이 담는 것에만 기대지 않는다
            cache.set(ck, result, 21600)
            return result
        cache.set(f"{ck}:없음", True, _차트_못받음_초)
        return cache.get_stale(ck) or []


# /top-movers(KIS 급등락)는 지웠다 — 화면이 안 부르는데 로그인 없이 시한도 없이 KIS 를 두 번 불렀다(점검)
