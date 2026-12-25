"""
펀더멘털 & 재무제표 서비스
- DB 캐시 우선 조회 (신선 → stale → 외부 API)
- 결과를 DB에 저장하여 이후 즉시 응답 가능
- 스케줄러에서 배치 갱신 호출
"""
import asyncio
import logging
import math
from datetime import datetime

from app.core import external_budget as 외부예산
from app.core import fetchcache
from app.core.cache import cache
from app.core.config import settings
from app.core.fetchcache import 캐시_우선_비동기
from app.db.database import SessionLocal
from app.models.stock import FinancialsCache, FundamentalsCache

log = logging.getLogger(__name__)


# ── 캐시 열쇠 — 시장까지 넣는다 ───────────────────────────────
# 예전 열쇠는 `fund:{symbol}` · `financials:{symbol}` 이었다. 시장이 빠져 있어서 `/stocks/KR/AAPL/fundamentals` 를
# 한 번 부르면(야후에 'AAPL.KS' 로 물어 빈손이다) 그 결과가 미국 AAPL 의 자리에 담겼다 — 로그인도 필요 없는
# 오염이다(점검). DB 캐시는 처음부터 (종목, 시장) 으로 담았으므로 옛 값은 그대로 이어 쓴다(메모리만 새 열쇠).

def 지표열쇠(symbol: str, market: str) -> str:
    return f"fund:{market}:{symbol}"


def 재무열쇠(symbol: str, market: str) -> str:
    return f"financials:{market}:{symbol}"


#: 원천이 빈손이었을 때 다시 안 묻는 시간(초). 미국 재무 미스 한 번이 FMP 4번(무료 하루 250회)이라 재무는 길게,
#: 투자지표(네이버 1번 + 야후 1번)는 짧게 — 잠깐 막힌 것이 오래 굳지 않게
지표_빈손초 = 120
재무_빈손초 = 600

FUND_FRESH_H = 24    # 펀더멘털 신선 기준: 24시간
FUND_STALE_H = 720   # 30일까지는 stale로 사용
FIN_FRESH_H  = 6     # 재무제표 신선 기준: 6시간
FIN_STALE_H  = 168   # 7일까지는 stale로 사용
#: 담아 둔 재무제표의 판 — 받는 법이 바뀌어 예전 것이 틀렸으면 올린다. 판이 다른 것은 신선해도 다시 받는다(못 받으면
#: 그것이라도 보인다). 2: 야후 'Operating Revenue' — 1판은 매출이 전 종목 비어 있었다(사용자: "손익계산서에 매출이 안나옴").
#: 3: 되살린 총매출 — 2판은 쿠팡 매출이 실제의 76%, 비자가 1.3배, 필립모리스가 2.3배였다(yf_service.되살린_총매출)
#: 4: 부채비율 = 부채총계 ÷ 자본총계 — 3판은 '빌린 돈 ÷ 자본' 이라 스크리닝과 달랐다(3판은 고쳐서 쓴다 — 부채비율_고친기록)
재무판 = 4


# ── DB 읽기/쓰기 ──────────────────────────────────────────────

def _now():
    return datetime.utcnow()


async def 시세돈_장부인가(symbol: str, market: str) -> bool:
    """장부를 주가와 같은 돈(국내 원 · 미국 달러)으로 쓰는 회사가 확실한가 — 스크리닝 표가 아는 것으로. 모르면 아니라고 본다.

    'fin_fx' 를 같이 담기 전에 받아 둔 기록(재무제표·지표 추이·컨센서스·투자지표)은 금액이 어느 나라 돈인지 적혀 있지 않다.
    이런 회사 것만 그대로 쓰고 나머지는 다시 받는다 — TSMC 의 대만 달러에 '$' 를 붙여 보이지 않게."""
    if market != "US":
        return True                 # 국내는 해외 회사(코드가 9 로 시작)까지 야후가 원으로 주고, ETF 는 장부가 없다
    from app.services.screening import service as 스크리닝
    줄 = await _스크리닝(스크리닝.한종목, market, symbol) or {}
    if 돈 := 줄.get("_장부돈"):                                         # table.장부돈칸 — 야후 재무가 적어 준 돈
        return 돈 == "USD"
    return 줄.get("fin_currency") == "USD" and not 줄.get("fin_fx")     # fin_fx — 다른 돈을 달러로 바꿔 둔 줄


async def 쓸_기록(담긴: "dict | None", symbol: str, market: str) -> "dict | None":
    """담아 둔 기록이 어느 돈인지 알거나(fin_fx 칸이 있다) 시세 돈이 확실하면 그대로, 모르면 None"""
    if not 담긴 or "fin_fx" in 담긴 or await 시세돈_장부인가(symbol, market):
        return 담긴
    return None


async def _run(fn, *args):
    """블로킹 일을 이벤트 루프 밖 스레드풀에서 실행(스크리닝 표 읽기 등)"""
    return await asyncio.get_running_loop().run_in_executor(None, fn, *args)


async def _DB(fn, *args):
    """DB 읽기·쓰기는 DB 전용 풀에서 — 야후를 기다리는 스레드 뒤에 줄 서지 않게(core/executor.db_executor)"""
    from app.core.executor import db_executor
    return await asyncio.get_running_loop().run_in_executor(db_executor, fn, *args)


