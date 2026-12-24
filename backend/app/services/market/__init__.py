"""시세·지수·환율·금리·순위 — 바깥에서 값을 받아 오는 곳.

폴더:
  yf_service/       야후 — 시세·일봉·지표·전 종목 훑기
  price_fetcher/    여러 종목 시세를 한꺼번에(네이버·야후), 지수, 환율
  market_extras/    선물·금리·환율·변동성
  ranking_service/  순위(국내·해외)
  gurus/            투자 대가(미국 SEC 13F)

시세:
  kis_service       한국투자증권 Open API(열쇠 필요)
  finnhub_service   Finnhub(열쇠 필요)
  cached_prices     이미 받아 둔 시세(내 자산·관심종목 목록용)
  watched           지금 화면에서 보고 있는 종목
  market_hours      장 시간
  bars              일봉 다루기

야후의 요약과 재무:
  yahoo_crumb       야후의 열쇠(crumb)를 아껴 쓰기
  yahoo_financials  재무제표·주식 수·월별 종가

값 바로잡기 — 외국 회사, 여러 종류의 주식:
  foreign_cap       본국 돈으로 온 시가총액을 달러로
  share_classes     한 회사의 여러 종류 주식(GOOGL·GOOG …)
  share_counts      주식 수를 두 곳에서 맞대어 고르기
  sector_fill       빠진 업종 찾기

그 밖:
  etf_holdings      ETF 보유 비중
  foreign_targets   해외 종목의 목표주가(네이버)
"""
