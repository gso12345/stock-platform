"""재무지표 추이와 컨센서스 — 분기에 한 번 바뀌는 값이라 DB 에도 남긴다.

원래 stocks.py 한 파일에 있던 것을 탭 단위로 가른 조각이다.
공용 폴백·시한 처리는 _공용 에 있다.
"""
import asyncio
import re
from typing import Literal

from fastapi import Path, Request

from app.core import fetchcache, 겹침
from app.core.cache import cache
from app.core.utils import safe_float as _safe_float
from app.services.fundamentals.dart_service import dart_service
from app.services.market.yf_service import _resolve_kr_symbol, 야후손익

from ._공용 import _run, _SYMBOL_PATTERN, DB에서, limiter, router_새로, 시한내결과들, 예산_쓰기

router = router_새로()

#: 담아 둔 지표 이력의 판 — 받는 법이 바뀌어 예전 것이 틀렸으면 올린다(판이 다르면 신선해도 다시 받는다).
#: 2: 야후 'Operating Revenue' — 1판은 'Total Revenue' 만 찾아 매출·PSR·이익률이 비었다
지표판 = 2

#: 컨센서스를 뒤에서 새로 받고 있는 종목 (get_forecasts)
_컨센서스받는중: set[str] = set()

#: 담아 둔 컨센서스의 판 — 국내만 본다(해외는 받는 법이 그대로다).
#: 2: 국내는 네이버 컨센서스(영업이익·순이익·PER·PBR·ROE·이익률 추정)를 더한다 — 1판은 야후의 매출·EPS 뿐이었다
컨센서스판 = 2

#: 네이버 연간 실적(컨센서스 열)을 받는 시한 — 야후 넷과 함께 12초 안에 끝나야 한다
네이버_컨센서스_시한 = 8


def 지표추이열쇠(symbol: str, market: str) -> str:
    """재무지표 추이 캐시 열쇠 — **시장을 넣는다.** 예전 열쇠(metrics_hist6:{종목})에는 시장이 없어, 같은 기호를
    다른 시장으로 부른 결과(예: 'AAPL' 을 KR 로 — 야후에 'AAPL.KS' 로 물어 빈손)가 미국 AAPL 자리에 담길 수
    있었다(점검). DB 캐시는 원래 (종목, 시장)으로 담겨 있어 그대로 쓴다.
    v6: 야후 'Operating Revenue'(지표판 2) · v5: DART 첫 연도 성장률 보완"""
    return f"metrics_hist6:{market}:{symbol}"


def 컨센서스열쇠(symbol: str, market: str) -> str:
    """컨센서스 추정치 캐시 열쇠 — 지표추이열쇠와 같은 까닭으로 시장을 넣는다."""
    return f"forecasts:v3:{market}:{symbol}"


#: 재무제표가 아예 없는 종목(갓 상장·스팩 등)은 세 시간 동안 다시 묻지 않는다. 예전엔 60초만 기억해서, 그런
#: 종목을 여는 사람마다 1분에 한 번씩 야후에 6번을 다시 물었다. 재무제표는 분기에 한 번 바뀐다.
지표추이_빈손초 = 3 * 3600
#: 오류·시간 초과로 못 받았을 때는 1분 — 야후가 잠깐 막힌 것일 수 있어 곧 다시 시도한다(빈손 3시간과 가른다)
지표추이_실패초 = 60
#: 지난 값(DB, 30일까지)을 내주면서 뒤에서 새로 받는 동안 메모리에 담아 두는 시간. 예전엔 지난 값을 메모리에
#: 안 담아서, 그 사이 들어온 요청마다 DB 를 다시 읽고 뒤에서 받기(야후 6번)도 또 시작했다. 새로 받으면 한
#: 시간짜리로 바뀌고, 못 받으면 1분 뒤 다시 시도한다(실패 1분과 맞춘다)
지난값_보관초 = 60
#: 컨센서스가 없는 종목(소형주 대부분)은 한 시간 다시 안 묻는다 — 예전엔 아무것도 안 담아 열 때마다 4번씩 물었다
컨센서스_빈손초 = 3600
#: 컨센서스를 오류·시간 초과로 못 받았을 때 — 곧 다시 시도한다
컨센서스_실패초 = 60

