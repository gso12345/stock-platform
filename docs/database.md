# DB

운영은 PostgreSQL(Supabase), 내 컴퓨터는 SQLite입니다. 표는 `backend/app/models/` 에 있고 서버가 뜰 때 저절로 만들어집니다. 칸을 더하는 법은 [개발 문서](development.md#db에-칸을-더할-때)에 있습니다.

표는 두 가지입니다. **사용자의 것**은 잃으면 되돌릴 수 없어 백업해야 하고, **받아 둔 것**은 지워도 서버가 다시 받습니다.

## 사용자의 것

### 회원

| 표 | 담는 것 |
|---|---|
| `users` | 회원. 비밀번호는 해시만. 탈퇴하면 그 회원의 기록이 모든 표에서 지워집니다(`services/account_delete.py`). `withdrawn_at` 은 2026년 12월 전에 탈퇴해 기록이 남은 계정의 표시이고, 관리자 화면 › 유저 관리에서 지웁니다 |
| `user_profiles` | 별명, 소개, 프로필 사진 |
| `quant_score_weights` | 퀀트 점수의 내 가중치 |
| `push_subscriptions` | 웹 푸시를 켠 기기 |

### 관심종목 · 내 자산

| 표 | 담는 것 |
|---|---|
| `watchlists` · `watchlist_folders` · `watchlist_items` | 관심종목과 폴더 |
| `portfolios` · `portfolio_items` | 포트폴리오와 보유 종목 |
| `portfolio_trades` | 사고판 기록(실현 손익) |
| `portfolio_snapshots` | 날마다의 평가액. 자산 그래프의 재료 |
| `price_alerts` | 가격 알림 |
| `guru_follows` | 투자 대가 팔로우 |

### 백테스트 · 스크리닝

| 표 | 담는 것 |
|---|---|
| `strategies` · `backtest_results` | 전략저장소의 전략과 결과 |
| `portfolio_experiments` | 자산배분 백테스트에서 저장한 실험 |
| `screening_presets` | 스크리닝의 저장한 조건 |

### 커뮤니티

| 표 | 담는 것 |
|---|---|
| `stock_posts` · `stock_comments` | 글과 댓글 |
| `stock_post_images` | 글에 붙인 사진. 글을 지우거나 사진을 빼면 같이 지워집니다 |
| `stock_post_likes` · `stock_comment_likes` · `stock_post_poll_votes` | 좋아요, 투표 |
| `stock_post_saves` | 저장한 글 |
| `user_follows` · `user_blocks` | 팔로우, 차단 |
| `notifications` | 알림 |
| `dm_threads` · `dm_messages` | 1:1 대화 |
| `reports` | 신고 |

### 운영

| 표 | 담는 것 |
|---|---|
| `site_popups` | 공지 팝업 |
| `admin_logs` | 관리자가 한 일 |
| `app_settings` | 관리자 화면에서 정한 값(SEC 연락 이메일) |
| `system_settings` | 토큰 서명 키(`jwt_secret`), 공지 글, 표 도장. 모델이 없고 `main.py` 가 만듭니다 |
| `push_keys` | 웹 푸시의 열쇠 |
| `usage_counters` | 검색·기능 사용 횟수 |

표를 읽고 쓰는 것은 서버뿐입니다. Supabase의 Data API가 쓰는 역할에는 표 권한을 두지 않습니다(`backend/app/db/api_roles.py`).

`system_settings.jwt_secret` 과 `push_keys` 는 비밀값입니다. DB를 넘기거나 복사할 때 [같이 바꿉니다](handover.md#4-db를-함께-넘길-때).

## 받아 둔 것

| 표 | 담는 것 |
|---|---|
| `kr_tickers` · `us_tickers` | 상장 종목 목록 |
| `ranking_snapshots` | 마지막 순위 |
| `screening_snapshots` | 스크리닝 표의 재료(전 종목의 재무·시세·베타·예상 EPS·이름, ETF의 총보수) |
| `fundamentals_cache` · `financials_cache` · `metrics_history_cache` | 투자지표, 재무제표, 지표의 흐름 |
| `analyst_cache` · `forecasts_cache` · `earnings_cache` | 투자의견, 컨센서스, 실적 발표일 |
| `disclosures_cache` · `dart_corp_map_cache` | 국내 공시, DART 회사 번호 |
| `quant_metrics_cache` · `quant_percentile_cache` | 퀀트 점수의 재료와 분포 |
| `ipo_snapshots` | 공모주 기록 |
| `guru_snapshots` | 투자 대가의 보유 종목(`guru:이름`), 분기별 흐름(`flow:이름`), 증권 번호와 티커(`tickers`), 분할(`splits`), 공시 뒤 수익률(`returns`) |

## 크기

무료 DB는 500MB까지입니다. 사진이 가장 많이 차지합니다(글 하나에 네 장까지, 모두 합쳐 1MB 안쪽). 받아 둔 것은 모두 합쳐 수십 MB입니다.
