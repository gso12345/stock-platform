"""여러 종목 시세 — 인증 배치 → 맨몸 배치 → spark 차례로, 되는 길을 쓴다.

마지막_야후경로 는 바뀐다 — 들여오지 말고 yahoo_quotes.마지막_야후경로 처럼 거쳐 읽는다."""
import asyncio
import logging
import os
import time

import httpx

from app.core.http import SSL
from app.core.utils import safe_float as _safe

from . import yahoo_spark
from .yahoo_base import YF_HEADERS, _yf_base
from .yahoo_spark import _fetch_yf_spark

log = logging.getLogger(__name__)


# ── Yahoo Finance — 미국 주식 ──────────────────────────────
# v7/quote 가 검증하는 화이트리스트. 항목을 추가하면 요청 전체가 빈 응답으로
# 실패한다 — 프리/애프터마켓 등이 필요하면 fetch_yf_quote_extended(단건)를 쓸 것
_YF_QUOTE_FIELDS = (
    "regularMarketPrice,regularMarketChange,regularMarketChangePercent,"
    "regularMarketPreviousClose,regularMarketOpen,regularMarketDayHigh,"
    "regularMarketDayLow,regularMarketVolume,regularMarketTime,"
    "marketCap,shortName,longName,currency"
)


def _parse_yf_quotes(res_list: list) -> dict[str, dict]:
    """v7/quote 응답을 우리 형식으로. 어떤 경로로 받아왔든 파싱은 하나뿐이다."""
    out: dict[str, dict] = {}
    for q in res_list or []:
        sym = q.get("symbol", "")
        curr = _safe(q.get("regularMarketPrice"))
        if not sym or not curr:
            continue
        out[sym] = {
            "symbol":      sym,
            "name":        q.get("longName") or q.get("shortName") or sym,
            "price":       curr,
            "prev_close":  _safe(q.get("regularMarketPreviousClose")),
            "change":      round(_safe(q.get("regularMarketChange")) or 0, 4),
            "change_rate": round(_safe(q.get("regularMarketChangePercent")) or 0, 4),
            "volume":      int(q.get("regularMarketVolume") or 0),
            "market_cap":  int(q.get("marketCap") or 0),
            "currency":    q.get("currency", "USD"),
            "open":        _safe(q.get("regularMarketOpen")),
            "high":        _safe(q.get("regularMarketDayHigh")),
            "low":         _safe(q.get("regularMarketDayLow")),
            # 정규장 마지막 체결 시각(유닉스 초). 등락률이 '어느 날 장' 의 것인지
            # 가려야 순위표에 어제 등락과 오늘 등락이 섞이지 않는다
            # (ranking_service._마지막_장만 참고)
            "regular_time": int(_safe(q.get("regularMarketTime")) or 0),
        }
    return out


def _fetch_yf_quotes_authed_sync(symbols: list[str], 칸들: str = _YF_QUOTE_FIELDS) -> list | None:
    """yfinance 의 인증된 세션으로 v7/quote 배치를 부른다. 못 쓰면 None(열쇠가 막혀 쉬는 중이면 묻지도 않는다 — 야후열쇠).

    야후는 언젠가부터 v7/quote 에 crumb(인증 토큰)를 요구한다. 우리가 httpx 로
    직접 부르면 crumb 이 없어 늘 빈 응답이 돌아왔고, 프로덕션에서 '야후 시세
    0% — 응답 없음'으로 몇 주를 보냈다. 그런데 종목별 단건 폴백은 잘 됐다 —
    그쪽은 yfinance 패키지를 쓰고, yfinance 가 crumb·쿠키·브라우저 흉내를
    전부 처리하기 때문이다. 같은 세션을 배치에도 쓰면 요청 한 번으로 끝난다.

    yfinance 내부 API에 기대는 코드라 버전이 바뀌면 깨질 수 있다. 그래서
    실패는 전부 None 으로 돌려보내고, 부르는 쪽이 기존 경로로 넘어간다."""
    try:
        from app.core.lazy_modules import yf
        YfData = yf.data.YfData
    except Exception:
        return None
    try:
        j = YfData().get_raw_json(
            f"https://{_yf_base()}.finance.yahoo.com/v7/finance/quote",
            params={"symbols": ",".join(symbols), "fields": 칸들},
            timeout=12,
        )
        return (j or {}).get("quoteResponse", {}).get("result", [])
    except Exception as e:
        log.debug(f"YF 인증 배치 실패: {type(e).__name__}: {e}")
        return None


#: 맨몸 배치가 거절되면(401·403 — 야후가 crumb 을 요구한다) 이만큼은 다시 안 묻는다(초). 예전엔 묶음마다 늘 거절당하면서도
#: 물었다 — 거절당하는 요청이 쌓일수록 야후는 우리 서버를 더 오래 막는다
YF_RAW_REST_SEC = int(os.getenv("YF_RAW_REST_SEC", 6 * 3600))
_맨몸_막힌때 = 0.0


