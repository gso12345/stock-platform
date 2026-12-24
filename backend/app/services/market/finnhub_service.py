"""
Finnhub API — 미국 주식 실시간 데이터
https://finnhub.io — 무료 60 req/min
"""
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.cache import cache
from app.core.config import settings
from app.core.http import 공용_동기
from app.core.utils import safe_float

BASE = "https://finnhub.io/api/v1"

#: 차트 기간 → 며칠. 차트 길(stocks/price)은 기간을 야후 이름(1mo·3mo·6mo·3y·5d·60d …)으로 바꿔 넘긴다 — 예전 표엔
#  그 이름들이 없어 모두 1년(365일)으로 받았다(1개월 차트에 1년치, 점검)
PERIOD_TO_DAYS = {
    "1m": 30, "3m": 90, "6m": 180, "1y": 365,
    "2y": 730, "5y": 1825, "10y": 3650, "max": 3650,
    "1d": 1, "5d": 5, "60d": 60, "1mo": 30, "3mo": 90, "6mo": 180, "3y": 1095,
}

RESOLUTION_MAP = {
    "1m": "D", "3m": "D", "6m": "D", "1y": "D",
    "2y": "W", "5y": "W", "10y": "M", "max": "M",
    "1d": "D", "5d": "D", "60d": "D", "1mo": "D", "3mo": "D", "6mo": "D", "3y": "W",
}

#: 캔들(/stock/candle)이 '권한 없음'(401·403 — 무료 요금제는 막혀 있다)이면 이만큼(초) 다시 묻지 않는다. 예전엔
#  미국 차트를 열 때마다 핀허브에 먼저 물어 403 을 받고서야 야후로 넘어갔다 — 그 한 번이 차트마다 붙고, 분당 60번
#  한도(시세·상세와 같이 쓴다)도 그만큼 깎였다
캔들_막힘초 = 6 * 3600
#: 그 차트가 빈손(no_data — 상장 전 기간·없는 기호)이면 그 차트만 10분 다시 안 묻는다
캔들_빈손초 = 600
#: 캔들이 막힌 때(time.time()) — 0 이면 안 막힘
_캔들_막힌때 = [0.0]

#: 상세 칸 가운데 **돈**인 것 — 배수·비율과 달리 어느 나라 돈인지, 주식 몇 주의 것인지에 따라 값이 달라진다
_돈칸 = ("market_cap", "eps", "enterprise_value", "week52_high", "week52_low")


def _미국시세_것만(d: dict, 나라: "str | None", 돈: "str | None") -> dict:
    """미국에서 거래되는 그 주식(달러)의 값이 아닌 돈 칸을 비운다 — 비운 칸은 야후 지표와 스크리닝 표가 채운다(routes/
    stocks/price).

    핀허브는 해외 회사의 시가총액·EPS·52주 최고/최저·기업가치를 **제 나라에 상장한 주식**의 것으로 준다. 운영에서 TSMC 의
    52주 최고가 2,590(대만 달러)·EPS 가 98.25, KB금융의 시가총액이 47.3조(원), HSBC 의 52주 최고가 1,610(펜스)이었고 화면은
    거기에 '$' 를 붙였다. 장부가 달러여도 1주의 크기가 달라(HSBC 1 ADR = 5주) 맞지 않는다 — 그래서 회사의 나라로 가린다.
    미국 회사도 주식 종류가 여럿이면 다른 종류의 것이 온다(버크셔 B 에 A 주의 EPS 53,755·52주 최고 894,950). 지금 시세와
    견주어 말이 안 되는 것을 비운다."""
    if (나라 or "US") != "US" or (돈 or "USD") != "USD":
        return {**d, **dict.fromkeys(_돈칸)}
    가격, 최고, 최저, per, eps = (d.get(k) for k in ("price", "week52_high", "week52_low", "per", "eps"))
    비울것: tuple = ()
    if 가격 and ((최고 and 가격 > 최고 * 1.5) or (최저 and 가격 < 최저 / 1.5)):
        비울것 += ("week52_high", "week52_low")
    if 가격 and per and eps and per * eps > 0 and not 1 / 3 <= 가격 / (per * eps) <= 3:
        비울것 += ("eps",)
    return {**d, **dict.fromkeys(비울것)} if 비울것 else d


