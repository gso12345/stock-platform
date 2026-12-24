"""실적과 투자의견.

원래 stocks.py 한 파일에 있던 것을 탭 단위로 가른 조각이다.
공용 폴백·시한 처리는 _common 에 있다.

── 캐시 열쇠에 시장을 넣는다 ────────────────────────────────────
예전 열쇠는 `earnings:{symbol}` · `analyst:v3:{symbol}` 이었다. 로그인 없이 `/stocks/KR/AAPL/earnings` 를 한 번
부르면(야후에 'AAPL.KS' 로 물어 빈손이다) 그 빈 결과가 미국 AAPL 의 자리에 한 시간 담겼다(점검). 이제 열쇠에
시장을 넣고(실적열쇠·투자의견열쇠), **빈 결과는 '빈손 표시' 로만** 기억한다 — 좋은 값을 빈 것이 덮지 못한다.
DB 캐시는 처음부터 (종목, 시장) 으로 담았으므로 옛 값을 그대로 이어 쓴다.
"""
import asyncio
import re
from datetime import date
from typing import Literal

from fastapi import Path, Request

from app.core import fetchcache
from app.core.cache import cache
from app.core.utils import safe_float as _safe_float
from app.services.fundamentals.fundamentals_service import 지표열쇠
from app.services.market.finnhub_service import finnhub_service
from app.services.market.foreign_targets import 목표주가 as 해외_목표주가
from app.services.market.yf_service.symbols import _resolve_kr_symbol
from app.services.market.yf_service import yf_service

from ._common import (
    _SYMBOL_PATTERN,
    DB에서,
    _run,
    limiter,
    router_새로,
    시한내결과들,
    예산_쓰기,
)

router = router_새로()

#: 실적·투자의견이 비어 온 종목을 다시 안 묻는 시간(초). 컨센서스가 없는 종목(소형주·ETF)은 거의 늘 비어 있고,
#: 하루에 몇 번 바뀌는 값도 아니다 — 1분마다 다시 묻던 것을 한 시간으로
빈손_보관초 = 3600
#: 야후가 답을 안 줘서(시한·막힘) 못 받은 종목 — '없는 종목' 과 다르다. 1분 뒤면 다시 묻는다
실패_보관초 = 60
#: 실적을 기다려 주는 상한(초). 넘으면 500 대신 지금 있는 것(없으면 빈 실적)을 주고 받는 일은 뒤에서 이어 간다
실적_기다림 = 15
#: 투자의견을 남이 받고 있을 때 기다려 주는 상한(초) — 받는 쪽의 시한과 같다
의견_기다림 = 20
#: 실적 DB — 하루 안이면 신선, 30일까지는 지난 값으로 쓴다
실적_신선시간 = 24
실적_지난시간 = 720
#: 담는 판 — 2 는 예상치(EPS·매출)를 제 이름으로 꺼낸 것, 3 은 그것을 시세의 돈으로 맞추고 **어느 돈인지**도 같이 담은 것.
#: 옛 기록은 하루 안이라도 다시 받는다
실적판 = 3
#: 예상치 칸 → 그 돈을 적어 두는 칸. 담는 쪽의 표시라 답에는 싣지 않는다
_예상치돈 = {"eps_estimate": "eps_currency", "revenue_estimate": "revenue_currency"}


def 실적열쇠(symbol: str, market: str) -> str:
    return f"earnings:{market}:{symbol}"


def 투자의견열쇠(symbol: str, market: str) -> str:
    return f"analyst:v3:{market}:{symbol}"


def _실적이_비었나(r) -> bool:
    return not (isinstance(r, dict) and any(r.get(k) for k in ("history", "upcoming", "eps_estimate", "revenue_estimate")))


