"""종목 라우트가 다 같이 쓰는 것.

시세를 어디서 어떤 차례로 받아 오는지(국내는 KIS → 캐시 → 네이버 →
순위캐시 → 야후, 해외는 Finnhub → 야후)가 여기 있다. 화면 여러 곳이
같은 폴백을 타야 해서 한곳에 둔다.

── 요청 제한(분당, 한 주소가 그 엔드포인트 전체에서) ─────────────────

제한은 이제 '주소 × 엔드포인트' 로 센다(core/rate_limit_key — 예전엔 '주소 × 요청 경로' 라 종목만 바꾸면 제한이 없었다).
칸이 넓어진 만큼 값을 다시 잡았다. 잣대는 '1분에 종목 20개를 넘겨 보는 사람' 이다 — 종목 하나를 열면 상세·차트
(흐름 차트 + 일별 미리 받기)·실적·NXT 등 8~10건이 나가고, 장중에는 상세·NXT 가 15초마다 다시 묻는다.
  · price · ohlcv · quant-score       120 — 종목마다 두세 번(차트 기간 칩·분봉 15초 폴링·퀀트 미리보기)
  · detail · nxt · earnings · analyst · forecasts · metrics-history · news · dividends · fundamentals ·
    financials · disclosures · valuation-position   60 — 종목마다 한 번 + 폴링(20종목이면 20~30건)
  · supply-demand · holdings          30 — 한 탭에서만 부른다
앱 전체에는 주소마다 분당 600 이 따로 있다(main.limiter 의 application_limits). 바깥(야후·DART…)에 실제로 묻는
횟수는 core/external_budget 이 따로 센다 — 캐시에서 내주는 요청은 안 센다.
"""
import asyncio
import concurrent.futures
import logging
import time

from fastapi import APIRouter
from slowapi import Limiter

from app.core.cache import cache
from app.core.config import settings
from app.core.rate_limit_key import 제한열쇠
from app.services.listings.ticker_service import get_fdr_price
from app.services.market.finnhub_service import finnhub_service
from app.services.market.kis_service import kis_service
from app.services.market.yf_service import yf_service

log = logging.getLogger(__name__)

"""퀀트 지표를 얼마나 오래 신선하다고 볼지.

재무(하루 단위)와 가격(분 단위)이 섞인 값이다. 예전엔 5분이었는데, 만료된
뒤 들어온 사람이 종목마다 OHLCV 를 새로 받는 값을 다 치렀다 — 관심종목
20개면 20번이고, 그게 그대로 '퀀트 탭이 느리다' 였다."""
QMETRICS_TTL = 1800
#: 가치 지표나 시세(모멘텀)가 통째로 빈 지표(조회가 시한에 걸렸다)는 이만큼만 둔다 — 30분 동안 그
#: 회사의 가치·모멘텀 점수가 '—' 로 굳지 않게 곧 다시 받는다(quant_score.지표가_반쪽인가)
QMETRICS_PARTIAL_TTL = 120


def 퀀트지표_담기(ck: str, 지표: dict, 시장: str, 바탕: dict | None = None) -> dict:
    """새로 모은 지표를 메모리에 담고, 담은 것을 돌려준다(DB 는 quant_store.저장 이 따로 — 반쪽은 거른다).

    반쪽(가치 지표나 시세가 통째로 빈 것)이면 먼저 있던 값으로 빈 칸을 채워 담고, 짧게만 둔다.
    지난 값을 뒤에서 새로 받다가(또는 같은 종목을 두 요청이 겹쳐 받다가) 한쪽이 시한에 걸리면,
    멀쩡하던 가치·모멘텀 점수를 그 반쪽이 덮어 '—' 로 만들었다.

    바탕 — 메모리에 지난 값이 없을 때 쓸 먼저 있던 값(DB 에 남긴 것). 서버가 막 다시 떠 스크리닝 표가 아직 없으면
    가치 지표가 통째로 비는데, 메모리도 비어 채울 것이 없었다 — 배포 직후 몇 분 동안 AAPL 이 가치 없이 매겨져
    B 가 S 로 나왔다(운영 확인)"""
    from app.services.quant.quant_score import 지표가_반쪽인가
    if not 지표가_반쪽인가(지표, 시장):
        cache.set(ck, 지표, QMETRICS_TTL)
        return 지표
    있던것 = cache.get_stale(ck) or 바탕
    if 있던것:
        지표 = {**있던것, **{k: v for k, v in 지표.items() if v is not None}}
    cache.set(ck, 지표, QMETRICS_PARTIAL_TTL)
    return 지표


