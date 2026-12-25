"""스크리닝 표의 한 줄 — 야후 요약과 1년 시세로 짓고, 지난 줄과 잇고, 새 시세를 덮는다."""
from __future__ import annotations

import time
from typing import Optional
from urllib.parse import urlparse

from app.core.lazy_modules import pd
from app.core.utils import safe_float as _safe

from .quotes import _clean
from .ratios import _배당수익률, _연배당금, _퍼센트, 바로잡은_비율

#: 스크리닝 화면이 거를 수 있는 값들. 여기 없는 키로 거르면
#  모든 종목이 '값 없음'으로 떨어져 결과가 조용히 0개가 된다 — 그래서
#  라우트가 이 목록으로 요청을 먼저 막는다.
스크리닝_숫자키 = frozenset({
    "price", "change_rate", "volume", "market_cap",
    "per", "forward_per", "pbr", "peg_ratio", "ev_ebitda", "ps_ratio", "dividend_yield",
    "rsi", "pct_from_52w_high", "pct_from_52w_low", "beta",
    "return_1m", "return_3m", "return_1y",
    # 퀀트 점수가 전 종목 분포로 쓴다(6-1 모멘텀·200일선·변동성) — 1년 시세로 낸다
    "return_6m", "ma200_dev", "volatility",
    "roe", "roa", "operating_margin", "profit_margin", "eps", "debt_ratio", "current_ratio",
    # 참고한 스크리너의 칸(사용자: "스크리닝 사이트 참고해줘") — 최근 1년 실적과 성장
    "revenue", "earnings", "fcf", "net_debt", "forward_eps_growth",
    # 연간 재무 흐름에서 낸다(연간흐름) — 받기 전인 종목은 값이 없다
    "rev_cagr_3y", "eps_cagr_3y",
    # ETF 의 총보수(%)
    "expense_ratio",
})
#: 거래소(코스피·코스닥·코넥스, 나스닥·NYSE …)는 상장된 모든 종목을 담으면서 생긴 칸이다
스크리닝_글자키 = frozenset({"sector", "country", "industry", "exchange"})


def _도메인(누리집: object) -> Optional[str]:
    """회사 누리집 주소 → 'nvidia.com'. 화면이 그 주소의 아이콘을 로고로 쓴다"""
    if not isinstance(누리집, str) or not 누리집.strip():
        return None
    주소 = 누리집.strip()
    if "://" not in 주소:
        주소 = "http://" + 주소
    try:
        이름 = (urlparse(주소).hostname or "").lower()
    except ValueError:
        return None
    if 이름.startswith("www."):
        이름 = 이름[4:]
    return 이름 or None


def _rsi14(closes: pd.Series) -> Optional[float]:
    """와일더 방식 RSI(14). 백테스트 엔진과 같은 식이어야 두 화면의 숫자가 맞는다."""
    if len(closes) < 15:
        return None
    d = closes.diff()
    up = d.where(d > 0, 0.0).ewm(com=13, adjust=False).mean().iloc[-1]
    down = (-d.where(d < 0, 0.0)).ewm(com=13, adjust=False).mean().iloc[-1]
    if down == 0:
        return 100.0 if up > 0 else 50.0
    return round(100 - 100 / (1 + up / down), 2)


def _몇달전수익률(closes: pd.Series, 달: int) -> Optional[float]:
    """마지막 날에서 `달` 개월 전(그날 이전의 마지막 거래일) 대비 수익률.
    받은 기간이 그만큼 안 되면 모른다 — 상장 두 달 된 종목의 '1년 수익률'을
    두 달 수익률로 채우면 안 된다."""
    if closes.empty:
        return None
    기준날 = closes.index[-1] - pd.DateOffset(months=달)
    앞 = closes[closes.index <= 기준날]
    if 앞.empty or not 앞.iloc[-1]:
        return None
    return round((float(closes.iloc[-1]) / float(앞.iloc[-1]) - 1) * 100, 2)


def _시세셈(closes: pd.Series) -> dict:
    """1년 남짓의 종가 → 퀀트의 시세 지표(200일선 이격도·변동성 …). 모자라면 있는 만큼, 못 내면 빈 것"""
    if closes is None or len(closes) < 15:
        return {}
    from app.services.quant.quant_score import compute_momentum_volatility
    try:
        return compute_momentum_volatility([float(x) for x in closes.tolist()])
    except Exception:
        return {}


