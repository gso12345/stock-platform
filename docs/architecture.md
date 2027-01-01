# 구조

## 한눈에

```mermaid
flowchart LR
  사람["브라우저<br>(PC·휴대폰, 설치형 PWA)"]
  화면["Vercel<br>화면 파일(정적)"]
  서버["Render<br>FastAPI 서버 1대"]
  DB[("Supabase<br>PostgreSQL")]
  밖["바깥 자료<br>네이버·야후·KRX·DART·SEC·나스닥 …"]
  일["GitHub Actions<br>시험·백업·분기 재무·살펴보기"]
  가지[("data-kr-quarterly 가지<br>국내 분기 재무 JSON")]

  사람 -- "화면 받기" --> 화면
  사람 -- "/api/v1 · /ws" --> 서버
  서버 --> DB
  서버 -- "받아서 캐시에" --> 밖
  서버 -- "국내 분기 재무" --> 가지
  일 --> 가지
  일 -- "하루 한 번 백업" --> DB
```

서버는 한 대를 전제로 합니다. 캐시, 요청 제한, 실시간 연결 수, 방문자 수를 프로세스 메모리에 들고 있습니다. 여러 대로 늘리려면 이것부터 바깥(Redis 등)으로 옮겨야 합니다.

지금 배포 환경은 Render 무료 요금제(메모리 512MB, CPU 0.1~0.15개)입니다. 코드 곳곳의 '조금씩 나눠 받기', '메모리가 모자라면 건너뛰기', '무거운 라이브러리는 쓸 때 부르기'가 여기에 맞춘 것입니다. 큰 서버로 옮기면 [환경변수](configuration.md#큰-서버로-옮길-때)로 늘릴 수 있습니다.

## 서버

### 요청이 지나가는 길

1. **미들웨어**(`app/main.py`) — 본문 크기 제한 → CORS → 압축 → 보안 머리말 → 사용 기록 → 요청 제한(slowapi)
2. **라우터**(`app/api/routes`) — 받은 값 확인(pydantic), 로그인 확인(`core/deps.py`), 내 것인지 확인
3. **서비스**(`app/services`) — 셈하기, 바깥에서 받기
4. **캐시**(`core/cache.py`) → 없으면 **DB** → 없으면 **바깥**

크고 잘 안 바뀌는 답(투자 대가의 목록과 상세)은 미리 지어 눌러(gzip) 두고 그대로 보냅니다. 브라우저가 같은 것을 이미 가졌으면 본문 없이 304로 답합니다(`core/ready_json.py`).

주소는 모두 `/api/v1` 아래에 있습니다. 내 컴퓨터에서는 `http://localhost:8000/docs` 에서 전체 목록을 봅니다(운영에서는 닫힙니다).

### 폴더

```
app/
  main.py              앱을 만들고 공통 처리와 주소를 붙인다. 표 준비도 여기(_표_준비)
  api/
    routes/            주소 하나에 함수 하나
      stocks/          종목 상세 — 탭마다 파일 하나(차트·재무·뉴스·공시 …)
      community/       글·댓글·피드·프로필·알림·신고
      backtest/        백테스트와 전략저장소
      admin/           관리자
      auth · dashboard · screening · portfolio · watchlist · alerts · ipo · gurus · dm · push · search
    websocket/         실시간 시세 — 캐시에 있는 값만 보낸다
  services/
    market/            시세·지수·환율·금리·순위
      yf_service/        야후 — 시세·일봉·지표
      price_fetcher/     여러 종목 시세를 한꺼번에(네이버·야후)
      market_extras/     선물·금리·환율·변동성
      ranking_service/   순위
      gurus/             투자 대가(SEC 13F)
    listings/          상장 종목 목록, 이름, 검색
    fundamentals/      재무제표·투자지표·공시(DART·SEC·FMP·야후)
    screening/         전 종목을 한 표로
    quant/             퀀트 점수
    backtest/          백테스트의 셈
    portfolio/         평가액 기록, 배당 달력, 보유 뉴스, 매매 손익
    ipo_service/       공모주와 시초가 예측
    scheduler/         뒤에서 도는 갱신
    news_service · push_service · alert_checker · keep_awake · account_delete …
  core/                설정, 캐시, 인증, 요청 제한, 메모리, 바깥에 묻는 규칙
  models/  db/         표, DB 연결, 표 도장
```

큰 분야는 폴더 하나로 나눠 두었습니다. 폴더의 `__init__.py` 맨 위에 조각마다 하는 일을 적은 지도가 있으니 거기부터 읽으면 됩니다.

### 바깥에 묻는 규칙

받아 오는 곳이 많고 자주 막힙니다. 그래서 어디서 받든 같은 규칙을 씁니다.

| 규칙 | 어디 |
|---|---|
| 캐시를 먼저 보고, 낡았으면 지난 값을 먼저 주고 뒤에서 새로 받는다 | `core/fetchcache.py` |
| 빈손도 잠깐 기억한다 — 막힌 곳을 요청마다 두드리지 않는다 | `core/fetchcache.py` |
| 같은 것을 동시에 두 번 받지 않는다 | `core/single_flight.py` |
| 잇달아 실패한 곳은 쉬게 하고 가끔만 다시 물어본다 | `core/backoff.py` |
| 한 사람이 바깥에 묻게 하는 횟수에 상한을 둔다 | `core/external_budget.py` |
| 이상한 값(0원, 하루 90% 변동 …)을 알아챈다 | `core/sanity.py` |
| 마지막으로 받은 것을 DB에 남겨, 다시 떠도 빈 화면이 아니게 한다 | `*_cache` · `*_snapshots` 표 |

어디가 막혀 있는지는 관리자 화면 › 시스템에서 봅니다(`core/health.py`).

### 뒤에서 도는 일

`services/scheduler/start.py` 가 서버가 뜰 때 띄웁니다.

| 일 | 간격 | 파일 |
|---|---|---|
| 시작 직후 첫 화면에 필요한 것 받기 | 한 번 | `startup.py` |
| 지수·환율·순위·금리·뉴스·종목 목록·자산 기록 갱신 | 10초마다 차례를 본다. 10분 넘게 아무도 안 쓰면 쉰다 | `periodic.py` |
| 화면에 떠 있는 종목 시세 | 장중 15초 | `watched_prices.py` |
| 투자 대가의 새 공시 확인과 받기, 팔로우한 사람에게 알리기 | 5분마다 차례를 본다. 한 사람은 6시간에 한 번 | `periodic.py` → `services/market/gurus/refresh.py` |
| 가격 알림 확인, 공모주 아침 알림 | 30초 | `alert_prices.py` |
| 잠들지 않게 스스로 두드리기. 이것도 '쓰는 중'으로 세어 위의 갱신이 쉬지 않는다 | 아무도 안 온 지 8분(Render에서만) | `services/keep_awake.py` |

### 표 준비

따로 마이그레이션 도구를 쓰지 않습니다. 서버가 뜰 때 `main._표_준비` 가 없는 표·칸·인덱스를 더합니다. 표 모양을 정하는 파일(`models/*.py`, `main.py`)이 지난번과 같으면 건너뜁니다(`db/schema_stamp.py`). 칸을 더하는 법은 [개발 문서](development.md#db에-칸을-더할-때)에 있습니다.

### 로그인

JWT 토큰 하나를 씁니다. 서명 키는 처음 뜰 때 만들어 DB(`system_settings.jwt_secret`)에 둡니다. 비밀번호를 바꾸거나 '다른 기기 로그아웃'을 누르면 `users.token_version` 이 올라 옛 토큰이 모두 막힙니다. 관리자는 환경변수 `ADMIN_USERNAME` 으로 정합니다([배포 문서](deploy.md#관리자-정하기)).

## 화면

### 폴더

```
src/
  main.tsx             시작점 — 주소와 화면을 잇는다
  routes/pages.ts      화면을 나눠 받기(lazy). 메뉴에 손을 대면 미리 받는다
  pages/               화면 하나에 파일 하나 — 조각을 자리에 놓고 잇는 일만 한다
  components/
    layout/            틀 — 옆 메뉴, 아래 탭, 검색, 시작 화면
    ui/                어디서나 쓰는 부품 — 카드·단추·탭·창(부품마다 한 파일, 가져올 때는 @/components/ui)
    common/            여러 화면이 쓰는 조각 — 종목 표, 끌어서 순서 바꾸는 목록, 오류 화면
    chart/             캔들 차트(stock/)와 지표, 원그래프, 막대그래프 틀
    dashboard/ stock/ portfolio/ screening/ backtest/ quant/ gurus/ ipo/ watchlist/ community/ dm/ admin/ account/
                       화면별 조각. 큰 화면은 주제별 폴더로 한 번 더 나눈다
                       (stock/financial, backtest/signal·allocation, community/feed·post·write, admin/system …)
  api/                 서버 부르기 — 분야마다 파일 하나. 화면은 api/stocks 에서 모두 가져온다
  hooks/               같이 쓰는 동작. 한 화면만 쓰는 것은 hooks/<화면>/ (portfolio, watchlist, stock, chat …)
  utils/               셈·글자 다루기(화면 없이도 도는 함수)
  store/               로그인 상태, 설정, 실시간 연결 상태(zustand)
  constants/           탭·색·약관·업데이트 내역 같은 고정값
```

### 서버에서 받은 값

- 모든 요청은 `api/client.ts` 를 지납니다. 로그인 토큰과 시간 상한을 붙이고, 로그인이 끊기면 로그인 화면으로 보냅니다.
- 받은 값은 TanStack Query가 들고 있습니다. 다음에 열 때 바로 보이도록 일부를 브라우저에 남깁니다(`api/queryPersist.ts`). 로그아웃하면 그 사람 것은 지웁니다.
- 실시간 시세는 WebSocket입니다(`hooks/useWebSocket.ts`). 끊기면 간격을 늘려 가며 다시 붙습니다.

### 보던 것

고른 탭·거르기·정렬처럼 뒤로 왔을 때 그대로여야 하는 것은 주소에 남깁니다. 투자 대가 화면은 `hooks/useViewState.ts` 의 `use보던것` 을 씁니다. 고칠 때마다 방문 기록이 쌓이지 않아 뒤로 가기 한 번이면 앞 화면으로 갑니다.

### 디자인

색·글꼴은 `index.css` 의 변수로 정합니다. 라이트·다크(또는 기기 설정)와, 설정에서 고르는 예전 디자인(`design-classic`)이 있습니다. 화면이 그려지기 전에 `index.html` 의 짧은 스크립트가 테마를 먼저 입힙니다. 이 스크립트를 고치면 `vercel.json` 두 곳의 `script-src` 해시도 같이 고쳐야 합니다(시험이 알려 줍니다).
