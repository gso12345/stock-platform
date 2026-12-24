"""
FMP (Financial Modeling Prep) — 해외 재무제표
https://financialmodelingprep.com — 무료 250 req/day
"""
from app.core.cache import cache
from app.core.config import settings
from app.core.http import 공용_동기

BASE = "https://financialmodelingprep.com/api/v3"

#: 빈손(빈 목록 — 다루지 않는 종목)이나 오류 본문(한도 초과 등)이면 그 표는 30분 다시 안 묻는다. 무료는 하루 250번인데,
#  예전엔 빈 목록을 담아도 '빈 것' 이라 캐시를 안 쓴 셈이 되고(if c := …) 오류는 아예 안 담아, 그런 종목을 열 때마다 4번씩
#  다시 물었다
빈손_보관초 = 1800


class FMPService:
    @property
    def _configured(self) -> bool:
        return bool(settings.FMP_API_KEY)

    def _get(self, endpoint: str, params: dict | None = None) -> list | dict:
        params = {**(params or {}), "apikey": settings.FMP_API_KEY}
        try:
            r = 공용_동기("fmp", timeout=12).get(f"{BASE}{endpoint}", params=params)
            return r.json()
        except Exception:
            return []

    # ── 실시간 시세 ────────────────────────────────────
    def get_quote(self, symbol: str) -> dict | None:
        if not self._configured:
            return None
        ck = f"fmp:quote:{symbol}"
        if c := cache.get(ck):
            return c
        data = self._get(f"/quote/{symbol}")
        if not data or not isinstance(data, list):
            return cache.get_stale(ck)
        q = data[0]
        result = {
            "symbol":      symbol,
            "name":        q.get("name"),
            "price":       q.get("price"),
            "prev_close":  q.get("previousClose"),
            "open":        q.get("open"),
            "high":        q.get("dayHigh"),
            "low":         q.get("dayLow"),
            "change":      q.get("change"),
            "change_rate": q.get("changesPercentage"),
            "volume":      q.get("volume"),
            "market_cap":  q.get("marketCap"),
            "per":         q.get("pe"),
            "eps":         q.get("eps"),
            "week52_high": q.get("yearHigh"),
            "week52_low":  q.get("yearLow"),
            "exchange":    q.get("exchange"),
            "currency":    "USD",
        }
        cache.set(ck, result, 15)
        return result

    # ── 회사 프로필 ────────────────────────────────────
    def get_profile(self, symbol: str) -> dict:
        if not self._configured:
            return {}
        ck = f"fmp:profile:{symbol}"
        if c := cache.get(ck):
            return c
        data = self._get(f"/profile/{symbol}")
        if not data or not isinstance(data, list):
            return {}
        p = data[0]
        result = {
            "name":          p.get("companyName"),
            "sector":        p.get("sector"),
            "industry":      p.get("industry"),
            "exchange":      p.get("exchangeShortName"),
            "website":       p.get("website"),
            "description":   p.get("description"),
            "country":       p.get("country"),
            "currency":      p.get("currency", "USD"),
            "logo":          p.get("image"),
            "ipo_date":      p.get("ipoDate"),
            "beta":          p.get("beta"),
        }
        cache.set(ck, result, 3600)
        return result

    # ── 손익계산서 (Income Statement) ─────────────────
    def get_income_statement(self, symbol: str, period: str = "annual", limit: int = 5) -> list:
        if not self._configured:
            return []
        ck = f"fmp:income:{symbol}:{period}:{limit}"
        if c := cache.get(ck):
            return c
        if cache.get(f"{ck}:miss"):
            return cache.get_stale(ck) or []
        data = self._get(f"/income-statement/{symbol}", {"period": period, "limit": limit})
        if not isinstance(data, list) or not data:
            cache.set(f"{ck}:miss", True, 빈손_보관초)
            return cache.get_stale(ck) or []
        result = []
        for item in data:
            result.append({
                "period":     item.get("calendarYear") or item.get("date", "")[:7],
                "revenue":    item.get("revenue"),
                "op_income":  item.get("operatingIncome"),
                "net_income": item.get("netIncome"),
                "gross_profit": item.get("grossProfit"),
                "ebitda":     item.get("ebitda"),
                "eps":        item.get("eps"),
                "돈":         item.get("reportedCurrency"),      # 장부 돈 — 부른 쪽이 시세 돈으로 바꾸고 뺀다
            })
        result.sort(key=lambda x: str(x["period"]))
        cache.set(ck, result, 3600)
        return result

    # ── 대차대조표 (Balance Sheet) ─────────────────────
    def get_balance_sheet(self, symbol: str, period: str = "annual", limit: int = 5) -> list:
        if not self._configured:
            return []
        ck = f"fmp:bs:{symbol}:{period}:{limit}"
        if c := cache.get(ck):
            return c
        if cache.get(f"{ck}:miss"):
            return cache.get_stale(ck) or []
        data = self._get(f"/balance-sheet-statement/{symbol}", {"period": period, "limit": limit})
        if not isinstance(data, list) or not data:
            cache.set(f"{ck}:miss", True, 빈손_보관초)
            return cache.get_stale(ck) or []
        result = [
            {
                "period":      item.get("calendarYear") or item.get("date", "")[:7],
                "total_assets":       item.get("totalAssets"),
                "total_liabilities":  item.get("totalLiabilities"),
                "total_equity":       item.get("totalStockholdersEquity"),
                "cash":               item.get("cashAndCashEquivalents"),
                "total_debt":         item.get("totalDebt"),
            }
            for item in data
        ]
        result.sort(key=lambda x: str(x["period"]))
        cache.set(ck, result, 3600)
        return result

    # ── 통합 재무 (프론트에서 바로 사용) ──────────────
    def get_financials(self, symbol: str) -> dict:
        # 4개 독립 요청 동시 실행 (순차 4회 → 병렬) — 부를 때마다 풀을 새로 짓지 않고 같이 쓰는 풀에서
        from app.core.executor import api로_한꺼번에
        annual_inc, qtr_inc, annual_bs, qtr_bs = api로_한꺼번에([
            (self.get_income_statement, symbol, "annual", 5), (self.get_income_statement, symbol, "quarter", 8),
            (self.get_balance_sheet, symbol, "annual", 5), (self.get_balance_sheet, symbol, "quarter", 8)])
        return {
            "annual":    self._merge_bs(annual_inc, annual_bs),
            "quarterly": self._merge_bs(qtr_inc, qtr_bs),
        }

    @staticmethod
    def _merge_bs(income_rows: list, bs_rows: list) -> list:
        """손익계산서 행에 대차대조표(같은 period)를 병합해 ROA/부채비율/마진을
        quant_score의 collect_quant_metrics 폴백 로직이 그대로 사용할 수 있게 한다."""
        bs_by_period = {r["period"]: r for r in bs_rows}
        merged = []
        for row in income_rows:
            row = {**row}
            bs = bs_by_period.get(row["period"])
            if bs:
                row.update({
                    "total_assets":      bs.get("total_assets"),
                    "total_equity":      bs.get("total_equity"),
                    "total_liabilities": bs.get("total_liabilities"),
                    "total_debt":        bs.get("total_debt"),
                    "cash":              bs.get("cash"),
                })
                if bs.get("total_equity"):
                    # total_debt(금융부채) 우선, 없으면 total_liabilities(영업부채 포함) 폴백
                    _debt_base = bs.get("total_debt") if bs.get("total_debt") is not None else bs.get("total_liabilities")
                    if _debt_base is not None:
                        row["debt_ratio"] = round(_debt_base / bs["total_equity"] * 100, 2)
                    if row.get("net_income") is not None:
                        row["roe"] = round(row["net_income"] / bs["total_equity"] * 100, 2)
                if bs.get("total_assets") and row.get("net_income") is not None:
                    row["roa"] = round(row["net_income"] / bs["total_assets"] * 100, 2)
            revenue = row.get("revenue")
            if revenue:
                if row.get("op_income") is not None:
                    row["op_margin"] = round(row["op_income"] / revenue * 100, 2)
                if row.get("net_income") is not None:
                    row["net_margin"] = round(row["net_income"] / revenue * 100, 2)
            merged.append(row)
        return merged

    # ── 핵심 재무 지표 ─────────────────────────────────
    def get_key_metrics(self, symbol: str) -> dict:
        if not self._configured:
            return {}
        ck = f"fmp:metrics:{symbol}"
        if c := cache.get(ck):
            return c
        data = self._get(f"/key-metrics/{symbol}", {"limit": 1})
        if not data or not isinstance(data, list):
            return {}
        m = data[0]
        result = {
            "per":            m.get("peRatio"),
            "pbr":            m.get("pbRatio"),
            "roe":            m.get("roe"),
            "roa":            m.get("roa"),
            "debt_ratio":     m.get("debtToEquity"),
            "current_ratio":  m.get("currentRatio"),
            "dividend_yield": m.get("dividendYield"),
            "ev_ebitda":      m.get("enterpriseValueOverEBITDA"),
        }
        cache.set(ck, result, 3600)
        return result

    # ── 미국 주식 상세 통합 ────────────────────────────
    def get_stock_detail(self, symbol: str) -> dict:
        quote   = self.get_quote(symbol) or {}
        profile = self.get_profile(symbol) or {}
        metrics = self.get_key_metrics(symbol) or {}
        return {
            **quote,
            "name":           profile.get("name") or quote.get("name", symbol),
            "sector":         profile.get("sector"),
            "industry":       profile.get("industry"),
            "exchange":       profile.get("exchange"),
            "website":        profile.get("website"),
            "description":    profile.get("description"),
            "beta":           profile.get("beta"),
            "roe":            metrics.get("roe"),
            "roa":            metrics.get("roa"),
            "debt_ratio":     metrics.get("debt_ratio"),
            "current_ratio":  metrics.get("current_ratio"),
            "ev_ebitda":      metrics.get("ev_ebitda"),
            "dividend_yield": metrics.get("dividend_yield") or quote.get("dividend_yield"),
        }


fmp_service = FMPService()