class FinnhubService:
    @property
    def _configured(self) -> bool:
        return bool(settings.FINNHUB_API_KEY)

    def _get(self, endpoint: str, params: dict | None = None) -> dict | list:
        return self._get_상태(endpoint, params)[1]

    def _get_상태(self, endpoint: str, params: dict | None = None) -> "tuple[int, dict | list]":
        """(HTTP 상태, 본문) — 연결은 같이 쓴다(core/http.공용_동기: 요청마다 TLS 를 새로 맺지 않는다)"""
        params = {**(params or {}), "token": settings.FINNHUB_API_KEY}
        try:
            r = 공용_동기("finnhub", timeout=10).get(f"{BASE}{endpoint}", params=params)
            try:
                return r.status_code, r.json()
            except Exception:
                return r.status_code, {}
        except Exception:
            return 0, {}

    # ── 실시간 시세 ────────────────────────────────────
    def get_quote(self, symbol: str) -> dict | None:
        if not self._configured:
            return None
        ck = f"fh:quote:{symbol}"
        if c := cache.get(ck):
            return c
        d = self._get("/quote", {"symbol": symbol})
        if not d or d.get("c") in (None, 0):
            return cache.get_stale(ck)
        pc = float(d.get("pc", 0))
        curr = float(d.get("c", 0))
        change = curr - pc
        result = {
            "symbol":      symbol,
            "price":       round(curr, 2),
            "prev_close":  round(pc, 2),
            "open":        round(float(d.get("o", 0)), 2),
            "high":        round(float(d.get("h", 0)), 2),
            "low":         round(float(d.get("l", 0)), 2),
            "change":      round(change, 2),
            "change_rate": round(float(d.get("dp", 0)), 2),
            "currency":    "USD",
        }
        #: 마지막 체결 시각(유닉스 초). 이 답이 price:{심볼} 을 덮으므로 같이 싣는다 — 빠지면 누가 상세를 연 종목만 해외
        #  목록에서 '언제 것인지 모르는 줄' 이 되어, 등락 순위에서 빠지고 서버가 다시 뜰 때 스크리닝에서도 사라졌다
        if d.get("t"):
            result["regular_time"] = int(d["t"])
        cache.set(ck, result, 15)  # 15초 캐시 (실시간)
        return result

    # ── 회사 프로필 ────────────────────────────────────
    def get_profile(self, symbol: str) -> dict:
        if not self._configured:
            return {}
        ck = f"fh:profile:{symbol}"
        if c := cache.get(ck):
            return c
        d = self._get("/stock/profile2", {"symbol": symbol})
        if not d:
            # API 오류/타임아웃 시 빈 데이터로 캐시하지 않고 이전 값 유지 (정확도 보존)
            return cache.get_stale(ck) or {}
        result = {
            "name":     d.get("name"),
            "exchange": d.get("exchange"),
            "industry": d.get("finnhubIndustry"),
            "market_cap": d.get("marketCapitalization", 0),  # 백만 달러 단위
            "logo":     d.get("logo"),
            "website":  d.get("weburl"),
            "currency": d.get("currency", "USD"),
            "country":  d.get("country"),
        }
        cache.set(ck, result, 3600)
        return result

    # ── 기본 재무 지표 ─────────────────────────────────
    def get_metrics(self, symbol: str) -> dict:
        if not self._configured:
            return {}
        ck = f"fh:metrics:{symbol}"
        if c := cache.get(ck):
            return c
        d = self._get("/stock/metric", {"symbol": symbol, "metric": "all"})
        m = d.get("metric") or {}
        if not m:
            # API 오류/타임아웃 시 빈 데이터로 캐시하지 않고 이전 값 유지 (정확도 보존)
            return cache.get_stale(ck) or {}
        def _sf(v):
            if v is None: return None
            try:
                import math
                f = float(v)
                return None if (math.isnan(f) or math.isinf(f) or f == 0) else f
            except Exception:
                return None

        def 먼저(*이름들):
            """앞에서부터 값이 있는 것"""
            return next((v for 이름 in 이름들 if (v := _sf(m.get(이름))) is not None), None)
        mc_millions = _sf(m.get("marketCapitalization"))
        ev_millions = _sf(m.get("enterpriseValue"))
        # '지금' 값이 먼저다 — 최근 12개월(TTM)·최근 분기(Quarterly), 없으면 지난 회계연도(Annual). 예전엔 거꾸로여서 엔비디아의
        # PBR 이 28.8배(지난 회계연도 말의 것)로 나왔다. 같은 때 야후는 12.7배였다
        빚비율 = 먼저("totalDebt/totalEquityQuarterly", "totalDebt/totalEquityAnnual",
                   "longTermDebt/equityQuarterly", "longTermDebt/equityAnnual")
        result = {
            "per":            먼저("peBasicExclExtraTTM", "peTTM"),
            "forward_per":    _sf(m.get("forwardPE")),
            "peg":            먼저("pegNormalizedAnnual", "peg5YExpected"),
            "pbr":            먼저("pb", "pbQuarterly", "pbAnnual"),
            "psr":            먼저("psTTM", "psAnnual"),
            "ev_ebitda":      먼저("evEbitdaTTM", "evEbitdaAnnual"),
            "ev_revenue":     먼저("evRevenueTTM", "evRevenueAnnual"),
            "market_cap":     int(mc_millions * 1_000_000) if mc_millions else None,
            "enterprise_value": int(ev_millions * 1_000_000) if ev_millions else None,
            "roe":            먼저("roeTTM", "roeRfy"),
            "roa":            먼저("roaTTM", "roaRfy"),
            "op_margin":      먼저("operatingMarginTTM", "operatingMarginAnnual"),
            "net_margin":     먼저("netProfitMarginTTM", "netProfitMarginAnnual"),
            "gross_margin":   먼저("grossMarginTTM", "grossMarginAnnual"),
            "eps":            먼저("epsBasicExclExtraItemsTTM", "epsTTM"),
            "current_ratio":  먼저("currentRatioQuarterly", "currentRatioAnnual"),
            "quick_ratio":    먼저("quickRatioQuarterly", "quickRatioAnnual"),
            # 핀허브는 배수(0.84)로 준다 — 다른 원천처럼 % 로. 그대로 내보내 애플의 부채비율이 '1%' 로 나왔다
            "debt_ratio":     None if 빚비율 is None else round(빚비율 * 100, 2),
            "week52_high":    _sf(m.get("52WeekHigh")),
            "week52_low":     _sf(m.get("52WeekLow")),
            "dividend_yield": 먼저("currentDividendYieldTTM", "dividendYieldIndicatedAnnual"),
            "beta":           _sf(m.get("beta")),
        }
        cache.set(ck, result, 3600)
        return result

    def 예상PER(self, symbol: str) -> "tuple[bool, float | None]":
        """(물어봤나, 예상 PER) — 스크리닝이 여러 종목을 차례로 묻는다(screening/quotes.미국_예상PER). 상세가 담아 둔 답이 있으면
        그것으로. 이쪽 답은 담아 두지 않는다(하루 수천 곳). 한도에 걸렸거나 못 닿으면 (False, None)"""
        if not self._configured:
            return False, None
        if c := cache.get(f"fh:metrics:{symbol}"):
            return True, c.get("forward_per")
        상태, d = self._get_상태("/stock/metric", {"symbol": symbol, "metric": "all"})
        m = d.get("metric") if isinstance(d, dict) else None
        if 상태 != 200 or not isinstance(m, dict):
            return False, None
        return True, safe_float(m.get("forwardPE"))

    # ── 애널리스트 목표가 ───────────────────────────────
    def get_price_target(self, symbol: str) -> dict:
        if not self._configured:
            return {}
        ck = f"fh:pt:{symbol}"
        if c := cache.get(ck):
            return c
        d = self._get("/stock/price-target", {"symbol": symbol})
        if not isinstance(d, dict) or not d.get("targetMean"):
            return {}
        result = {
            "mean":   d.get("targetMean"),
            "high":   d.get("targetHigh"),
            "low":    d.get("targetLow"),
            "median": d.get("targetMedian"),
        }
        cache.set(ck, result, 21600)  # 6시간
        return result

    # ── 애널리스트 추천 동향 (최신월) ────────────────────
    def get_recommendation_trends(self, symbol: str) -> dict:
        if not self._configured:
            return {}
        ck = f"fh:rec:{symbol}"
        if c := cache.get(ck):
            return c
        d = self._get("/stock/recommendation", {"symbol": symbol})
        if not isinstance(d, list) or not d:
            return {}
        row = d[0]
        result = {
            "strong_buy":  int(row.get("strongBuy", 0) or 0),
            "buy":         int(row.get("buy", 0) or 0),
            "hold":        int(row.get("hold", 0) or 0),
            "sell":        int(row.get("sell", 0) or 0),
            "strong_sell": int(row.get("strongSell", 0) or 0),
            "period":      row.get("period", ""),
        }
        cache.set(ck, result, 21600)  # 6시간
        return result

    # ── 다음 실적발표 ───────────────────────────────────
    def get_next_earnings(self, symbol: str) -> dict:
        """다음 실적발표일과 그 분기의 예상 EPS·매출 → {upcoming, eps_estimate, revenue_estimate}. 없거나 못 받으면 {}.

        야후가 서버를 막았을 때의 대신이다(routes/stocks/analyst) — 야후의 실적 일정은 열쇠가 있어야 답하는 길에만 있어,
        막히면 카바·GM 같은 종목의 발표일과 예상치가 통째로 빈다. **어느 돈인지는 안 적어 준다** — 부르는 쪽이 가린다."""
        if not self._configured:
            return {}
        ck = f"fh:earnings:{symbol}"
        if c := cache.get(ck):
            return c
        오늘 = datetime.now(ZoneInfo("America/New_York")).date()       # 장이 끝난 뒤 발표하는 날에는 우리 날짜가 하루 앞서 있다
        d = self._get("/calendar/earnings", {"symbol": symbol, "from": str(오늘), "to": str(오늘 + timedelta(days=120))})
        같게 = lambda x: str(x).upper().replace(".", "-")               # 버크셔는 BRK.B 로 온다
        줄들 = [r for r in (d.get("earningsCalendar") if isinstance(d, dict) else None) or []
              if isinstance(r, dict) and str(r.get("date") or "") >= str(오늘) and 같게(r.get("symbol")) == 같게(symbol)]
        if not 줄들:
            return {}
        첫 = min(줄들, key=lambda r: r["date"])
        result = {"upcoming": [str(첫["date"])[:10]], "eps_estimate": safe_float(첫.get("epsEstimate")),
                  "revenue_estimate": safe_float(첫.get("revenueEstimate"))}
        cache.set(ck, result, 21600)  # 6시간
        return result

    # ── OHLCV 차트 데이터 ───────────────────────────────
    def get_candles(self, symbol: str, period: str = "1y", resolution: str = "") -> list:
        if not self._configured:
            return []
        if not resolution:
            resolution = RESOLUTION_MAP.get(period, "D")
        ck = f"fh:candle:{symbol}:{period}:{resolution}"
        if c := cache.get(ck):
            return c
        if time.time() - _캔들_막힌때[0] < 캔들_막힘초 or cache.get(f"{ck}:miss"):
            return cache.get_stale(ck) or []          # 권한이 없다(6시간) / 이 차트는 방금 빈손이었다(10분)
        days = PERIOD_TO_DAYS.get(period, 365)
        now = int(time.time())
        start = now - days * 86400
        상태, d = self._get_상태("/stock/candle", {
            "symbol": symbol, "resolution": resolution,
            "from": start, "to": now,
        })
        if not isinstance(d, dict):
            d = {}
        if 상태 in (401, 403) or "access" in str(d.get("error") or "").lower():
            _캔들_막힌때[0] = time.time()
            return cache.get_stale(ck) or []
        if d.get("s") == "no_data":
            cache.set(f"{ck}:miss", True, 캔들_빈손초)
            return cache.get_stale(ck) or []
        if d.get("s") != "ok":
            return cache.get_stale(ck) or []
        result = []
        ts_list = d.get("t", [])
        for i in range(len(ts_list)):
            dt = datetime.fromtimestamp(ts_list[i]).strftime("%Y-%m-%d")
            result.append({
                "date":   dt,
                "open":   round(float(d["o"][i]), 2),
                "high":   round(float(d["h"][i]), 2),
                "low":    round(float(d["l"][i]), 2),
                "close":  round(float(d["c"][i]), 2),
                "volume": int(d["v"][i]),
            })
        cache.set(ck, result, 300)
        return result

    # ── 미국 주식 상세 (통합) ──────────────────────────
    def get_stock_detail(self, symbol: str) -> dict:
        # 3개 요청 병렬 실행 (순차 900ms+ → 병렬 300ms) — 부를 때마다 풀을 새로 짓지 않고 같이 쓰는 풀에서
        from app.core.executor import api로_한꺼번에
        quote, profile, metrics = api로_한꺼번에([
            (self.get_quote, symbol), (self.get_profile, symbol), (self.get_metrics, symbol)])
        quote, profile, metrics = quote or {}, profile or {}, metrics or {}
        mc_raw = profile.get("market_cap", 0) or 0
        return _미국시세_것만({
            **quote,
            "name":           profile.get("name") or quote.get("name", symbol),
            "exchange":       profile.get("exchange"),
            "sector":         profile.get("industry"),
            "market_cap":     int(mc_raw * 1_000_000) or None,  # 백만 → 실제값(모르면 빈칸)
            "per":            metrics.get("per"),
            "pbr":            metrics.get("pbr"),
            "psr":            metrics.get("psr"),
            "forward_per":    metrics.get("forward_per"),
            "peg":            metrics.get("peg"),
            "ev_ebitda":      metrics.get("ev_ebitda"),
            "ev_revenue":     metrics.get("ev_revenue"),
            "enterprise_value": metrics.get("enterprise_value"),
            "roe":            metrics.get("roe"),
            "roa":            metrics.get("roa"),
            "op_margin":      metrics.get("op_margin"),
            "net_margin":     metrics.get("net_margin"),
            "gross_margin":   metrics.get("gross_margin"),
            "eps":            metrics.get("eps"),
            "current_ratio":  metrics.get("current_ratio"),
            "quick_ratio":    metrics.get("quick_ratio"),
            "debt_ratio":     metrics.get("debt_ratio"),
            "week52_high":    metrics.get("week52_high"),
            "week52_low":     metrics.get("week52_low"),
            "dividend_yield": metrics.get("dividend_yield"),
            "beta":           metrics.get("beta"),
            "currency":       "USD",         # 시세의 돈 — profile 의 currency 는 그 회사가 제 나라에 상장한 주식의 것이다(TWD)
        }, profile.get("country"), profile.get("currency"))


    # ── 종목 검색 ──────────────────────────────────────
    def search(self, query: str) -> list[dict]:
        """Finnhub 심볼 검색 — 미국 전 종목 대상"""
        if not self._configured:
            return []
        ck = f"fh:search:{query.lower()}"
        if c := cache.get(ck):
            return c
        d = self._get("/search", {"q": query})
        results = []
        for item in (d.get("result") or [])[:20]:
            sym = item.get("symbol", "")
            desc = item.get("description", "")
            typ = item.get("type", "")
            # 미국 주식/ETF만 필터 (점 없는 심볼 = 미국)
            if not sym or "." in sym:
                continue
            market = "ETF" if typ == "ETP" else "US"
            results.append({
                "symbol":   sym,
                "name":     desc,
                "market":   market,
                "exchange": item.get("displaySymbol", sym),
                "type":     typ,
                "price":    None,
                "change_rate": None,
                "currency": "USD",
            })
        cache.set(ck, results, 300)
        return results


finnhub_service = FinnhubService()
