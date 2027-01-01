# 배포

`main` 에 올리면 Render와 Vercel이 각자 가져가 배포합니다. 서버는 2분, 화면은 4분쯤 걸립니다.

## 처음부터 배포하기

### 1. DB — Supabase

1. 프로젝트를 만듭니다. 지역은 서버와 같은 곳으로 고릅니다(`render.yaml` 의 `oregon` 이면 **West US (Oregon)**). 요청 하나에 DB를 여러 번 오가므로, 멀면 그만큼 느려집니다. **Data API**는 끕니다 — 서버가 DB에 직접 붙어 쓰지 않습니다.
2. **Session pooler**(포트 5432) 주소를 받아 둡니다. 이것이 `DATABASE_URL` 입니다.

표는 서버가 처음 뜰 때 만듭니다.

### 2. 서버 — Render

**New › Blueprint**로 저장소를 고르면 `render.yaml` 대로 만들어집니다. 손으로 Web Service를 만들면 `render.yaml` 의 값이 쓰이지 않으니 아래를 직접 넣습니다.

| 칸 | 값 |
|---|---|
| Region | Oregon (US West) |
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt && python -m compileall -q app` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*' --ws-max-size 65536` |
| Health Check Path | `/health` |
| 환경변수 `PYTHON_VERSION` | `3.11.18`. 안 적으면 3.14로 만들어져 설치에서 멈춥니다 |
| 환경변수 `APP_ENV` | `production` |

만든 뒤 **Environment**에 환경변수를 적어도 둘 넣습니다. 나머지는 [configuration.md](configuration.md)에 있습니다. 여러 줄을 한꺼번에 넣으려면 **Add from .env**를 누릅니다.

| 이름 | 값 |
|---|---|
| `DATABASE_URL` | 1번에서 받은 주소 |
| `FRONTEND_URL` | 화면 주소(예: `https://example.vercel.app`). 여럿이면 쉼표로 잇습니다 |

`--forwarded-allow-ips` 가 없으면 모든 사람이 한 주소로 보여, 요청 제한이 서비스 전체에 걸립니다.

### 3. 화면 — Vercel

저장소를 연결하면 맨 위의 `vercel.json` 대로 빌드합니다. 환경변수 하나를 넣습니다.

| 이름 | 값 |
|---|---|
| `VITE_API_URL` | 서버 주소(예: `https://example.onrender.com`). 끝에 `/` 를 붙이지 않습니다 |

