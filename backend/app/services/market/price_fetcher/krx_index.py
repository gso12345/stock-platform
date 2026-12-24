"""국내 지수 — pykrx(KRX 공식 자료). 네이버·야후가 다 안 될 때 마지막으로 본다."""
import logging

from .naver_index import INDEX_DISPLAY, _거래량

log = logging.getLogger(__name__)


# ── pykrx(KRX 공식 데이터) — 네이버/야후 모두 실패한 지수용 최종 폴백 ──
#: 코스피100 도 — 야후에 종목이 없어 이 길이 유일한 차트 원천이다(예전엔 빠져 있어 지수 상세 차트가 늘 비었다, 점검)
PYKRX_INDEX_MARKET = {
    "KOSPI": "KOSPI", "KOSPI200": "KOSPI", "KOSPI100": "KOSPI",
    "KOSDAQ": "KOSDAQ",
}
PYKRX_INDEX_NAME = {
    "KOSPI": "코스피", "KOSPI200": "코스피200", "KOSPI100": "코스피 100",
    "KOSDAQ": "코스닥지수",
}
#: 이름 표기가 흔들리는 지수용. 지금은 비어 있다 — 코스닥150 을 빼면서
#: 유일한 항목이 없어졌다. 자리를 남겨 두는 이유는 KRX 가 표기를 바꾸는
#: 일이 실제로 있어서다(띄어쓰기 하나로 이름 대조가 어긋난다).
PYKRX_INDEX_NAME_ALIASES: dict[str, list[str]] = {"KOSPI100": ["코스피100"]}

#: KRX 가 쓰는 지수 코드. 이름으로 찾기 전에 이걸 먼저 걸어 본다.
#
# 이름 대조는 두 가지가 약하다.
#   · KRX 가 표기를 조금만 바꿔도(띄어쓰기 하나) 못 찾는다. 별칭을 세 개나
#     둔 것 자체가 그 증거다.
#   · 코스닥 지수가 백 개가 넘는데 하나하나 이름을 물어본다. 찾는 것이
#     목록 뒤쪽이면 그만큼 왕복한다.
#
# 코드는 안 바뀐다. 실제로 이 저장소는 이미 2203 을 알고 있었다 —
# scheduler 의 KIS 코드표에 적혀 있다. 그런데 pykrx 쪽은 이름으로만
# 찾고 있었다.
#
# 코드가 틀렸으면 빈 표가 오고, 그러면 예전처럼 이름으로 찾는다.
# 없던 실패가 생기지는 않는다.
PYKRX_INDEX_TICKER = {
    "KOSPI":     "1001",
    "KOSPI200":  "1028",
    "KOSPI100":  "1034",
    "KOSDAQ":    "2001",
}


def _이름꼴(s) -> str:
    """지수 이름 견주기용 — 띄어쓰기를 뺀다(KRX 는 '코스피 200' 처럼 띄어 쓰기도 한다)"""
    return "".join(str(s or "").split())


def _pykrx_일봉코드(pkrx, name: str) -> "str | None":
    """일봉을 받을 KRX 지수 코드. 아는 코드가 그 이름이면 그것을 쓰고(지수 목록 백여 개를 훑지 않는다), 아니면
    목록에서 이름으로 찾는다. 일봉은 코드만 믿고 받지 않는다 — 코드가 다른 지수를 가리키면(표가 바뀌었다면) 그
    지수의 그래프가 말없이 나간다"""
    이름들 = {_이름꼴(n) for n in [PYKRX_INDEX_NAME.get(name)] + PYKRX_INDEX_NAME_ALIASES.get(name, []) if n}
    if not 이름들:
        return None
    아는것 = PYKRX_INDEX_TICKER.get(name)
    if 아는것:
        try:
            if _이름꼴(pkrx.get_index_ticker_name(아는것)) in 이름들:
                return 아는것
        except Exception:
            pass
    for t in pkrx.get_index_ticker_list(market=PYKRX_INDEX_MARKET.get(name)):
        if _이름꼴(pkrx.get_index_ticker_name(t)) in 이름들:
            return t
    return None