async def _fetch_yf_quotes_raw(symbols: list[str]) -> list | None:
    """crumb 없이 그냥 호출 — 야후가 인증을 요구하기 전의 경로."""
    global _맨몸_막힌때
    if time.time() - _맨몸_막힌때 < YF_RAW_REST_SEC:
        return None
    base = _yf_base()
    url = (f"https://{base}.finance.yahoo.com/v7/finance/quote"
           f"?symbols={','.join(symbols)}&fields={_YF_QUOTE_FIELDS}")
    try:
        async with httpx.AsyncClient(timeout=12, headers=YF_HEADERS, verify=SSL) as cl:
            r = await cl.get(url)
        if r.status_code != 200:
            if r.status_code in (401, 403):
                _맨몸_막힌때 = time.time()
            log.debug(f"YF {base} 인증 없는 배치 status={r.status_code}")
            return None
        return r.json().get("quoteResponse", {}).get("result", [])
    except Exception as e:
        log.debug(f"YF 인증 없는 배치 실패: {e}")
        return None


#: 마지막으로 야후 시세를 어느 길로 받았나 — 관리자 화면에 함께 적는다
#: ('인증 배치' · '맨몸 배치' · 'spark(v7)' · 'spark(v8)' · '없음')
마지막_야후경로 = "아직 없음"

#: 인증 배치가 오류로 끝나면(거절·한도 초과·연결 실패 — 없는 종목이라 결과가
#: 빈 것과는 다르다) 이만큼은 그 길을 건너뛴다(초). 막힌 길을 묶음마다 다시
#: 두드리면 묶음 시한(refresh_us_rows 의 25초)을 거기서 다 써 뒤의 spark 까지
#: 못 가고, 한도 초과(429)라면 야후가 더 오래 막는다.
#: 짧게 둔다 — 보고 있는 종목 갱신(15초마다)도 이 길을 쓰므로, 길게 쉬면
#: 야후가 잠깐 막혔다 풀려도 그동안 그쪽까지 덜 좋은 길로 돈다
YF_AUTH_REST_SEC = int(os.getenv("YF_AUTH_REST_SEC", 60))
_인증_막힌때 = 0.0


async def fetch_yf_quotes(symbols: list[str]) -> dict[str, dict]:
    """Yahoo Finance 여러 종목 시세 — 인증 배치 → 맨몸 배치 → spark 순.

    앞의 둘(v7/quote)은 crumb(인증 토큰)가 있어야 한다. 서버가 crumb 을 못
    받으면 둘 다 빈손이 되고, 그동안 해외 순위표는 통째로 비었다 — 순위표를
    채우는 두 경로(인기·S&P500 갱신, 전종목 훑기)가 이 함수만 쓰기 때문이다.
    spark 는 crumb 없이 되는 길이라 마지막에 둔다. 다만 시가총액은 안 준다
    (순위표는 알던 시가총액을 지킨다 — ranking_service._아는값_지키기)."""
    global 마지막_야후경로, _인증_막힌때
    if not symbols:
        return {}
    res = None
    if time.time() - _인증_막힌때 >= YF_AUTH_REST_SEC:
        loop = asyncio.get_running_loop()
        try:
            # 인증 경로는 yfinance 내부 구조에 기댄다. 그쪽에서 예외가 새어 나와도
            # 시세 조회 전체가 죽으면 안 되므로 여기서 한 번 더 막는다
            res = await loop.run_in_executor(None, _fetch_yf_quotes_authed_sync, symbols)
        except Exception as e:
            log.debug(f"YF 인증 배치에서 예외: {type(e).__name__}: {e}")
            res = None
        if res is None:
            _인증_막힌때 = time.time()
    if res:
        마지막_야후경로 = "인증 배치"
        return _parse_yf_quotes(res)
    if res := await _fetch_yf_quotes_raw(symbols):
        마지막_야후경로 = "맨몸 배치"
        return _parse_yf_quotes(res)
    if 받음 := await _fetch_yf_spark(symbols):
        마지막_야후경로 = f"spark({yahoo_spark._spark_판})"
        return 받음
    마지막_야후경로 = "없음"
    return {}


