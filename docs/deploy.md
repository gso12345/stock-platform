# 배포

`main` 에 올리면 Render와 Vercel이 각자 가져가 배포합니다. 서버는 2분, 화면은 4분쯤 걸립니다.

## 처음부터 배포하기

### 1. DB — Supabase

1. 프로젝트를 만듭니다. 지역은 서버와 같은 곳으로 고릅니다(`render.yaml` 의 `oregon` 이면 **West US (Oregon)**). 요청 하나에 DB를 여러 번 오가므로, 멀면 그만큼 느려집니다.
2. **Session pooler**(포트 5432) 주소를 받아 둡니다. 이것이 `DATABASE_URL` 입니다.

표는 서버가 처음 뜰 때 만듭니다.

### 2. 서버 — Render

저장소를 연결하고 **Blueprint**로 만들면 `render.yaml` 대로 됩니다. 손으로 Web Service를 만들면 `render.yaml` 의 값이 쓰이지 않으니 아래를 직접 넣습니다.

| 칸 | 값 |
|---|---|
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt && python -m compileall -q app` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*' --ws-max-size 65536` |
| Health Check Path | `/health` |

환경변수는 적어도 둘을 넣습니다. 나머지는 [configuration.md](configuration.md)에 있습니다.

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

도메인을 따로 쓰면 `VITE_SITE_URL` 도 넣습니다. 공유 미리보기와 검색 엔진에 알리는 주소입니다.

### 4. 확인

서버 주소의 `/health` 가 `healthy` 라고 답하고, 화면에서 대시보드가 채워지면 됩니다. 처음에는 종목 목록과 순위가 차는 데 몇 분 걸립니다.

## 관리자 정하기

1. 화면에서 **아이디와 비밀번호로 가입**합니다. 소셜 로그인 계정은 관리자가 될 수 없습니다.
2. 서버 환경변수 `ADMIN_USERNAME` 에 그 아이디를 적습니다. 여럿이면 쉼표로 잇습니다.
3. 서버가 다시 뜨면 로그아웃하고 다시 로그인합니다.

차례가 중요합니다. `ADMIN_USERNAME` 에 적힌 아이디로는 새로 가입할 수 없습니다.

관리자에서 내리려면 먼저 `ADMIN_USERNAME` 에서 지운 뒤, 관리자 화면 › 유저 관리에서 권한을 내립니다.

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
| `kr-quarterly.yml` | 일·수요일 | DART에서 국내 분기 재무를 받아 `data-kr-quarterly` 가지에 | |
| `keep-alive.yml` | 10분마다 부르고, 한 번 뜨면 6시간쯤 지킨다 | 무료 서버가 잠들지 않게 두드리기. 서버나 DB가 몇 분째 멈추면 저장소에 이슈를 열어 주인에게 메일이 가고, 돌아오면 닫습니다 | 저장소 변수 `BACKEND_URL` |
| `android.yml` | 손으로 누를 때 | [안드로이드 앱](android.md) 만들기 | 서명하려면 비밀값 넷(없으면 서명 없이) |

### 백업 켜기

저장소 Settings › Secrets and variables › Actions에 비밀값 둘을 넣어야 백업이 만들어집니다. **없으면 작업은 성공으로 뜨지만 아무것도 받지 않습니다.** 되살리는 명령은 `backup.yml` 맨 위에 있습니다.

켜면 암호화한 사본이 GitHub(미국)에 30일 보관됩니다. 개인정보처리방침 6번(맡긴 곳)에 GitHub, Inc.를 더합니다.

## 무료 요금제에서 알아 둘 것

- Render 무료 서버는 15분 동안 아무도 안 오면 잠들고, 깨는 데 30초 넘게 걸립니다. 서버가 스스로 8분마다 두드려(`SELF_PING_SEC`) 막습니다.
- 메모리 512MB를 넘으면 다시 뜹니다. 관리자 화면 › 시스템에서 봅니다.
- Supabase 무료 DB는 오래 안 쓰면 멈추고, 백업을 내려받을 수 없습니다. 그래서 `backup.yml` 이 있습니다.
- 무료 서버의 주소는 여러 서비스가 나눠 써서, 야후 같은 곳이 자주 막습니다. 그래서 다른 곳에서 받는 길을 여럿 두었습니다([data-sources.md](data-sources.md)).
