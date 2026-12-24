"""일봉 — 기간 이름, 더 긴 일봉에서 잘라 쓰기, 표(DataFrame)를 화면이 쓰는 목록으로."""
from __future__ import annotations

from app.core.cache import cache
from app.core.lazy_modules import pd

#: 야후 기간 이름에 없어 시작 날짜로 받는 기간 — 이름 → 오늘부터 거슬러 갈 날수(get_ohlcv)
날짜로받는기간 = {"15y": 5479}

PERIOD_MAP = {
    "1d": "1d", "5d": "5d",
    "1m": "1mo", "1mo": "1mo", "3m": "3mo", "3mo": "3mo",
    "6m": "6mo", "6mo": "6mo",
    "1y": "1y", "2y": "2y", "3y": "3y", "5y": "5y", "10y": "10y", "max": "max",
}

#: 일봉을 잘라 쓸 수 있는 기간 — 이름 → 오늘부터 거슬러 갈 날수. 짧은 것부터(더 긴 것에서 자른다). 5d·1d 는
#  '마지막 거래일 몇 개' 라 날수가 아니라 봉 수로 자른다
_일봉기간_날수 = {"1mo": 31, "1m": 31, "3mo": 92, "3m": 92, "6mo": 183, "6m": 183, "1y": 366, "2y": 731,
                 "3y": 1096, "5y": 1827, "10y": 3653, "15y": 5479}
_일봉기간_봉수 = {"1d": 1, "5d": 5}
#: 잘라 낼 바탕으로 볼 더 긴 기간들(짧은 것부터 — 덜 큰 것을 꺼내야 압축 풀기가 싸다)
_긴기간들 = ("1y", "2y", "3y", "5y", "10y", "15y", "max")


def _긴_일봉에서(symbol: str, period: str) -> "list | None":
    """같은 종목의 더 긴 일봉이 신선하게 담겨 있으면 그것을 period 만큼 자른 것, 없으면 None"""
    if period in _일봉기간_날수:
        날수 = _일봉기간_날수[period]
        자르기 = None
    elif period in _일봉기간_봉수:
        날수 = 0
        자르기 = _일봉기간_봉수[period]
    else:
        return None
    for 긴것 in _긴기간들:
        if 긴것 == period:
            continue
        if 긴것 != "max" and _일봉기간_날수.get(긴것, 0) <= 날수:
            continue
        봉 = cache.get(f"ohlcv:{symbol}:{긴것}:1d")
        if not 봉:
            continue
        if 자르기:
            return list(봉[-자르기:])
        경계 = (pd.Timestamp.today().normalize() - pd.Timedelta(days=날수)).strftime("%Y-%m-%d")
        return [b for b in 봉 if str(b.get("date", ""))[:10] >= 경계]
    return None


def _봉목록(hist: pd.DataFrame, rp, 날짜들: list) -> list:
    """가격표(DataFrame) → [{date, open, high, low, close, volume}, …]

    iterrows 를 쓰지 않는다. iterrows 는 줄마다 pandas Series 를 새로 만들어,
    일봉 전체(1만 줄 남짓)면 0.4초가 걸렸다 — 0.15 CPU 로는 2.7초, 지수 상세가
    기본으로 여는 S&P500 전체(2만 5천 줄)는 5.7초다. 열을 통째로 파이썬 목록으로
    꺼내 짝지으면 같은 결과가 20배 넘게 빨리 나온다.

    값 다루는 법(rp, int)은 예전과 똑같이 둔다 — 반올림 하나 달라져도 차트의
    마지막 값이 시세와 어긋난다.

    시가·고가·저가·거래량이 빈(NaN) 줄은 종가·0 으로 채운다 — 종가는 앞에서 dropna 로 늘 있다. 예전엔 국내 종목의
    빈 시가 하나가 int(NaN) 으로 터져 시세 **전체**를 못 받았고(백테스트가 '종목 코드를 확인해 주세요'),
    미국은 NaN 이 그대로 나가 JSON 으로 못 바꿨다(점검). NaN 은 자기와 같지 않다(x == x 가 거짓)."""
    거래량 = hist["Volume"].tolist() if "Volume" in hist.columns else [0] * len(hist)
    return [
        {"date": d, "open": rp(o if o == o else c), "high": rp(h if h == h else c),
         "low": rp(l if l == l else c), "close": rp(c), "volume": int(v) if v == v else 0}
        for d, o, h, l, c, v in zip(
            날짜들, hist["Open"].tolist(), hist["High"].tolist(),
            hist["Low"].tolist(), hist["Close"].tolist(), 거래량,
        )
    ]


def _일자들(index) -> list:
    """일봉 이상의 날짜 — 예전 str(idx.date()) 와 같은 'YYYY-MM-DD'."""
    return index.strftime("%Y-%m-%d").tolist()