@router.get("/{market}/{symbol}/metrics-history")
# 6/분이던 것을 60/분으로 — 종목을 넘겨 보는 사람(1분에 20종목)도 막혔다. 무거운 것은 '바깥에 나갈 때' 라
# 그때만 사람(IP)마다 외부예산(metrics-history 6/분)으로 센다. 캐시·DB 에서 주는 것은 안 센다
@limiter.limit("60/minute")
async def get_metrics_history(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """재무지표 연간/분기별 추이 (yfinance)

    메모리 → DB(한 번 읽어 나이로 가른다: 24시간 안이면 신선, 30일까지는 지난 값) → 외부 API 순으로 본다.

    이 화면 하나가 야후에 재무제표 6종을 한꺼번에 물어본다. 종목상세에서
    가장 무거운 호출인데 예전에는 메모리 캐시만 써서, 프로세스가
    재시작되면(무료 플랜에서는 잦다) 그 6번을 처음부터 다시 했다.
    재무제표는 분기에 한 번 바뀌므로 하루 지난 값도 충분히 쓸 만하다.

    받는 일은 종목마다 한 번만(core/겹침) — 탭·사람 여럿이 한꺼번에 열어도 야후 6번은 한 벌이다. 재무제표가
    없는 종목은 3시간, 오류·시간 초과는 1분 동안 다시 안 묻는다('빈손 표시' 로만 — 담긴 좋은 값은 안 덮는다)."""
    from app.models.stock import MetricsHistoryCache
    from app.services.fundamentals.fundamentals_service import _db_읽기, _db_set
    ck = 지표추이열쇠(symbol, market)
    if c := cache.get(ck):
        return c

    def _지금판(d) -> bool:
        return isinstance(d, dict) and d.get("_판") == 지표판

    # DB 는 한 번만 읽는다(30일까지) — 예전엔 24시간·30일로 같은 줄을 두 번 읽었다
    담긴, 나이 = await DB에서(_db_읽기, MetricsHistoryCache, symbol, market, 720)
    if 담긴 and _지금판(담긴) and 나이 <= 24:
        cache.set(ck, 담긴, 3600)
        return 담긴

    # 옛 판(받는 법이 바뀌기 전 — 매출이 빈 것)은 '지난 값' 으로 곧바로 내주지 않고 지금 다시 받는다. 받은 것의 빈 칸만
    # 옛 판으로 메우고, 못 받으면 옛 판이라도 내준다
    옛판 = 담긴 if 담긴 and not _지금판(담긴) else None
    _stale_mh = (담긴 if _지금판(담긴) else None) or cache.get_stale(ck)
    빈값 = {"annual": [], "quarterly": []}

    if fetchcache.빈손인가(ck):
        # 방금 물어봤는데 재무제표가 없었다(3시간) / 못 받았다(1분) — 다시 묻지 않는다
        return _stale_mh or 옛판 or 빈값
    if 겹침.도는중인가(ck) and _stale_mh:
        return _stale_mh                     # 이미 뒤에서 받고 있다 — 지난 값으로 답한다

    from app.core.느린모듈 import yf
    yf_sym = _resolve_kr_symbol(symbol, "KS") if market == "KR" else symbol

    def _process(fin_df, bal_df, shares, hist):
        """income + balance sheet 결합하여 지표 dict 반환"""
        rows: dict = {}

        def sv(df, row, col):
            try:
                v = df.loc[row, col]
                return float(v) if v == v and v is not None else None
            except Exception:
                return None

        if fin_df is not None and not fin_df.empty:
            for col in fin_df.columns:
                p = str(col)[:10]
                rows.setdefault(p, {"period": p})
                # 줄 이름은 야후가 바꾼다 — 'Total Revenue' 만 찾다가 매출·PSR·이익률이 전 종목 비었다(yf_service.야후줄)
                손익 = 야후손익(fin_df, col)
                rev          = 손익["매출"]
                op           = 손익["영업이익"] if 손익["영업이익"] is not None else 손익["EBIT"]
                net          = 손익["순이익"]
                gross        = 손익["매출총이익"]
                ebit         = 손익["EBIT"] if 손익["EBIT"] is not None else op
                interest_exp = 손익["이자비용"]
                # EPS: DataFrame 직접 읽기 (현재 주식수보다 정확, 주식분할·자사주 영향 없음) — 야후가 줄을 빼면 아래에서
                # 순이익 ÷ 주식 수로
                eps_df       = 손익["EPS"]
                rows[p]["revenue"]    = int(rev) if rev else None
                rows[p]["op_income"]  = int(op)  if op  else None
                rows[p]["net_income"] = int(net) if net else None
                if rev and op:    rows[p]["op_margin"]    = round(op / rev * 100, 2)
                if rev and net:   rows[p]["net_margin"]   = round(net / rev * 100, 2)
                if rev and gross: rows[p]["gross_margin"] = round(gross / rev * 100, 2)
                if eps_df is not None:
                    rows[p]["eps"] = round(eps_df, 2)
                elif net and shares:
                    rows[p]["eps"] = round(net / shares, 2)
                if ebit and interest_exp and interest_exp != 0:
                    rows[p]["interest_coverage"] = round(ebit / abs(interest_exp), 2)

        if bal_df is not None and not bal_df.empty:
            for col in bal_df.columns:
                p = str(col)[:10]
                rows.setdefault(p, {"period": p})
                equity       = sv(bal_df, "Stockholders Equity", col) or sv(bal_df, "Common Stock Equity", col)
                debt         = sv(bal_df, "Total Debt", col)
                total_assets = sv(bal_df, "Total Assets", col)
                cash         = sv(bal_df, "Cash And Cash Equivalents", col) or \
                               sv(bal_df, "Cash Cash Equivalents And Short Term Investments", col)
                cur_a   = sv(bal_df, "Current Assets", col)
                cur_l   = sv(bal_df, "Current Liabilities", col)
                inv     = sv(bal_df, "Inventory", col)
                net     = rows[p].get("net_income")
                if equity and equity != 0:
                    rows[p]["equity"]    = int(equity)
                    if net:   rows[p]["roe"]       = round(net / equity * 100, 2)
                    if debt:  rows[p]["debt_ratio"] = round(debt / equity * 100, 2)
                    if shares:rows[p]["bps"]        = round(equity / shares, 2)
                if total_assets:
                    rows[p]["total_assets"] = int(total_assets)
                    if net is not None: rows[p]["roa"] = round(net / total_assets * 100, 2)
                if debt and cash:
                    rows[p]["net_debt"] = int(debt - cash)
                if cur_a and cur_l and cur_l != 0:
                    rows[p]["current_ratio"] = round(cur_a / cur_l, 2)
                    if inv: rows[p]["quick_ratio"] = round((cur_a - inv) / cur_l, 2)

        # 해당 기간 말 주가로 PER/PBR/PSR 계산
        if hist is not None and not hist.empty:
            import pandas as pd
            for p, row in rows.items():
                try:
                    p_date = pd.Timestamp(p)
                    # 기간 말 이전 가장 가까운 종가
                    past = hist[hist.index <= p_date]
                    if past.empty:
                        continue
                    close = float(past["Close"].iloc[-1])
                    row["period_close"] = round(close, 2)
                    if row.get("eps") and row["eps"] != 0:
                        row["per"] = round(close / row["eps"], 2)
                    if row.get("bps") and row["bps"] != 0:
                        row["pbr"] = round(close / row["bps"], 2)
                    rev = row.get("revenue")
                    if rev and rev != 0 and shares:
                        row["psr"] = round(close / (rev / shares), 2)
                except Exception:
                    pass

        return sorted(rows.values(), key=lambda x: x["period"])

    # ── _process와 같은 레벨 (get_metrics_history 스코프) ──────────

    def _add_growth(sorted_list: list):
        """YoY 성장률 계산 — 이미 정렬된 rows 리스트에 in-place 추가"""
        for i, row in enumerate(sorted_list):
            if i == 0:
                continue
            prev = sorted_list[i - 1]
            for key, gkey in [
                ("revenue",    "revenue_growth"),
                ("op_income",  "op_income_growth"),
                ("net_income", "net_income_growth"),
                ("eps",        "eps_growth"),
            ]:
                cv, pv = row.get(key), prev.get(key)
                if cv and pv and pv != 0:
                    row[gkey] = round((cv - pv) / abs(pv) * 100, 2)
            # PEG 보완 — PER ÷ EPS 성장률(%) (quant_score.py의 PEG 계산과 동일한 정의)
            if row.get("peg") is None and row.get("per") and row.get("eps_growth"):
                if row["eps_growth"] > 0:
                    row["peg"] = round(row["per"] / row["eps_growth"], 2)

    def _process_cf(cf_df) -> dict:
        """현금흐름 DataFrame → {period: {operating_cf, ...}} dict"""
        result: dict = {}
        if cf_df is None or cf_df.empty:
            return result
        for col in cf_df.columns:
            p = str(col)[:10]
            result.setdefault(p, {"period": p})

            def sv(name, _col=col, _df=cf_df):
                try:
                    v = _df.loc[name, _col]
                    return int(float(v)) if v == v and v is not None else None
                except Exception:
                    return None

            op    = sv("Operating Cash Flow")
            inv   = sv("Investing Cash Flow")
            fin   = sv("Financing Cash Flow")
            capex = sv("Capital Expenditure")
            da    = sv("Depreciation And Amortization") or sv("Depreciation Amortization Depletion")
            fcf   = sv("Free Cash Flow")

            if op    is not None: result[p]["operating_cf"] = op
            if inv   is not None: result[p]["investing_cf"] = inv
            if fin   is not None: result[p]["financing_cf"] = fin
            if capex is not None: result[p]["capex"] = capex
            if da    is not None: result[p]["da"] = da
            if fcf   is not None:
                result[p]["free_cf"] = fcf
            elif op is not None and capex is not None:
                result[p]["free_cf"] = op + capex
        return result

    def _fetch():
        try:
            t = yf.Ticker(yf_sym)
            shares = None

            # 1차: fast_info (IP 차단에 강함)
            try:
                fi = t.fast_info
                shares = float(getattr(fi, "shares", None) or 0) or None
            except Exception:
                pass

            # 2차: info (느리지만 fallback)
            if not shares:
                try:
                    shares = float(t.info.get("sharesOutstanding") or 0) or None
                except Exception:
                    pass

            # 3차: KR 종목은 market_cap / price 로 추정
            if not shares and market == "KR":
                try:
                    fi2 = t.fast_info
                    mc = getattr(fi2, "market_cap", None)
                    lp = getattr(fi2, "last_price", None)
                    if mc and lp and lp > 0:
                        shares = mc / lp
                except Exception:
                    pass

            hist = None
            try:
                # PER/PBR/PSR 계산용 주가 이력 — 6년으로 2020년부터 커버
                hist = t.history(period="6y", interval="1mo")
                if hist.index.tz is not None:
                    hist.index = hist.index.tz_localize(None)
            except Exception:
                pass

            # 재무 DataFrame 6종을 공용 풀에서 병렬 조회
            from app.core.executor import detail_executor

            def _get(attr):
                try:
                    return getattr(yf.Ticker(yf_sym), attr)
                except Exception:
                    return None

            _futures = {attr: detail_executor.submit(_get, attr) for attr in (
                "financials", "balance_sheet",
                "quarterly_financials", "quarterly_balance_sheet",
                "cashflow", "quarterly_cashflow",
            )}
            # 마감은 여섯 개 전체에 한 번(20초) — 하나씩 기다리면 다 늦을 때 6 × 20초를 붙들었다
            dfs = dict(zip(_futures, 시한내결과들(list(_futures.values()), 20)))
            if all(v is None for v in dfs.values()):
                # 여섯 가지가 모두 오류·시간 초과 — 야후가 막힌 것이지 재무제표가 없는 종목이 아니다.
                # '빈손 3시간' 으로 굳히지 않고 1분 뒤 다시 시도하게 실패로 알린다
                return {"annual": [], "quarterly": [], "_실패": True}

            annual    = _process(dfs["financials"],          dfs["balance_sheet"],          shares, hist)
            quarterly = _process(dfs["quarterly_financials"], dfs["quarterly_balance_sheet"], shares, hist)

            # YoY 성장률 추가
            _add_growth(annual)
            _add_growth(quarterly)

            # KR 종목: DART로 연간 첫 해 성장률 보완
            # yfinance가 최신 4년만 반환하면 가장 오래된 해(예: 2022)에 이전 연도 데이터가 없어
            # 성장률을 계산할 수 없음 — DART 5년 데이터로 전년도 수치를 가져와 보완
            if market == "KR" and annual:
                first = annual[0]
                has_growth = any(first.get(k) for k in ["revenue_growth", "op_income_growth", "net_income_growth"])
                has_data = any(first.get(k) for k in ["revenue", "op_income", "net_income"])
                if not has_growth and has_data:
                    first_year = first.get("period", "")[:4]
                    try:
                        dart_annual = dart_service.get_financials(symbol).get("annual", [])
                        prev_year = str(int(first_year) - 1)
                        prev = next((r for r in dart_annual if str(r.get("period", ""))[:4] == prev_year), None)
                        if prev:
                            for key, gkey in [
                                ("revenue",    "revenue_growth"),
                                ("op_income",  "op_income_growth"),
                                ("net_income", "net_income_growth"),
                            ]:
                                cv, pv = first.get(key), prev.get(key)
                                if cv and pv and pv != 0:
                                    first[gkey] = round((cv - pv) / abs(pv) * 100, 2)
                    except Exception:
                        pass

            # 현금흐름 병합
            try:
                cf_a = _process_cf(dfs["cashflow"])
                for row in annual:
                    row.update({k: v for k, v in cf_a.get(row["period"], {}).items() if k != "period"})
            except Exception:
                pass
            try:
                cf_q = _process_cf(dfs["quarterly_cashflow"])
                for row in quarterly:
                    row.update({k: v for k, v in cf_q.get(row["period"], {}).items() if k != "period"})
            except Exception:
                pass

            return {"annual": annual, "quarterly": quarterly, "_판": 지표판}
        except Exception:
            return {"annual": [], "quarterly": [], "_실패": True}

    바탕 = _stale_mh or 옛판

    async def _받아_담기():
        """받아서(60초 상한 — 재무이력은 데이터가 많다) 성공하면 메모리·DB 에 담는다. 이번에 일부 기간·칸이
        비어 오면 지난 값(또는 옛 판)으로 메운다(있는 값은 새것). 빈손이면 3시간, 실패면 1분 '빈손 표시' 만
        남긴다 — 예전엔 빈 결과를 캐시 자리에 60초 담아, 지난 값이 있던 자리도 그 사이 빈 표가 됐다."""
        loop = asyncio.get_running_loop()
        try:
            result = await asyncio.wait_for(loop.run_in_executor(None, _fetch), timeout=60)
        except Exception:
            result = {"annual": [], "quarterly": [], "_실패": True}
        실패 = bool(result.pop("_실패", False))
        if result.get("annual") or result.get("quarterly"):
            if 바탕:
                result = {
                    "annual":    _merge_forecast_lists(result.get("annual", []),    바탕.get("annual", [])),
                    "quarterly": _merge_forecast_lists(result.get("quarterly", []), 바탕.get("quarterly", [])),
                    "_판": 지표판,
                }
            cache.set(ck, result, 3600)
            # DB 에도 남긴다 — 재시작해도 이 6번을 다시 하지 않도록. 담기가 실패해도 받은 값은 내준다
            try:
                await DB에서(_db_set, MetricsHistoryCache, symbol, market, result)
            except Exception:
                pass
            return result
        fetchcache.빈손_표시(ck, 지표추이_실패초 if 실패 else 지표추이_빈손초)
        return None

    if _stale_mh:
        # 지난 값으로 곧바로 답하고 새로 받는 것은 뒤에서 한 번만 — 그동안 지난 값을 메모리에 담아 둔다
        cache.set(ck, _stale_mh, 지난값_보관초)
        if 예산_쓰기(request, "metrics-history", _stale_mh) is None:
            asyncio.get_running_loop().create_task(겹침.한번만(ck, _받아_담기))
        return _stale_mh

    # 지난 값이 없다 — 받아야 한다. 누가 이미 받고 있으면 그것을 같이 기다리고(예산 안 씀), 아니면 예산을 쓴다
    if not 겹침.도는중인가(ck):
        예산_쓰기(request, "metrics-history")     # 다 썼으면 429 + Retry-After
    결과 = await 겹침.한번만(ck, _받아_담기)
    return 결과 or 옛판 or 빈값


def _period_to_label(code: str) -> tuple[str, str] | None:
    """yfinance 상대 기간 코드(0q/+1q/-1y 등)를 실제 연도·분기 라벨로 변환
    반환: (라벨, "annual"|"quarterly") — 변환 불가/장기(±5y) 코드는 None
    """
    from datetime import datetime
    m = re.match(r"^([+-]?\d+)([qy])$", code)
    if not m:
        return None
    offset = int(m.group(1))
    unit = m.group(2)
    today = datetime.now()
    if unit == "y":
        if abs(offset) >= 5:
            return None
        return (str(today.year + offset), "annual")
    cur_q = (today.month - 1) // 3 + 1
    global_idx = today.year * 4 + (cur_q - 1) + offset
    return (f"{global_idx // 4}-Q{global_idx % 4 + 1}", "quarterly")


def _merge_forecast_lists(new_list: list, stale_list: list) -> list:
    """기간(period)별로 병합 — 새로 받아온 값을 우선하고, 이번에 타임아웃 등으로
    빠진 항목/필드는 이전 캐시 값으로 채워 정확도를 유지"""
    if not stale_list:
        return new_list
    stale_map = {item.get("period"): item for item in stale_list}
    seen = set()
    merged = []
    for item in new_list:
        period = item.get("period")
        seen.add(period)
        base = dict(stale_map.get(period, {}))
        base.update({k: v for k, v in item.items() if v is not None})
        merged.append(base)
    for period, item in stale_map.items():
        if period not in seen:
            merged.append(item)
    return sorted(merged, key=lambda x: x.get("period", ""))


@router.get("/{market}/{symbol}/forecasts")
# 10/분이던 것을 60/분으로 — 종목을 넘겨 보는 사람도 막혔다. 바깥에 나갈 때만 외부예산(forecasts 10/분)으로 센다
@limiter.limit("60/minute")
async def get_forecasts(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """컨센서스 추정치 — 연간/분기별 매출·EPS·영업이익·순이익·EBITDA·성장률
    in-memory → DB(한 번 읽어 나이로: 24시간 신선, 30일까지 지난 값) → 외부 API 순으로 조회해
    Render 재시작으로 메모리 캐시가 비워져도 데이터가 바로 사라지지 않게 한다.

    컨센서스가 없는 종목은 한 시간 '빈손 표시' 로 기억한다 — 예전엔 아무것도 안 담아 열 때마다 야후에 4번 물었다."""
    from app.models.stock import ForecastsCache
    from app.services.fundamentals.fundamentals_service import _db_읽기, _db_set
    ck = 컨센서스열쇠(symbol, market)
    if c := cache.get(ck):
        return c

    def _지금판(d) -> bool:
        # 국내만 판을 본다 — 해외는 받는 법이 그대로라 옛 것도 그대로 쓴다
        return market != "KR" or (isinstance(d, dict) and d.get("_판") == 컨센서스판)

    # DB 는 한 번만 읽는다(30일까지) — 예전엔 24시간·30일로 같은 줄을 두 번 읽었다
    담긴, 나이 = await DB에서(_db_읽기, ForecastsCache, symbol, market, 720)
    if 담긴 and _지금판(담긴) and 나이 <= 24:
        cache.set(ck, 담긴, 3600)
        return 담긴
    # 옛 판(네이버 컨센서스를 더하기 전)은 '지난 값' 으로 곧바로 내주지 않고 지금 다시 받는다 — 받은 것의 빈 칸만
    # 옛 판으로 메우고, 못 받으면 옛 판이라도 내준다(get_metrics_history 와 같은 길)
    옛판 = 담긴 if 담긴 and not _지금판(담긴) else None
    stale = (담긴 if _지금판(담긴) else None) or cache.get_stale(ck)
    빈값 = {"annual": [], "quarterly": []}
    if fetchcache.빈손인가(ck):
        return stale or 옛판 or 빈값         # 한 시간 안에 물어봤는데 컨센서스가 없었다(또는 1분 안에 실패)

    from app.core.느린모듈 import yf
    yf_sym = _resolve_kr_symbol(symbol, "KS") if market == "KR" else symbol
    # 네이버 종목 코드 — 국내 여섯 자리('005930', 새 코드는 '0000J0' 처럼 글자가 섞인다)만
    네이버코드 = symbol.split(".")[0].upper() if market == "KR" else ""
    if not re.fullmatch(r"[0-9A-Z]{6}", 네이버코드):
        네이버코드 = ""

    def _fetch():
        from app.core.executor import detail_executor

        # 4개 yfinance 속성을 병렬로 조회 (각각 별도 Ticker 인스턴스)
        def _get_ee():
            try:
                return yf.Ticker(yf_sym).earnings_estimate
            except Exception:
                return None

        def _get_re():
            try:
                return yf.Ticker(yf_sym).revenue_estimate
            except Exception:
                return None

        def _get_et():
            try:
                return yf.Ticker(yf_sym).eps_trend
            except Exception:
                return None

        def _get_ge():
            try:
                return yf.Ticker(yf_sym).growth_estimates
            except Exception:
                return None

        def _get_nv():
            """국내 — 네이버 연간 실적의 컨센서스 열. 못 받으면 None, 받았는데 추정이 없으면 []"""
            if not 네이버코드:
                return None
            from app.core.http import 공용_동기
            from app.services.market.price_fetcher import NAVER_HEADERS
            from app.services.screening.sources import NAVER_연간, 네이버_컨센서스_읽기
            try:
                r = 공용_동기("naver-finance", headers=NAVER_HEADERS, timeout=네이버_컨센서스_시한).get(
                    NAVER_연간.format(코드=네이버코드), headers=NAVER_HEADERS, timeout=네이버_컨센서스_시한)
                if r.status_code != 200:
                    return None
                return 네이버_컨센서스_읽기(r.json())
            except Exception:
                return None

        # with 블록은 종료 시 모든 작업 완료까지 대기해 result(timeout=) 효과를
        # 무력화한다. 그렇다고 요청마다 새 풀을 만들면 시한을 넘긴 작업의
        # 스레드가 그대로 쌓이므로(app/core/executor.py 참고), 크기가 정해진
        # 공용 풀에 얹고 시한만 지킨다.
        f_ee = detail_executor.submit(_get_ee)
        f_re = detail_executor.submit(_get_re)
        f_et = detail_executor.submit(_get_et)
        f_ge = detail_executor.submit(_get_ge)
        futs = [f_ee, f_re, f_et, f_ge]
        if 네이버코드:
            futs.append(detail_executor.submit(_get_nv))
        # 마감은 전체에 한 번(12초) — 하나씩 기다리면 다 늦을 때 4 × 12초를 붙들었다
        ee, re_, et, ge, *나머지 = 시한내결과들(futs, 12)
        nv = 나머지[0] if 나머지 else None
        if all(x is None for x in (ee, re_, et, ge)) and not nv:
            # 다 오류·시간 초과 — 컨센서스가 없는 종목이 아니라 못 받은 것이다(빈손 한 시간으로 굳히지 않는다)
            return {"annual": [], "quarterly": [], "_실패": True}

        annual: dict = {}
        quarterly: dict = {}

        def _upsert(store, period, **kwargs):
            if period not in store:
                store[period] = {"period": period, "type": "forecast"}
            for k, v in kwargs.items():
                if v is not None and store[period].get(k) is None:
                    store[period][k] = v

        # ── 네이버 컨센서스(국내) — 먼저 넣어 같은 해의 야후 값보다 앞선다 ──
        # 국내 증권사 추정의 평균이라 실적(회계 EPS)과 같은 기준이다. 야후는 빈 칸(EPS 최저·최고, 애널리스트 수 따위)만 채운다
        for 줄 in nv or []:
            _upsert(annual, 줄["period"], **{k: v for k, v in 줄.items() if k not in ("period", "type")})

        # ── earnings_estimate (EPS 추정, 연간+분기) ──────────
        try:
            if ee is not None and not ee.empty:
                for idx, row in ee.iterrows():
                    conv = _period_to_label(str(idx))
                    if conv is None:
                        continue
                    p, bucket = conv
                    store = quarterly if bucket == "quarterly" else annual
                    _upsert(store, p,
                        eps_est=_safe_float(row.get("avg") or row.get("Avg Estimate")),
                        eps_low=_safe_float(row.get("low") or row.get("Low Estimate")),
                        eps_high=_safe_float(row.get("high") or row.get("High Estimate")),
                        eps_analysts=_safe_float(row.get("numberOfAnalysts") or row.get("No. of Analysts")),
                    )
        except Exception:
            pass

        # ── revenue_estimate (매출 추정) ─────────────────────
        try:
            if re_ is not None and not re_.empty:
                for idx, row in re_.iterrows():
                    conv = _period_to_label(str(idx))
                    if conv is None:
                        continue
                    p, bucket = conv
                    store = quarterly if bucket == "quarterly" else annual
                    _upsert(store, p,
                        revenue_est=_safe_float(row.get("avg") or row.get("Avg Estimate")),
                        revenue_low=_safe_float(row.get("low") or row.get("Low Estimate")),
                        revenue_high=_safe_float(row.get("high") or row.get("High Estimate")),
                    )
        except Exception:
            pass

        # ── eps_trend (추정치 변화 추이) ─────────────────────
        try:
            if et is not None and not et.empty:
                for idx, row in et.iterrows():
                    conv = _period_to_label(str(idx))
                    if conv is None:
                        continue
                    p, bucket = conv
                    store = quarterly if bucket == "quarterly" else annual
                    _upsert(store, p,
                        eps_current=_safe_float(row.get("current")),
                        eps_7d_ago=_safe_float(row.get("7daysAgo")),
                        eps_30d_ago=_safe_float(row.get("30daysAgo")),
                        eps_90d_ago=_safe_float(row.get("90daysAgo")),
                    )
        except Exception:
            pass

        # ── growth_estimates (성장률 추정) ───────────────────
        try:
            if ge is not None and not ge.empty:
                for idx, row in ge.iterrows():
                    conv = _period_to_label(str(idx))
                    if conv is None:
                        continue
                    p, bucket = conv
                    store = quarterly if bucket == "quarterly" else annual
                    _upsert(store, p,
                        growth_est=_safe_float(row.get(yf_sym) or row.get("stock")),
                    )
        except Exception:
            pass

        return {
            "annual":    sorted(annual.values(),    key=lambda x: x["period"]),
            "quarterly": sorted(quarterly.values(), key=lambda x: x["period"]),
            "_판": 컨센서스판,
        }

    def _합치기(새것: dict, 지난것: dict | None) -> dict:
        if not 지난것:
            return 새것
        return {
            "annual":    _merge_forecast_lists(새것.get("annual", []),    지난것.get("annual", [])),
            "quarterly": _merge_forecast_lists(새것.get("quarterly", []), 지난것.get("quarterly", [])),
            "_판": 컨센서스판,
        }

    if stale:
        # 지난 값(30일 이내)이 있으면 그것으로 곧바로 답하고, 새로 받는 것은
        # 뒤에서 한다 — 투자의견(get_analyst)이 이미 이렇게 한다.
        #
        # 예전에는 지난 값을 들고도 야후 속성 네 개(각 12초 상한)를 다 받을
        # 때까지 기다렸다. 신선 기간이 하루라 대부분의 종목이 이 갈래로
        # 오는데, 그 대기가 투자의견 탭과 재무>밸류에이션을 여는 사람에게
        # 고스란히 붙었다. 컨센서스는 하루에 몇 번 바뀌는 값이 아니다.
        cache.set(ck, stale, 3600)
        # 바깥에 나가는 것만 예산을 센다 — 다 썼으면 지난 값만 주고 새로 받기는 건너뛴다
        if ck not in _컨센서스받는중 and 예산_쓰기(request, "forecasts", stale) is None:
            _컨센서스받는중.add(ck)

            async def _bg_forecasts():
                try:
                    받은것 = await _run(_fetch)
                    실패 = bool(받은것.pop("_실패", False))
                    # **새로 받은 것이 있을 때만** 담는다. 예전엔 못 받아도 지난 값과 합친 것(= 지난 값)을 새
                    # 시각으로 DB 에 다시 써서, 30일 된 지난 값이 '24시간 안의 신선한 값' 으로 둔갑했다
                    if 받은것.get("annual") or 받은것.get("quarterly"):
                        새것 = _합치기(받은것, stale)
                        cache.set(ck, 새것, 3600)
                        await DB에서(_db_set, ForecastsCache, symbol, market, 새것)
                    else:
                        fetchcache.빈손_표시(ck, 컨센서스_실패초 if 실패 else 컨센서스_빈손초)
                except Exception:
                    pass
                finally:
                    _컨센서스받는중.discard(ck)

            asyncio.get_running_loop().create_task(_bg_forecasts())
        return stale

    async def _받아_담기():
        try:
            result = await _run(_fetch)
        except Exception:
            result = {"annual": [], "quarterly": [], "_실패": True}
        실패 = bool(result.pop("_실패", False))
        if result.get("annual") or result.get("quarterly"):
            # 옛 판이 있었으면 이번에 빠진 칸만 그것으로 메운다(야후 하나가 시간을 넘겨도 지난 EPS 최저·최고는 남게)
            result = _합치기(result, 옛판)
            cache.set(ck, result, 3600)
            try:
                await DB에서(_db_set, ForecastsCache, symbol, market, result)
            except Exception:
                pass                          # 담기가 실패해도 받은 값은 내준다
            return result
        # 빈 결과는 '빈손 표시' 로만 — 한 시간(실패면 1분) 다시 안 묻는다. 옛 판이 있으면 그것이라도
        fetchcache.빈손_표시(ck, 컨센서스_실패초 if 실패 else 컨센서스_빈손초)
        return 옛판

    # 지난 값이 없다 — 누가 이미 받고 있으면 같이 기다리고(예산 안 씀), 아니면 예산을 쓴다(다 썼으면 429)
    if not 겹침.도는중인가(ck):
        예산_쓰기(request, "forecasts")
    return await 겹침.한번만(ck, _받아_담기) or 빈값