def _이번분기_추정(t) -> dict:
    """아직 발표 안 한 분기(야후 '0q')의 EPS·매출 추정 평균과 그것이 **어느 돈인지** → {칸: (값, 돈)}. 두 표는 한 요청으로
    온다. 못 물었으면(막힘·시한) 예외가 그대로 나간다 — 추정이 없는 종목(빈 표)과 가른다"""
    out = {}
    for 칸, 표 in (("eps_estimate", t.earnings_estimate), ("revenue_estimate", t.revenue_estimate)):
        줄 = 표.loc["0q"] if 표 is not None and "0q" in 표.index else {}
        돈 = 줄.get("currency")
        out[칸] = (_safe_float(줄.get("avg")), 돈 if isinstance(돈, str) and 돈 else None)
    return out


async def _시세돈인_예상치만(답: dict, symbol: str, market: str) -> dict:
    """예상치는 시세와 같은 돈(국내 원 · 미국 달러)인 것만 보인다. 야후는 회사마다, 칸마다 다른 돈으로 준다 — TSMC 의 다음
    분기 EPS 는 5.16 **달러**인데 매출은 1.7조 **대만 달러**라, 그대로 '$' 를 붙이면 서른 배 틀린 값이다. 받을 때 지금 환율로
    바꿔 담고(_fetch), 환율을 못 받은 것만 여기서 비운다 — 틀린 값보다 빈칸이 낫다.

    어느 돈인지는 야후가 예상치와 함께 적어 준 것(_이번분기_추정)을 본다. 그것을 못 받은 기록만 스크리닝 표의 장부 돈으로
    가린다. 예전엔 늘 그 표만 봤는데, 서버가 막 뜬 뒤에는 표가 없거나 일부 종목만 있다 — 그동안(운영에서 5분 넘게) 애플·
    CAVA 의 예상치가 빠진 답이 나갔고, 화면은 그 답을 한 시간 들고 있었다"""
    속 = {k: v for k, v in 답.items() if k != "_판" and k not in _예상치돈.values()}
    시세돈 = "KRW" if market == "KR" else "USD"
    모름 = []
    for 칸, 돈칸 in _예상치돈.items():
        if 속.get(칸) is None:
            continue
        if (돈 := 답.get(돈칸)) is None:
            모름.append(칸)
        elif 돈 != 시세돈:
            속[칸] = None
    if 모름 and market != "KR":
        from app.services.fundamentals.fundamentals_service import 시세돈_장부인가
        if not await 시세돈_장부인가(symbol, market):
            속.update(dict.fromkeys(모름))
    return 속