def fetch_pykrx_index(name: str) -> dict | None:
    """KRX 공식 데이터(pykrx)로 지수 조회 — 네이버 내부 코드/야후 심볼이 안 맞을 때 보강용.
    동기 함수이므로 호출 측에서 run_in_executor로 실행해야 함."""
    market = PYKRX_INDEX_MARKET.get(name)
    target_name = PYKRX_INDEX_NAME.get(name)
    if not market or not target_name:
        return None
    try:
        from app.core import pykrx_light
        pkrx = pykrx_light.stock()
        import datetime as dt

        today = dt.date.today()
        fromdate = (today - dt.timedelta(days=10)).strftime("%Y%m%d")
        todate = today.strftime("%Y%m%d")

        def 받기(t):
            try:
                d = pkrx.get_index_ohlcv_by_date(fromdate, todate, t)
                return d[d["종가"] > 0] if d is not None and len(d) else None
            except Exception:
                return None

        # 1) 아는 코드로 바로 — 이름 대조 없이 한 번에 끝난다
        df = 받기(PYKRX_INDEX_TICKER.get(name)) if PYKRX_INDEX_TICKER.get(name) else None

        # 2) 코드가 안 통하면 예전처럼 이름으로 찾는다
        if df is None or len(df) < 1:
            aliases = [target_name] + PYKRX_INDEX_NAME_ALIASES.get(name, [])
            ticker = None
            for t in pkrx.get_index_ticker_list(market=market):
                t_name = pkrx.get_index_ticker_name(t)
                if t_name in aliases:
                    ticker = t
                    break
            if not ticker:
                return None
            df = 받기(ticker)

        if df is None or len(df) < 1:
            return None

        curr = float(df["종가"].iloc[-1])
        if len(df) >= 2:
            prev = float(df["종가"].iloc[-2])
            change = curr - prev
            change_rate = (change / prev) * 100 if prev else 0.0
        else:
            change = change_rate = 0.0

        return {
            "index":       name,
            "name":        INDEX_DISPLAY.get(name, name),
            "value":       round(curr, 2),
            "change":      round(change, 2),
            "change_rate": round(change_rate, 2),
        }
    except Exception as e:
        log.debug(f"pykrx 지수 {name} 실패: {e}")
        return None


def fetch_pykrx_index_ohlcv(name: str, period: str = "1y") -> list:
    """KRX 공식 데이터(pykrx)로 지수 일봉 OHLCV 조회 — 야후 심볼이 안 맞을 때 보강용.
    동기 함수이므로 호출 측에서 run_in_executor로 실행해야 함."""
    market = PYKRX_INDEX_MARKET.get(name)
    target_name = PYKRX_INDEX_NAME.get(name)
    if not market or not target_name:
        return []
    try:
        from app.core import pykrx_light
        pkrx = pykrx_light.stock()
        import datetime as dt

        ticker = _pykrx_일봉코드(pkrx, name)
        if not ticker:
            return []

        days_map = {
            "1d": 5, "5d": 9,
            "1mo": 31, "3mo": 92, "6mo": 183,
            "1y": 366, "2y": 731, "3y": 1100, "5y": 1830, "10y": 3660, "max": 3660,
        }
        days = days_map.get(period, 366)
        today = dt.date.today()
        fromdate = (today - dt.timedelta(days=days)).strftime("%Y%m%d")
        todate = today.strftime("%Y%m%d")
        df = pkrx.get_index_ohlcv_by_date(fromdate, todate, ticker)
        df = df[df["종가"] > 0]
        return [
            {
                "date":   idx.strftime("%Y-%m-%d"),
                "open":   round(float(row["시가"]), 2),
                "high":   round(float(row["고가"]), 2),
                "low":    round(float(row["저가"]), 2),
                "close":  round(float(row["종가"]), 2),
                "volume": _거래량(row.get("거래량", 0)),
            }
            for idx, row in df.iterrows()
        ]
    except Exception as e:
        log.debug(f"pykrx 지수 OHLCV {name} 실패: {e}")
        return []