_퀀트갱신중: set[str] = set()


def _퀀트지표_뒤로미루기(sym: str, mkt: str, ck: str) -> None:
    """지난 값으로 먼저 답하고, 새 값은 뒤에서 받아 둔다.

    같은 종목을 여러 사람이 동시에 열면 갱신이 겹친다. 한 번에 하나만
    돌게 표시해 둔다 — 0.15 CPU 에서는 겹치는 것 자체가 비용이다."""
    if ck in _퀀트갱신중:
        return
    _퀀트갱신중.add(ck)

    def _받기():
        try:
            import asyncio as _a

            from app.services.quant.quant_score import collect_quant_metrics as _c
            m = _a.run(_c(sym, mkt, fetch_ohlcv=True))
            퀀트지표_담기(ck, dict(m), mkt)
            # 서버가 잠들었다 깨도 쓸 수 있게 남겨 둔다(quant_store) — 새로 다 모은 것만
            from app.services.quant.quant_store import 저장
            저장(sym, mkt, dict(m))
        except Exception as e:
            log.warning("퀀트 지표 배경 갱신 실패 %s %s: %s", mkt, sym, type(e).__name__)
        finally:
            _퀀트갱신중.discard(ck)

    try:
        from app.core.executor import background_executor
        background_executor.submit(_받기)
    except Exception:
        _퀀트갱신중.discard(ck)


limiter = Limiter(key_func=제한열쇠, key_style="endpoint")


def router_새로() -> APIRouter:
    """조각마다 제 라우터를 만든다.

    접두사(/stocks)는 안 붙인다 — __init__ 이 하나로 모을 때 한 번만
    붙여야, 조각을 옮겨도 주소가 안 바뀐다."""
    return APIRouter()

#: 종목 기호의 꼴 — 글자·숫자로 시작하고, 그 뒤로 글자·숫자·점·붙임표 19자까지.
#: 예전 꼴(^[A-Za-z0-9.\-]{1,20}$)은 '..'·'.'·'-' 처럼 점·붙임표만으로 된 값도 받았다 — 캐시 열쇠와 바깥 주소에
#: 그대로 들어가는 값이다(점검). 국내 6자리(005930)·꼬리(.KS/.KQ)·영문 섞인 새 코드(0193W0)·미국 클래스주
#: (BRK-B·BRK.B)는 모두 글자·숫자로 시작하므로 그대로 통과한다. 알림·실시간 시세도 이 꼴을 쓴다.
_SYMBOL_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9.\-]{0,19}$"


async def _run(fn, *args):
    loop = asyncio.get_running_loop()
    return await asyncio.wait_for(loop.run_in_executor(None, fn, *args), timeout=15)


async def DB에서(fn, *args, 시한: float = 15):
    """DB 캐시 읽기·쓰기를 DB 전용 풀에서(core/executor.db_executor).

    asyncio 기본 풀에는 야후 호출·파싱이 같이 얹힌다. 야후가 느린 날 그 풀이 야후를 기다리는 스레드로 차면,
    몇 ms 면 끝날 DB 읽기가 그 뒤에 줄을 서 '캐시가 있는데 느린 화면' 이 됐다."""
    from app.core.executor import db_executor
    loop = asyncio.get_running_loop()
    return await asyncio.wait_for(loop.run_in_executor(db_executor, fn, *args), timeout=시한)


