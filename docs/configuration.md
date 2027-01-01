# 환경변수

서버는 환경변수나 `backend/.env` 를 읽습니다. 본보기는 [`backend/.env.example`](../backend/.env.example)입니다. 아무것도 안 적어도 뜹니다. 키가 없는 곳의 자료만 빠지거나 다른 곳에서 받습니다.

키와 비밀번호는 저장소에 올리지 말고 배포하는 곳의 설정 화면에만 넣습니다.

## 꼭 필요한 것 (운영)

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./stockplatform.db` | DB 주소. 운영은 PostgreSQL. SQLite로 두면 다시 배포할 때마다 자료가 사라집니다 |
| `FRONTEND_URL` | 내 컴퓨터(`http://localhost:5173`) | 화면 주소. 이 주소에서 온 요청만 받습니다(CORS). 여럿이면 쉼표로. 운영에서 빠뜨리면 화면에 자료가 하나도 안 나오고, 서버 기록 첫머리에 까닭이 남습니다 |
| `ADMIN_USERNAME` | 없음 | 관리자 아이디. [정하는 차례](deploy.md#관리자-정하기)가 있습니다 |
| `APP_ENV` | DB로 정함 | `development` · `staging` · `production`. 비우면 SQLite는 개발, 그 밖은 운영입니다. 운영에서는 API 설명서가 닫히고 내 컴퓨터 주소를 안 받습니다 |
| `SECRET_KEY` | 없음 | 로그인 토큰의 서명 키. 없으면 처음 뜰 때 만들어 DB에 둡니다. DB에 있는 키가 먼저입니다 |

## 자료를 더 받게 하는 키

모두 선택입니다. 어디서 받는지는 [data-sources.md](data-sources.md)에 있습니다.

| 이름 | 어디서 | 있으면 |
|---|---|---|
| `FINNHUB_API_KEY` | [finnhub.io](https://finnhub.io) 무료 | 해외 실시간 시세, 투자의견, 실적 일정, 스크리닝의 해외 예상 PER |
| `DART_API_KEY` | [OpenDART](https://opendart.fss.or.kr) 무료 | 국내 공시 목록, 스크리닝의 국내 전 종목 재무, 야후에 없는 종목의 재무제표 |
| `KIS_APP_KEY` · `KIS_APP_SECRET` · `KIS_IS_REAL` | [한국투자증권 Open API](https://apiportal.koreainvestment.com), 계좌 필요 | 국내 실시간 시세. `KIS_IS_REAL` 은 실전이면 `true`, 모의면 `false` |
| `FMP_API_KEY` | [Financial Modeling Prep](https://financialmodelingprep.com) | 해외 재무제표 |
| `BOK_API_KEY` | [한국은행 ECOS](https://ecos.bok.or.kr) 무료 | 국내 기준금리·국고채. 기본값 `sample` 은 몇 줄만 줍니다 |
| `KRX_ID` · `KRX_PW` | [KRX 정보데이터시스템](https://data.krx.co.kr) 회원 | 국내 전 종목 PER·PBR·배당·업종을 한 번에 |
| `SEC_USER_AGENT` | 직접 적음(예: `MyApp me@example.com`) | 미국 SEC가 요구하는 연락처. 관리자 화면 › 시스템에서도 넣을 수 있습니다 |
| `KR_QUARTERLY_URL` | `kr-quarterly.yml` 이 만든 파일 | 국내 분기 순이익·자본. 비우면 Render에 연결한 저장소의 `data-kr-quarterly` 가지에서 받습니다. 다른 곳에 두었으면 적습니다(`{code}` 자리에 종목코드) |

## 소셜 로그인

넣은 것만 로그인 화면에 단추가 뜹니다.

| 이름 | 뜻 |
|---|---|
| `OAUTH_REDIRECT_BASE` | 서버 주소. 비우면 Render가 알려 주는 주소를 쓰니, 서버에 도메인을 따로 붙였을 때만 적습니다. 각 사이트에 등록할 콜백은 `<서버 주소>/api/v1/auth/oauth/<google·naver·kakao>/callback` |
| `GOOGLE_CLIENT_ID` · `GOOGLE_CLIENT_SECRET` | Google Cloud Console |
| `NAVER_CLIENT_ID` · `NAVER_CLIENT_SECRET` | 네이버 개발자센터 |
| `KAKAO_CLIENT_ID` · `KAKAO_CLIENT_SECRET` | 카카오 개발자 |

## 화면 (빌드할 때)

| 이름 | 뜻 |
|---|---|
| `VITE_API_URL` | 서버 주소. 비우면 같은 주소의 `/api` 를 씁니다(내 컴퓨터) |
| `VITE_SITE_URL` | 화면의 바깥 주소. 비우면 Vercel이 알려 주는 주소를 씁니다. 둘 다 없으면 사이트맵과 검색에 알리는 주소를 만들지 않습니다 |

## 큰 서버로 옮길 때

기본값은 메모리 512MB · CPU 0.15개에 맞춰 있습니다. 메모리 2GB라면 이 정도부터 해 볼 만합니다.

```
MEMORY_LIMIT_MB=2048
MAX_CACHE_BYTES=419430400
ENABLE_HEAVY_PREFETCH=1
SCREEN_SCAN_WORKERS=8
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=10
SELF_PING_SEC=0
```

## 조절값

대개 건드릴 일이 없습니다. 까닭은 코드의 주석에 있습니다.

### 메모리와 캐시

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `MEMORY_LIMIT_MB` | 512 | 서버의 메모리 한도(MB) |
| `MEMORY_WORK_CEILING` | 0.9 | 뒤에서 도는 일(자료 받기·표 짓기)은 지금 쓰는 메모리에 그 일이 더 쓸 몫을 더해 이 비율 아래일 때만 합니다 |
| `MEMORY_HEAVY_THRESHOLD` | 0.75 | 얼마나 더 쓸지 모르는 무거운 일은 이 비율을 넘으면 건너뜁니다 |
| `MEMORY_TRIM_THRESHOLD` · `MEMORY_TRIM_MIN_INTERVAL` | 0.85 · 30초 | 이 비율을 넘으면 메모리를 정리합니다 |
| `MAX_CACHE_BYTES` | 80MB | 응답 캐시의 상한 |
| `CACHE_COMPRESS_OVER` | 256KB | 이보다 큰 값은 눌러서 둡니다 |
| `STALE_MAX_BYTES` · `STALE_MAX_ITEMS` | 16MB · 400 | 바깥이 막혔을 때 쓸 지난 값의 상한 |
| `STALE_SHARED_MAX_BYTES` · `STALE_SHARED_MAX_ITEMS` | 8MB · 200 | 〃 (모두가 같이 보는 것) |
| `STALE_PRICE_MAX_BYTES` · `STALE_PRICE_MAX_ITEMS` | 6MB · 3,000 | 〃 (시세) |
| `LAST_QUOTE_MAX_ITEMS` | 10,000 | 마지막 가격을 기억할 종목 수 |
| `MALLOC_ARENA_MAX` | 2(코드에서도 겁니다) | 메모리 조각을 줄이는 리눅스 설정 |
| `MEM_TRACE` | 끔 | `1` 이면 어디서 메모리를 쓰는지 기록합니다. 느려지니 잠깐만 |
| `ERROR_MAX_KINDS` | 200 | 관리자 화면에 들고 있을 오류 종류 수 |
| `VISITOR_MAX_FINGERPRINTS` | 200,000 | 하루에 셀 방문자 수의 상한 |

### DB

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `DB_POOL_SIZE` · `DB_MAX_OVERFLOW` | 5 · 5 | 연결 수 |
| `DB_POOL_TIMEOUT` | 10초 | 연결을 기다리는 한도 |
| `DB_IDLE_PING_SEC` | 30초 | 이만큼 넘게 논 연결은 쓰기 전에 살아 있나 확인합니다. 끊겼으면 새로 잇습니다 |

### 뒤에서 도는 일

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `IDLE_PAUSE_SEC` | 600초 | 이만큼 아무도 안 쓰면 주기 갱신을 쉽니다 |
| `SELF_PING_SEC` | 480초 | 이만큼 아무도 안 오면 스스로 제 주소를 두드려 잠들지 않게 하고, 주기 갱신도 이어 갑니다(Render에서만). 0이면 끕니다 |
| `STARTUP_WARM_DELAY` · `STARTUP_FIRST_WAIT` | 2초 · 20초 | 뜬 직후 첫 화면을 준비하는 시간 |
| `ENABLE_HEAVY_PREFETCH` | 끔 | `1` 이면 재무까지 미리 받습니다. 큰 서버에서만 |
| `KR_TICKER_TTL_SEC` · `US_TICKER_TTL_SEC` | 12시간 · 24시간 | 상장 종목 목록을 다시 받는 간격 |
| `KR_RATES_REFRESH_WAIT_SEC` · `KR_RATES_SLOW_SOURCE_SEC` | 90초 · 30초 | 국내 금리를 기다리는 한도 |

### 바깥에 묻기

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `FETCH_MISS_TTL` | 60초 | 못 받았을 때 다시 안 묻는 시간 |
| `FETCH_WAIT_SEC` | 4초 | 화면이 새 값을 기다려 주는 한도 |
| `FETCH_INFLIGHT_MAX_SEC` | 180초 | '받는 중' 표시를 믿는 한도 |
| `FX_MISS_TTL` · `FX_WAIT_SEC` | 60초 · 3초 | 환율의 것 |
| `EXTRAS_MISS_TTL` · `US_RATES_WAIT_SEC` | 60초 · 30초 | 해외 금리·환율의 것 |
| `RATE_REST_AFTER` · `RATE_PROBE_SLOTS` | 3번 · 2곳 | 금리 주소를 쉬게 하는 기준, 다시 찔러볼 수 |
| `INDEX_REST_AFTER` · `INDEX_PROBE_EVERY` | 5번 · 60회 | 지수 주소를 쉬게 하는 기준, 다시 찔러볼 간격 |
| `INDEX_COLD_WAIT` · `INDEX_COLD_RETRY` · `INDEX_REFILL_MIN_GAP` | 3초 · 60초 · 30초 | 지수가 하나도 없을 때 기다리기 |
| `DASH_BG_REFRESH_MAX_SEC` | 180초 | 대시보드를 뒤에서 채우는 일의 한도 |
| `PRICE_BATCH_TIMEOUT` | 3초 | 내 자산·관심종목 시세를 기다리는 한도 |
| `PYKRX_CONNECT_TIMEOUT` · `PYKRX_READ_TIMEOUT` | 5초 · 15초 | KRX의 한도 |
| `SANITY_STUCK_SEC` | 3시간 | 값이 이만큼 안 변하면 의심합니다 |
| `YF_REQUEST_TIMEOUT` | 10초 | 야후 요청 하나의 한도 |
| `YF_AUTH_REST_SEC` · `YF_RAW_REST_SEC` · `YF_SPARK_REST_SEC` | 60초 · 6시간 · 5분 | 야후의 세 길이 막혔을 때 쉬는 시간 |
| `YF_SPARK_BATCH` · `YF_MAX_SINGLE_FALLBACK` | 20 · 20 | 한 번에 묻는 종목 수, 하나씩 다시 물을 종목 수 |

### 스크리닝과 순위

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `SCREEN_TABLE_TTL_SEC` | 300초 | 표를 새로 만드는 간격 |
| `SCREEN_FIRST_WAIT_SEC` | 5초 | 표가 없을 때 기다려 주는 시간 |
| `SCREEN_FULL_TTL_SEC` · `SCREEN_PRICE_TTL_SEC` | 6시간 · 300초 | 주요 종목의 재무 · 가격을 다시 받는 간격 |
| `SCREEN_SCAN_WORKERS` | 4 | 동시에 묻는 수 |
| `SCREEN_MEMORY_STOP` | 0.9 | 이 메모리 비율을 넘으면 받기를 멈춥니다 |
| `SCREEN_NAVER_PER_RUN` · `SCREEN_NAVER_EVERY_SEC` | 120 · 180초 | 국내 지표를 한 번에 받는 수와 간격 |
| `SCREEN_PX_PER_RUN` · `SCREEN_PX_EVERY_SEC` | 300 · 600초 | 1년 시세와 베타의 것 |
| `SCREEN_FIN_PER_RUN` · `SCREEN_FIN_EVERY_SEC` · `SCREEN_FIN_TOP` | 100 · 600초 · 10,000 | 국내·해외 재무의 것, 해외는 시가총액 몇 위까지 |
| `SCREEN_FIN_PER_REFRESH` · `SCREEN_FIN_BUDGET_SEC` | 60 · 120초 | 주요 종목을 새로 찍을 때 연간 흐름을 받는 수와 한도 |
| `SCREEN_ETF_US_TOP` · `SCREEN_ETF_KR_TOP` | 60 · 20 | 종목마다 자세히 받을 ETF 수 |
| `US_SWEEP` · `US_STARTUP_SWEEP` | 1,500 · 300 | 해외 시세를 한 번에 훑는 종목 수(평소 · 막 떴을 때) |
| `US_NASDAQ_RETRY_SEC` | 3,600초 | 나스닥 목록을 못 받았을 때 다시 묻는 간격 |

### 뉴스

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `NEWS_FEED_TIMEOUT` | 10초 | 언론사 하나를 기다리는 시간 |
| `NEWS_FEED_WORKERS` · `NEWS_FEED_BATCH` · `NEWS_ROUND_BUDGET` | 0(알아서) | 동시에 받는 수, 한 번에 받는 곳 수, 한 번의 시간 |
| `NEWS_FEED_REST_AFTER` · `NEWS_FEED_PROBE` | 5번 · 2곳 | 실패한 곳을 쉬게 하는 기준, 다시 찔러볼 수 |
| `NEWS_MISS_TTL` | 90초 | 빈손일 때 다시 안 훑는 시간 |

### 공모주

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `IPO_SOURCE_BASE` | 38커뮤니케이션 | 받는 곳 |
| `IPO_REFRESH_SEC` · `IPO_DETAIL_REFRESH_SEC` · `IPO_RETRY_SEC` | 30분 · 1시간 · 10분 | 목록 · 상세를 받는 간격, 실패했을 때 쉬는 시간 |
| `IPO_PAGES` · `IPO_BACKFILL_PAGES` · `IPO_DETAIL_MAX` | 2 · 50 · 400 | 받는 쪽 수(평소 · 처음), 상세를 받는 수 |
| `IPO_PAGE_PAUSE` · `IPO_DETAIL_PAUSE` | 0.3초 · 0.5초 | 쪽 사이에 쉬는 시간 |

### 알림

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `VAPID_PRIVATE_KEY` | DB에 있는 것 | 웹 푸시의 열쇠. 없으면 처음 쓸 때 만들어 DB에 둡니다. 바꾸면 켜 둔 기기가 모두 다시 켜야 합니다 |

`RENDER_EXTERNAL_URL` · `RENDER_GIT_REPO_SLUG` 는 Render가 넣어 주는 값이라 적지 않습니다.
