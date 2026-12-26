# 개발

내 컴퓨터에서 띄우는 법은 [README](../README.md#바로-띄워-보기)에 있습니다.

## 자주 쓰는 명령

| 어디서 | 명령 | 하는 일 |
|---|---|---|
| `backend/` | `uvicorn app.main:app --reload` | 서버 (8000) |
| | `python -m pytest -q` | 시험 전부. 하나만은 `python -m pytest -q tests/screening` |
| | `ruff check --fix .` | 코드 검사(문법, 안 쓰는 것, 들여오기 차례) |
| `frontend/` | `npm run dev` | 화면 (5173). `/api` 는 8000번으로 넘어간다 |
| | `npm test` · `npx vitest run src/components/stock` | 시험 전부 · 폴더 하나 |
| | `npm run lint` · `npm run typecheck` · `npm run build` | 코드 검사 · 타입 검사 · 빌드 |

검사 도구는 `pip install -r requirements-dev.txt` 로 깔립니다.

## 규칙

- **이름** — 파일·폴더·주소·표·칸은 영어, 코드 안의 변수·함수·주석은 한국어를 많이 씁니다. 라이브러리가 정한 이름과 밖에서 부르는 함수는 영어인 곳도 있습니다. 새 코드는 주변을 따릅니다.
- **주석** — 무엇을 하는지보다 왜 그런지를 적습니다. `사용자: "…"` 는 그렇게 만든 요청, `점검` 은 전에 찾은 문제입니다.
- **오류** — 바깥에서 받는 일은 실패해도 화면이 비지 않게 합니다. 지난 값을 주고, 무엇이 안 됐는지는 `core/health.py` 에 남깁니다.
- **화면 글** — 짧은 해요체로 씁니다. 도움말은 꼭 필요한 곳에만 둡니다. 낱말 가운데서 줄이 바뀌지 않게 합니다(시험이 봅니다).
- **비밀값과 개인정보** — 코드·문서·시험에 적지 않습니다. 열쇠는 배포하는 곳의 설정 화면에 넣고, 시험의 메일은 `name@example.com` 으로 적습니다(시험 `test_no_private_info.py` 가 봅니다). 한 번 올린 것은 지워도 이력에 남습니다.

### 큰 파일은 폴더로

파일 하나가 1,000줄쯤 되면 같은 이름의 폴더로 나눕니다. 예: `services/ipo_service/`.

```
ipo_service/
  __init__.py     맨 위에 조각 지도. 밖에서 쓰는 이름만 다시 내보낸다(__all__)
  source.py …     조각 — 주제 하나
```

- 밖에서는 `from app.services.ipo_service import 한눈에` 처럼 폴더에서 가져옵니다.
- **바뀌는 전역값은 한 조각에만 둡니다.** `global` 로 바꾸는 값을 다른 조각이 `from .store import _자료` 로 들여오면 옛 값을 계속 봅니다. `from . import store` 하고 `store._자료` 로 씁니다. 그런 조각은 맨 위 설명에 적어 두었습니다.

### 무거운 라이브러리

pandas·numpy·yfinance·feedparser 는 `from app.core.lazy_modules import np, pd, yf, feedparser` 로 가져옵니다. 처음 쓸 때 읽혀 서버가 빨리 뜹니다. `import pandas` 를 파일 맨 위에 적지 않습니다(시험이 봅니다).

## 기능을 더할 때

### 새 주소(API)

1. `app/api/routes/` 의 알맞은 파일(없으면 새 파일)에 함수를 더합니다.
2. 새 파일이면 `app/main.py` 맨 아래 `길_붙이기` 에 한 줄을 더합니다.
3. 받는 값에 한도를 둡니다 — 글자 수, 개수, 숫자 범위(`core/inputs.py`).
4. 로그인이 필요하면 `Depends(require_user)`, 관리자만이면 `Depends(require_admin)` 를 씁니다.
5. 무거운 일이면 `@limiter.limit("20/minute")` 를 답니다. 안 달아도 주소마다 분당 300번으로 막힙니다.
6. 누구에게나 답이 같은 GET 이면 `frontend/src/api/client.ts` 의 `공개조회길` 에 더합니다. 토큰을 붙이지 않아 브라우저의 사전 확인(OPTIONS)이 줄어듭니다.

### DB에 칸을 더할 때

1. `app/models/` 의 표에 칸을 더합니다.
2. **이미 있는 표라면** `app/main.py` 의 `_표_준비` 에 `_add_col_if_missing("표", "칸", "형식")` 한 줄을 더합니다. 이것이 없으면 내 컴퓨터의 새 DB에서는 되고 운영 DB에서는 안 됩니다.
3. 새 표는 모델만 만들고 `main.py` 에서 들여오면 저절로 생깁니다.

칸을 지우거나 형식을 바꾸는 일은 저절로 되지 않습니다. DB에서 직접 하고, 그 전에 백업합니다.

### 새 환경변수

1. 열쇠·주소는 `core/config.py` 의 `Settings` 에, 조절값은 쓰는 파일에서 `os.getenv("이름", 기본값)` 으로 읽습니다.
2. [configuration.md](configuration.md)와 `backend/.env.example` 에 적습니다(시험이 봅니다).

### 새로 받아 오는 곳

- 연결은 `core/http.py` 의 것을 빌려 씁니다(요청마다 새로 맺지 않습니다).
- `core/fetchcache.py` 의 `캐시_우선` 으로 감싸고, 자주 막히는 곳이면 `core/backoff.py` 의 `쉼표` 를 씁니다.
- 받은 XML·압축은 `core/untrusted_files.py` 로 읽습니다.
- [data-sources.md](data-sources.md)에 한 줄을 더합니다.

### 새 화면

1. `src/pages/` 에 파일을 만들고 `src/routes/pages.ts` 와 `src/main.tsx` 에 한 줄씩 더합니다.
2. 메뉴에 넣으려면 `src/components/layout/Layout.tsx` 와 `src/constants/moreNav.ts` 를 고칩니다.
3. 화면 제목은 `useDocumentTitle` 로 정합니다. 고른 탭과 거르기를 남기려면 `useViewState` 를 씁니다.
4. 색은 `src/index.css` 에 이름 붙인 것만 씁니다. 옅게 쓸 때는 클래스에서 `bg-accent-blue/10`, `style` 안에서는 `rgb(var(--accent-blue-rgb) / 10%)` 로 적습니다. `color-mix()` 는 2023년 전의 브라우저가 모르므로 `style` 에 쓰지 않습니다. 클래스에서 나오는 것은 `postcss.config.js` 가 빌드할 때 바꿉니다.

### 업데이트 내역

관리자 화면에 보이는 목록은 `src/constants/updateLog.ts` 입니다. 배포할 때 그날 것을 맨 위에 더합니다. 같은 날짜는 하나만 두고 제목은 짧게 씁니다.

## 시험

- 바깥에 나가지 않습니다. 서버 시험은 받아 오는 함수를 가짜로 바꿔 끼웁니다. 그래도 새는 것을 막으려고 GitHub에서는 닿지 않는 프록시를 걸고 돌립니다. 내 컴퓨터에서 똑같이 하려면 이렇게 합니다.

  ```bash
  export HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 NO_PROXY=127.0.0.1,localhost,testserver
  ```

- 시험은 `backend/stockplatform.db` 를 씁니다. `.env` 에 운영 DB 주소를 적은 채로 돌리지 마세요.
- `tests/conftest.py` 가 시험마다 캐시·요청 제한·쉬는 표시를 지웁니다.
- 커뮤니티 시험은 `tests/community_lab.py` 의 `마당` 을 받아 씁니다. 시험마다 빈 DB를 따로 만들고, 여러 사람이 실제로 API를 눌러 봅니다. PostgreSQL에서 돌려 보려면 이름이 `lab` 으로 끝나는 DB를 만들어 `LAB_DATABASE_URL` 에 적습니다.
- 폴더로 나눈 것을 시험할 때는 `tests/helpers.py` 의 `한몸("app.services.ipo_service")` 으로 바꿔 끼웁니다. 그 이름을 가진 조각 모두에 끼워 줍니다.
- 소스 글을 직접 보는 시험이 있습니다(예: "라우터에서 스레드풀을 만들지 않는다"). 파일을 옮기면 같이 고칩니다.
- 서버와 화면이 같은 값을 쓰는지 보는 서버 시험은 `tests/helpers.py` 의 `화면글("constants/community.ts")` 로 화면 파일을 읽습니다. 파일이 없으면 건너뛰지 않고 실패합니다.
- 화면의 약속은 `frontend/src/__tests__/rules/` 에 모았습니다. 글자 크기, 휴대폰에서 넘침, 색, 낱말 끊김 같은 것입니다.
- `src/__tests__/bundle.test.ts` 는 `dist/` 의 크기를 봅니다. `npm run build` 를 먼저 해야 뜻이 있습니다.

## 코드에 나오는 말

| 말 | 뜻 |
|---|---|
| 사진 | 마지막으로 받은 결과를 통째로 DB에 남긴 것(snapshot) |
| 묵은 값 · 지난 값 | 캐시 시간이 지난 값(stale). 새로 받는 동안 먼저 보여 준다 |
| 빈손 | 물어봤는데 못 받은 것(miss). 잠깐 기억해 다시 안 묻는다 |
| 쉼표 · 쉬는 곳 | 잇달아 실패해 잠시 안 묻는 곳(backoff) |
| 열쇠 | API 키, 캐시 키, 또는 야후가 요구하는 crumb |
| 원천 | 자료를 받는 곳 |
| 기초 줄 | 스크리닝 표에서 종목마다 있는 바탕(시세·시가총액·이름) |
| 훑기 | 많은 종목을 조금씩 나눠 차례로 받는 것 |
| 도장 | 표 모양이 지난번과 같은지 적어 둔 값 |
| 대가 | 투자 대가 메뉴의 투자자 |
| 길 | 주소(route) 또는 파일 경로 |
| 재 보니 · 실측 | 운영 서버나 내 컴퓨터에서 직접 잰 수 |
