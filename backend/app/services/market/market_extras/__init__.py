"""국내 시장 부가 데이터 — 선물(KOSPI200)·환율(원/달러·엔·유로)·금리(기준금리·CD·국고채·회사채)·변동성(VKOSPI).

  futures        KOSPI200 선물
  diagnosis      금리 원천마다 이번에 무엇이 돌아왔나(관리자 화면)
  rates_naver    네이버에서 받는 금리 — 목록 API, 지표 API, 시장지표 페이지
  rates_ecos     한국은행 ECOS 에서 받는 금리(열쇠가 있어야 한다)
  rates_krx      KRX(pykrx)에서 받는 국고채·회사채
  vkospi         변동성 지수
  us_rates       미국 금리·환율 배치, 환율 카드
  kr_rates       위의 원천들을 모아 국내 금리 목록 만들기
"""