def _db_읽기(model, symbol: str, market: str, max_age_h: float) -> "tuple[dict | None, float | None]":
    """(담긴 것, 몇 시간 묵었나) — 한 번만 읽는다. 없거나 max_age_h 보다 묵었으면 (None, None).
    fetched_at 이 빈 줄은 나이 0 으로 본다(예전 규칙 그대로 — 신선한 것으로 썼다).

    예전에는 '신선한가' 와 '지난 것이라도 있나' 를 따로 물어, 메모리에 없을 때마다 DB 를 두 번 건넜다
    (Supabase 라 한 번이 네트워크 왕복이다). 한 번 읽고 나이로 가른다."""
    db = SessionLocal()
    try:
        row = db.query(model).filter(
            model.symbol == symbol,
            model.market == market,
        ).first()
        if not row or not row.data:
            return None, None
        if row.fetched_at is None:
            return row.data, 0.0
        나이 = (_now() - row.fetched_at).total_seconds() / 3600
        if 나이 > max_age_h:
            return None, None
        return row.data, max(0.0, 나이)
    except Exception as e:
        log.debug(f"DB 읽기 실패 {symbol}: {e}")
        return None, None
    finally:
        db.close()


def _db_get(model, symbol: str, market: str, max_age_h: float) -> dict | None:
    return _db_읽기(model, symbol, market, max_age_h)[0]


#: ON CONFLICT 로 못 쓰는 표(유니크 제약이 없다 — 아주 옛날에 만들어진 표) — 그 표만 예전 방식(읽고 고치기)으로
_한벌제약없음: set[str] = set()


def _한벌제약이_있나(model) -> bool:
    표 = model.__table__
    if 표.name in _한벌제약없음:
        return False
    from sqlalchemy import UniqueConstraint
    return any(isinstance(c, UniqueConstraint) and {col.name for col in c.columns} == {"symbol", "market"}
               for c in 표.constraints)


def _db_set(model, symbol: str, market: str, data: dict):
    """(종목, 시장) 한 줄을 넣거나 고친다 — 한 번의 INSERT … ON CONFLICT 로.

    예전에는 SELECT 로 찾아 보고 UPDATE(또는 INSERT)했다. 왕복이 둘이고, 두 요청이 같은 종목을 동시에 처음
    담으면 둘 다 '없다' 를 보고 INSERT 해 한쪽이 유니크 제약에 걸려 버려졌다. PostgreSQL·SQLite 모두
    ON CONFLICT 를 알아서 방언별로 쓴다. 표에 (symbol, market) 유니크 제약이 없으면 그 표만 예전 방식이다."""
    if not data:
        return
    db = SessionLocal()
    try:
        방언 = db.get_bind().dialect.name
        if 방언 in ("postgresql", "sqlite") and _한벌제약이_있나(model):
            if 방언 == "postgresql":
                from sqlalchemy.dialects.postgresql import insert as 넣기
            else:
                from sqlalchemy.dialects.sqlite import insert as 넣기
            지금 = _now()
            문 = 넣기(model.__table__).values(symbol=symbol, market=market, data=data, fetched_at=지금)
            문 = 문.on_conflict_do_update(index_elements=["symbol", "market"],
                                          set_={"data": 문.excluded.data, "fetched_at": 지금})
            try:
                db.execute(문)
                db.commit()
                return
            except Exception as e:
                # 유니크 제약이 실제 DB 에 없다(모델과 다르게 오래전에 만들어진 표) — 그 표만 예전 방식으로
                db.rollback()
                if "conflict" in str(e).lower() or "constraint" in str(e).lower():
                    _한벌제약없음.add(model.__table__.name)
                    log.warning("%s 에 (symbol, market) 유니크 제약이 없어 예전 방식으로 씁니다", model.__table__.name)
                else:
                    raise
        row = db.query(model).filter(
            model.symbol == symbol,
            model.market == market,
        ).first()
        if row:
            row.data = data
            row.fetched_at = _now()
        else:
            row = model(symbol=symbol, market=market, data=data, fetched_at=_now())
            db.add(row)
        db.commit()
    except Exception as e:
        db.rollback()
        log.debug(f"DB 저장 실패 {symbol}: {e}")
    finally:
        db.close()


def get_all_fund_symbols() -> list[tuple[str, str]]:
    """펀더멘털 DB 캐시에 저장된 모든 (symbol, market)"""
    db = SessionLocal()
    try:
        rows = db.query(FundamentalsCache.symbol, FundamentalsCache.market).all()
        return [(r.symbol, r.market) for r in rows]
    except Exception:
        return []
    finally:
        db.close()


# ── 외부 API Fetch 로직 ───────────────────────────────────────

async def _fetch_fund(symbol: str, market: str) -> dict:
    from app.services.market.yf_service import yf_service
    loop = asyncio.get_running_loop()

    if market == "KR":
        from app.services.market.price_fetcher import fetch_naver_stock
        code6 = symbol.replace(".KS", "").replace(".KQ", "")
        naver_fund: dict = {}
        try:
            naver = await asyncio.wait_for(fetch_naver_stock(code6), timeout=8)
            if naver:
                naver_fund = {
                    k: naver[k] for k in
                    ("per", "pbr", "eps", "bps", "dividend_yield", "week52_high", "week52_low", "market_cap",
                     "forward_per", "forward_eps")
                    if naver.get(k) is not None
                }
        except Exception:
            pass
        try:
            # 꼬리가 없으면 종목 목록에서 코스피·코스닥을 찾는다 — 늘 .KS 를 붙이면 코스닥은 야후가 빈손이다
            from app.services.market.yf_service.symbols import _resolve_kr_symbol
            yf_sym = symbol if symbol.endswith((".KS", ".KQ")) else _resolve_kr_symbol(code6, "KS")
            yf_fund = await asyncio.wait_for(
                loop.run_in_executor(None, yf_service.get_fundamentals, yf_sym, "KR"),
                timeout=15,
            )
        except Exception:
            yf_fund = {}
        return {**(yf_fund or {}), **naver_fund}

    # US / ETF
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(None, yf_service.get_fundamentals, symbol, market),
            timeout=20,
        ) or {}
    except Exception:
        return {}