도메인을 따로 쓰려면 [아래](#내-주소도메인-쓰기)를 봅니다.

### 4. 확인

서버 주소의 `/health` 가 `healthy` 라고 답하고, 화면에서 대시보드가 채워지면 됩니다. 처음에는 종목 목록과 순위가 차는 데 몇 분 걸립니다.

## 관리자 정하기

1. 화면에서 **아이디와 비밀번호로 가입**합니다. 소셜 로그인 계정은 관리자가 될 수 없습니다.
2. 서버 환경변수 `ADMIN_USERNAME` 에 그 아이디를 적습니다. 여럿이면 쉼표로 잇습니다.
3. 서버가 다시 뜨면 로그아웃하고 다시 로그인합니다.

차례가 중요합니다. `ADMIN_USERNAME` 에 적힌 아이디로는 새로 가입할 수 없습니다.

관리자에서 내리려면 먼저 `ADMIN_USERNAME` 에서 지운 뒤, 관리자 화면 › 유저 관리에서 권한을 내립니다.

## 내 주소(도메인) 쓰기

1. 도메인을 사서 Vercel › 프로젝트 › Settings › Domains에 더하고, 거기 나오는 값을 도메인을 산 곳의 DNS에 적습니다. Vercel에서 바로 사면 DNS는 저절로 맞춰집니다. `www` 가 붙은 주소는 안 붙은 주소로 넘어가게 둡니다(**Edit › Redirect to**). 반대로 두려면 3번의 `VITE_SITE_URL` 에 `www` 가 붙은 주소를 적습니다.
2. 서버의 `FRONTEND_URL` **맨 앞에** 새 주소를 더합니다(예: `https://example.com,https://example.vercel.app`). 빠지면 새 주소에서는 자료가 하나도 안 보입니다. 소셜 로그인을 마치면 맨 앞의 주소로 돌아옵니다.
3. 화면을 다시 배포합니다. 공유 미리보기와 검색 엔진에 알리는 주소가 새 주소로 바뀝니다. 안 바뀌면 `VITE_SITE_URL` 에 새 주소를 적습니다.
4. 안드로이드 앱이 여는 주소는 저장소 변수 `SITE_URL` 입니다([android.md](android.md)). 고치면 앱을 다시 만듭니다.

옛 주소도 그대로 열립니다. 로그인과 설정은 주소마다 따로 저장되므로 새 주소에서는 한 번 더 로그인해야 하고, 홈 화면에 설치한 앱과 알림도 새 주소에서 다시 켭니다.

## 검색에 등록하기

검색에 나올 화면은 `frontend/src/constants/searchPages.ts` 에 적힌 것입니다. 화면마다 제목과 설명이 든 HTML이 만들어지고 사이트맵에도 들어갑니다. 로그인해야 보이는 화면과 회원이 올린 글·프로필은 검색 로봇이 들어오지 않게 막아 둡니다(`frontend/src/utils/siteUrl.ts` 의 `막을곳`).

- **네이버** — [서치어드바이저](https://searchadvisor.naver.com)에 주소를 넣고 소유 확인 방법으로 **HTML 태그**를 고릅니다. 받은 태그를 `frontend/index.html` 의 '네이버 사이트 인증' 자리에 넣어 배포한 뒤 소유 확인을 누릅니다. 그다음 **요청 › 사이트맵 제출**에서 사이트맵 주소를 냅니다.
- **구글** — [서치 콘솔](https://search.google.com/search-console)에 **도메인**으로 등록합니다. 도메인을 산 곳의 DNS에 구글이 주는 글 한 줄(TXT)을 적으면 되고, 배포하지 않아도 됩니다. DNS를 만지지 않으려면 **URL 접두어**로 등록하고 네이버처럼 HTML 태그를 '구글 사이트 인증' 자리에 넣습니다. 그다음 **Sitemaps**에서 사이트맵 주소를 냅니다.

사이트맵 주소는 `https://example.com/sitemap.xml` 입니다. 실제로 검색에 나오기까지는 몇 주가 걸릴 수 있습니다.

## 배포한 뒤에 보기

- GitHub Actions의 `시험` 이 초록인지
- `/health` 의 답, 관리자 화면 › 시스템의 메모리(512MB 가운데 400MB 안쪽이면 넉넉합니다)와 자료 상태
- `/health` 의 `jobs` — `skipped` 가 계속 늘면 메모리가 모자라 뒤에서 자료 받는 일(스크리닝 · 공모주 · 투자 대가)을 건너뛰고 있다는 뜻입니다
- 대시보드, 종목 상세(국내·해외 하나씩), 로그인, 내 자산

깨진 것이 아예 안 나가게 하려면 Render › Settings › Auto-Deploy를 **After CI checks pass** 로 바꿉니다.

## 되돌리기

- 서버: Render › Deploys에서 잘 되던 것의 **Rollback**
- 화면: Vercel › Deployments에서 잘 되던 것의 **Promote to Production**
- 그다음 `main` 을 `git revert` 로 되돌려 저장소와 맞춥니다

DB의 칸은 더하기만 하므로 옛 서버도 새 DB에서 돕니다.

## 자동 작업(GitHub Actions)

| 파일 | 언제 | 하는 일 | 필요한 것 |
|---|---|---|---|
| `test.yml` | `main` 에 올릴 때, PR | 코드 검사·시험·빌드 | |
| `backup.yml` | 날마다 새벽 3:23 | DB를 받아 암호화해 30일 보관 | 비밀값 `DATABASE_URL`, `BACKUP_PASSPHRASE` |
| `db-move.yml` | 손으로 누를 때 | [DB를 새 DB로 옮기고](#db를-다른-지역으로-옮기기) 표마다 똑같은지 맞춰 보기 | 비밀값 `MOVE_FROM_DATABASE_URL`, `MOVE_TO_DATABASE_URL` |
| `kr-quarterly.yml` | 4 · 6 · 9 · 12월 21일과 23일 | DART에서 국내 분기 재무를 받아 `kr-quarterly-update` 가지에. [다음 배포 때 넣습니다](#국내-분기-재무-새로-넣기) | |
| `server-check.yml` | 세 시간에 한 번 | 잠든 서버를 깨우고, 서버나 DB가 몇 분째 멈추면 저장소에 이슈를 열어 주인에게 메일이 가고, 돌아오면 닫습니다 | 저장소 변수 `BACKEND_URL`(없으면 아무것도 하지 않습니다) |
| `android.yml` | 손으로 누를 때 | [안드로이드 앱](android.md) 만들기 | 저장소 변수 `SITE_URL`, `BACKEND_URL`. 서명하려면 비밀값 넷(없으면 서명 없이) |

### 백업 켜기

저장소 Settings › Secrets and variables › Actions에 비밀값 둘을 넣어야 백업이 만들어집니다. **없으면 작업은 성공으로 뜨지만 아무것도 받지 않습니다.** 되살리는 명령은 `backup.yml` 맨 위에 있습니다.

켜면 암호화한 사본이 GitHub(미국)에 30일 보관됩니다. 개인정보처리방침 6번(맡긴 곳)에 GitHub, Inc.를 더합니다.

### 국내 분기 재무 새로 넣기

지난 5년의 PER · PBR 자리를 셈하는 국내 분기 순이익과 자본은 `backend/data/` 의 파일로 코드와 함께 배포합니다. `kr-quarterly.yml` 이 석 달마다 새 파일을 만들어 두면, 다음에 배포할 때 함께 넣습니다.

```bash
git fetch origin kr-quarterly-update && git checkout FETCH_HEAD -- backend/data
```

서두를 것은 없습니다. 최근 다섯 분기는 야후가 주므로, 파일이 한 해 넘게 묵어야 빈 분기가 생깁니다. 지금 파일을 만든 날은 `gzip -dc backend/data/*.gz | head -n 1` 로 봅니다.

### DB를 다른 지역으로 옮기기

계정까지 새로 만들어 옮길 때는 [moving.md](moving.md)를 봅니다. 여기는 DB만 옮길 때입니다.

Supabase는 만든 프로젝트의 지역을 바꿀 수 없습니다. 새 프로젝트를 만들어 자료를 옮깁니다. 옛 DB는 읽기만 하므로, 도중에 잘못돼도 옛 DB 그대로 다시 켜면 됩니다. 서버가 멈추는 시간은 10분쯤입니다.

**준비** — 서버는 켜 둔 채로 합니다.

1. Supabase에서 새 프로젝트를 만듭니다. 지역은 서버와 같은 곳으로, DB 비밀번호는 **Generate a password**로 만들어 적어 두고, **Data API**는 끕니다.
2. 새 프로젝트의 **Connect › Session pooler** 주소를 복사하고 `[YOUR-PASSWORD]` 를 1번의 비밀번호로 바꿉니다.
3. GitHub 저장소 Settings › Secrets and variables › Actions에 비밀값 둘을 넣습니다.

   | 이름 | 값 |
   |---|---|
   | `MOVE_FROM_DATABASE_URL` | 지금 DB의 주소 — Render › Environment의 `DATABASE_URL` 그대로 |
   | `MOVE_TO_DATABASE_URL` | 2번의 새 주소 |

4. GitHub › Actions › **DB 옮기기** › **Run workflow**. 칸은 끈 채로 누릅니다. 연습이고, 몇 번을 해도 됩니다. `연습이 잘 됐어요` 가 나오면 준비가 끝났습니다.

**옮기기** — 사람이 적은 시간에 합니다.

5. Render › Settings 맨 아래의 **Suspend**로 서버를 멈춥니다.
6. **DB 옮기기**를 다시 돌립니다. 이번에는 **서버를 멈췄어요**를 켭니다. `표 …개가 모두 같아요` 가 나와야 합니다. 빨갛게 끝나면 갈아타지 말고 적힌 글을 봅니다.
7. Render › Environment의 `DATABASE_URL` 을 새 주소로 바꾸고 **Resume**으로 켭니다.
8. Render › Logs의 첫머리 `PostgreSQL 사용 중` 에 새 주소가 보이는지, 서버 주소의 `/health/db` 가 정상이라고 답하는지, 로그인과 내 자산이 그대로인지 봅니다. 옛 주소로 떴으면 **Manual Deploy**를 누릅니다.

**그 뒤**

- 3번의 비밀값 둘을 지웁니다. 백업을 켜 두었으면 비밀값 `DATABASE_URL` 도 새 주소로 바꿉니다.
- 옛 프로젝트는 일주일쯤 두었다가 지웁니다. 무료로는 한 사람이 둘까지 켜 둘 수 있습니다.
- 옛 DB로 돌아가려면 Render의 `DATABASE_URL` 을 옛 주소로 바꿉니다. 새 DB에서 그사이 쓴 글은 옛 DB에 없습니다.
- 로그인과 웹 푸시는 이어집니다. 서명 키와 푸시 열쇠도 함께 옮겨집니다.
- 이미 쓰고 있는 DB에는 덮어쓰지 않습니다. 서버를 켜 보기만 해 회원이 하나도 없는 DB는 괜찮습니다. 새 DB에 처음부터 다시 담으려면 그 프로젝트를 지우고 새로 만듭니다.

## 무료 요금제에서 알아 둘 것

- Render 무료 서버는 15분 동안 아무도 안 오면 잠들고, 깨는 데 1분 넘게 걸립니다. 아무도 안 온 지 8분이 되면 서버가 스스로 제 주소를 두드려(`SELF_PING_SEC`) 막고, 그래도 잠들면 `server-check.yml` 이나 처음 들어온 사람이 깨웁니다.
- 무료 서버는 한 달 750시간까지입니다. 하나를 내내 켜 두면 744시간이라, 같은 계정에 무료 서버를 둘 켜 두면 모자라서 멈춥니다.
- GitHub Actions는 이 저장소를 시험하고 배포하는 데만 씁니다. 서버를 몇 시간씩 두드리는 일을 넣으면 약관에 걸려 계정이 막힐 수 있습니다.
- 비공개 저장소의 GitHub Actions는 한 달 [2,000분쯤](https://docs.github.com/en/billing/concepts/product-billing/github-actions)까지 무료입니다. 다 쓰면 다음 달까지 멈추고, 카드를 등록하지 않았으면 돈은 나가지 않습니다. `main` 에 한 번 올릴 때 시험이 15분쯤, 서버 살펴보기가 한 달에 240분을 씁니다. 백업 파일은 모두 합쳐 500MB까지입니다.
- Vercel 무료는 비공개 저장소에서 [계정 주인이 쓴 커밋](https://vercel.com/docs/git)만 올립니다. 커밋의 author가 주인의 GitHub 주소여야 하고, 글에 `Co-Authored-By` 줄이 있으면 막힐 수 있습니다. **Blocked**로 나올 때 해 볼 것은 [moving.md](moving.md#4-화면--사람-claude) 4단계에 있습니다.
- 메모리 512MB를 넘으면 다시 뜹니다. 관리자 화면 › 시스템에서 봅니다.
- Vercel 무료(Hobby)는 [개인이 돈을 벌지 않고 쓰는 곳](https://vercel.com/docs/limits/fair-use-guidelines)에만 됩니다. 광고를 달거나 돈을 받기 시작하면 유료로 올립니다.
- Supabase 무료 DB는 오래 안 쓰면 멈추고, 백업을 내려받을 수 없습니다. 그래서 `backup.yml` 이 있습니다.
- 무료 서버의 주소는 여러 서비스가 나눠 써서, 야후 같은 곳이 자주 막습니다. 그래서 다른 곳에서 받는 길을 여럿 두었습니다([data-sources.md](data-sources.md)).
