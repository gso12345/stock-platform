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
| 국내 분기 순이익 · 자본 | DART 일괄 파일(열쇠 없이). 석 달마다 줄여 [코드와 함께](deploy.md#국내-분기-재무-새로-넣기) 배포 | `kr_quarterly.py`, `dart_bulk.py` |
| 해외 재무제표 | FMP(열쇠) → 야후 → SEC | `services/fundamentals/fundamentals_service.py` |
| 해외 전 종목 재무 | SEC EDGAR | `services/fundamentals/sec_frames.py` |
| 해외 전 종목 예상 PER | 야후 → Finnhub(열쇠) | `services/screening/quotes.py` |
| ETF 총보수 | 국내는 네이버, 해외는 야후 → 네이버 | `services/screening/quotes.py` |
| 국내 공시 | DART(열쇠), 없으면 네이버 | `dart_service.py`, `naver_disclosures.py` |
| 투자의견 · 목표주가 · 실적일 | 야후 → Finnhub(열쇠) → 네이버. 국내는 네이버 먼저 | `api/routes/stocks/analyst.py`, `foreign_targets.py` |
| 수급(외국인 · 기관) | KRX(pykrx) | `api/routes/stocks/flows.py` |
| ETF 보유 비중 | 국내는 네이버 → KRX, 해외는 야후와 네이버 | `services/market/etf_holdings.py`, `api/routes/stocks/flows.py` |
| 투자 대가(13F) | SEC EDGAR. 분할 기록과 공시 뒤 수익률은 야후 | `services/market/gurus/` |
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

## 투자 대가(13F)를 세는 법

미국 주식을 1억 달러 넘게 굴리는 곳은 분기가 끝나고 45일 안에 그 분기 말의 보유를 SEC에 냅니다. 누구를 볼지는 `services/market/gurus/people.py` 에 적습니다. 사람을 더하고 배포하면 서버가 5분 안에 받기 시작합니다.

| 말 | 뜻 |
|---|---|
| 신규 · 추가 · 축소 · 매도 | 앞 분기와 주식 수를 견준 것. 분할·병합이 있었으면 비율로 맞춘 뒤 견줍니다 |
| 순매수 인원 | (신규 + 추가한 사람) − (축소 + 매도한 사람). 음수면 순매도 |
| 새로 크게 산 | 새로 담았고 그 사람 포트폴리오의 1%가 넘는 종목 |
| 겹치는 비중 | 종목마다 두 사람 비중 가운데 작은 쪽을 모두 더한 값 |
| 상장 폐지 | 티커는 알지만 SEC의 새 결제 불이행 자료에 더는 안 나오는 종목 |

- 한 회사는 한 번만 셉니다. 종류가 여럿인 주식(구글 A·C)은 합치고, 한 사람은 한쪽으로만 셉니다.
- 새 공시를 낸 지 오래된 사람은 인원에서 뺍니다. 먼저 낸 사람이 있어 분기가 섞이면 화면에 적습니다.
- 공시에는 증권 번호(CUSIP)만 있습니다. 티커는 SEC의 결제 불이행 자료로 잇고, 거기 없으면 회사 이름이 우리 종목 목록에서 하나만 맞을 때 잇습니다(`tickers.py`).
- 회사가 증권 번호를 바꾸면 옛 번호와 이어 견줍니다(`splits.py`). 안 이으면 신규와 매도로 갈려 보입니다. 티커와 이름을 맞추는 규칙을 고쳤으면 `refresh.py` 의 `맞춤판` 을 올립니다. 공시를 다시 받지 않고 5분 안에 다시 맞춥니다.
- 상장이 끝난 회사는 네이버에 한글 이름이 없습니다. `services/listings/ticker_service/builtin.py` 의 `GONE_NAME_MAP` 에 적어 둡니다. 2026년 12월 뒤에 없어진 회사는 받아 둔 이름이 남아 있어 적지 않아도 됩니다.
- 3천 종목 넘게 굴리는 곳(시타델·르네상스·D.E. 쇼·밀레니엄)은 이번이나 앞 분기에 평가액이 500위 안에 든 종목만 남기고 셉니다(`people.py` 의 `keep`). 서버 메모리(512MB)를 아끼려는 것이고, 평가액·종목 수·비중은 공시 전부로 셉니다.
- 새 공시를 받는 동안에는 지난 값을 그대로 보입니다. 티커·증권 번호·분할을 다 맞춘 뒤 한꺼번에 바꿔 끼웁니다(`refresh.py`).

## 막혔는지 보는 곳

- 관리자 화면 › 시스템 — 곳마다 마지막으로 된 때와 실패한 까닭
- `/health` — 야후의 상태

## 이상한 값

야후의 재무는 가끔 단위나 통화가 틀립니다(예: ADR의 이익이 본국 돈으로 옴). 고치는 규칙은 `services/screening/table/corrections.py`, `services/market/foreign_cap.py`, `share_classes.py`, `share_counts.py` 에 모여 있습니다.