def 스크리닝줄(symbol: str, market: str, info: dict, hist: pd.DataFrame,
              연간: Optional[dict] = None, 환율: Optional[float] = None, 자본찾기=None) -> Optional[dict]:
    """야후의 info + 1년 시세 → 스크리닝 표 한 줄. 네트워크 없이 부를 수 있게 떼어 둔다.
    연간 — 연간흐름() 의 결과(있으면 4년 매출·EPS 와 3년 성장률이 붙는다).
    환율 — 장부 돈(financialCurrency)이 시세 돈(currency)과 다른 회사만: 장부 돈 1 = 시세 돈 얼마.
    자본찾기 — 야후 PBR 을 못 믿을 때 재무상태표의 자본을 물어 주는 함수(바로잡은_비율)."""
    closes = hist["Close"].dropna() if hist is not None and "Close" in hist else pd.Series(dtype=float)
    if len(closes):
        curr = float(closes.iloc[-1])
    else:
        curr = _safe(info.get("currentPrice") or info.get("regularMarketPrice"))
    if not curr:
        return None  # 값 하나 없는 줄은 표에 올려 봐야 '-' 뿐이다

    if len(closes) >= 2 and closes.iloc[-2]:
        change_rate = (curr / float(closes.iloc[-2]) - 1) * 100
    else:
        change_rate = _safe(info.get("regularMarketChangePercent"))

    volume = None
    if hist is not None and "Volume" in hist and len(hist["Volume"].dropna()):
        volume = int(hist["Volume"].dropna().iloc[-1])
    elif info.get("volume") is not None:
        volume = int(info["volume"])

    # 52주 고저는 마지막 날에서 1년 안쪽만 본다 — 받은 시세는 1년보다 길다
    일년 = closes[closes.index > closes.index[-1] - pd.DateOffset(years=1)] if len(closes) else closes
    고점 = float(일년.max()) if len(일년) else _safe(info.get("fiftyTwoWeekHigh"))
    저점 = float(일년.min()) if len(일년) else _safe(info.get("fiftyTwoWeekLow"))

    연배당, 배당 = _연배당금(info, curr), _배당수익률(info, curr)

    빚, 현금 = _safe(info.get("totalDebt")), _safe(info.get("totalCash"))
    다음eps, 지난eps = _safe(info.get("forwardEps")), _safe(info.get("trailingEps"))

    # 한국 종목은 표·상세·관심목록 모두 '005930' 처럼 접미사 없이 쓴다
    보일이름 = symbol
    보일시장 = market
    if symbol.endswith((".KS", ".KQ")):
        보일이름 = symbol.rsplit(".", 1)[0]
        보일시장 = "KR"

    시세돈 = info.get("currency") or ("KRW" if 보일시장 == "KR" else "USD")
    #: 장부 돈은 야후가 알려 준 때만 — 상세(info)가 막혀 모르는데 시세 돈('USD')으로 적으면, 받아 둔 'JPY'·'TWD' 를
    #  막힌 회차가 'USD' 로 덮고(_줄_잇기 는 빈 칸만 남긴다) 해외 회사가 달러 장부로 보인다(table._시총_달러로)
    장부돈 = info.get("financialCurrency")
    #: 최근 1년 실적(매출·순이익·FCF·순부채)은 시세 돈으로 바꿔 둔다 — 세우고 거르는 값이라
    #  회사마다 돈이 다르면 토요타(엔)·TSMC(대만 달러)가 '매출 1등' 이 된다.
    #  환율을 모르면 비운다 — 틀린 순서보다 '모름' 이 낫다
    비율 = 1.0 if 장부돈 in (None, 시세돈) else _safe(환율)

    def 시세돈으로(v: Optional[float]) -> Optional[float]:
        return None if v is None or not 비율 else v * 비율

    고침 = 바로잡은_비율(info, curr, 환율, 자본찾기)
    return _clean({
        "symbol": 보일이름,
        "name": info.get("longName") or info.get("shortName") or 보일이름,
        "market": 보일시장,
        "sector": info.get("sector"),
        "price": round(curr, 2),
        "change_rate": round(change_rate, 2) if change_rate is not None else None,
        "volume": volume,
        #: ETF 는 야후가 시가총액 대신 순자산(totalAssets)을 준다 — 크기 순으로 세울 수 있게 그걸 쓴다
        "market_cap": info.get("marketCap") or (info.get("totalAssets") if market == "ETF" else None),
        "per": _safe(info.get("trailingPE")),
        "forward_per": _safe(info.get("forwardPE")),
        "pbr": 고침["pbr"] if 고침 else _safe(info.get("priceToBook")),
        "peg_ratio": _safe(info.get("trailingPegRatio") or info.get("pegRatio")),
        "ev_ebitda": 고침["ev_ebitda"] if 고침 else _safe(info.get("enterpriseToEbitda")),
        "ps_ratio": 고침["psr"] if 고침 else _safe(info.get("priceToSalesTrailing12Months")),
        "dividend_yield": 배당,
        #: ETF 만 준다(이미 %)
        "expense_ratio": _safe(info.get("netExpenseRatio")) or None,
        "rsi": _rsi14(closes),
        "pct_from_52w_high": round((curr / 고점 - 1) * 100, 2) if 고점 else None,
        "pct_from_52w_low": round((curr / 저점 - 1) * 100, 2) if 저점 else None,
        #: 묶음 시세로 가격만 새로 받을 때 다시 나누려고 남긴다 — 52주 고저·연 배당금·다음 해 예상 EPS
        "high_52w": round(고점, 4) if 고점 else None,
        "low_52w": round(저점, 4) if 저점 else None,
        "dividend_rate": 연배당,
        "forward_eps": 다음eps,
        # ETF 는 3년 베타(beta3Year)만 준다
        "beta": _safe(info.get("beta") if info.get("beta") is not None else info.get("beta3Year")),
        "return_1m": _몇달전수익률(closes, 1),
        "return_3m": _몇달전수익률(closes, 3),
        "return_6m": _몇달전수익률(closes, 6),
        "return_1y": _몇달전수익률(closes, 12),
        # 200일선 이격도·변동성 — 퀀트가 한 종목을 매길 때와 같은 셈(1년 시세 줄도 같다: sources.시세흐름_지표)
        **{k: v for k, v in _시세셈(closes).items() if k in ("ma200_dev", "volatility")},
        "roe": _퍼센트(info.get("returnOnEquity")),
        "roa": _퍼센트(info.get("returnOnAssets")),
        "operating_margin": _퍼센트(info.get("operatingMargins")),
        "profit_margin": _퍼센트(info.get("profitMargins")),
        "eps": _safe(info.get("trailingEps")),
        "current_ratio": _safe(info.get("currentRatio")),
        "currency": 시세돈,
        #: 회사가 장부를 쓰는 돈 — 미국 상장이라도 TSMC 처럼 대만 달러로 적는 회사가 있다.
        #  4년 흐름(rev_hist·eps_hist)은 이 돈 그대로다
        "fin_currency": 장부돈,
        "revenue": 시세돈으로(_safe(info.get("totalRevenue"))),
        "earnings": 시세돈으로(_safe(info.get("netIncomeToCommon"))),
        #: 이 실적이 어느 분기까지의 것인가(YYYYMMDD) — 표가 분기 넷을 더한 것과 견줘 더 새것을 쓴다(table.build._요약보다_먼저)
        "quarter_end": int(time.strftime("%Y%m%d", time.gmtime(분기끝))) if (분기끝 := _safe(info.get("mostRecentQuarter"))) else None,
        "fcf": 시세돈으로(_safe(info.get("freeCashflow"))),
        #: 순부채 = 빚 − 현금. 마이너스면 빚보다 현금이 많다
        "net_debt": 시세돈으로(빚 - 현금 if 빚 is not None and 현금 is not None else None),
        #: 다음 회계연도 예상 EPS ÷ 최근 1년 EPS − 1. 최근이 적자(0 이하)면 성장률이 뜻이 없다
        "forward_eps_growth": (round((다음eps / 지난eps - 1) * 100, 1)
                               if 다음eps is not None and 지난eps and 지난eps > 0 else None),
        "country": info.get("country"),
        "industry": info.get("industry"),
        "domain": _도메인(info.get("website")),
        **(연간 or {}),
    })