async def _fetch_fin(symbol: str, market: str) -> dict:
    """원천에서 받은 재무제표에 지금 판(재무판)을 단다 — 담아 둔 것의 판을 읽을 때 견준다. fin_fx 는 금액을 시세 돈으로
    바꿨으면 원래 장부 돈('TWD')"""
    r = await _fetch_fin_원천(symbol, market)
    if r and (r.get("annual") or r.get("quarterly")):
        return {"fin_fx": None, **r, "_판": 재무판}
    return r


def _지금판(d) -> bool:
    return isinstance(d, dict) and d.get("_판") == 재무판


def 부채비율_고친기록(담긴: "dict | None", 옛판: int, 새판: int) -> "dict | None":
    """담아 둔 재무제표·지표 추이가 부채비율만 다른 바로 앞 판이면, 그 칸을 (자산총계 − 자본) ÷ 자본으로 고쳐 지금 판의 꼴로 낸다.
    다른 판이면 None. 부른 쪽은 이것을 '지난 값' 으로 쳐서 곧바로 보이고 뒤에서 새로 받는다 — 판만 올리면 배포한 날 종목을 처음 여는
    사람마다 야후를 기다린다"""
    if not isinstance(담긴, dict) or 담긴.get("_판") != 옛판:
        return None

    def 고친(r: dict) -> dict:
        r = {k: v for k, v in r.items() if k != "debt_ratio"}
        자산, 자본 = r.get("total_assets"), r.get("total_equity") or r.get("equity")
        if 자산 and 자본 and 자본 > 0:
            r["debt_ratio"] = round((자산 - 자본) / 자본 * 100, 2)
        return r
    return {**담긴, "_판": 새판, **{k: [고친(r) for r in 담긴.get(k) or []] for k in ("annual", "quarterly")}}


async def _fetch_fin_원천(symbol: str, market: str) -> dict:
    loop = asyncio.get_running_loop()

    # 국내는 곧장 야후로 간다. 예전엔 DART 에 해마다·분기마다 하나씩(많으면 22번) 먼저 물었는데, 운영에서 본 국내
    # 재무제표는 모두 야후 것이었다 — 답의 계정을 account_id 로 찾은 탓으로 보인다(잘 되는 일괄 조회는 account_nm 으로
    # 읽는다). 고쳐 쓰지 않고 뺐다: DART 주요계정에는 EBITDA·현금흐름이 없어 표가 오히려 빈다. 종목을 처음 열 때마다
    # 기다리기만 하던 자리다. 야후가 빈 종목은 get_financials 의 일괄 원천(DART → 네이버)이 채운다
    if market != "KR" and settings.FMP_API_KEY:
        from app.services.fundamentals.fmp_service import fmp_service
        try:
            r = await asyncio.wait_for(
                loop.run_in_executor(None, _fmp_재무, fmp_service, symbol, market), timeout=15
            )
            if r and (r.get("annual") or r.get("quarterly")):
                return r
        except Exception:
            pass

    return await _yf_financials(symbol, market)


def _fmp_재무(fmp_service, symbol: str, market: str) -> dict:
    """FMP 재무제표를 시세 돈으로 — FMP 도 회사 장부의 돈 그대로 준다(줄마다 '돈' 칸)"""
    from app.services.market import yahoo_financials as 야후재무
    r = fmp_service.get_financials(symbol) or {}
    답 = {k: [dict(줄) for 줄 in r.get(k) or ()] for k in ("annual", "quarterly")}
    돈들 = {줄.get("period"): 줄.pop("돈", None) for 줄 in (*답["annual"], *답["quarterly"])}
    return 야후재무.시세돈으로(답, 돈들, 야후재무.시세돈(market))


async def _yf_financials(symbol: str, market: str) -> dict:
    from app.services.market import yahoo_financials as 야후재무
    from app.services.market.yf_service.income import 야후손익
    from app.services.market.yf_service.symbols import _resolve_kr_symbol
    yf_sym = _resolve_kr_symbol(symbol, "KS") if market == "KR" else symbol

    def _fetch():
        표 = 야후재무.여섯표(yf_sym)          # 지표 추이(metrics-history)와 한 벌을 나눠 쓴다
        result = {"annual": [], "quarterly": []}
        돈들: dict = {}                       # 기간 → 장부 돈(TSMC 'TWD')

        def sv(df, row, col):
            try:
                v = df.loc[row, col]
                f = float(v)
                return int(f) if not (math.isnan(f) or math.isinf(f)) else None
            except Exception:
                return None

        pairs = [
            ("financials", "cashflow", "balance_sheet", "annual"),
            ("quarterly_financials", "quarterly_cashflow", "quarterly_balance_sheet", "quarterly"),
        ]
        for (fa, ca, ba, key) in pairs:
            try:
                fin, cf, bal = 표[fa], 표[ca], 표[ba]
                if fin.empty:
                    continue
                돈들.update(getattr(fin, "돈", {}))
                rows = []
                for col in fin.columns:
                    period = str(col)[:10]
                    # 줄 이름은 야후가 바꾼다 — 'Total Revenue' 가 'Operating Revenue' 가 되어 매출이 전 종목 비었다.
                    # 바뀐 이름까지 한 곳(yf_service.야후줄)에서 찾는다
                    손익 = 야후손익(fin, col)

                    def 정수(v):
                        return int(v) if v is not None else None
                    rd = {
                        "period":       period,
                        "revenue":      정수(손익["매출"]),
                        "op_income":    정수(손익["영업이익"] if 손익["영업이익"] is not None else 손익["EBIT"]),
                        "net_income":   정수(손익["순이익"]),
                        "gross_profit": 정수(손익["매출총이익"]),
                        "ebit":         정수(손익["EBIT"]),
                        "ebitda":       정수(손익["EBITDA"]),
                        "eps":          손익["EPS"],
                    }
                    if col in cf.columns:
                        rd["operating_cf"] = sv(cf, "Operating Cash Flow", col)
                        rd["investing_cf"] = sv(cf, "Investing Cash Flow", col)
                        rd["financing_cf"] = sv(cf, "Financing Cash Flow", col)
                        rd["capex"]         = sv(cf, "Capital Expenditure", col)
                        fcf, cap = rd.get("operating_cf"), rd.get("capex")
                        rd["free_cf"] = (fcf + cap) if fcf and cap else None
                    if col in bal.columns:
                        rd["total_debt"]   = sv(bal, "Total Debt", col)
                        rd["total_equity"] = sv(bal, "Stockholders Equity", col) or sv(bal, "Common Stock Equity", col)
                        rd["total_assets"] = sv(bal, "Total Assets", col)
                        rd["total_liabilities"] = sv(bal, "Total Liabilities Net Minority Interest", col)
                        rd["debt_ratio"]   = 야후재무.부채비율(bal, col, market)
                        rd["cash"]         = sv(bal, "Cash And Cash Equivalents", col) or \
                                              sv(bal, "Cash Cash Equivalents And Short Term Investments", col)
                    rev = rd.get("revenue")
                    if rev:
                        if rd.get("gross_profit"):
                            rd["gross_margin"] = round(rd["gross_profit"] / rev * 100, 2)
                        if rd.get("op_income"):
                            rd["op_margin"] = round(rd["op_income"] / rev * 100, 2)
                        if rd.get("net_income"):
                            rd["net_margin"] = round(rd["net_income"] / rev * 100, 2)
                    # 펀더멘털 API(yfinance .info)에 returnOnAssets·returnOnEquity 가
                    # 없는 종목(특히 국내 종목)을 위한 재무제표 기반 자체 계산
                    if rd.get("net_income") is not None and rd.get("total_assets"):
                        rd["roa"] = round(rd["net_income"] / rd["total_assets"] * 100, 2)
                    if rd.get("net_income") is not None and rd.get("total_equity"):
                        rd["roe"] = round(rd["net_income"] / rd["total_equity"] * 100, 2)
                    rows.append(rd)
                result[key] = sorted(rows, key=lambda x: x["period"])
            except Exception:
                pass
        return 야후재무.시세돈으로(result, 돈들, 야후재무.시세돈(market))

    try:
        return await asyncio.wait_for(
            asyncio.get_running_loop().run_in_executor(None, _fetch), timeout=30
        )
    except Exception:
        return {"annual": [], "quarterly": []}


