"""서버가 하는 일. 폴더마다 __init__.py 에 조각 지도가 있다.

  market/        시세·지수·환율·금리·순위·투자 대가
  listings/      상장 종목 목록, 이름, 검색
  fundamentals/  재무제표·투자지표·공시
  screening/     전 종목을 한 표로
  quant/         퀀트 점수
  backtest/      백테스트의 셈
  portfolio/     내 자산 — 날마다 평가액, 배당 달력, 보유 종목 뉴스, 매매 손익
  ipo_service/   공모주 상장일 시초가 예측
  scheduler/     뒤에서 도는 갱신(서버가 뜰 때·주기마다)

한 파일로 된 것:
  news_service    뉴스 모으기
  news_images     그림 없는 기사의 대표 사진 찾기
  ipo_calendar    공모주 일정을 캘린더 파일로
  alert_checker   가격 알림 확인
  push_service    웹 푸시 보내기
  account_delete  회원과 그 사람의 자료 지우기
  keep_awake      서버가 잠들지 않게
  demo_data       받을 곳이 없을 때 보여 줄 예시 값
"""