@router.get("/{market}/{symbol}/earnings")
@limiter.limit("60/minute")
async def get_earnings(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """실적발표 일정·예상치·과거 실적. 담아 두는 것은 받은 그대로(어느 돈인지까지)이고, 예상치를 보일지는 답할 때 가른다"""
    return await _시세돈인_예상치만(await _실적(request, market, symbol), symbol, market)


async def _실적(request: Request, market: str, symbol: str) -> dict:
    """실적발표 일정 및 과거 실적 (yfinance)

    메모리 → DB(하루 신선·30일 지난 값) → 야후(한 사람만, 15초까지만 기다린다).
    예전엔 야후가 15초를 넘기면 500 이 났고(화면 머리의 실적 D-day 배지가 모든 탭에서 이걸 부른다), 그때는 아무것도
    안 담아 다음 사람도 15초를 기다렸다. 빈 결과도 기억하지 않아 실적이 없는 종목은 매번 야후에 갔다."""
    from app.models.stock import EarningsCache
    from app.services.fundamentals.fundamentals_service import _db_set, _db_읽기
    ck = 실적열쇠(symbol, market)
    빈값 = {"history": [], "upcoming": []}
    if c := cache.get(ck):
        return c

    try:
        담긴, 나이 = await DB에서(_db_읽기, EarningsCache, symbol, market, 실적_지난시간)
    except Exception:
        담긴, 나이 = None, None
    if 담긴 and 나이 is not None and 나이 <= 실적_신선시간 and 담긴.get("_판") == 실적판:
        cache.set(ck, 담긴, 3600)
        return 담긴
    지난 = 담긴 or cache.get_stale(ck)

    # 바깥에 나갈 참이면(빈손 표시도, 받는 중도 아니면) 예산을 쓴다 — 다 썼으면 지난 값, 그것도 없으면 429
    if not (fetchcache.빈손인가(ck) or fetchcache.받는중인가(ck)):
        if (답 := 예산_쓰기(request, "earnings", 지난)) is not None:
            return 답

    from app.core.lazy_modules import yf
    from app.services.market import yahoo_financials as 야후재무
    yf_sym = _resolve_kr_symbol(symbol, "KS") if market == "KR" else symbol
    시세돈 = 야후재무.시세돈(market)

    def _fetch():
        t = yf.Ticker(yf_sym)
        result = {"history": [], "upcoming": []}

        # 과거 실적 — 지금 yfinance 는 늘 None 을 준다(재무제표 탭에 같은 숫자가 있다)
        try:
            earn = t.earnings
            if earn is not None and not earn.empty:
                for idx, row in earn.iterrows():
                    result["history"].append({
                        "period": str(idx),
                        "revenue": int(row.get("Revenue", 0) or 0),
                        "earnings": int(row.get("Earnings", 0) or 0),
                    })
        except Exception:
            pass

        # 향후 실적 발표 일정
        try:
            cal = t.calendar
        except Exception:
            # 야후가 답을 안 줬다(막힘·시한). 발표일이 아직 안 지났고 예상치도 든 기록이 있으면 그것이 낫다(예상치가 어느
            # 돈인지도 안다). 없으면 해외 종목은 핀허브의 일정으로 — 판을 낮춰 담아 다음에 다시 야후에 묻는다. 예상치를 늘
            # 못 꺼내던 때(2026-12-23 까지)에 담은 날짜뿐인 기록을 믿으면, 그 전에 열어 본 종목일수록 예상치가 안 나온다
            옛 = 지난 or {}
            쓸만 = (any(str(d) >= date.today().isoformat() for d in 옛.get("upcoming") or ())
                  and any(옛.get(칸) is not None for 칸 in _예상치돈))
            대신 = finnhub_service.get_next_earnings(symbol) if market != "KR" and not 쓸만 else None
            if 대신:
                return {**result, **대신, "_판": 실적판 - 1}
            if not result["history"]:
                raise                # '일정이 없는 종목' 이 아니다. 한 시간이 아니라 1분만 기억한다
            cal = None
        if isinstance(cal, dict):
            ed = cal.get("Earnings Date")
            result["upcoming"] = [str(dt)[:10] for dt in (ed if isinstance(ed, list) else [ed]) if dt]
            # 예전엔 'EPS Estimate'·'Revenue Estimate' 로 찾았는데 yfinance 1.x 에는 없는 이름이라 늘 비었다
            result["eps_estimate"] = _safe_float(cal.get("Earnings Average"))
            result["revenue_estimate"] = _safe_float(cal.get("Revenue Average"))
        result["_판"] = 실적판
        if not _실적이_비었나(result):
            # 일정에는 예상치가 어느 돈인지가 없다 — 실적 추정에서 돈과 같이 받는다. 값도 그쪽을 먼저 쓴다(재무제표 탭의
            # 예상 분기와 같은 값. 일정 쪽은 비거나(소니 EPS) 조금 어긋나는 종목이 있다)
            try:
                for 칸, (값, 돈) in _이번분기_추정(t).items():
                    if 값 is not None:
                        # 장부 돈으로 온 것(TSMC 매출 — 대만 달러)은 지금 환율로
                        배 = 야후재무.환율(돈, 시세돈)
                        if 배 is None:              # 환율을 못 받았다 — 그 돈 그대로 담고(보일 때 비운다) 다음에 다시 받는다
                            result["_판"] = 실적판 - 1
                        elif 배 != 1.0:
                            값, 돈 = round(값 * 배, 4 if 칸 == "eps_estimate" else None), 시세돈
                        result[칸] = 값
                    result[_예상치돈[칸]] = 돈
            except Exception:
                result["_판"] = 실적판 - 1          # 어느 돈인지 못 물었다 — 옛 기록처럼 담아 다음에 다시 받는다
        return result

    async def _받기():
        r = await asyncio.get_running_loop().run_in_executor(None, _fetch)
        return None if _실적이_비었나(r) else r   # 빈 것은 빈손 표시로만(한 시간) — 좋은 값을 안 덮는다

    async def _담기(r):
        cache.set(ck, r, 3600)
        await DB에서(_db_set, EarningsCache, symbol, market, r)

    답 = await fetchcache.캐시_우선_비동기(
        ck, _받기, 빈값, miss_ttl=빈손_보관초, 지난값=지난, 담기=_담기, 대기=실적_기다림,
        겹치면_기다림=0 if 지난 else 실적_기다림)       # 지난 값도 없는데 남이 받는 중 — 빈 실적 대신 그것을 기다린다
    return fetchcache.받는중_표시(ck, 답)


# yfinance recommendationKey → 한글 라벨 (전용 컨센서스 모듈이 비어있을 때 보조 소스로 사용)
_REC_KEY_LABEL = {
    "strong_buy": "강력매수", "buy": "매수", "outperform": "매수", "overweight": "매수",
    "hold": "보유", "neutral": "보유", "market_perform": "보유", "equal_weight": "보유",
    "sell": "매도", "underperform": "매도", "underweight": "매도",
    "strong_sell": "강력매도",
}


@router.get("/{market}/{symbol}/analyst")
@limiter.limit("60/minute")
async def get_analyst(request: Request, market: Literal["KR","US","ETF"], symbol: str = Path(..., pattern=_SYMBOL_PATTERN)):
    """애널리스트 투자의견 — 목표주가, 의견분포, 최근 리포트
    in-memory → DB(한 번 읽어 나이로: 24h 신선 / 30일 지난 값 + 백그라운드 갱신) → 외부 API 순으로 조회.
    DB에 영속 저장해 Render 재시작으로 메모리 캐시가 비워져도 데이터가 사라지지 않게 한다.

    빈 결과는 한 시간 '빈손 표시' 로만 기억한다 — 예전엔 아무것도 안 담아, 컨센서스가 없는 종목은 열 때마다
    야후 여섯 가지(최악 72초)를 다시 물었다. 바깥 조회는 주소마다 분당 10번(core/external_budget)."""
    from app.models.stock import AnalystCache
    from app.services.fundamentals.fundamentals_service import _db_set, _db_읽기
    ck = 투자의견열쇠(symbol, market)
    if c := cache.get(ck):
        return c

    def _신선시간(r: dict) -> int:
        """야후가 막힌 사이 핀허브·네이버 것만 담긴 해외 종목(리포트·의견 추이가 없다)은 한 시간 — 하루로 두면 야후가
        풀려도 다음 날까지 반쪽이다"""
        return 24 if market == "KR" or r.get("consensus_history") or r.get("reports") else 1

    담긴, 나이 = await DB에서(_db_읽기, AnalystCache, symbol, market, 720)   # 30일까지는 stale로 사용
    if 담긴 and 나이 is not None and 나이 <= _신선시간(담긴):
        cache.set(ck, 담긴, _신선시간(담긴) * 3600)
        return 담긴

    db_stale = 담긴
    stale_analyst = db_stale or cache.get_stale(ck)
    if db_stale:
        cache.set(ck, db_stale, 3600)
    if fetchcache.빈손인가(ck):
        return stale_analyst or {}            # 방금 물어봤는데 빈손이었다

    from app.core.lazy_modules import yf
    yf_sym = _resolve_kr_symbol(symbol, "KS") if market == "KR" else symbol
    code6 = symbol.replace(".KS","").replace(".KQ","") if market == "KR" else ""

    def _fetch():
        from app.core.executor import detail_executor

        # 3개 yfinance 속성을 병렬로 조회 (순차 실행 시 15s 타임아웃 → 병렬 시 ~4s)
        def _get_apt():
            try:
                return yf.Ticker(yf_sym).analyst_price_targets
            except Exception:
                return None

        def _get_rs():
            try:
                return yf.Ticker(yf_sym).recommendations_summary
            except Exception:
                return None

        def _get_ud():
            try:
                return yf.Ticker(yf_sym).upgrades_downgrades
            except Exception:
                return None

        def _get_fund():
            try:
                return yf_service.get_fundamentals(yf_sym, market)
            except Exception:
                return None

        # Finnhub 목표주가/추천동향 — 국내 종목은 미지원이라 KR 제외
        def _get_fh_pt():
            if market == "KR":
                return None
            try:
                return finnhub_service.get_price_target(yf_sym)
            except Exception:
                return None

        def _get_fh_rec():
            if market == "KR":
                return None
            try:
                return finnhub_service.get_recommendation_trends(yf_sym)
            except Exception:
                return None

        # 요청마다 새 풀을 만들면 시한을 넘긴 작업의 스레드가 그대로 쌓인다
        # (app/core/executor.py 참고). 크기가 정해진 공용 풀에 얹는다.
        # 여섯 개를 마감 하나(12초)로 기다린다 — 하나씩 기다리면 최악 6 × 12 = 72초였다(시한내결과들)
        apt, rs, ud, fund, fh_pt, fh_rec = 시한내결과들(
            [detail_executor.submit(f) for f in (_get_apt, _get_rs, _get_ud, _get_fund, _get_fh_pt, _get_fh_rec)],
            12)

        result: dict = {}

        # 목표주가
        if apt and isinstance(apt, dict):
            result["price_targets"] = {
                "current": _safe_float(apt.get("current")),
                "mean":    _safe_float(apt.get("mean")),
                "median":  _safe_float(apt.get("median")),
                "high":    _safe_float(apt.get("high")),
                "low":     _safe_float(apt.get("low")),
            }

        # 투자의견 분포 (현재월)
        try:
            if rs is not None and not rs.empty:
                row = rs[rs["period"] == "0m"]
                if row.empty:
                    row = rs.iloc[[0]]
                r = row.iloc[0]
                result["consensus"] = {
                    "strong_buy":  int(r.get("strongBuy", 0) or 0),
                    "buy":         int(r.get("buy", 0) or 0),
                    "hold":        int(r.get("hold", 0) or 0),
                    "sell":        int(r.get("sell", 0) or 0),
                    "strong_sell": int(r.get("strongSell", 0) or 0),
                }
                history = []
                for _, hr in rs.iterrows():
                    history.append({
                        "period":      hr.get("period", ""),
                        "strong_buy":  int(hr.get("strongBuy", 0) or 0),
                        "buy":         int(hr.get("buy", 0) or 0),
                        "hold":        int(hr.get("hold", 0) or 0),
                        "sell":        int(hr.get("sell", 0) or 0),
                        "strong_sell": int(hr.get("strongSell", 0) or 0),
                    })
                result["consensus_history"] = history
        except Exception:
            pass

        # 최근 애널리스트 리포트 (최대 30개)
        try:
            if ud is not None and not ud.empty:
                reports = []
                for dt, row in ud.head(30).iterrows():
                    reports.append({
                        "date":         str(dt)[:10],
                        "firm":         str(row.get("Firm", "") or ""),
                        "to_grade":     str(row.get("ToGrade", "") or ""),
                        "from_grade":   str(row.get("FromGrade", "") or ""),
                        "action":       str(row.get("Action", "") or ""),
                        "price_action": str(row.get("priceTargetAction", "") or ""),
                        "target":       _safe_float(row.get("currentPriceTarget")),
                        "prior_target": _safe_float(row.get("priorPriceTarget")),
                    })
                result["reports"] = reports
        except Exception:
            pass

        # 목표주가/투자의견 보완 — 전용 컨센서스 모듈(apt/rs)이 비어있을 때
        # 펀더멘털(yfinance info)에 들어있는 컨센서스 값으로 대체 (국내 종목 등에서 자주 발생)
        if fund:
            if not result.get("price_targets") and fund.get("target_price_mean"):
                price_cached = cache.get(f"price:{symbol}") or cache.get_stale(f"price:{symbol}") or {}
                result["price_targets"] = {
                    "current": price_cached.get("price"),
                    "mean":    fund.get("target_price_mean"),
                    "high":    fund.get("target_price_high"),
                    "low":     fund.get("target_price_low"),
                }
            if not result.get("consensus") and fund.get("recommendation"):
                rec_label = _REC_KEY_LABEL.get(str(fund.get("recommendation","")).lower())
                if rec_label:
                    nc = result.setdefault("naver_consensus", {})
                    nc.setdefault("recommendation", rec_label)
                    if fund.get("analyst_count"):
                        nc.setdefault("analyst_count", int(fund["analyst_count"]))

        # 목표주가/투자의견 추가 보완 — yfinance에서 아무것도 못 얻었을 때 Finnhub로 대체
        if not result.get("price_targets") and fh_pt:
            price_cached = cache.get(f"price:{symbol}") or cache.get_stale(f"price:{symbol}") or {}
            result["price_targets"] = {
                "current": price_cached.get("price"),
                "mean":    fh_pt.get("mean"),
                "high":    fh_pt.get("high"),
                "low":     fh_pt.get("low"),
                "median":  fh_pt.get("median"),
            }
        if not result.get("consensus") and fh_rec:
            result["consensus"] = {
                "strong_buy":  fh_rec.get("strong_buy", 0),
                "buy":         fh_rec.get("buy", 0),
                "hold":        fh_rec.get("hold", 0),
                "sell":        fh_rec.get("sell", 0),
                "strong_sell": fh_rec.get("strong_sell", 0),
            }

        # 그래도 목표주가가 없으면 네이버의 것(핀허브의 목표주가는 유료라 비어 온다)
        if market == "US" and not (result.get("price_targets") or {}).get("mean") and (목표 := 해외_목표주가(symbol)):
            price_cached = cache.get(f"price:{symbol}") or cache.get_stale(f"price:{symbol}") or {}
            result["price_targets"] = {"current": price_cached.get("price"), **목표}

        if not result and apt is None and rs is None and ud is None:
            return None              # 야후가 하나도 답을 안 줬다(시한·막힘) — '의견이 없는 종목'({})과 다르다
        return result

    # KR 종목: Naver 컨센서스 목표주가 + 애널리스트 의견 직접 조회
    async def _fetch_kr_analyst() -> dict:
        """네이버 통합(integration) API의 totalInfos에서 목표주가·투자의견 항목을 값의
        패턴으로 탐지해 조회한다 (전용 consensusOpinion/opinion/consensus 엔드포인트는
        더 이상 응답하지 않아 제거됨 — 가격 조회에도 쓰이는 integration 엔드포인트를 재사용)"""
        import math

        import httpx

        from app.core.http import SSL
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/80.0 Mobile Safari/537.36",
            "Referer": "https://m.stock.naver.com/",
        }

        def _sf(v):
            try:
                f = float(str(v).replace(",",""))
                return None if (math.isnan(f) or math.isinf(f)) else f
            except Exception:
                return None

        # "4.04매수" / "3.50중립" 같은 투자의견 점수+등급 패턴
        _opinion_re = re.compile(r"^(\d(?:\.\d{1,2})?)\s*(적극매수|매수|중립|보유|매도|적극매도)$")
        _grade_to_label = {
            "적극매수": "강력매수", "매수": "매수", "중립": "보유", "보유": "보유",
            "매도": "매도", "적극매도": "강력매도",
        }

        try:
            loop = asyncio.get_running_loop()
            r = await asyncio.wait_for(
                loop.run_in_executor(None, lambda: httpx.get(
                    f"https://m.stock.naver.com/api/stock/{code6}/integration",
                    headers=headers, timeout=8, verify=SSL,
                )), timeout=10
            )
            if r.status_code != 200:
                return {}
            infos = r.json().get("totalInfos") or []

            out: dict = {}
            opinion_score = opinion_grade = None
            target_price = None

            for item in infos:
                name = str(item.get("name") or "")
                code = str(item.get("code") or "")
                value = str(item.get("value") or "").strip()
                if not value:
                    continue

                m = _opinion_re.match(value.replace(" ", ""))
                if m:
                    opinion_score = _sf(m.group(1))
                    opinion_grade = m.group(2)
                    continue

                if ("목표" in name and "주가" in name) or "target" in code.lower() or "goal" in code.lower():
                    tv = _sf(value)
                    if tv:
                        target_price = tv

            if target_price:
                price_src = cache.get(f"price:{yf_sym}") or cache.get_stale(f"price:{yf_sym}") or {}
                out["price_targets"] = {
                    "current": price_src.get("price"),
                    "mean":    target_price,
                }

            if opinion_grade:
                nc = out.setdefault("naver_consensus", {})
                nc["recommendation"] = _grade_to_label.get(opinion_grade, opinion_grade)
                if opinion_score is not None:
                    nc["score"] = opinion_score

            return out
        except Exception:
            return {}

    if stale_analyst:
        # stale 캐시(메모리 또는 DB) 즉시 반환, 백그라운드에서 갱신 + DB 영속 저장.
        # 한 번에 하나만(같은 종목을 여럿이 열어도), 예산이 있을 때만 — 없으면 지난 값으로 충분하다
        if not fetchcache.받는중인가(ck) and 예산_쓰기(request, "analyst", stale_analyst) is None:
            fetchcache._받는중[ck] = __import__("time").time()

            async def _bg_analyst():
                try:
                    loop2 = asyncio.get_running_loop()
                    r2 = await asyncio.wait_for(loop2.run_in_executor(None, _fetch), timeout=20) or {}
                    if market == "KR":
                        naver_r = await _fetch_kr_analyst()
                        r2 = {**r2, **naver_r}
                    _enrich_analyst_fallback(r2, yf_sym, market, symbol)
                    _fill_analyst_gaps(r2, stale_analyst)
                    if r2:
                        cache.set(ck, r2, _신선시간(r2) * 3600)
                        await DB에서(_db_set, AnalystCache, symbol, market, r2)
                except Exception:
                    pass
                finally:
                    fetchcache._받는중.pop(ck, None)
            asyncio.get_running_loop().create_task(_bg_analyst())
        return stale_analyst

    if fetchcache.받는중인가(ck):
        # 남이 받는 중 — 보여 줄 지난 값도 없으니 그것이 담기기를 기다린다. 예전엔 곧바로 빈 의견을 줬고, 화면은 그것을
        # 15분 동안 '투자의견 없음' 으로 보였다
        return fetchcache.받는중_표시(ck, await fetchcache.끝나기를_기다려(ck, 의견_기다림) or {})
    예산_쓰기(request, "analyst")              # 지난 값이 없다 — 다 썼으면 429
    fetchcache._받는중[ck] = __import__("time").time()

    async def _빈손(): return {}
    try:
        # 야후와 네이버(국내)를 함께 묻는다 — 예전엔 야후가 다 온 뒤에야 네이버에 물어 그만큼 더 기다렸다
        result, naver_analyst = await asyncio.gather(
            asyncio.wait_for(asyncio.get_running_loop().run_in_executor(None, _fetch), timeout=의견_기다림),
            _fetch_kr_analyst() if market == "KR" else _빈손(),
            return_exceptions=True)
        못받음 = result is None or isinstance(result, BaseException)
        result = {} if 못받음 else result
        # 네이버 값을 앞세우고 야후로 메운다
        if not isinstance(naver_analyst, BaseException):
            result = {**result, **naver_analyst}

        _enrich_analyst_fallback(result, yf_sym, market, symbol)
        _fill_analyst_gaps(result, stale_analyst)
    finally:
        fetchcache._받는중.pop(ck, None)

    if result:
        cache.set(ck, result, _신선시간(result) * 3600)
        await DB에서(_db_set, AnalystCache, symbol, market, result)
    else:
        # 빈 결과는 한 시간 — 담긴 좋은 값은 안 건드린다. 야후가 답을 안 준 것이면 1분만(예전엔 그것도 한 시간 '없음')
        fetchcache.빈손_표시(ck, 실패_보관초 if 못받음 else 빈손_보관초)
    return result or {}