# ── 스크리닝 표와 잇기 ────────────────────────────────────────
# 종목 상세는 종목별 원천(야후·네이버·핀허브)만 보고, 스크리닝은 전 종목 일괄 원천(SEC·DART 일괄·KRX·네이버 …)을
# 본다. 운영에서는 야후 상세가 막혀, 스크리닝에는 매출·순이익·PER 이 있는 종목이 상세에서는 비었고(사용자: "스크리닝이랑
# 재무제표가 같이 연동되야하는 거 아니야?"), 둘 다 있어도 원천마다 셈이 달라 같은 회사의 예상 PER 이 한쪽은 32배, 한쪽은
# 37배였다. 그래서 뜻이 갈리는 지표는 표의 것을 먼저 쓰고(표의_지표), 나머지는 빈 칸만 채운다.
# 캐시에는 넣지 않는다(읽을 때마다 지금의 스크리닝 표로) — 종목별 원천은 다음에 다시 받아 본다.

#: 투자지표 칸 ← 스크리닝 표의 칸
_표에서 = {
    "per": "per", "forward_per": "forward_per", "pbr": "pbr", "peg": "peg_ratio", "psr": "ps_ratio",
    "ev_ebitda": "ev_ebitda", "roe": "roe", "roa": "roa", "op_margin": "operating_margin",
    "net_margin": "profit_margin", "eps": "eps", "forward_eps": "forward_eps", "dividend_yield": "dividend_yield",
    "debt_ratio": "debt_ratio", "current_ratio": "current_ratio", "beta": "beta", "week52_high": "high_52w",
    "week52_low": "low_52w", "market_cap": "market_cap", "sector": "sector", "industry": "industry",
}


#: 종목 화면도 표의 것을 먼저 쓰는 칸(시장마다). 표에 값이 있으면 언제나 —
#:   예상 PER·EPS       원천마다 내다보는 해가 다르다(네이버 올해 · 야후 내년 · 핀허브는 그 사이)
#:   베타               야후는 국내 종목도 미국 지수와 견준다(표는 코스피). 해외도 원천마다 견준 기간이 다르다
#:   해외의 PBR·배당    핀허브는 지난 분기·회계연도 말의 시세로 나눈 값이다. ETF 의 배당은 야후 요약의 것이 묵은 곳이 많다
_표가_먼저 = {"US": ("forward_eps", "forward_per", "beta", "pbr", "dividend_yield"),
          "KR": ("forward_eps", "forward_per", "beta"), "ETF": ("per", "beta", "dividend_yield")}
#: 표가 최근 1년 실적으로 낸 줄이면(table.최근칸) 이것들도 — 핀허브는 회사 전체의 시가총액을 상장사 몫의 순이익으로 나눠
#: 인터랙티브브로커스가 118배였다(스크리닝 31배). 지난 회계연도로 낸 줄이면 종목별 원천이 더 새것이다 — 다만 EPS 가 야후 호가의 최근
#: 1년 것이면(table.호가이익칸) EPS·PER 은 표의 것이다. 국내의 PER·PBR·EPS·배당은 두 화면 다 네이버의 것이라 여기 없다
_최근이면_표가_먼저 = {
    "US": ("eps", "per", "psr", "ev_ebitda", "roe", "roa", "op_margin", "net_margin", "current_ratio"),
    "KR": ("psr", "ev_ebitda", "roe", "roa", "op_margin", "net_margin", "current_ratio")}