def _요약이_왔나(줄: dict) -> bool:
    """야후 상세(info)가 온 줄인가 — 막히면 이름 자리에 종목 코드가 오고 시가총액이 없다"""
    return 줄.get("name") not in (None, "", 줄.get("symbol")) or 줄.get("market_cap") is not None


def _줄_잇기(옛: dict, 새: dict) -> dict:
    """야후 상세(info)가 막혀 가격만 온 줄이면, 비어 온 칸(None)은 지난 줄의 값을 남긴다.

    운영 서버에서 야후 상세가 막히면 새 줄에는 1년 시세로 낸 값(가격·RSI·수익률 …)만 있고 나머지
    칸은 None 으로 온다. 예전엔 그 줄로 통째로 덮어서, 6시간마다 멀쩡하던 시가총액·PER·배당·회사명이
    지워졌다(사용자: "시가총액이 안나옴", "국내주식은 회사명이아닌 코드가 나와").
    상세가 온 줄(이름이 종목 코드가 아니거나 시가총액이 있다)은 그대로 쓴다 — 적자로 돌아서 PER 이
    사라진 것까지 지난 값으로 덮으면 안 된다."""
    if _요약이_왔나(새):
        return 새
    합친 = dict(옛)
    합친.update({k: v for k, v in 새.items() if v is not None and k != "name"})
    합친["name"] = 옛.get("name") or 새.get("name")
    # 요약이 온 때(_screen_one 이 적는다)를 모르는 줄은 이제부터 센다 — 오래 막히면 표가 다른 원천을 먼저 쓴다(table.요약_묵음)
    합친.setdefault("info_at", time.time())
    return 합친