def _fill_analyst_gaps(result: dict, stale: dict | None):
    """이번 조회에서 타임아웃 등으로 빠진 항목을 이전 캐시 값으로 채워 정확도 유지 (새 값이 우선)"""
    if not stale:
        return
    for k, v in stale.items():
        if not result.get(k) and v:
            result[k] = v


def _enrich_analyst_fallback(result: dict, symbol: str, market: str, 원래기호: str | None = None):
    """price/fund 캐시로 투자의견·목표주가 보완 — 1차 조회가 비어있을 때 모든 시장 공통 폴백.
    symbol 은 야후 기호(국내는 꼬리가 붙는다), 원래기호는 화면이 부른 기호 — 둘 중 담긴 쪽을 쓴다"""
    후보 = [x for x in dict.fromkeys((원래기호, symbol)) if x]
    fund_cached = next((v for x in 후보 if (v := cache.get_stale(지표열쇠(x, market)))), None)
    price_cached = next((v for x in 후보 if (v := cache.get_stale(f"price:{x}"))), None)
    for src in [fund_cached, price_cached]:
        if not src:
            continue
        if not result.get("price_targets"):
            tp_mean = src.get("target_price_mean")
            curr    = src.get("price")
            if tp_mean:
                result["price_targets"] = {
                    "current": curr,
                    "mean":    tp_mean,
                    "high":    src.get("target_price_high"),
                    "low":     src.get("target_price_low"),
                }
        if src.get("forward_per") or src.get("recommendation"):
            nc = result.setdefault("naver_consensus", {})
            if nc.get("cons_per") is None and src.get("forward_per"):
                nc["cons_per"] = src.get("forward_per")
                nc["cons_eps"] = src.get("forward_eps")
            if nc.get("recommendation") is None:
                rec_label = _REC_KEY_LABEL.get(str(src.get("recommendation","")).lower())
                if rec_label:
                    nc["recommendation"] = rec_label
            if src.get("analyst_count"):
                nc.setdefault("analyst_count", src.get("analyst_count"))