#: 시세로 나눈 배수 — 표를 지은 때의 시세로 낸 것을 지금 시세로 맞춘다
_시세배수 = ("per", "forward_per", "pbr", "psr", "peg")
#: 0 이하면 '셀 수 없다'(적자·자본잠식)인 배수 — 화면에는 빈칸으로(스크리닝 표의 columns.배수칸 과 같은 규칙). 퀀트는 그대로 본다
_화면배수 = ("per", "forward_per", "pbr", "peg", "ev_ebitda")
#: 자본이 0 이하면 뜻이 없는 칸 — 적자를 마이너스 자본으로 나눈 ROE 는 플러스가 된다
_자본으로_나눈칸 = ("roe", "pbr", "debt_ratio")


def 표의_지표(줄: dict, 갈래: str, 가격: "float | None" = None) -> "tuple[dict, dict]":
    """스크리닝 표의 한 줄(service.한종목) → (종목별 원천보다 먼저 쓰는 칸들, 그 밖의 칸들 — 빈 칸만 채운다).
    갈래 — 어느 표의 줄인가(US·KR·ETF), 가격 — 지금 시세(알면 배수를 거기 맞춘다).

    먼저 쓰는 칸이 None 이면 '없다' 는 뜻이라 원천의 것도 지운다 — 적자 회사의 PER, 이익이 줄어든 회사의 PEG(야후의 국내 PEG 는
    지난 회계연도 EPS 로 낸 것이라 삼성에스디에스가 626배였다), 자본잠식인 회사의 ROE·PBR·부채비율(맥도날드 ROE 95%), 채권·원자재
    ETF 의 PER"""
    from app.services.screening.table import (
        틀린PER,
        달수칸,
        물음칸,
        받은정보,
        배수_가림,
        베타달수,
        이익없음,
        잠식칸,
        최근칸,
        호가이익칸,
    )
    최근, 보일 = bool(줄.get(최근칸)), 배수_가림(줄)
    값 = {칸: 보일.get(표칸) for 칸, 표칸 in _표에서.items() if 줄.get(표칸) is not None}
    for 배수, 주당 in (("per", "eps"), ("forward_per", "forward_eps")):
        if 주당 in 값 and 값[주당] <= 0:
            값.setdefault(배수, None)
    표가격 = 줄.get("price")
    if 가격 and 표가격 and 0.5 < (배 := 가격 / 표가격) < 2:             # 그 밖은 주식을 나눴거나 합친 것이다
        값.update({칸: round(값[칸] * 배, 2) for 칸 in _시세배수 if 값.get(칸)})
        if 값.get("dividend_yield"):
            값["dividend_yield"] = round(값["dividend_yield"] / 배, 2)
    먼저칸 = {*_표가_먼저.get(갈래, ()), *(_최근이면_표가_먼저.get(갈래, ()) if 최근 else ())}
    if 줄.get(호가이익칸):
        먼저칸.update(("eps", "per"))
    if 줄.get(잠식칸):
        값.update(dict.fromkeys(_자본으로_나눈칸))
        먼저칸.update(_자본으로_나눈칸)
    if 갈래 == "ETF" and int(줄.get(물음칸) or 0) & (받은정보 | 틀린PER | 이익없음):
        값.setdefault("per", None)
    if 0 < (줄.get(달수칸) or 0) < 베타달수:
        값.setdefault("beta", None)                         # 상장한 지 1년이 안 됐다 — 야후는 다섯 달 치로도 적는다(SK하이닉스 ADR 2.48)
    if 갈래 == "KR" or (갈래 == "US" and 최근):
        값.setdefault("peg", None)
        먼저칸.add("peg")
    return {k: v for k, v in 값.items() if k in 먼저칸}, {k: v for k, v in 값.items() if k not in 먼저칸}


def 표로_채운_지표(지표: dict, 줄: dict | None, market: str = "", 가격: "float | None" = None) -> dict:
    """투자지표에 스크리닝 표의 한 줄을 이은 새 dict — 같은 회사의 같은 지표가 메뉴마다 다르지 않게(사용자: "메뉴마다 연동좀해줘").
    표가 먼저인 칸(표의_지표)은 덮고 나머지는 빈 칸만 채운다. 적자 회사의 0 이하인 배수는 채우지 않는다(퀀트는 표를 따로 본다)"""
    if not 줄:
        return 지표
    먼저, 나머지 = 표의_지표(줄, market, 가격)
    out = {**지표, **먼저}
    return {**out, **{k: v for k, v in 나머지.items() if v is not None and out.get(k) is None}}


def 배수_화면용(지표: dict) -> dict:
    """화면에 보낼 투자지표 — 0 이하인 배수와, 자본이 마이너스인 회사의 ROE·부채비율을 비운 새 dict. 네이버·야후는 예상이 적자인 회사의
    예상 PER 을 −799배로 준다"""
    def 수(k: str) -> float:
        return v if isinstance(v := 지표.get(k), (int, float)) else 1.0
    뺄것 = {k: None for k in _화면배수 if 수(k) <= 0}
    if min(수("pbr"), 수("bps"), 수("debt_ratio")) < 0:
        뺄것.update({k: None for k in _자본으로_나눈칸 if 지표.get(k) is not None})
    return {**지표, **뺄것} if 뺄것 else 지표