def _시한내결과(fut, timeout: float):
    """시한 안에 온 결과만 쓰고, 늦은 것은 없는 셈 친다.

    화면 하나가 야후에 대여섯 가지를 물어보는데, 그중 하나가 늦다고 응답
    전체를 붙들고 있을 수는 없다. 늦은 것은 다음 요청에서 캐시로 채워진다.

    cancel() 을 같이 부르는 이유 — 아직 시작도 안 한 작업까지 굳이 돌릴
    이유가 없다. 이미 시작한 작업은 취소되지 않지만, 공용 풀 위에서 도니
    끝나면 스레드가 풀로 돌아온다.

    **여러 개를 기다릴 때는 이것을 하나씩 부르지 말 것**(시한내결과들) — 하나씩 부르면 시한이 하나마다 새로
    시작해, 여섯 개가 다 늦으면 6 × 시한을 기다린다."""
    try:
        return fut.result(timeout=timeout)
    except Exception:
        fut.cancel()
        return None


def 시한내결과들(futs: list, timeout: float) -> list:
    """여러 작업을 **마감 하나로** 기다린다 — 시한 안에 끝난 것의 결과, 늦거나 터진 것은 None.

    예전에는 _시한내결과 를 차례로 불렀다. 그러면 시한이 작업마다 새로 시작한다 — 투자의견은 6개 × 12초 =
    최악 72초, 지표 추이는 6개 × 20초 = 120초를 붙들었다(점검). concurrent.futures.wait 는 전체에 한 번의
    마감을 건다. 늦은 것은 cancel() — 아직 시작 안 한 것은 안 돌린다(이미 시작한 것은 끝나면 풀로 돌아온다)."""
    끝난것, 남은것 = concurrent.futures.wait(futs, timeout=timeout)
    for f in 남은것:
        f.cancel()
    out = []
    for f in futs:
        if f in 끝난것 and not f.cancelled() and f.exception() is None:
            out.append(f.result())
        else:
            out.append(None)
    return out


def 바깥_허락(request, 이름: str):
    """서비스에 넘기는 바깥 조회 예산(core/external_budget.허락) — 캐시에 없어 바깥에 물을 때만 센다."""
    from app.core import external_budget as 외부예산
    return 외부예산.허락(request, 이름)


def 예산_쓰기(request, 이름: str, 지난값=None):
    """라우트가 직접 바깥에 물으려는 참이다 — 예산을 한 칸 쓴다. 다 썼으면 지난 값이 있으면 그것을 돌려주고
    (부른 쪽이 그대로 답한다), 없으면 429 를 낸다. 물어도 되면 None."""
    from app.core import external_budget as 외부예산
    if 외부예산.쓰기(request, 이름):
        return None
    if 지난값 is not None:
        return 지난값
    raise 외부예산.다씀(request, 이름)


# ── 국내 주식 ──────────────────────────────────────────────
def _네이버열쇠(code6: str) -> tuple:
    return ("naver_detail", code6)


async def 네이버_상세(code6: str) -> "dict | None":
    """네이버 모바일 상세(basic + integration 두 건) — 같은 종목을 동시에 두 번 받지 않는다(core/single_flight).

    탭 여럿·사람 여럿이 같은 종목을 한꺼번에 열면 요청마다 네이버 두 건씩 나갔다(점검). 먼저 받은 쪽의 것을 같이
    쓴다. 받은 것은 부른 쪽이 price:{종목} 에 15초 담는다(상세·시세 모두)."""
    from app.core.single_flight import 한번만
    from app.services.market.price_fetcher import fetch_naver_stock
    return await 한번만(_네이버열쇠(code6), lambda: fetch_naver_stock(code6))


def 네이버_받는중인가(code6: str) -> bool:
    from app.core.single_flight import 도는중인가
    return 도는중인가(_네이버열쇠(code6))


