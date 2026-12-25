"""한 종목씩 받는 것 — 시세·일봉·기본 지표·지수."""
from __future__ import annotations

from typing import Optional

from app.core.cache import cache
from app.core.lazy_modules import pd, yf
from app.core.single_flight import 한번만_스레드
from app.core.utils import safe_float as _safe

from .history import PERIOD_MAP, _긴_일봉에서, _봉목록, _일자들, 날짜로받는기간
from .ratios import _배당수익률, 바로잡은_비율
from .session import _야후일봉
from .symbols import _INDUSTRY_KO, _SECTOR_KO, INDEX_NAMES, INDEX_SYMBOLS, _resolve_kr_symbol

PRICE_TTL  = 120     # 현재가 캐시 120초 (30→120: 외부 API 호출 빈도 75% 감소)
INDEX_TTL  = 60      # 지수 캐시 60초
OHLCV_TTL  = 21600   # OHLCV 캐시 6시간 (일봉 이상은 당일 변경 없음)
분봉_TTL   = 60      # 분봉은 장중에 1분마다 새 봉이 선다
FUND_TTL   = 86400   # 재무지표 캐시 24시간


def _clean(d: dict) -> dict:
    return {k: _safe(v) if isinstance(v, float) else v for k, v in d.items()}


#: 야후 요약이 정말 왔으면 이 가운데 하나는 있다. PEG 는 뺀다 — 요약이 막혀도 다른 길로 그것만 온다
_지표_알맹이 = ("market_cap", "per", "forward_per", "pbr", "psr", "eps", "forward_eps", "bps", "roe", "net_margin", "beta",
            "dividend_yield", "week52_high", "shares_outstanding")


def 지표가_왔나(지표: "dict | None") -> bool:
    """투자지표에 값이 하나라도 있나. 야후가 막히면 yfinance 는 오류 대신 빈 요약을 준다 — 그것으로 지으면 칸만 있고 값은 모두
    None 인 기록이 된다. '받았다' 로 치면 하루(DB 는 서른 날) 동안 그 종목의 지표가 비거나 다른 원천의 어림값으로 나온다
    (운영에서 샌디스크·SK하이닉스 ADR 이 그랬다)"""
    return any((지표 or {}).get(k) is not None for k in _지표_알맹이)