def 일괄_재무(시장: str, 줄: dict | None) -> dict:
    """스크리닝의 연간 재무 원천 한 줄(service.재무_원천줄) → 재무제표 탭의 연간 표. 원천에 있는 만큼만 —
    매출·EPS 는 해마다(미국 네 해·국내 매출 세 해), 순이익·영업이익은 그해와 지난해, 현금흐름·재무상태는 그해만.
    성장률은 metrics-history 의 _add_growth 와 같은 식"""
    빈 = {"annual": [], "quarterly": []}
    if not 줄:
        return 빈
    해들 = {int(k.split("@", 1)[1]) for k in 줄 if "@" in k and k.split("@", 1)[1].isdigit()}
    끝 = int(줄["_끝해"]) if 줄.get("_끝해") else max(해들, default=0)
    if not 끝:
        return 빈
    해들 = sorted(해들 | {끝})
    순이익칸 = "earnings" if 시장 == "US" else "net_income"
    rows: list[dict] = []
    for 해 in 해들:
        r: dict = {"period": str(해), "revenue": 줄.get(f"rev@{해}"), "eps": 줄.get(f"eps@{해}")}
        if 해 == 끝:
            if r["revenue"] is None:
                r["revenue"] = 줄.get("revenue")
            r.update(net_income=줄.get(순이익칸), op_income=줄.get("op_income"), total_assets=줄.get("assets"),
                     total_equity=줄.get("equity"), total_liabilities=줄.get("liabilities"),
                     operating_cf=줄.get("ocf"))
            if 줄.get("capex") is not None:
                r["capex"] = -abs(줄["capex"])                  # 야후·FMP 처럼 나간 돈은 음수
                if r["operating_cf"] is not None:
                    r["free_cf"] = r["operating_cf"] - abs(줄["capex"])
        elif 해 == 끝 - 1:
            r.update(net_income=줄.get(f"{순이익칸}_prev"), op_income=줄.get("op_income_prev"))
        매출, 영업, 순, 자본 = r.get("revenue"), r.get("op_income"), r.get("net_income"), r.get("total_equity")
        if 매출:
            if 영업 is not None:
                r["op_margin"] = round(영업 / 매출 * 100, 2)
            if 순 is not None:
                r["net_margin"] = round(순 / 매출 * 100, 2)
        if 자본:
            if r.get("total_liabilities") is not None:
                r["debt_ratio"] = round(r["total_liabilities"] / 자본 * 100, 2)
            if 순 is not None:
                r["roe"] = round(순 / 자본 * 100, 2)
        if r.get("total_assets") and 순 is not None:
            r["roa"] = round(순 / r["total_assets"] * 100, 2)
        rows.append({k: v for k, v in r.items() if v is not None})
    for 앞, 뒤 in zip(rows, rows[1:]):
        if int(뒤["period"]) - int(앞["period"]) != 1:
            continue                                            # 가운데 해가 비면 두 해 성장이 '전년 대비' 가 된다
        for 칸, 성장칸 in (("revenue", "revenue_growth"), ("op_income", "op_income_growth"),
                         ("net_income", "net_income_growth"), ("eps", "eps_growth")):
            cv, pv = 뒤.get(칸), 앞.get(칸)
            if cv and pv:
                뒤[성장칸] = round((cv - pv) / abs(pv) * 100, 2)
    rows = [r for r in rows if len(r) > 1]
    출처 = 줄.get("_출처") or ("SEC" if 시장 == "US" else "DART")
    # 해외 회사의 SEC 값은 이미 지금 환율로 달러다(sources.미국_SEC) — 원래 장부 돈을 같이 알린다
    return {"annual": rows, "quarterly": [], "source": 출처, "fin_fx": 줄.get("fin_fx")} if rows else 빈


async def _스크리닝(fn, *args):
    """스크리닝 쪽 읽기 — 실패하면 None(상세 화면을 그 때문에 깨지 않는다)"""
    try:
        return await _run(fn, *args)
    except Exception as e:
        log.debug("스크리닝 원천 읽기 실패: %s", type(e).__name__)
        return None


# ── 공개 API: 캐시 계층 통합 ──────────────────────────────────

def _바깥에_물어도_되나(symbol: str, market: str) -> bool:
    """상장 목록에 **없다고 확실한** 종목은 바깥에 묻지 않는다(ticker_service.상장됐나 — 모르면 묻는다)"""
    try:
        from app.services.listings.ticker_service import 상장됐나
        return 상장됐나(symbol, market) is not False
    except Exception:
        return True


#: 처음 여는 종목이라 보여 줄 것이 아무것도 없을 때, 화면이 받아 오기를 기다리는 상한(초). 퀀트 점수·가치 위치와 같다.
#: 예전엔 4초(fetchcache.WAIT_SEC)에 빈 표를 줬는데 화면은 그것을 15분 동안 그대로 믿었다. 운영에서 재 보니 처음 여는
#: 종목의 재무제표가 3.5~3.8초(안정된 서버), 막 뜬 서버에서는 7초였다 — 4초는 늘 아슬아슬했다
화면_기다림 = 15


def _겹치면(기다림: "float | None", 지난) -> float:
    """남이 이미 받는 중일 때 기다려 줄 초. 부른 쪽이 정했으면 그대로. 화면이면 지난 값이 있을 때는 곧바로 그것을,
    없으면 혼자 받을 때와 같은 4초 — 예전엔 0초라, 종목을 열면 상세가 뒤에서 지표를 받기 시작하고 곧이어 화면이
    같은 것을 물으면 늘 빈손이었다"""
    if 기다림 is not None:
        return 기다림
    return 0 if 지난 is not None else fetchcache.WAIT_SEC


async def _마저_기다리기(ck: str, 기다림: "float | None") -> "dict | None":
    """화면 상한(4초)이 지났고 대신 보여 줄 것도 없다 — 아직 받는 중이면 화면_기다림 까지 마저 기다린다"""
    if 기다림 is not None or not fetchcache.받는중인가(ck):
        return None
    return await fetchcache.끝나기를_기다려(ck, 화면_기다림 - fetchcache.WAIT_SEC)


async def get_fundamentals(symbol: str, market: str, 기다림: "float | None" = None, 바깥허락=None) -> dict:
    """투자지표 — 종목별 원천(_투자지표)에 스크리닝 표의 같은 종목 값을 이어서(표로_채운_지표).

    바깥허락 — 캐시(메모리·DB)에 없어 바깥에 물어야 할 때 한 번 부르는 것(요청의 바깥 조회 예산, core/external_budget).
    거짓을 주면 지난 값이 있으면 그것을, 없으면 외부예산.예산다씀 을 낸다."""
    from app.services.screening import service as 스크리닝
    지표 = await _투자지표(symbol, market, 기다림, 바깥허락)
    표줄 = await _스크리닝(스크리닝.한종목, market, symbol)
    if not 지표 and not 표줄:
        지표 = await _마저_기다리기(지표열쇠(symbol, market), 기다림) or 지표
    return 표로_채운_지표(지표, 표줄, market)


