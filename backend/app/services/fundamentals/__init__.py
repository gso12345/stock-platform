"""재무 — 투자지표(PER·PBR …), 재무제표, 공시.

  fundamentals_service  캐시 먼저 조회(메모리 → DB → 바깥)
  dart_service          국내 공시와 재무제표(OpenDART)
  naver_disclosures     국내 공시 목록(네이버, 열쇠 없이)
  kr_quarterly          국내 분기 순이익·자본 — dart_bulk 이 만든 파일(backend/data)을 읽는다
  dart_bulk             DART 일괄 파일을 파일 하나로 — 서버가 아니라 GitHub Actions 가 돌린다(kr-quarterly.yml)
  fmp_service           해외 재무제표(FMP, 열쇠 필요)
  sec_frames            해외 전 종목 재무(미국 SEC)
  valuation             가치 위치 — 지난 PER·PBR 가운데 지금이 어디쯤인지
"""