async def get_kr_price(symbol: str) -> dict:
    """KIS → 캐시 → Naver → 순위캐시 → yfinance 순으로 폴백"""
    code6 = symbol.replace(".KS","").replace(".KQ","")
    ck = f"price:{symbol}"

    # 0순위: 신선한 캐시
    fresh = cache.get(ck)
    if fresh and fresh.get("price") and not fresh.get("_demo"):
        return fresh

    # 1순위: KIS 실시간
    if settings.KIS_APP_KEY:
        result = await kis_service.get_price(code6)
        if result and result.get("price"):
            cache.set(ck, result, 15)
            return result

    # 2순위: Naver 모바일 API
    try:
        naver = await 네이버_상세(code6)
        if naver and naver.get("price"):
            naver = dict(naver)
            cache.set(ck, naver, 15)
            return naver
    except Exception:
        pass

    # 3순위: stale 캐시
    stale = cache.get_stale(ck)
    if stale and stale.get("price") and not stale.get("_demo"):
        return stale

    # 4순위: 순위 캐시에서 해당 종목 가격 추출
    #
    # 하루가 넘은 순위의 가격은 안 쓴다 — 서버가 뜰 때 DB 에 남긴 마지막 순위를 깔아서(국내순위_사진_불러오기), 며칠 잠들어
    # 있었으면 며칠 전 가격일 수 있다
    하루전 = time.time() - 86400
    for cat in ("시가총액", "상승률", "거래량"):
        rank_cache = cache.get_stale(f"rank:kr:{cat}") or []
        for r in rank_cache:
            if r.get("symbol") == symbol and r.get("price") and (r.get("as_of") or 0) > 하루전:
                result = {
                    "symbol": symbol, "name": r.get("name", ""),
                    "price": r["price"], "change": r.get("change", 0),
                    "change_rate": r.get("change_rate", 0),
                    "volume": r.get("volume", 0), "market_cap": r.get("market_cap", 0),
                    "currency": "KRW",
                }
                cache.set(ck, result, 30)
                return result

    # 5순위: FDR 전일 종가
    fdr = get_fdr_price(symbol) or get_fdr_price(code6+".KS") or get_fdr_price(code6+".KQ")
    if fdr and fdr.get("price"):
        return fdr

    # 6순위: yfinance (최후 수단)
    try:
        result = await asyncio.wait_for(
            asyncio.get_running_loop().run_in_executor(None, yf_service.get_stock_price, symbol, "KR"),
            timeout=10
        )
        if result and result.get("price"):
            cache.set(ck, result, 30)
            return result
    except Exception:
        pass

    return {"symbol": symbol, "price": None, "change_rate": 0, "currency": "KRW"}


async def get_us_price(symbol: str) -> dict:
    """Finnhub → Yahoo Finance → yfinance 순으로 폴백"""
    from app.services.market.price_fetcher import fetch_yf_quotes
    ck = f"price:{symbol}"

    # 신선한 캐시 (30초 이내)
    fresh = cache.get(ck)
    if fresh and fresh.get("price") and not fresh.get("_demo"):
        return fresh

    # 1순위: Finnhub (실시간, IP 차단 없음)
    if settings.FINNHUB_API_KEY:
        try:
            result = await _run(finnhub_service.get_quote, symbol)
            if result and result.get("price"):
                # 시세만 온다 — 알던 이름·거래량·시가총액은 남긴다(종목 상세와 같은 규칙). 그대로 덮으면 관심종목에 담으려고
                # 연 종목이 해외 목록에서 거래량 0 이 되어 거래 순위에서 빠졌다
                지난 = cache.get_stale(ck) or {}
                남길것 = {} if 지난.get("_demo") else {k: 지난[k] for k in ("name", "volume", "market_cap") if 지난.get(k)}
                result = {**남길것, **result}
                cache.set(ck, result, 15)
                return result
        except Exception:
            pass

    # 2순위: Yahoo Finance 직접 조회
    try:
        data = await fetch_yf_quotes([symbol])
        q = data.get(symbol)
        if q and q.get("price"):
            cache.set(ck, q, 30)
            return q
    except Exception:
        pass

    # stale 캐시
    stale = cache.get_stale(ck)
    if stale and stale.get("price") and not stale.get("_demo"):
        return stale

    # 3순위: yfinance 직접 호출
    try:
        result = await _run(yf_service.get_stock_price, symbol, "US")
        if result and result.get("price"):
            cache.set(ck, result, 30)
            return result
    except Exception:
        pass

    return {"symbol": symbol, "price": None, "change_rate": 0, "currency": "USD"}
