"""실시간 시세·지수·환율 받기.

  naver_stocks   국내 종목 — 네이버 금융 모바일 API(무료, 실시간)
  naver_index    국내 지수 — 네이버 금융
  krx_index      국내 지수 — pykrx(KRX 공식 자료). 네이버·야후가 다 안 될 때
  yahoo_base     야후에 물을 때 쓰는 머리말과 서버 고르기(query1 / query2)
  yahoo_spark    여러 종목 시세 — 열쇠(crumb) 없이 되는 길
  yahoo_quotes   여러 종목 시세 — 열쇠가 있는 길부터 차례로
  fx             원/달러·원/유로
"""
from .fx import get_eurkrw, get_usdkrw
from .krx_index import fetch_pykrx_index, fetch_pykrx_index_ohlcv
from .naver_index import fetch_naver_index_ohlcv, fetch_naver_indices, 지수쉼표
from .naver_stocks import (
    NAVER_HEADERS,
    fetch_naver_closes,
    fetch_naver_prices_light,
    fetch_naver_stock,
    fetch_naver_stocks,
)
from .yahoo_quotes import (
    fetch_yf_index_quotes,
    fetch_yf_quote_extended,
    fetch_yf_quotes,
    fetch_yf_quotes_with_fallback,
)
from .yahoo_spark import fetch_yf_closes, 날짜종가들_읽기

__all__ = [
    "NAVER_HEADERS", "fetch_naver_stock", "fetch_naver_prices_light", "fetch_naver_stocks", "fetch_naver_closes", "지수쉼표",
    "fetch_naver_indices", "fetch_naver_index_ohlcv", "fetch_pykrx_index", "fetch_pykrx_index_ohlcv", "날짜종가들_읽기",
    "fetch_yf_closes", "fetch_yf_quotes", "fetch_yf_quote_extended", "fetch_yf_index_quotes",
    "fetch_yf_quotes_with_fallback", "get_usdkrw", "get_eurkrw",
]