async def get_financials(symbol: str, market: str, 기다림: "float | None" = None, 바깥허락=None) -> dict:
    """재무제표 — 종목별 원천(_재무제표)이 비면 스크리닝과 같은 연간 재무 원천(미국 SEC · 국내 DART → 네이버)으로"""
    r = await _재무제표(symbol, market, 기다림, 바깥허락)
    if r and (r.get("annual") or r.get("quarterly")):
        return r
    from app.services.screening import service as 스크리닝
    줄 = await _스크리닝(스크리닝.재무_원천줄, market, symbol)
    일괄 = 일괄_재무(market, 줄)
    if 일괄["annual"] and market == "US":
        # 스크리닝처럼 해마다 EPS 도 시세 1주(ADR·B 주)로 — 안 맞추면 TSMC 의 EPS 가 스크리닝(ADR)과 다섯 배 다르다
        배율 = 시세주_배율(줄, await _스크리닝(스크리닝.한종목, market, symbol))
        if 배율:
            for 해 in 일괄["annual"]:
                if 해.get("eps") is not None:
                    해["eps"] = round(해["eps"] * 배율, 2)
    if 일괄["annual"]:
        return 일괄
    return await _마저_기다리기(재무열쇠(symbol, market), 기다림) or r


def 시세주_배율(줄: dict | None, 표줄: dict | None) -> float | None:
    """SEC 의 장부 EPS 를 시세 1주로 맞출 배율 — 스크리닝 표(table._시세주_EPS)와 같은 기준. 해외 상장사(원주 EPS)이거나
    시세 ÷ EPS 가 시가총액 ÷ 순이익과 EPS_어긋남 배 넘게 다르면(다른 종류 주식) 순이익 × 시세 ÷ 시가총액 ÷ 장부 EPS.
    맞출 필요가 없거나 알 수 없으면 None"""
    from app.services.screening.table import EPS_어긋남
    eps, 순이익 = (줄 or {}).get("eps"), (줄 or {}).get("earnings")
    가격, 시총 = (표줄 or {}).get("price"), (표줄 or {}).get("market_cap")
    if not eps or 순이익 is None or not 가격 or not 시총 or 시총 <= 0:
        return None
    몫 = 가격 * 순이익 / 시총
    if not 몫 or (몫 > 0) != (eps > 0):
        return None
    견줌 = eps / 몫
    if not (줄 or {}).get("foreign") and 1 / EPS_어긋남 <= 견줌 <= EPS_어긋남:
        return None
    return 몫 / eps


def _예산_확인(ck: str, 바깥허락) -> "object":
    """바깥에 물으려는 참이다 — 예산을 본다. 돌려주는 것:
      · None — 물어도 된다(예산을 썼거나, 셀 필요가 없다)
      · 지난 값 — 예산을 다 썼지만 지난 값이 있다(그것을 준다)
    둘 다 아니면 외부예산.예산다씀 을 낸다(라우트가 429 로 바꾼다).

    빈손 표시가 있거나 남이 이미 받는 중이면 이번 요청은 바깥에 안 나가므로 세지 않는다."""
    if 바깥허락 is None or fetchcache.빈손인가(ck) or fetchcache.받는중인가(ck):
        return None
    if 바깥허락():
        return None
    지난 = cache.get_stale(ck)
    if 지난 is not None:
        return 지난
    raise 바깥허락.다씀() if hasattr(바깥허락, "다씀") else 외부예산.예산다씀()


async def _투자지표(symbol: str, market: str, 기다림: "float | None" = None, 바깥허락=None) -> dict:
    """in-memory → DB(한 번 읽어 나이로: 신선 / 지난 것+bg갱신) → 외부 API fetch

    `기다림` — 아무 데도 없을 때 받아 오기를(남이 받는 중이면 그것을) 기다려 주는 상한(초).
    안 주면 화면이 부른 것 — 화면 상한(fetchcache.WAIT_SEC)만 기다린다(남이 받는 중이어도 같다, _겹치면)."""
    ck = 지표열쇠(symbol, market)

    if fresh := cache.get(ck):
        return fresh

    from app.services.market.yf_service.quotes import 지표가_왔나
    담긴, 나이 = await _DB(_db_읽기, FundamentalsCache, symbol, market, FUND_STALE_H)
    if not 지표가_왔나(담긴):
        담긴 = None                 # 야후가 막혔을 때 빈 답을 담아 둔 기록 — 없는 것으로 치고 다시 받는다
    if 담긴 and "debt_ratio" in 담긴:
        담긴 = {k: v for k, v in 담긴.items() if k != "debt_ratio"}      # 옛 기록의 야후 것 — '빌린 돈 ÷ 자본' 이라 뜻이 다르다
    담긴 = await 쓸_기록(담긴, symbol, market)
    if 담긴 and market != "KR" and "fin_fx" not in 담긴:
        담긴 = {**담긴, "dividend_yield": None}     # 0.3% 아래 배당을 100배로 적던 때의 기록 — 스크리닝 표의 값이 채운다
    if 담긴 and 나이 <= FUND_FRESH_H:
        cache.set(ck, 담긴, 86400)
        return 담긴
    if 담긴:
        cache.set(ck, 담긴, 3600)
        # 지난 값으로 답하고 새것은 뒤에서 — 예산이 없으면 뒤에서 받지도 않는다(지난 값이면 충분하다)
        if 바깥허락 is None or 바깥허락():
            asyncio.create_task(_bg_fund(symbol, market))
        return 담긴

    """여기서부터가 '아무 데도 없다' 인 자리다.

    예전에는 곧장 _fetch_fund 를 불렀다. 성공하면 담아 두니 두 번째부터
    빠른데, **실패하면 아무것도 안 담았다**. 원천이 죽어 있는 동안은
    요청마다 처음부터 다시 받으러 갔다 — 서버를 띄워 재 보니 재무제표가
    첫 요청 5.4초, 두 번째 2.6초였다. 캐시가 있는데 안 빨라진다.

    겹침도 안 막았다. 종목 상세는 탭 예닐곱 개가 한꺼번에 열리는
    화면이라, 같은 종목을 동시에 여러 번 받고 있었다."""
    if not _바깥에_물어도_되나(symbol, market):
        return cache.get_stale(ck) or {}            # 상장 목록에 없는 종목 — 바깥에 안 묻는다
    if (지난 := _예산_확인(ck, 바깥허락)) is not None:
        return 지난

    async def _담기(r):
        cache.set(ck, r, 86400)
        await _DB(_db_set, FundamentalsCache, symbol, market, r)

    지난 = cache.get_stale(ck)
    return await 캐시_우선_비동기(
        ck, lambda: _fetch_fund(symbol, market), {}, miss_ttl=지표_빈손초,
        지난값=지난, 담기=_담기, 대기=기다림, 겹치면_기다림=_겹치면(기다림, 지난))