@router.get("/{market}/{symbol}/dividends")
@limiter.limit("60/minute")
async def get_stock_dividends(
    request: Request,
    market: Literal["KR", "US", "ETF"],
    symbol: str = Path(..., pattern=_SYMBOL_PATTERN),
):
    """한 종목의 배당 — 지난 내역, 달마다 얼마·언제, 다음 배당일.

    배당 달력(/portfolio/dividends)이 쓰는 것과 **같은 서비스·같은
    캐시**를 본다. 다른 점은 로그인이 필요 없다는 것뿐이다.

    ── 왜 따로 열었나 ──

    내 자산 화면의 미리보기(로그인 전)가 배당 탭을 보여 준다. 예전에는
    그 자리에 지어낸 예시를 넣었는데, 그러면 화면이 무엇을 할 수 있는지
    보여 주려다 **없는 값을 진짜처럼 보여 주는** 셈이 된다.

    같은 캐시를 쓰므로 값이 두 벌로 갈리지 않고, 미리보기가 채운 캐시를
    로그인한 사람이 그대로 쓴다(반대도 마찬가지다).

    받아 오는 종목 수는 화면이 정한다 — 여기서는 한 종목만 본다.
    캐시에 없으면 하루치를 새로 받고, 안 되는 종목은 쉬게 둔다
    (services/dividend_service 의 규칙 그대로).
    """
    from app.services.portfolio import dividend_service as DV

    정보 = await _run(DV.한종목, symbol, market)
    if not 정보:
        # 배당을 안 주는 종목이거나 아직 못 받았다. 404 로 만들면 화면이
        # 오류 상자를 띄우는데, '배당이 없다' 는 오류가 아니다
        return {}
    #: 전부(history)는 백테스트 재투자용이다 — 화면은 recent 로 충분하고, 오래 준 종목은 수백 건이라 무겁다
    return {k: v for k, v in 정보.items() if k != "history"}