class 야후시세:
    """시세·일봉·기본 지표·지수 — 야후에 한 종목씩 묻는다"""

    def get_stock_price(self, symbol: str, market: str = "US") -> dict:
        if market == "KR":
            symbol = _resolve_kr_symbol(symbol, "KS")

        ck = f"price:{symbol}"
        cached = cache.get(ck)
        if cached:
            return cached

        ticker = yf.Ticker(symbol)
        currency = "KRW" if market == "KR" else "USD"

        # 1차: fast_info (가장 빠르고 IP 차단에 강함)
        curr = prev = high = low = open_ = volume = market_cap = None
        name = symbol
        try:
            fi = ticker.fast_info
            curr     = _safe(getattr(fi, "last_price",       None))
            prev     = _safe(getattr(fi, "previous_close",   None))
            high     = _safe(getattr(fi, "day_high",         None))
            low      = _safe(getattr(fi, "day_low",          None))
            open_    = _safe(getattr(fi, "open",             None))
            # 일일 거래량 우선, 없으면 3개월 평균으로 폴백
            volume   = int(
                getattr(fi, "last_volume", None) or
                getattr(fi, "three_month_average_volume", 0) or 0
            )
            market_cap = int(getattr(fi, "market_cap",       0) or 0)
            w52h     = _safe(getattr(fi, "year_high",        None))
            w52l     = _safe(getattr(fi, "year_low",         None))
            currency = getattr(fi, "currency", currency) or currency
        except Exception:
            w52h = w52l = None

        # 2차: history (fast_info 실패 또는 curr=None 시)
        if not curr:
            try:
                hist = ticker.history(period="5d")
                closes = hist["Close"].dropna() if len(hist) > 0 else pd.Series(dtype=float)
                if len(closes) >= 2:
                    prev = float(closes.iloc[-2])
                    curr = float(closes.iloc[-1])
                elif len(closes) == 1:
                    curr = float(closes.iloc[-1])
                if len(hist) > 0:
                    last = hist.iloc[-1]
                    open_  = open_  or _safe(last.get("Open"))
                    high   = high   or _safe(last.get("High"))
                    low    = low    or _safe(last.get("Low"))
                    volume = volume or int(last.get("Volume", 0) or 0)
            except Exception:
                pass

        # 3차: info — price 없을 때만 (속도 최적화: fast_info/history로 price 확보 시 스킵)
        info: dict = {}
        if not curr:
            try:
                info = ticker.info or {}
                curr     = _safe(info.get("regularMarketPrice") or info.get("currentPrice"))
                prev     = prev     or _safe(info.get("regularMarketPreviousClose") or info.get("previousClose"))
                high     = high     or _safe(info.get("regularMarketDayHigh"))
                low      = low      or _safe(info.get("regularMarketDayLow"))
                open_    = open_    or _safe(info.get("regularMarketOpen"))
                daily_vol = int(info.get("regularMarketVolume") or info.get("volume") or 0)
                volume   = daily_vol if daily_vol > 0 else volume
                market_cap = market_cap or int(info.get("marketCap") or 0)
                w52h     = w52h     or _safe(info.get("fiftyTwoWeekHigh"))
                w52l     = w52l     or _safe(info.get("fiftyTwoWeekLow"))
                currency = info.get("currency", currency) or currency
            except Exception:
                pass
        # name: .info 결과 또는 stale 캐시에서 보완
        name = info.get("longName") or info.get("shortName") or (cache.get_stale(ck) or {}).get("name") or symbol

        if not curr:
            stale = cache.get_stale(ck)
            return stale if stale else {"symbol": symbol, "price": None, "change": 0, "change_rate": 0, "currency": currency}

        curr = round(curr, 2)
        change      = round(curr - prev, 2) if prev else 0
        change_rate = round(change / prev * 100, 2) if prev else 0

        result = _clean({
            "symbol":      symbol,
            "name":        name,
            "price":       curr,
            "prev_close":  round(prev, 2) if prev else None,
            "change":      change,
            "change_rate": change_rate,
            "open":        round(open_, 2) if open_ else None,
            "high":        round(high,  2) if high  else None,
            "low":         round(low,   2) if low   else None,
            "volume":      volume,
            "amount":      int(curr * volume) if curr and volume else 0,
            "market_cap":  market_cap,
            "currency":    currency,
            "week52_high": round(w52h, 2) if w52h else None,
            "week52_low":  round(w52l, 2) if w52l else None,
            "dividend_yield": _배당수익률(info, curr),
            "per":         _safe(info.get("trailingPE")),
            "pbr":         _safe(info.get("priceToBook")),
            "eps":         _safe(info.get("trailingEps")),
            "beta":        _safe(info.get("beta")),
        })
        cache.set(ck, result, PRICE_TTL)
        return result

    def _resample_nday(self, hist, n: int, is_kr: bool = False) -> list:
        """1일봉 DataFrame을 N일봉으로 리샘플링"""
        rule = f"{n}B"  # N 영업일 단위 (Business Day)
        rs = hist.resample(rule).agg({
            "Open":   "first",
            "High":   "max",
            "Low":    "min",
            "Close":  "last",
            "Volume": "sum",
        }).dropna(subset=["Close"])
        def _rp(v): return int(round(float(v))) if is_kr else round(float(v), 2)
        return _봉목록(rs, _rp, _일자들(rs.index))

    def get_ohlcv(self, symbol: str, period: str = "1y", interval: str = "1d", market: str = "US") -> list:
        if market == "KR":
            symbol = _resolve_kr_symbol(symbol, "KS")
        ck = f"ohlcv:{symbol}:{period}:{interval}"
        cached = cache.get(ck)
        if cached:
            return cached
        # 같은 종목의 더 긴 일봉이 담겨 있으면 잘라 쓴다 — 차트(전체)·가치 위치(5년)·퀀트(2년)가 같은 종목의 일봉을
        # 기간만 다르게 따로 받았다(점검). 일봉은 기간이 달라도 같은 날은 같은 값이다
        if interval == "1d" and (잘린것 := _긴_일봉에서(symbol, period)) is not None:
            return 잘린것
        # 같은 것을 동시에 두 번 받지 않는다 — 탭 여럿·사람 여럿이 같은 차트를 한꺼번에 연다. 뒷사람은 앞사람이
        # 받은 것을 쓴다(core/single_flight)
        return 한번만_스레드(ck, lambda: self._ohlcv_받기(symbol, period, interval, market, ck))

    def _ohlcv_받기(self, symbol: str, period: str, interval: str, market: str, ck: str) -> list:
        if cached := cache.get(ck):             # 기다리는 사이 앞사람이 담았다
            return cached

        # N일봉 (3d/10d/30d/60d) — 1d 데이터 fetch 후 리샘플링
        NDAY_MAP = {"3d": 3, "10d": 10, "30d": 30, "60d": 60}
        is_kr = market == "KR"
        if interval in NDAY_MAP:
            n = NDAY_MAP[interval]
            hist = _야후일봉(symbol, period="max", interval="1d", auto_adjust=False)
            if hist is None:
                return []
            hist = hist.dropna(subset=["Close"])
            if hist.empty:
                return []
            if hist.index.tz is not None:
                hist.index = hist.index.tz_convert("Asia/Seoul").tz_localize(None) if is_kr else hist.index.tz_localize(None)
            result = self._resample_nday(hist, n, is_kr=is_kr)
            cache.set(ck, result, OHLCV_TTL)
            return result

        is_intraday = interval in ("1m","2m","5m","15m","30m","60m","90m","1h")
        yf_period = PERIOD_MAP.get(period, "5d" if is_intraday else "1y")
        # 실제 종가(auto_adjust=False) 사용 — 배당 조정 종가와의 불일치 방지
        # (yfinance 기본값 auto_adjust=True는 배당을 반영해 과거 종가를 깎아내려
        #  실제 거래된 가격과 달라짐 — 오래된 데이터일수록 오차가 커짐)
        if period in 날짜로받는기간 and not is_intraday:
            #: 야후의 기간 이름은 10y 다음이 max(상장 이후 전부)뿐이다. 10년 백테스트는 앞의 400일 워밍업 때문에
            #  10y 를 넘어 max 를 받았다 — 미국 대형주는 수십 년치(코카콜라 1962년부터)라 쓸 몫의 몇 배였다.
            #  시작 날짜로 그만큼만 받는다(max 도 시작 날짜도 야후에 시간대를 한 번 묻는 것은 같다)
            시작 = (pd.Timestamp.today().normalize() - pd.Timedelta(days=날짜로받는기간[period])).strftime("%Y-%m-%d")
            hist = _야후일봉(symbol, start=시작, interval=interval, auto_adjust=False)
        else:
            hist = _야후일봉(symbol, period=yf_period, interval=interval, auto_adjust=False)
        # 없는 종목은 빈 목록 — 예전에는 빈 표의 시간대(tz)를 읽다 터져, 부른 쪽이 이를 '받다가 실패' 로 읽었다
        # (주가예측이 없는 종목에 '잠시 뒤 다시 해 주세요' 503 을 냈다). 받다가 실패는 지금도 예외다
        if hist is None:
            return []
        hist = hist.dropna(subset=["Close"])
        if hist.empty:
            return []
        # 타임존 제거
        if hist.index.tz is not None:
            hist.index = hist.index.tz_convert("Asia/Seoul").tz_localize(None) if is_kr else hist.index.tz_localize(None)
        def _rp(v): return int(round(float(v))) if is_kr else round(float(v), 2)
        # 분봉은 datetime, 일봉 이상은 date만
        날짜들 = [str(t)[:19] for t in hist.index] if is_intraday else _일자들(hist.index)
        result = _봉목록(hist, _rp, 날짜들)
        # 분봉은 1분만 — 예전엔 일봉과 같이 6시간을 들고 있어, 장중 분봉 차트가 몇 시간 전에서 멈춰 있었다(점검).
        # 라우트(/ohlcv)가 응답을 따로 짧게 담아 두므로 여기서 길게 들 이유도 없다
        cache.set(ck, result, 분봉_TTL if is_intraday else OHLCV_TTL)
        return result

    def get_fundamentals(self, symbol: str, market: str = "US") -> dict:
        if market == "KR":
            symbol = _resolve_kr_symbol(symbol, "KS")
        # 자기 전용 키를 쓴다.
        #
        # 예전에는 `fund:{symbol}` 에 썼는데, 그건 fundamentals_service 가
        # "네이버로 보완까지 끝낸 값" 을 담는 공유 키다. 여기서 야후 단독
        # 결과를 그 키에 박으면, /fundamentals 가 그걸 먼저 읽고 그대로
        # 돌려준다(fundamentals_service 의 `if fresh := cache.get(ck)`).
        # 네이버 보완 경로(_fetch_fund)는 영영 안 돈다.
        #
        # 국내 종목은 야후에 trailingEps 가 없는 경우가 많아, 그 상태로
        # 기본정보 EPS 가 끝까지 빈다. 게다가 stale 도 '있음' 으로 치므로
        # 한 번 오염되면 스스로 유지된다.
        #
        # 얄궂게도 _fetch_fund 자신이 이 함수를 부른다 — 즉 정식 경로조차
        # 자기가 곧 병합해 덮을 키를 먼저 야후 단독값으로 쓰고 있었다.
        ck = f"fund_yf:{symbol}"
        cached = cache.get(ck)
        if cached:
            return cached
        try:
            info = yf.Ticker(symbol).info
        except Exception:
            stale = cache.get_stale(ck)
            return stale if stale else {}
        # 국내 종목의 PER·PBR·EPS·BPS 는 여기서 채우지 않는다 — fundamentals_service._fetch_fund 가 네이버 값으로 덮는다.
        #
        # 예전엔 야후에 PER 이 없으면 KRX 에 오늘부터 열흘을 거슬러 하루씩 물었다. 그런데 KRX 는 이제 로그인을
        # 요구해 언제나 403 이다(실측 12/23: 날마다 0.3~0.8초, 한 번도 값을 못 받음). 코스닥 종목을 처음 열 때
        # 가치위치·퀀트점수·투자의견이 이 헛걸음 열 번을 기다렸다(서버의 느린 CPU 로 13~16초).
        def _pct(key, max_abs=None):
            v = info.get(key)
            if not v:
                return None
            val = round(float(v) * 100, 2)
            # 비현실적인 값 제거
            if max_abs and abs(val) > max_abs:
                return None
            return val

        시세 = _safe(info.get("currentPrice") or info.get("regularMarketPrice"))

        # yfinance가 EV/PEG 계열을 직접 제공하지 않는 경우(국내 종목 등)
        # 시가총액·부채·현금·EBITDA·매출·EPS성장률로 자체 계산해 보완
        per_val = _safe(info.get("trailingPE"))
        ev = _safe(info.get("enterpriseValue"))
        if ev is None:
            mc = _safe(info.get("marketCap"))
            debt = _safe(info.get("totalDebt"))
            cash = _safe(info.get("totalCash"))
            if mc is not None and (debt is not None or cash is not None):
                ev = mc + (debt or 0) - (cash or 0)

        ev_ebitda = _safe(info.get("enterpriseToEbitda"))
        if ev_ebitda is None:
            ebitda = _safe(info.get("ebitda"))
            if ev and ebitda:
                ev_ebitda = round(ev / ebitda, 2)

        ev_revenue = _safe(info.get("enterpriseToRevenue"))
        if ev_revenue is None:
            total_revenue = _safe(info.get("totalRevenue"))
            if ev and total_revenue:
                ev_revenue = round(ev / total_revenue, 2)

        # 야후 제공값(5년 기준 EPS 성장률 기반)만 사용 — 1년 성장률(earningsGrowth) 기반
        # 자체 추정은 기준 연수가 달라 일관성이 깨지므로 제거. 야후 값이 없으면
        # quant_score.collect_quant_metrics가 재무제표 다년치 EPS로 5년 기준으로 보완한다.
        peg = _safe(info.get("trailingPegRatio")) or _safe(info.get("pegRatio"))

        result = _clean({
            "per":          per_val,
            "forward_per":  _safe(info.get("forwardPE")),
            "peg":          peg,
            "pbr":          _safe(info.get("priceToBook")),
            "psr":          _safe(info.get("priceToSalesTrailing12Months")),
            "pcr":          _safe(info.get("priceToFreeCashflows")) or _safe(info.get("priceToOperatingCashflows")),
            "ev_ebitda":    ev_ebitda,
            "ev_revenue":   ev_revenue,
            "roe":          _pct("returnOnEquity", max_abs=200),  # 200% 초과는 이상치
            "roa":          _pct("returnOnAssets", max_abs=100),
            "gross_margin": _pct("grossMargins", max_abs=100),
            "op_margin":    _pct("operatingMargins", max_abs=100),
            "net_margin":   _pct("profitMargins", max_abs=100),
            "eps":          _safe(info.get("trailingEps")),
            "forward_eps":  _safe(info.get("forwardEps")),
            "bps":          _safe(info.get("bookValue")),
            "dividend_yield": _배당수익률(info, 시세),
            "payout_ratio": _pct("payoutRatio", max_abs=500),
            # 부채비율은 안 담는다 — 야후의 debtToEquity 는 '빌린 돈 ÷ 자본' 이라 뜻이 다르다. 스크리닝 표의 것(부채총계 ÷ 자본총계)을 쓴다
            "current_ratio":_safe(info.get("currentRatio")),
            "quick_ratio":  _safe(info.get("quickRatio")),
            "beta":         round(float(info.get("beta")), 2) if info.get("beta") else None,
            "week52_high":  _safe(info.get("fiftyTwoWeekHigh")),
            "week52_low":   _safe(info.get("fiftyTwoWeekLow")),
            "ma50":         _safe(info.get("fiftyDayAverage")),
            "ma200":        _safe(info.get("twoHundredDayAverage")),
            "market_cap":        info.get("marketCap"),
            "enterprise_value":  ev,
            "shares_outstanding":info.get("sharesOutstanding"),
            "float_shares":      info.get("floatShares"),
            "sector":      _SECTOR_KO.get(info.get("sector",""), info.get("sector")),
            "industry":    _INDUSTRY_KO.get(info.get("industry",""), info.get("industry")),
            "description": info.get("longBusinessSummary") or info.get("description") or "",
            # 컨센서스
            "target_price_mean": _safe(info.get("targetMeanPrice")),
            "target_price_high": _safe(info.get("targetHighPrice")),
            "target_price_low":  _safe(info.get("targetLowPrice")),
            "recommendation":    info.get("recommendationKey") or info.get("recommendation"),
            "analyst_count":     info.get("numberOfAnalystOpinions"),
            #: 장부 돈이 달러가 아니어서 비율을 바꿔 낸 회사의 장부 돈('TWD'). 이 칸이 없는 기록은 고치기 전에 담은 것이다
            "fin_fx": 장부돈 if (장부돈 := info.get("financialCurrency")) and 장부돈 != (info.get("currency") or 장부돈) else None,
            **바로잡은_비율(info, 시세, self._장부환율(info), self._자본찾기(symbol)),
        })
        if not 지표가_왔나(result):
            return cache.get_stale(ck) or {}            # 못 받은 것이다 — 담지 않는다
        cache.set(ck, result, FUND_TTL)
        return result

    def get_market_index(self, index_name: str) -> dict:
        ck = f"idx:{index_name}"
        cached = cache.get(ck)
        if cached:
            return cached
        symbol = INDEX_SYMBOLS.get(index_name, index_name)
        display_name = INDEX_NAMES.get(index_name, index_name)
        try:
            hist = yf.Ticker(symbol).history(period="5d")
            closes = hist["Close"].dropna()
        except Exception:
            stale = cache.get_stale(ck)
            return stale if stale else {"index": index_name, "name": display_name, "value": 0, "change": 0, "change_rate": 0}

        if len(closes) >= 2:
            prev = float(closes.iloc[-2])
            curr = float(closes.iloc[-1])
            change = curr - prev
            change_rate = (change / prev) * 100 if prev else 0
        elif len(closes) == 1:
            curr = float(closes.iloc[-1])
            change = change_rate = 0.0
        else:
            stale = cache.get_stale(ck)
            return stale if stale else {"index": index_name, "name": display_name, "value": 0, "change": 0, "change_rate": 0}

        result = _clean({
            "index": index_name,
            "name": display_name,
            "value": round(curr, 2),
            "change": round(change, 2),
            "change_rate": round(change_rate, 2),
        })
        cache.set(ck, result, INDEX_TTL)
        return result

    def get_index_ohlcv(self, index_name: str, period: str = "1y", interval: str = "1d") -> list:
        """지수 OHLCV 데이터 (연봉은 월봉 데이터를 리샘플링)"""
        yf_sym = INDEX_SYMBOLS.get(index_name, index_name)
        ck = f"idx_ohlcv:{index_name}:{period}:{interval}"
        if cached := cache.get(ck):
            return cached
        try:
            # 연봉은 yfinance 미지원 → 월봉으로 받아서 연간 리샘플링
            actual_interval = "1mo" if interval == "1y" else interval
            yf_period = "max" if interval == "1y" else PERIOD_MAP.get(period, "1y")
            hist = yf.Ticker(yf_sym).history(period=yf_period, interval=actual_interval)
            # 시가·고가·저가가 빈 봉이 섞이면 JSON 이 깨지고, 거래량이 빈 봉은 int(NaN) 으로 줄 전체를 잃었다(점검)
            hist = hist.dropna(subset=[c for c in ("Open", "High", "Low", "Close") if c in hist.columns])
            if "Volume" in hist.columns:
                hist["Volume"] = hist["Volume"].fillna(0)
            hist.index = hist.index.tz_localize(None)

            if interval == "1y":
                hist = hist.resample("YE").agg({
                    "Open": "first", "High": "max", "Low": "min",
                    "Close": "last", "Volume": "sum"
                }).dropna()

            result = _봉목록(hist, lambda v: round(float(v), 2), _일자들(hist.index))
            cache.set(ck, result, OHLCV_TTL)
            return result
        except Exception:
            return cache.get_stale(ck) or []

    def _장부환율(self, info: dict) -> Optional[float]:
        """장부 돈이 시세 돈과 다른 회사(TSMC·토요타…)만 '장부 돈 1 = 시세 돈 얼마'. 같으면 묻지 않는다"""
        장부, 시세 = info.get("financialCurrency"), info.get("currency")
        if not 장부 or not 시세 or 장부 == 시세:
            return None
        return self._환율(장부, 시세)

    def _자본찾기(self, 기호: str):
        """재무상태표의 자본을 달러로 물어 주는 함수(바로잡은_비율 의 자본찾기) — 부를 때만 묻는다. 못 받으면 None"""
        def 찾기() -> Optional[float]:
            from app.services.market import yahoo_financials as 야후재무
            try:
                금액, 돈 = 야후재무.지금자본(기호) or (None, None)
            except Exception:
                return None
            배 = 1.0 if 돈 == "USD" else self._환율(돈, "USD") if 돈 else None
            return 금액 * 배 if 금액 and 배 else None
        return 찾기

    def _환율(self, 원래: str, 바꿀: str) -> Optional[float]:
        """1 원래 = 바꿀 얼마. 하루 한 번만 묻는다 — 같은 돈을 쓰는 종목이 여럿이다"""
        ck = f"fx:{원래}{바꿀}"
        if (v := cache.get(ck)) is not None:
            return v
        try:
            종가 = yf.Ticker(f"{원래}{바꿀}=X").history(period="5d")["Close"].dropna()
            v = _safe(종가.iloc[-1]) if len(종가) else None
        except Exception:
            v = None
        if v is None or v <= 0:
            # 못 받았으면 지난 환율, 그것도 없으면 스크리닝이 들고 있는 환율(담지는 않는다 — 다음에 다시 묻는다)
            from app.services.screening.service import 달러환율
            return cache.get_stale(ck) or (달러환율(원래) if 바꿀 == "USD" else None)
        cache.set(ck, v, 86400)
        return v