#: 스크리닝 한 줄을 내는 셈의 판 — 셈을 고치면 올린다. **야후 요약(info)이 온 줄에만** 찍는다. 옛 판 줄이 많은 사진은 요약이
#: 되는 대로 새로 찍는다(그동안은 그 사진으로 답한다). 2(2026-12-24): 해외 회사의 PBR·PSR·기업가치 배수(TSMC PBR 66배),
#: 배당수익률(ETF 0% · 0.3% 아래). 3: 2 는 요약이 막혀 시세만 온 줄에도 찍혀, 옛 셈의 값이 새 판 행세를 했다
스크리닝줄_판 = 3


def _시세_덮기(줄: dict, q: dict) -> None:
    """묶음 시세로 가격에 딸린 칸을 고친다. 재무(EPS·배당금·매출)는 그대로 두고 새 가격으로 다시 나눈다."""
    값 = _safe(q.get("price"))
    if not 값 or 값 <= 0:
        return
    옛값 = _safe(줄.get("price"))
    줄["price"] = round(값, 2)
    if (등락 := _safe(q.get("change_rate"))) is not None:
        줄["change_rate"] = round(등락, 2)
    if q.get("volume"):
        줄["volume"] = int(q["volume"])
    시총 = _safe(q.get("market_cap"))
    if 시총 and 시총 > 0:
        줄["market_cap"] = 시총
    elif 옛값 and 줄.get("market_cap"):
        줄["market_cap"] = round(줄["market_cap"] * 값 / 옛값)       # 주식 수는 그대로다
    if (고점 := _safe(줄.get("high_52w"))):
        고점 = max(고점, 값)
        줄["high_52w"], 줄["pct_from_52w_high"] = 고점, round((값 / 고점 - 1) * 100, 2)
    if (저점 := _safe(줄.get("low_52w"))):
        저점 = min(저점, 값)
        줄["low_52w"], 줄["pct_from_52w_low"] = 저점, round((값 / 저점 - 1) * 100, 2)
    if (연배당 := _safe(줄.get("dividend_rate"))) is not None:
        줄["dividend_yield"] = round(연배당 / 값 * 100, 2)
    if (매출 := _safe(줄.get("revenue"))) and 매출 > 0 and 줄.get("market_cap"):
        줄["ps_ratio"] = round(줄["market_cap"] / 매출, 2)
    # PER 은 EPS 가 시세와 같은 돈일 때만 다시 나눈다 — 해외 상장사의 EPS 는 장부 돈일 수 있다
    if 줄.get("currency") == 줄.get("fin_currency"):
        if (eps := _safe(줄.get("eps"))) and eps > 0:
            줄["per"] = round(값 / eps, 2)
        if (다음 := _safe(줄.get("forward_eps"))) and 다음 > 0:
            줄["forward_per"] = round(값 / 다음, 2)