async def _재무제표(symbol: str, market: str, 기다림: "float | None" = None, 바깥허락=None) -> dict:
    """in-memory → DB(한 번 읽어 나이로) → 외부 API fetch — `기다림` 은 _투자지표 와 같다"""
    ck = 재무열쇠(symbol, market)
    빈표 = {"annual": [], "quarterly": []}

    if (fresh := cache.get(ck)) and _지금판(fresh):
        return fresh

    담긴, 나이 = await _DB(_db_읽기, FinancialsCache, symbol, market, FIN_STALE_H)
    담긴 = await 쓸_기록(담긴, symbol, market)
    if (고친것 := 부채비율_고친기록(담긴, 3, 재무판)) is not None:
        담긴, 나이 = 고친것, FIN_STALE_H
    if 담긴 and _지금판(담긴) and 나이 <= FIN_FRESH_H:
        cache.set(ck, 담긴, 3600)
        return 담긴
    if 담긴 and _지금판(담긴):
        cache.set(ck, 담긴, 1800)
        if 바깥허락 is None or 바깥허락():
            asyncio.create_task(_bg_fin(symbol, market))
        return 담긴
    # 옛 판(받는 법이 바뀌기 전에 담은 것) — 신선해도 다시 받는다. 못 받으면 그것이라도 보인다
    옛판 = 담긴

    if not _바깥에_물어도_되나(symbol, market):
        return cache.get_stale(ck) or 옛판 or 빈표   # 상장 목록에 없는 종목 — 바깥에 안 묻는다
    if (지난 := _예산_확인(ck, 바깥허락)) is not None:
        return 지난

    # 재무제표는 '틀은 왔는데 속이 빈' 응답이 흔하다. 그런 것을 성공으로
    # 담으면 빈 표가 한 시간 굳으므로, 여기서 미리 빈손으로 바꾼다.
    async def _받기():
        r = await _fetch_fin(symbol, market)
        return r if r and (r.get("annual") or r.get("quarterly")) else None

    async def _담기(r):
        cache.set(ck, r, 3600)
        await _DB(_db_set, FinancialsCache, symbol, market, r)

    지난 = cache.get_stale(ck) or 옛판
    return await 캐시_우선_비동기(
        ck, _받기, 빈표, miss_ttl=재무_빈손초,
        지난값=지난, 담기=_담기, 대기=기다림, 겹치면_기다림=_겹치면(기다림, 지난))


async def _bg_fund(symbol: str, market: str):
    try:
        r = await _fetch_fund(symbol, market)
        if r:
            cache.set(지표열쇠(symbol, market), r, 86400)
            await _DB(_db_set, FundamentalsCache, symbol, market, r)
    except Exception:
        pass


async def _bg_fin(symbol: str, market: str):
    try:
        r = await _fetch_fin(symbol, market)
        if r and (r.get("annual") or r.get("quarterly")):
            cache.set(재무열쇠(symbol, market), r, 3600)
            await _DB(_db_set, FinancialsCache, symbol, market, r)
    except Exception:
        pass


# ── 배치 갱신 (스케줄러 호출) ─────────────────────────────────

async def batch_refresh(symbols: list[tuple[str, str]]):
    """(symbol, market) 목록을 순차 갱신 (rate limit 고려 0.8s 간격)"""
    ok_fund = ok_fin = 0
    for symbol, market in symbols:
        # 펀더멘털
        try:
            r = await _fetch_fund(symbol, market)
            if r:
                await _DB(_db_set, FundamentalsCache, symbol, market, r)
                cache.set(지표열쇠(symbol, market), r, 86400)
                ok_fund += 1
        except Exception as e:
            log.debug(f"배치 펀더멘털 실패 {symbol}: {e}")
        await asyncio.sleep(0.8)

        # 재무제표
        try:
            r = await _fetch_fin(symbol, market)
            if r and (r.get("annual") or r.get("quarterly")):
                await _DB(_db_set, FinancialsCache, symbol, market, r)
                cache.set(재무열쇠(symbol, market), r, 3600)
                ok_fin += 1
        except Exception as e:
            log.debug(f"배치 재무제표 실패 {symbol}: {e}")
        await asyncio.sleep(0.8)

    log.info(f"배치 갱신 완료 — 펀더멘털 {ok_fund}개 · 재무제표 {ok_fin}개 / 전체 {len(symbols)}개")
    return ok_fund, ok_fin
