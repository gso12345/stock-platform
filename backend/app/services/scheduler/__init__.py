"""백그라운드 데이터 갱신 — 서버가 뜰 때 띄운 루프들이 시세·지수·환율·순위·뉴스를 돌아가며 새로 받는다.

  tasks           백그라운드 일 띄우기 — 참조를 잡아 두고, 끝나면 로그를 남긴다
  indices         국내·미국 지수, 환율
  stocks          인기 종목 시세와 미국 순위표
  watched_prices  지금 화면에서 보고 있는 종목만 빠르게(장중 15초)
  alert_prices    가격 알림을 걸어 둔 종목의 시세와 알림 확인(30초)
  dividends       보유 종목의 배당을 미리 조금씩 채우기
  prefetch        무거운 선제 캐싱(큰 서버에서만 켠다)
  startup         서버가 뜬 직후 한 번 — 첫 화면이 기다리는 것부터 차례로
  periodic        주기 갱신 — 10초마다 돌며 무엇을 할 차례인지 본다
  start           루프들을 띄우는 곳(main.py 의 lifespan 이 부른다)

받는 곳: 한국은 네이버 금융(열쇠가 있으면 한국투자증권 KIS), 미국은 야후 금융.
"""
from .start import start_background_tasks

__all__ = ["start_background_tasks"]
