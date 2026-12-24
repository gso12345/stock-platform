# 자료를 받는 곳

대부분 열쇠 없이 받습니다. 공식 API가 아닌 곳이 많아 **예고 없이 모양이 바뀌거나 막힐 수 있습니다.** 그래서 한 가지를 여러 곳에서 받고, 모두 안 되면 DB에 남긴 마지막 값을 보여 줍니다.

돈을 받는 서비스로 운영하려면 곳마다 이용 약관을 확인해야 합니다. 특히 시세를 다시 보여 주는 일은 거래소와 계약이 필요할 수 있습니다.

## 무엇을 어디서

앞의 것이 안 되면 뒤의 것을 씁니다.

| 자료 | 받는 곳 | 코드 |
|---|---|---|
| 국내 시세 | 한국투자증권(열쇠) → 네이버 → 야후 | `services/market/kis_service.py`, `price_fetcher/` |
| 해외 시세 | Finnhub(열쇠) → 야후 | `services/market/finnhub_service.py`, `price_fetcher/` |
| 국내 지수 | 네이버 → KRX(pykrx) → 야후 | `price_fetcher/naver_index.py`, `krx_index.py` |
| 해외 지수 · 환율 | 야후 | `yf_service/`, `price_fetcher/fx.py` |
| 차트 | 한국투자증권(열쇠, 국내 일봉) → 야후. 국내 지수는 네이버 | `api/routes/stocks/price.py`, `yf_service/history.py` |
| 국내 금리 | 네이버, 한국은행(열쇠), KRX | `market_extras/` |
| 국내 종목 목록 | KRX → GitHub의 FinanceData 묶음 → pykrx | `services/listings/krx_listing.py` |
| 해외 종목 목록 | NASDAQ Trader → GitHub의 US-Stock-Symbols | `services/listings/us_listing.py` |
| 해외 종목의 한글 이름 | 네이버 해외주식 | `services/listings/naver_world.py` |
| 국내 순위 | 네이버 → KRX 전일 종가 | `ranking_service/kr.py` |
| 해외 순위 · 시가총액 · 업종 | 나스닥 → 야후 | `ranking_service/us_nasdaq.py` |
| 국내 재무제표 | 야후 → DART(열쇠) → 네이버 | `services/fundamentals/fundamentals_service.py` |
| 국내 전 종목 지표 | KRX(회원), 네이버, DART(열쇠) | `services/screening/sources.py` |
| 국내 분기 순이익 · 자본 | DART 일괄 파일(열쇠 없이) | `dart_bulk.py`, `.github/workflows/kr-quarterly.yml` |
| 해외 재무제표 | FMP(열쇠) → 야후 → SEC | `services/fundamentals/fundamentals_service.py` |
| 해외 전 종목 재무 | SEC EDGAR | `services/fundamentals/sec_frames.py` |
| 해외 전 종목 예상 PER | 야후 → Finnhub(열쇠) | `services/screening/quotes.py` |
| ETF 총보수 | 국내는 네이버, 해외는 야후 → 네이버 | `services/screening/quotes.py` |
| 국내 공시 | DART(열쇠), 없으면 네이버 | `dart_service.py`, `naver_disclosures.py` |
| 투자의견 · 목표주가 · 실적일 | 야후 → Finnhub(열쇠) → 네이버. 국내는 네이버 먼저 | `api/routes/stocks/analyst.py`, `foreign_targets.py` |
| 수급(외국인 · 기관) | KRX(pykrx) | `api/routes/stocks/flows.py` |
| ETF 보유 비중 | 국내는 네이버 → KRX, 해외는 야후와 네이버 | `services/market/etf_holdings.py`, `api/routes/stocks/flows.py` |
| 투자 대가(13F) | SEC EDGAR | `services/market/gurus/` |
| 공모주 | 38커뮤니케이션 | `services/ipo_service/` |
| 뉴스 | 언론사 RSS(국내 29곳 · 해외 17곳), 네이버, 구글 뉴스, 야후 | `services/news_service.py`, `api/routes/stocks/news.py` |

## 한도와 버릇

| 곳 | 알아 둘 것 |
|---|---|
| 야후 | 클라우드 서버의 주소를 자주 막습니다(429). 열쇠(crumb)가 필요한 길과 아닌 길이 있어 `yahoo_crumb.py` 가 아껴 씁니다 |
| Finnhub 무료 | 분당 60번. 종목 상세를 한 번 열 때 세 번, 스크리닝이 분당 20번까지 씁니다 |
| DART | 하루 20,000번 |
| FMP 무료 | 하루 250번 |
| SEC | 초당 10번. 연락처를 적은 User-Agent가 없으면 막습니다. 관리자 화면 › 시스템에서 이메일을 넣습니다 |
| KRX | 전 종목 지표는 회원 로그인이 있어야 합니다 |
| 38커뮤니케이션 · 언론사 | 한꺼번에 두드리지 않도록 사이를 띄웁니다 |

## 막혔는지 보는 곳

- 관리자 화면 › 시스템 — 곳마다 마지막으로 된 때와 실패한 까닭
- `/health` — 야후의 상태

## 이상한 값

야후의 재무는 가끔 단위나 통화가 틀립니다(예: ADR의 이익이 본국 돈으로 옴). 고치는 규칙은 `services/screening/table/corrections.py`, `services/market/foreign_cap.py`, `share_classes.py`, `share_counts.py` 에 모여 있습니다.