async def fetch_yf_quote_extended(symbol: str) -> dict | None:
    """단건 조회 + 프리마켓/애프터마켓 시세(marketState=PRE/POST). 종목 상세 페이지에서만 사용 —
    fields 화이트리스트 검증 실패 위험을 배치 조회(fetch_yf_quotes)와 분리해 격리.

    인증된 길로 묻는다 — 예전엔 crumb 없이 물어 언제나 401 이었다(장전·장후 시세가 한 번도 안 나왔다)."""
    fields = (
        "regularMarketPrice,regularMarketChange,regularMarketChangePercent,regularMarketPreviousClose,"
        "regularMarketOpen,regularMarketDayHigh,regularMarketDayLow,regularMarketVolume,marketCap,"
        "shortName,longName,currency,marketState,"
        "preMarketPrice,preMarketChange,preMarketChangePercent,"
        "postMarketPrice,postMarketChange,postMarketChangePercent"
    )
    try:
        res_list = await asyncio.get_running_loop().run_in_executor(None, _fetch_yf_quotes_authed_sync, [symbol], fields)
        if not res_list:
            return None
        q = res_list[0]
        market_state = q.get("marketState")
        pre_price  = _safe(q.get("preMarketPrice"))
        post_price = _safe(q.get("postMarketPrice"))
        return {
            "market_state":      market_state,
            "pre_market_price":        pre_price if market_state == "PRE" else None,
            "pre_market_change":       round(_safe(q.get("preMarketChange")) or 0, 4) if market_state == "PRE" and pre_price else None,
            "pre_market_change_rate":  round(_safe(q.get("preMarketChangePercent")) or 0, 4) if market_state == "PRE" and pre_price else None,
            "post_market_price":       post_price if market_state == "POST" else None,
            "post_market_change":      round(_safe(q.get("postMarketChange")) or 0, 4) if market_state == "POST" and post_price else None,
            "post_market_change_rate": round(_safe(q.get("postMarketChangePercent")) or 0, 4) if market_state == "POST" and post_price else None,
        }
    except Exception as e:
        log.debug(f"YF 확장 시세(프리/애프터마켓) {symbol} 실패: {e}")
        return None


async def fetch_yf_index_quotes(symbols: list[str]) -> dict[str, dict]:
    return await fetch_yf_quotes(symbols)


def _fetch_yf_quote_single_sync(symbol: str) -> dict | None:
    """YF v7 멀티쿼트가 인식하지 못하는(상장 직후/희귀 ETF 등) 종목 대비 폴백 —
    yfinance 패키지(fast_info → history 순)로 단건 조회"""
    from app.core.lazy_modules import yf
    try:
        fi = yf.Ticker(symbol).fast_info
        price = float(getattr(fi, "last_price", 0) or 0)
        prev  = float(getattr(fi, "previous_close", 0) or 0)
        if price > 0:
            chg  = round(price - prev, 4) if prev else 0
            chgr = round(chg / prev * 100, 4) if prev else 0
            return {"symbol": symbol, "name": symbol, "price": price, "prev_close": prev,
                    "change": chg, "change_rate": chgr, "volume": 0, "market_cap": 0, "currency": "USD"}
    except Exception:
        pass
    try:
        hist = yf.Ticker(symbol).history(period="2d", interval="1d")
        if not hist.empty:
            price = float(hist["Close"].iloc[-1])
            prev  = float(hist["Close"].iloc[-2]) if len(hist) >= 2 else price
            chg   = round(price - prev, 4)
            chgr  = round(chg / prev * 100, 4) if prev else 0
            return {"symbol": symbol, "name": symbol, "price": price, "prev_close": prev,
                    "change": chg, "change_rate": chgr, "volume": 0, "market_cap": 0, "currency": "USD"}
    except Exception:
        pass
    return None


# 배치가 실패했을 때 단건으로 다시 물어볼 최대 종목 수.
# 단건은 종목당 요청 하나라 비싸다 — 0.15 CPU 에서 수십 개를 매 주기마다
# 돌리면 그것만으로 CPU 를 다 쓴다. 배치가 정상이면 여기까지 오지 않는다.
MAX_SINGLE_FALLBACK = int(os.getenv("YF_MAX_SINGLE_FALLBACK", 20))


async def fetch_yf_quotes_with_fallback(
    symbols: list[str], max_fallback: int | None = None,
) -> tuple[dict[str, dict], int]:
    """배치 우선 → 빠진 종목만 yfinance 단건으로 보강.

    반환: (시세, 단건으로 메운 종목 수). 두 번째 값은 계측용이다 — 배치가
    죽었는데 폴백이 받쳐주고 있는 상태를 '정상'과 구분하기 위해 쓴다."""
    out = await fetch_yf_quotes(symbols)
    missing = [s for s in symbols if s not in out]
    if not missing:
        return out, 0

    cap = MAX_SINGLE_FALLBACK if max_fallback is None else max_fallback
    if len(missing) > cap:
        log.info(f"YF 단건 폴백 {len(missing)}종목 중 {cap}개만 시도 (비용 제한)")
        missing = missing[:cap]

    loop = asyncio.get_running_loop()
    results = await asyncio.gather(
        *(loop.run_in_executor(None, _fetch_yf_quote_single_sync, s) for s in missing),
        return_exceptions=True,
    )
    filled = 0
    for sym, r in zip(missing, results):
        if isinstance(r, dict):
            out[sym] = r
            filled += 1
    return out, filled
