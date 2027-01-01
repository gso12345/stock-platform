# Integral

Integral(인테그랄)은 한국·미국 주식과 ETF를 고르고, 따져 보고, 지켜보는 웹앱입니다. PC·휴대폰 브라우저에서 쓰고, 휴대폰에는 앱처럼 설치할 수 있습니다(PWA). 안드로이드 앱과 홈 화면 위젯도 있습니다.

| | |
|---|---|
| 서버 | Python 3.11 · FastAPI · SQLAlchemy · PostgreSQL (내 컴퓨터에서는 SQLite) |
| 화면 | React 18 · TypeScript · Vite · Tailwind CSS · TanStack Query |
| 안드로이드 앱 | Kotlin · WebView — 사이트를 그대로 띄우고 위젯·공유·저장을 더합니다 |
| 배포 | Render(서버) · Vercel(화면) · Supabase(DB) — `main` 에 올리면 자동으로 나갑니다 |

## 기능

| 메뉴 | 하는 일 |
|---|---|
| 대시보드 | 국내·해외 지수, 환율, 금리, 종목 순위, 주요 뉴스 |
| 종목 상세 | 시세·차트, 재무제표, 투자지표, 컨센서스, 공시, 뉴스, 수급, ETF 보유 비중, 가치 위치 |
| 스크리닝 | 상장된 모든 종목(국내 약 2,900 · 해외 약 5,900 · ETF 약 7,100)을 조건으로 거르기 |
| 퀀트 | 가치·품질·모멘텀·성장·안정성 점수와 종목끼리 견주기 |
| 백테스트 | 매매 조건, 여러 종목, 팩터, 자산배분을 지난 자료로 돌려 보기. 결과는 전략저장소에 |
| 공모주 | 청약 일정, 상장일 시초가 예측 |
| 투자 대가 | 유명 투자자가 미국 SEC에 낸 분기 보유 종목(13F). 여럿이 사고판 종목, 내 종목을 가진 대가, 두 사람 비교 |
| 내 자산 · 관심종목 | 보유 종목 평가, 자산 그래프, 배당 달력, 매매 기록, 가격 알림 |
| 피드 · 메시지 | 글·댓글·투표·팔로우, 1:1 대화, 알림(웹 푸시) |
| 관리자 | 회원·글·신고·공지 관리, 서버 상태, 받아 오는 자료의 상태 |

## 바로 띄워 보기

준비물: Python 3.11, Node.js 20 이상. DB와 API 키는 없어도 됩니다.

```bash
# 1. 서버 — http://localhost:8000 (API 설명서는 /docs)
cd backend
python -m venv venv
source venv/bin/activate              # 윈도우: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                  # 윈도우: copy .env.example .env
uvicorn app.main:app --reload

# 2. 화면 — http://localhost:5173 (새 터미널에서)
cd frontend
npm ci
npm run dev
```

한 번 깔아 둔 뒤에는 `start-dev.bat`(윈도우)이나 `./start-dev.sh`(맥·리눅스)로 둘을 한꺼번에 띄웁니다.

## 폴더

```
backend/            서버
  app/
    main.py         시작점 — 공통 처리, 주소 붙이기, 표 준비
    api/routes/     주소(라우터) — 받은 값 확인, 누구 것인지 확인, 저장
    api/websocket/  실시간 시세
    services/       하는 일 — 시세·재무·스크리닝·백테스트 …
    core/           어디서나 쓰는 바탕 — 설정·캐시·인증·메모리·받기 규칙
    models/  db/    표와 DB 연결
  data/             코드와 함께 배포하는 자료(국내 분기 재무)
  tests/            서버 시험(분야별 폴더)
frontend/           화면
  src/
    pages/          화면 하나에 파일 하나
    components/     화면 조각(분야별 폴더)
    api/            서버 부르기
    hooks/ utils/ store/ constants/ types/ routes/
  public/           아이콘, 서비스 워커(sw.js)
android/            안드로이드 앱과 홈 화면 위젯
docs/               설명서
.github/workflows/  자동 작업 — 시험, DB 백업·옮기기, 국내 분기 재무 만들기, 서버 살펴보기, 안드로이드 앱 만들기
render.yaml  vercel.json   배포 설정
```

## 시험과 검사

```bash
cd backend  && pip install -r requirements-dev.txt && ruff check . && python -m pytest -q
cd frontend && npm run lint && npm run typecheck && npm test
```

서버 시험 약 5,200개, 화면 시험 약 4,400개입니다. 바깥에 나가지 않고 돌며, `main` 에 올리면 GitHub Actions(`시험`)가 같은 것을 돌립니다.

## 설명서

| 문서 | 내용 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 전체 구조, 요청이 지나가는 길, 폴더마다 하는 일 |
| [docs/development.md](docs/development.md) | 개발 규칙, 기능을 더하는 법, 시험, 코드에 나오는 말 |
| [docs/configuration.md](docs/configuration.md) | 환경변수 |
| [docs/deploy.md](docs/deploy.md) | 처음부터 배포하기, 관리자 정하기, 백업, 되돌리기 |
| [docs/database.md](docs/database.md) | 표 |
| [docs/data-sources.md](docs/data-sources.md) | 자료를 받는 곳과 막혔을 때 |
| [docs/android.md](docs/android.md) | 안드로이드 앱 — 만들기, 서명, 이름·주소 바꾸기 |
| [docs/moving.md](docs/moving.md) | 같은 사람이 새 계정으로 옮기기(회원 자료까지) |
| [docs/handover.md](docs/handover.md) | 운영하는 사람이 바뀔 때 바꿀 것 |

[CLAUDE.md](CLAUDE.md)는 Claude Code로 일할 때 저절로 읽히는 안내입니다.

## 라이선스

정해 두지 않았습니다. 라이선스 파일이 없으면 모든 권리는 저작권자에게 있습니다. 쓰는 라이브러리의 라이선스는 [docs/handover.md](docs/handover.md#라이브러리-라이선스)에 적었습니다.
