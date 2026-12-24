"""시세·차트·상세·재무지표 — 종목 상세를 열면 가장 먼저 뜨는 것들.

원래 stocks.py 한 파일에 있던 것을 탭 단위로 가른 조각이다.
공용 폴백·시한 처리는 _common 에 있다.
"""
import asyncio
import gzip
import json
import re
from typing import Literal

from fastapi import Path, Query, Request, Response

from app.core import fetchcache
from app.core import single_flight as 겹침
from app.core.cache import cache
from app.core.config import settings
from app.services.demo_data import get_demo_ohlcv
from app.services.fundamentals.fundamentals_service import 재무열쇠, 지표열쇠
from app.services.market.finnhub_service import finnhub_service
from app.services.market.kis_service import kis_service
from app.services.market.yf_service import yf_service

from ._common import (
    _SYMBOL_PATTERN,
    _run,
    get_kr_price,
    get_us_price,
    limiter,
    router_새로,
    네이버_받는중인가,
    네이버_상세,
    바깥_허락,
    예산_쓰기,
)

router = router_새로()

#: 장전·장후 시세를 뒤에서 받고 있는 종목 (get_stock_detail 의 _with_ext_hours)
_장외받는중: set[str] = set()

# ── 엔드포인트 ─────────────────────────────────────────────
@router.get("/{market}/{symbol}/price")
@limiter.limit("120/minute")
async def get_stock_price(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    if market == "KR":
        return await get_kr_price(symbol)
    return await get_us_price(symbol)


# ── 차트(OHLCV) ───────────────────────────────────────────────
# period·interval 이 아무 글자나 받았다(점검). 받은 글자가 그대로 캐시 열쇠가 되어 — 'period=aaaa…' 를 줄줄이
# 바꿔 부르면 칸이 끝없이 늘었고 — 야후에도 그대로 갔다. 화면이 실제로 보내는 값만 받는다(나머지는 422).
# 화면이 보내는 값과 이 목록이 어긋나면 tests/stocks/test_detail_performance.py 의 '화면이 보내는 차트 값' 이 잡는다.
봉기간 = Literal["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "3y", "5y", "10y", "max", "60d", "1m", "3m", "6m"]
봉간격 = Literal["1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "3d", "5d", "10d", "30d", "60d",
              "1wk", "1mo", "3mo", "1y"]

#: 같은 것을 다르게 부르는 이름 → 하나로(캐시 열쇠가 두 벌로 갈리지 않게)
_기간별칭 = {"1m": "1mo", "3m": "3mo", "6m": "6mo"}
_간격별칭 = {"1h": "60m"}
_분봉 = ("1m", "2m", "5m", "15m", "30m", "60m", "90m")
#: 분봉은 야후가 받는 기간이 정해져 있다(1분봉 7일·나머지 60일) — 화면이 무엇을 보내든 그 기간으로 받는다
#  (예전에도 그렇게 받았다. 이제 캐시 열쇠도 그 기간으로 — '1분봉 1년'·'1분봉 전체' 가 같은 칸이다)
_분봉기간 = {"1m": "5d"}
_분봉_기본기간 = "60d"
_야후간격 = {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1d", "5d", "1wk", "1mo", "3mo"}
#: yfinance 에 없는 N일봉 — yf_service.get_ohlcv 가 일봉을 받아 묶는다(NDAY_MAP)
_N일봉 = {"3d", "10d", "30d", "60d"}

#: 눌러 둔 응답을 들고 있는 시간(초). 분봉은 화면이 15초마다 다시 묻는다 — 그보다 짧거나 비슷하게
_봉_보관초 = {
    "1m": 15, "2m": 30, "5m": 60, "15m": 60, "30m": 120, "60m": 180, "90m": 180,
    "1d": 300, "5d": 1800, "1wk": 1800, "1mo": 3600, "3mo": 3600, "1y": 3600,
    "3d": 3600, "10d": 3600, "30d": 3600, "60d": 3600,
}
#: 못 받았을 때 다시 안 묻는 시간(초) — 그동안은 예시 봉으로 답한다(바깥에 안 나간다)
_봉_빈손초 = 60


def 봉_정규화(symbol: str, period: str, interval: str) -> tuple[str, str, str]:
    """(종목, 기간, 간격) 을 캐시·바깥 조회에 쓸 꼴로 — 종목은 대문자, 별칭은 본이름, 분봉 기간은 야후 기간"""
    interval = _간격별칭.get(interval, interval)
    period = _기간별칭.get(period, period)
    if interval in _분봉:
        period = _분봉기간.get(interval, _분봉_기본기간)
    return symbol.upper(), period, interval


def 봉열쇠(market: str, symbol: str, period: str, interval: str) -> str:
    return f"ohlcv_gz:{market}:{symbol}:{period}:{interval}"


def _resample_to_annual(daily_or_monthly: list) -> list:
    """월봉 데이터를 연봉으로 리샘플링"""
    by_year: dict = {}
    for bar in daily_or_monthly:
        year = bar["date"][:4]
        if year not in by_year:
            by_year[year] = {"date": f"{year}-01-01", "open": bar["open"], "high": bar["high"], "low": bar["low"], "close": bar["close"], "volume": bar["volume"]}
        else:
            by_year[year]["high"]   = max(by_year[year]["high"], bar["high"])
            by_year[year]["low"]    = min(by_year[year]["low"],  bar["low"])
            by_year[year]["close"]  = bar["close"]
            by_year[year]["volume"] += bar["volume"]
    return sorted(by_year.values(), key=lambda x: x["date"])


def _누르기(봉: list) -> bytes:
    return gzip.compress(json.dumps(봉, ensure_ascii=False, separators=(",", ":")).encode(), 6)


@router.get("/{market}/{symbol}/ohlcv")
@limiter.limit("120/minute")
async def get_stock_ohlcv(
    request: Request,
    market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN),
    period: 봉기간 = Query("1y"),
    interval: 봉간격 = Query("1d"),
):
    """
    OHLCV 데이터 조회
    interval: 1m/2m/5m/15m/30m/60m/90m = 분봉, 1d = 일봉, 3d/5d/10d/30d/60d = N일봉, 1wk = 주봉, 1mo/3mo = 월봉,
              1y = 연봉
    period: 1d/5d/1mo/3mo/6mo/1y/2y/3y/5y/10y/max (1m·3m·6m 은 1mo·3mo·6mo 와 같다)

    **gzip 으로 눌러 둔 JSON 바이트를 캐시해 그대로 내보낸다.** 예전엔 캐시에 담긴 목록을 꺼내(큰 값은 압축을 풀고
    JSON 을 읽어) 요청마다 다시 JSON 으로 쓰고, 앱의 GZip 미들웨어가 또 눌렀다 — 일봉 전체(수천 줄)면 캐시에
    있는데도 0.15 CPU 로 1초 가까이 이벤트 루프를 붙들었다(점검). 지수 차트(/dashboard/index/…/ohlcv)가 이미 이렇게
    한다. gzip 을 못 받는 쪽에만 풀어서 준다. GZip 미들웨어는 Content-Encoding 이 이미 붙은 응답은 다시 안 누른다.
    """
    sym, 기간, 간격 = 봉_정규화(symbol, period, interval)
    눌린 = await _봉_눌린(request, market, sym, 기간, 간격)
    if "gzip" in (request.headers.get("accept-encoding") or "").lower():
        return Response(눌린, media_type="application/json",
                        headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})
    return Response(gzip.decompress(눌린), media_type="application/json", headers={"Vary": "Accept-Encoding"})


async def _봉_눌린(request, market: str, symbol: str, period: str, interval: str) -> bytes:
    """그 차트의 눌린 JSON — 캐시(한 겹) → 지난 것(+뒤에서 갱신) → 바깥(한 사람만)"""
    ck = 봉열쇠(market, symbol, period, interval)
    if (b := cache.get(ck)) is not None:
        return b
    보관 = _봉_보관초.get(interval, 300)
    지난 = cache.get_stale(ck)
    if 지난 is not None:
        # 지난 값을 곧바로 주고 새것은 뒤에서 — 한 번에 하나만(같은 차트를 여럿이 열어도), 예산이 있을 때만
        if not 겹침.도는중인가(ck) and not cache.get(f"{ck}:miss") and 예산_쓰기(request, "ohlcv", 지난) is None:
            asyncio.create_task(_봉_새로(market, symbol, period, interval, ck, 보관))
        return 지난
    if cache.get(f"{ck}:miss"):
        return _누르기(get_demo_ohlcv(symbol, period))
    if not 겹침.도는중인가(ck):
        예산_쓰기(request, "ohlcv")           # 다 썼으면 429(지난 값도 없다)
    b = await _봉_새로(market, symbol, period, interval, ck, 보관)
    return b if b is not None else _누르기(get_demo_ohlcv(symbol, period))


async def _봉_새로(market, symbol, period, interval, ck, 보관) -> "bytes | None":
    """받아서 눌러 담는다 — 같은 차트를 동시에 두 번 안 받는다. 못 받으면 빈손 표시를 남기고 None"""
    async def _받기():
        try:
            봉 = await _ohlcv(market, symbol, period, interval)
        except Exception:
            봉 = None
        if not 봉:
            cache.set(f"{ck}:miss", True, _봉_빈손초)
            return None
        b = await asyncio.get_running_loop().run_in_executor(None, _누르기, 봉)
        cache.set(ck, b, 보관)
        return b
    try:
        return await 겹침.한번만(ck, _받기)
    except Exception:
        return None


async def _ohlcv(market: str, symbol: str, period: str, interval: str) -> list:
    """원천에서 봉을 받는다(캐시는 부른 쪽이 눌러서 한 겹만 담는다). 못 받으면 빈 목록."""
    is_annual = interval == "1y"
    # yfinance는 1y interval을 지원하지 않으므로 1mo로 가져와서 연봉으로 리샘플링
    yf_interval_mapped = "1mo" if is_annual else interval
    yf_iv = yf_interval_mapped if (yf_interval_mapped in _야후간격 or yf_interval_mapped in _N일봉) else "1d"

    def _resample(bars: list) -> list:
        if is_annual:
            return _resample_to_annual(bars)
        return bars

    if market == "KR":
        code6 = symbol.replace(".KS","").replace(".KQ","")

        # KIS API — 일봉만 지원
        if settings.KIS_APP_KEY and interval == "1d":
            result = await kis_service.get_ohlcv(code6, period)
            if result:
                return result

        # yfinance 폴백 (분봉/N일봉 포함)
        try:
            result = await _run(yf_service.get_ohlcv, symbol, period, yf_iv, "KR")
            if result:
                return _resample(result)
        except Exception:
            pass
        return []

    # Finnhub — 분봉 지원 (N일봉은 yfinance가 자체 리샘플링하므로 그쪽으로)
    if settings.FINNHUB_API_KEY and interval not in _N일봉:
        finnhub_res_map = {"1m":"1","5m":"5","15m":"15","30m":"30","60m":"60","1d":"D","1wk":"W","1mo":"M","1y":"M"}
        resolution = finnhub_res_map.get(interval, "D")
        try:
            result = await _run(finnhub_service.get_candles, symbol, period, resolution)
        except Exception:
            result = []
        if result:
            return _resample(result)

    # yfinance 폴백 (분봉/N일봉 포함)
    try:
        result = await _run(yf_service.get_ohlcv, symbol, period, yf_iv, "US")
        if result:
            return _resample(result)
    except Exception:
        pass
    return []


@router.get("/{market}/{symbol}/nxt")
@limiter.limit("60/minute")
async def get_stock_nxt(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """대체거래소(넥스트레이드/NXT) 시세 — KR 종목 중 NXT 거래 가능 종목만 시세 반환"""
    if market != "KR" or not settings.KIS_APP_KEY:
        return {"available": False}
    code6 = symbol.replace(".KS","").replace(".KQ","")
    result = await kis_service.get_nxt_price(code6)
    return result or {"available": False}


@router.get("/{market}/{symbol}/detail")
@limiter.limit("60/minute")
async def get_stock_detail(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    # 바깥(네이버·Finnhub·야후)에 물어야 할 때만 예산을 쓴다 — 다 썼으면 지난 시세라도, 그것도 없으면 429
    if _상세_바깥필요(market, symbol):
        지난 = cache.get_stale(f"price:{symbol}")
        지난 = 지난 if 지난 and 지난.get("price") and not 지난.get("_demo") else None
        if (답 := 예산_쓰기(request, "detail", 지난)) is not None:
            return _한글이름(market, symbol, 표로_채운_상세(market, symbol, 답))
    return _한글이름(market, symbol, 표로_채운_상세(market, symbol, await _상세(market, symbol)))


def _한글이름(market: str, symbol: str, d: dict) -> dict:
    """해외 종목 이름은 한글로(별칭 → 네이버), 받은 영문 이름은 name_en 으로 — 사용자: "해외종목들 회사이름 모두
    한국어로 나오도록 해줘". 상세의 이름은 Finnhub·야후가 준 영문이라 머리에 'Apple Inc' 가 나왔다. 관심종목·내 자산에
    담을 때도 이 이름을 쓴다. 받은 dict 는 캐시에 담긴 것일 수 있어 새로 만든다(with_ko_name)"""
    if market not in ("US", "ETF") or not isinstance(d, dict):
        return d
    from app.services.listings.ticker_service import with_ko_name
    return with_ko_name(d, market, symbol)          # 주소의 종목 코드로 찾는다(받은 상세의 코드는 BRK.B 꼴일 수 있다)


def _상세_바깥필요(market: str, symbol: str) -> bool:
    """이번 상세가 바깥에 나가는가 — 캐시(또는 남이 받는 중인 것)로 답할 수 있으면 아니다"""
    if market == "KR":
        fresh = cache.get(f"price:{symbol}")
        if fresh and fresh.get("price") and fresh.get("open") and not fresh.get("_demo"):
            return False
        return not 네이버_받는중인가(symbol.replace(".KS", "").replace(".KQ", ""))
    if settings.FINNHUB_API_KEY:
        return cache.get(f"fh:quote:{symbol}") is None      # 시세는 15초만 든다 — 나머지는 한 시간
    지난 = cache.get_stale(f"price:{symbol}")
    return not (지난 and 지난.get("price") and not 지난.get("_demo"))


#: 종목 상세 칸 → 스크리닝 표 칸. 상세의 원천(네이버·Finnhub·야후 캐시)이 비운 칸만 표의 값으로 채운다.
#: 시가총액은 따로 — 표의 주식 수 × 지금 시세로 낸다(표의 시가총액은 표를 지은 때의 시세다)
_상세_표칸 = {
    "per": "per", "pbr": "pbr", "eps": "eps", "forward_per": "forward_per",
    "forward_eps": "forward_eps", "psr": "ps_ratio", "peg": "peg_ratio", "ev_ebitda": "ev_ebitda",
    "roe": "roe", "roa": "roa", "op_margin": "operating_margin", "net_margin": "profit_margin",
    "debt_ratio": "debt_ratio", "current_ratio": "current_ratio", "dividend_yield": "dividend_yield",
    "week52_high": "high_52w", "week52_low": "low_52w", "beta": "beta",
}
#: 0 이 '모른다' 인 칸(PER 0 · 52주 고점 0 인 회사는 없다). 배당수익률·ROE 의 0 은 값이다
_상세_0은모름 = frozenset({"per", "pbr", "psr", "week52_high", "week52_low"})
#: 이름표는 표의 것을 쓴다 — 같은 회사가 스크리닝에선 '반도체', 상세에선 영문 'Semiconductors' 로 갈렸다
_상세_이름칸 = ("sector", "industry")


def 표로_채운_상세(market: str, symbol: str, d: dict) -> dict:
    """종목 상세의 빈 칸을 스크리닝 표의 그 종목 줄로 — 사용자: "메뉴마다 연동좀해줘 같은회사 같은지표 데이터여도
    어떤 메뉴에는 나오는데 어떤 메뉴에는 아예 안나와". 상세는 자기 원천만 봐서, 그게 막히면 스크리닝·관심종목에 다
    있는 시가총액·52주·배당수익률·업종이 상세에서만 비었다.
      · 숫자는 빈 칸만 채운다(상세의 원천이 준 값이 먼저다). 적자 회사의 0 이하인 배수는 채우지 않는다
      · 국내 종목의 베타·PEG 는 표의 것(국내_표의_지표)
      · 시가총액은 표와 3배 넘게 어긋나면 표의 주식 수 × 지금 시세 — 야후가 TSMC 를 대만 달러로 주는 따위(표가 달러로
        바로잡는다, foreign_cap)와 단위가 다른 원천을 걸러 메뉴끼리 같은 값이 되게
      · 업종·산업은 표의 이름(한글)
    표가 아직 없으면 그대로 — 한종목 이 뒤에서 짓게 맡긴다. 받은 dict 는 캐시에 담긴 것일 수 있어 새로 만든다"""
    if not isinstance(d, dict) or not d.get("price") or market not in ("KR", "US", "ETF"):
        return d
    # ETF 는 스크리닝의 ETF 표에서 — 국내 ETF 는 네이버 ETF 목록의 시가총액, 미국 ETF 는 야후 줄의 순자산. 예전엔 ETF
    # 시장 주소를 아예 안 봤고, 국내 ETF(KR 주소)는 주식 표에 없어 빈손이었다. 상세의 원천(네이버 종목·야후 시세)은
    # ETF 시가총액을 안 줘 0 이 그대로 나갔다(사용자: "ETF 시가총액 0으로 나와"). 해외 ETF 를 US 주소로 열어도
    # (예전에 담은 보유·관심종목) 주식 표에 없으니 ETF 표로 — 운영에서 ETF/SPY 는 나오고 US/SPY 만 비었다
    코드 = symbol.split(".")[0]
    try:
        from app.services.screening.service import 한종목
        줄 = 한종목(market, symbol) if market != "ETF" else None
        if not 줄:
            줄 = 한종목("ETF", 코드 if re.fullmatch(r"[0-9A-Z]{6}", 코드) and 코드[:1].isdigit() else symbol)
    except Exception:
        줄 = None
    if not 줄:
        if d.get("market_cap") == 0:
            # 모르는 것은 0 이 아니라 빈칸 — 화면이 '0' 대신 '—' 를 적는다(받은 dict 는 캐시의 것일 수 있어 새로)
            d = {**d, "market_cap": None}
        return d
    from app.services.fundamentals.fundamentals_service import 국내_표의_지표
    from app.services.screening.table import 배수_가림
    줄, out = 배수_가림(줄), dict(d)
    if market == "KR":
        out |= 국내_표의_지표(줄)
    for 상세칸, 표칸 in _상세_표칸.items():
        v = 줄.get(표칸)
        지금 = out.get(상세칸)
        if v is not None and (지금 is None or 지금 == "" or (상세칸 in _상세_0은모름 and not 지금)):
            out[상세칸] = v
    for 칸 in _상세_이름칸:
        if 줄.get(칸):
            out[칸] = 줄[칸]
    from app.services.market.foreign_cap import 닻_배
    표시총, 표가격, 가격 = 줄.get("market_cap"), 줄.get("price"), out.get("price")
    if 표시총 and 표가격 and 가격:
        표값 = 표시총 / 표가격 * 가격
        지금 = out.get("market_cap")
        if not 지금 or max(지금 / 표값, 표값 / 지금) > 닻_배:
            out["market_cap"] = round(표값)
    elif market == "US":
        # 표가 비운 해외 회사(그 나라 돈으로 온 것을 바꿀 환율·닻이 없었다) — 상세도 같은 값을 띄우지 않는다
        from app.services.screening.service import 해외시총_주식수
        if 해외시총_주식수().get(symbol) == 0.0:
            out["market_cap"] = None
    if out.get("market_cap") == 0:
        out["market_cap"] = None                 # 모르는 것은 0 이 아니라 빈칸
    return out


def _표의_지금배수(market: str, symbol: str) -> dict:
    """야후 지표를 아직 못 받은 종목 — 스크리닝 표에서 **지금 시세로 나눈** PBR·배당수익률을 먼저 가져온다. Finnhub 의 것은 지난
    분기·회계연도 말의 시세로 나눈 값이다. 표가 최근 1년 실적으로 낸 줄이면 PER·EPS·PSR 도 — Finnhub 은 회사 전체의 시가총액을
    상장사 몫의 순이익으로 나눠 인터랙티브브로커스가 118배였다(스크리닝 31배). 지난 회계연도로 낸 줄이면 Finnhub 이 더 새것이다"""
    try:
        from app.services.screening.service import 한종목
        from app.services.screening.table import 최근칸
        줄 = 한종목(market, symbol) or {}
    except Exception:
        return {}
    칸들 = {"pbr": "pbr", "dividend_yield": "dividend_yield",
          **({"per": "per", "eps": "eps", "psr": "ps_ratio"} if 줄.get(최근칸) else {})}
    return {k: 줄[표칸] for k, 표칸 in 칸들.items() if 줄.get(표칸) is not None}


async def _상세(market: str, symbol: str) -> dict:
    if market == "KR":
        code6 = symbol.replace(".KS","").replace(".KQ","")

        # 신선한 캐시에 open/high/low까지 있으면 Naver 재요청 생략
        price = None
        fresh = cache.get(f"price:{symbol}")

        if fresh and fresh.get("price") and fresh.get("open") and not fresh.get("_demo"):
            price = dict(fresh)                       # 담긴 것을 고쳐 쓰지 않게 한 벌 떠서
        else:
            # 가격만 기다린다.
            #
            # 예전에는 여기서 fundamentals 를 같이 gather 했다. 병렬이니
            # 공짜처럼 보이지만 아니다 — gather 는 둘 다 끝나야 넘어가므로,
            # 네이버가 1초에 와도 지표가 8초를 끌면 응답은 8초 뒤에 나간다.
            # 종목을 처음 여는 사람이 그 8초를 통째로 문다.
            #
            # 지표는 아래에서 캐시에 있으면 그 자리에서 채우고, 없으면
            # 백그라운드로 받는다. 화면 쪽도 detail 에 지표가 비면
            # fundamentals 를 따로 부르므로(StockDetail.tsx) 곧 채워진다.
            #
            # 같은 종목을 동시에 두 번 안 받고(탭 여럿·사람 여럿), 받은 것은 15초 들고 있는다 — 화면은 장중 15초마다
            # 상세를 다시 묻는다. 예전엔 요청마다 네이버 두 건을 새 클라이언트로 받고 어디에도 안 담았다(점검)
            naver_res = await 네이버_상세(code6)
            price = dict(naver_res) if naver_res and naver_res.get("price") else None
            if price:
                cache.set(f"price:{symbol}", dict(price), 15)

        # Naver 실패 시 캐시 → yfinance 폴백
        if not price or not price.get("price"):
            price = await get_kr_price(symbol)

        if not price or not price.get("price"):
            return {"symbol": symbol, "price": None, "currency": "KRW"}

        # 종목명이 없거나 코드와 같으면 보완
        if not price.get("name") or price.get("name") == symbol:
            price["name"] = price.get("name") or code6

        # 시가/고가/저가/전일종가 없으면 캐시 우선 → 없으면 yfinance 호출
        if not price.get("open") or not price.get("prev_close"):
            ohlcv_cached = cache.get_stale(f"ohlcv:KR:{symbol}:5d:1d") or cache.get_stale(f"ohlcv:KR:{symbol}:1y:1d")
            if ohlcv_cached and len(ohlcv_cached) >= 2:
                latest = ohlcv_cached[-1]
                prev   = ohlcv_cached[-2]
                if not price.get("open"):       price["open"]       = latest.get("open")
                if not price.get("high"):       price["high"]       = latest.get("high")
                if not price.get("low"):        price["low"]        = latest.get("low")
                if not price.get("prev_close"): price["prev_close"] = prev.get("close")
            else:
                # 캐시에 없으면 yfinance 호출
                try:
                    ohlcv = await asyncio.wait_for(
                        asyncio.get_running_loop().run_in_executor(None, yf_service.get_ohlcv, symbol, "5d", "1d", "KR"),
                        timeout=10
                    )
                    if ohlcv and len(ohlcv) >= 2:
                        latest = ohlcv[-1]
                        prev   = ohlcv[-2]
                        if not price.get("open"):       price["open"]       = latest.get("open")
                        if not price.get("high"):       price["high"]       = latest.get("high")
                        if not price.get("low"):        price["low"]        = latest.get("low")
                        if not price.get("prev_close"): price["prev_close"] = prev.get("close")
                except Exception:
                    pass

        # fundamentals 캐시에서 재무지표 보완 (forward_per, peg, ev_ebitda 등)
        # 네이버 시세 응답에는 재무지표가 없어서 fundamentals 로 채운다.
        #
        # per·eps·pbr·bps 가 이 목록에 없었다. forward_eps(선행 EPS)는 있는데
        # 정작 eps(현재 EPS)가 빠져 있어서, 국내 종목은 detail 응답의 eps 가
        # 끝까지 비어 있었다. 재무제표 탭은 detail 이 비면 fundamentals 를
        # 다시 보므로 값이 나왔고, 기본정보는 detail 만 보고 있어서 안 나왔다.
        # 같은 화면에서 한쪽만 비는 그 증상의 뿌리가 여기다.
        _KR_FUND_KEYS = (
            "per", "eps", "pbr", "bps",
            "forward_per", "peg", "ev_ebitda", "ev_revenue", "enterprise_value",
            "psr", "forward_eps", "roe", "roa", "gross_margin", "op_margin",
            "net_margin", "debt_ratio", "current_ratio", "quick_ratio",
            "beta", "payout_ratio", "sector", "industry", "description",
        )
        fund_ck = 지표열쇠(symbol, "KR")
        fund_data = cache.get(fund_ck) or cache.get_stale(fund_ck)
        if fund_data:
            for key in _KR_FUND_KEYS:
                if not price.get(key) and fund_data.get(key) is not None:
                    price[key] = fund_data[key]
        else:
            # 캐시가 없으면 백그라운드로 채우고 이번 응답은 그대로 보낸다.
            #
            # 예전에는 여기서 최대 4초를 동기 대기했다. 첫 조회에서도 지표가
            # 바로 보이게 하려던 것인데, 그 4초는 종목상세를 처음 여는 사람이
            # 전부 문다 — 화면이 통째로 4초 늦게 뜬다.
            #
            # 지금은 화면 쪽이 detail 에 지표가 비면 fundamentals 를 따로
            # 부른다(StockDetail.tsx 의 기본지표가_비었나). 그 요청은 detail 과
            # 나란히 나가므로, 기다리지 않아도 지표는 곧 채워진다. 여기서
            # 붙잡고 있을 이유가 없어졌다.
            _yf_sym_bg = symbol if symbol.endswith((".KS",".KQ")) else f"{symbol}.KS"

            async def _bg_fund_kr():
                """정식 경로로 채운다.

                예전에는 여기서 yf_service.get_fundamentals(야후 단독)를 부르고
                그 결과를 `fund:{symbol}` 에 그대로 박았다. 그런데 그 키는
                /fundamentals 엔드포인트가 제일 먼저 읽고 그대로 돌려주는
                키다(fundamentals_service.get_fundamentals). 그래서 detail 이
                한 번 다녀가면, 네이버로 per·eps·pbr·bps 를 보완하는 경로
                (_fetch_fund)가 영영 안 돌았다.

                국내 종목은 야후에 trailingEps 가 없는 경우가 많다. 그러면
                오염된 캐시 탓에 /fundamentals 도 EPS 를 못 주고, 기본정보
                EPS 가 끝까지 빈다 — 이번 문의의 뿌리 중 하나다."""
                try:
                    from app.services.fundamentals.fundamentals_service import get_fundamentals as _정식
                    await asyncio.wait_for(_정식(symbol, "KR"), timeout=20)
                except Exception:
                    pass

            asyncio.create_task(_bg_fund_kr())

        return price
    else:
        from app.services.market.price_fetcher import fetch_yf_quote_extended

        # 프리마켓/애프터마켓 시세 — 단건 전용 조회(배치 조회와 분리, 짧게 캐시)
        #
        # **기다리지 않는다.** 예전에는 가격·지표를 다 모은 뒤 이걸 차례로
        # 한 번 더 받아서, 미국 종목 상세가 그 왕복만큼 늘 늦게 떴다. 게다가
        # 장중·휴장에는 화면이 이 칸을 쓰지도 않는다(장전·장후에만 보인다).
        #   · 받아 둔 것이 있으면 붙인다.
        #   · 없으면 장전·장후일 때만 뒤에서 받는다 — 화면은 15초마다 상세를
        #     다시 묻으므로 다음 번에 붙는다.
        #   · 못 받았으면 10분 동안 다시 안 묻는다. 예전에는 실패도 30초만
        #     기억해서, 안 되는 조회를 30초마다 되풀이했다.
        async def _with_ext_hours(result: dict) -> dict:
            if not result:
                return result
            ext_ck = f"ext:{symbol}"
            ext = cache.get(ext_ck)
            if ext is None:
                ext = {}
                from app.services.market import market_hours
                if market_hours.us_session() in ("pre", "after") and ext_ck not in _장외받는중:
                    _장외받는중.add(ext_ck)

                    async def _bg_ext():
                        try:
                            받음 = await fetch_yf_quote_extended(symbol)
                            cache.set(ext_ck, 받음 or {}, 30 if 받음 else 600)
                        except Exception:
                            cache.set(ext_ck, {}, 600)
                        finally:
                            _장외받는중.discard(ext_ck)

                    asyncio.create_task(_bg_ext())
            return {**result, **{k: v for k, v in ext.items() if v is not None}}

        # US: Finnhub 우선 → 캐시 → yfinance 폴백
        # Finnhub으로 가격+재무 통합 조회
        if settings.FINNHUB_API_KEY:
            try:
                detail = await _run(finnhub_service.get_stock_detail, symbol)
                if detail and detail.get("price"):
                    # Finnhub은 volume을 제공하지 않으므로 YF 캐시에서 보완
                    prev = cache.get_stale(f"price:{symbol}") or {}
                    for field in ("volume", "market_cap", "name"):
                        if not detail.get(field) and prev.get(field):
                            detail[field] = prev[field]
                    # 여전히 volume이 없으면 별도 캐시(YF 기반)로 보완, 없으면 백그라운드 갱신
                    if not detail.get("volume"):
                        vol_ck = f"vol:{symbol}"
                        vol_cached = cache.get(vol_ck) or cache.get_stale(vol_ck)
                        if vol_cached:
                            if vol_cached.get("volume"):
                                detail["volume"] = vol_cached["volume"]
                            if not detail.get("market_cap") and vol_cached.get("market_cap"):
                                detail["market_cap"] = vol_cached["market_cap"]
                        else:
                            _sym_vol = symbol
                            async def _bg_vol_us():
                                try:
                                    p = await asyncio.wait_for(
                                        asyncio.get_running_loop().run_in_executor(
                                            None, yf_service.get_stock_price, _sym_vol, "US"
                                        ), timeout=10
                                    )
                                    if p and p.get("volume"):
                                        cache.set(vol_ck, {"volume": p.get("volume"), "market_cap": p.get("market_cap")}, 1800)
                                except Exception:
                                    pass
                            asyncio.create_task(_bg_vol_us())
                    # 거래대금 계산
                    if detail.get("price") and detail.get("volume"):
                        detail["amount"] = detail["price"] * detail["volume"]
                    # 지표는 야후 것(스크리닝·재무제표 탭과 같은 값)이 먼저, 없는 칸만 Finnhub 의 것을 남긴다. 예전엔 거꾸로
                    # 였는데 Finnhub 은 배수를 지난 회계연도 말의 것으로 줘, 운영에서 엔비디아 PBR 이 28.8배(야후 12.7배)·
                    # 코카콜라 배당이 3.14%(2.28%)로 나왔다. 둘 다 하루에 한 번 바뀌는 값이라 '실시간' 을 묵은 것으로
                    # 덮는 것이 아니다 — 시세에서 바로 나오는 것과 글(_빈칸만)은 Finnhub 이 먼저다
                    #
                    # per·eps·pbr·bps 는 예전에 이 목록에 없었다. Finnhub 이 그 종목의 metrics 를 못 주면 채울 길이
                    # 없어 기본정보의 EPS 가 끝까지 비었다(국내의 _KR_FUND_KEYS 와 같은 빠짐)
                    _VALUATION_FIELDS = (
                        "per", "eps", "pbr", "bps",
                        "forward_per", "peg", "ev_ebitda", "ev_revenue",
                        "enterprise_value", "psr", "forward_eps",
                        "gross_margin", "op_margin", "net_margin",
                        "roe", "roa", "debt_ratio", "current_ratio", "quick_ratio",
                        "dividend_yield", "payout_ratio", "beta", "description", "sector", "industry",
                        # 해외 회사는 Finnhub 이 제 나라 주식의 것을 줘 비워 둔 칸(finnhub_service._미국시세_것만)
                        "market_cap", "week52_high", "week52_low",
                    )
                    _빈칸만 = ("market_cap", "week52_high", "week52_low", "description", "sector", "industry")
                    fund_ck = 지표열쇠(symbol, market)
                    fund_cached = cache.get(fund_ck)
                    지표 = fund_cached or cache.get_stale(fund_ck) or _표의_지금배수(market, symbol)
                    for f in _VALUATION_FIELDS:
                        if 지표.get(f) is not None and (f not in _빈칸만 or not detail.get(f)):
                            detail[f] = 지표[f]
                    if (detail.get("eps") or 0) < 0:
                        detail["per"] = None          # 적자면 PER 은 없다 — 두 원천이 갈려 EPS −0.44 에 PER 590 이 서지 않게
                    if not fund_cached:
                        # 캐시가 없으면(묵은 것뿐이어도) 백그라운드로 채우고 이번 응답은 그대로
                        # 보낸다. 예전에는 여기서 최대 4초를 동기 대기했는데,
                        # 그 4초는 종목상세를 처음 여는 사람이 전부 문다.
                        # 화면 쪽이 detail 에 지표가 비면 fundamentals 를 따로
                        # 부르므로(StockDetail.tsx), 붙잡고 있을 이유가 없다.
                        _sym_fund = symbol

                        async def _bg_fund_us():
                                # 국내와 같은 이유로 정식 경로를 쓴다 — 야후 단독 결과로
                                # 공유 캐시(fund:*)를 덮으면 /fundamentals 가 그걸 그대로
                                # 돌려주게 되고, 보완 경로가 영영 안 돈다
                                try:
                                    from app.services.fundamentals.fundamentals_service import (
                                        get_fundamentals as _정식,
                                    )
                                    await asyncio.wait_for(_정식(_sym_fund, market), timeout=20)
                                except Exception:
                                    pass

                        asyncio.create_task(_bg_fund_us())
                    cache.set(f"price:{symbol}", detail, 15)
                    return await _with_ext_hours(detail)
            except Exception:
                pass

        fund_ck = 지표열쇠(symbol, market)
        fund_cached = cache.get(fund_ck) or cache.get_stale(fund_ck)

        cached = cache.get_stale(f"price:{symbol}")
        if cached and cached.get("price") and not cached.get("_demo"):
            if fund_cached:
                return await _with_ext_hours({**cached, **fund_cached})
            # 가격은 이미 있다. 지표 때문에 4초를 더 기다릴 이유가 없다 —
            # 그 4초는 화면이 통째로 늦게 뜨는 시간이다. 백그라운드로 채운다.
            _sym_f2 = symbol

            async def _bg_fund_us2():
                # 국내와 같은 이유로 정식 경로를 쓴다 — 야후 단독 결과로
                # 공유 캐시(fund:*)를 덮으면 /fundamentals 가 그걸 그대로
                # 돌려주게 되고, 보완 경로가 영영 안 돈다
                try:
                    from app.services.fundamentals.fundamentals_service import get_fundamentals as _정식
                    await asyncio.wait_for(_정식(_sym_f2, market), timeout=20)
                except Exception:
                    pass

            asyncio.create_task(_bg_fund_us2())
            return await _with_ext_hours(cached)

        # 캐시 없으면 price + fundamentals 병렬 fetch (짧은 타임아웃)
        try:
            price_task = asyncio.wait_for(
                asyncio.get_running_loop().run_in_executor(None, yf_service.get_stock_price, symbol, "US"),
                timeout=10
            )
            fund_task = asyncio.wait_for(
                asyncio.get_running_loop().run_in_executor(None, yf_service.get_fundamentals, symbol, "US"),
                timeout=4
            )
            price_result, fund_result = await asyncio.gather(price_task, fund_task, return_exceptions=True)
            p = price_result if isinstance(price_result, dict) else {}
            if p.get("price"):
                cache.set(f"price:{symbol}", p, 30)
            if isinstance(fund_result, dict) and fund_result:
                cache.set(fund_ck, fund_result, 86400)
                p = {**p, **fund_result} if p else p
            return await _with_ext_hours(p) if p else {"symbol": symbol, "price": None, "currency": "USD"}
        except Exception:
            return {"symbol": symbol, "price": None, "currency": "USD"}


@router.get("/{market}/{symbol}/fundamentals")
@limiter.limit("60/minute")
async def get_fundamentals(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """벨류에이션 지표 (PER, PBR, ROE 등) — DB 캐시 우선.

    전용 제한이 없었다(앱 전체 기본만). 캐시가 빈 종목 한 번에 네이버 + 야후로 나간다. 상장 목록에 없는 종목은
    바깥에 안 묻고 {} (fundamentals_service._바깥에_물어도_되나), 바깥 조회는 주소마다 예산 안에서."""
    from app.services.fundamentals.fundamentals_service import get_fundamentals as _svc
    답 = await _svc(symbol, market, 바깥허락=바깥_허락(request, "fundamentals"))
    return fetchcache.받는중_표시(지표열쇠(symbol, market), 답)


@router.get("/{market}/{symbol}/financials")
@limiter.limit("60/minute")
async def get_financials(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """재무제표 (손익·현금흐름·재무상태) — DB 캐시 우선.

    해외 미스 한 번에 FMP 4번(무료 하루 250회)이다(점검).
    상장 목록에 없는 종목은 빈 표, 바깥 조회는 주소마다 분당 10번(core/external_budget), 못 받은 것도 10분 기억한다."""
    from app.services.fundamentals.fundamentals_service import get_financials as _svc
    답 = await _svc(symbol, market, 바깥허락=바깥_허락(request, "financials"))
    return fetchcache.받는중_표시(재무열쇠(symbol, market), 답)
