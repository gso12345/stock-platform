# 운영하는 사람이 바뀔 때

코드에는 비밀값이 없습니다. 바꿀 것은 **계정, 환경변수, DB 안의 비밀값, 코드에 적힌 기본 주소**입니다.

## 1. 저장소

- 지금 코드만 넘기려면 새 저장소에 지금 상태만 올립니다.

  ```bash
  git archive --format=tar HEAD | (mkdir ../new-repo && tar -x -C ../new-repo)
  cd ../new-repo && git init -b main && git add -A && git commit -m "처음"
  ```

- `data-kr-quarterly` 가지는 새 저장소에서 Actions › **국내 분기 재무(DART)** 를 한 번 돌리면 생깁니다. 서버는 Render에 연결한 저장소의 이 가지에서 파일을 받으니 주소를 따로 적지 않아도 됩니다. 저장소가 비공개면 못 받으니, 파일을 공개된 곳에 두고 `KR_QUARTERLY_URL` 에 그 주소를 적습니다.
- 라이선스 파일이 없습니다. 넘기는 조건을 정하고 `LICENSE` 를 더합니다.

## 2. 새로 만들 계정

| 곳 | 하는 일 | 옮길 수 있나 |
|---|---|---|
| GitHub | 코드, 자동 작업 | 저장소 이전 또는 새 저장소 |
| Render | 서버 | 새로 만들기([배포 문서](deploy.md)) |
| Vercel | 화면 | 프로젝트 이전 또는 새로 만들기 |
| Supabase | DB | 조직 이전 또는 [새 프로젝트로 옮기기](deploy.md#db를-다른-지역으로-옮기기) |
| 도메인 | 쓰는 것이 있으면 | 등록 대행사에서 이전 |
| 안드로이드 서명 열쇠 | 앱 | 파일과 비밀번호를 그대로 넘깁니다. 없으면 이미 깔린 앱을 새 판으로 바꿀 수 없습니다 |
| Finnhub · DART · FMP · 한국은행 · 한국투자증권 · KRX | 자료 | 안 됨. 새로 신청 |
| 구글 · 네이버 · 카카오 | 소셜 로그인 | 앱 소유자 변경 또는 새로 등록. 새로 등록하면 전에 소셜로 가입한 사람은 이어지지 않을 수 있습니다 |

한국투자증권 열쇠는 **개인 증권 계좌**에 묶여 있습니다. 넘기지 않고 반드시 지웁니다.

## 3. 코드에 적힌 기본값

환경변수를 넣으면 쓰이지 않지만, 넘긴 뒤에는 고치는 것이 좋습니다.

| 어디 | 무엇 |
|---|---|
| `backend/app/core/config.py` | `FRONTEND_URL` 의 기본값 |
| `backend/app/services/push_service.py` | `_연락처` 의 주소 |
| `frontend/src/utils/siteUrl.ts` | `기본사이트주소` |
| `.github/workflows/keep-alive.yml` | `BASE` (저장소 변수 `BACKEND_URL` 이 먼저) |
| `render.yaml` | `FRONTEND_URL`, 서비스 이름 |
| `android/gradle.properties` | 앱 이름, 앱이 여는 사이트와 서버 주소([android.md](android.md)) |
| `frontend/src/constants/appName.ts` | 서비스 이름. 함께 고칠 곳(설치한 앱 · 안드로이드 · 서버)은 `frontend/src/__tests__/appName.test.ts` 가 알려 줍니다 |
| `frontend/src/constants/searchPages.ts` | 검색 결과와 공유 미리보기에 나오는 제목·설명 |
| `frontend/src/pages/Terms.tsx` · `Privacy.tsx` | 고친 날. 개인정보처리방침 6번에는 맡긴 곳, 12번에는 받을 수 있는 연락처를 적습니다(연락처는 지금 비어 있음) |
| `frontend/public/manifest.json` · `components/layout/Logo.tsx` | 설치한 앱의 이름과 설명, 아이콘 |

이름과 아이콘을 바꾸면 `frontend/scripts/make-app-images.mjs` 로 아이콘·시작 화면·공유 그림을 다시 만듭니다.

## 4. DB를 함께 넘길 때

회원 없이 코드만 넘기는 것이 가장 간단합니다. 새 DB면 표는 저절로 생깁니다.

회원까지 넘기려면 넘기기 **전에** 회원에게 알려야 합니다(개인정보 보호법 제27조) — 넘긴다는 사실, 받는 사람의 이름과 연락처, 원하지 않을 때 하는 방법.

넘긴 직후에는 이것을 바꿉니다.

| 무엇 | 어떻게 | 생기는 일 |
|---|---|---|
| 토큰 서명 키 | `DELETE FROM system_settings WHERE key = 'jwt_secret';` 하고 서버를 다시 띄우기 | 모두 다시 로그인 |
| 웹 푸시 열쇠 | `DELETE FROM push_keys; DELETE FROM push_subscriptions;` | 알림을 다시 켜야 함 |
| 관리자 | `ADMIN_USERNAME` 을 새 사람으로, 옛 관리자는 관리자 화면 › 유저 관리에서 권한 내리기 | |
| DB 비밀번호 | Supabase에서 바꾸고 `DATABASE_URL` 고치기 | |
| 백업 암호 | `BACKUP_PASSPHRASE` 바꾸기, 전에 받은 백업 지우기 | |

## 5. 확인할 약속

- **자료** — 열쇠 없이 받는 곳(네이버·야후·38커뮤니케이션 …)은 개인 용도와 상업 용도의 조건이 다를 수 있습니다. 시세를 다시 보여 주는 일은 거래소·정보 업체와 계약이 필요할 수 있습니다. [data-sources.md](data-sources.md)의 곳마다 확인합니다.
- **투자 정보** — 점수·예측·백테스트를 돈을 받고 제공하면 유사투자자문업 신고 대상일 수 있습니다. 전문가에게 확인합니다.
- **개인정보** — 개인정보 처리방침의 운영자·보관 기간·맡긴 곳을 새 운영에 맞게 고칩니다.
- **뉴스** — 기사는 제목과 짧은 글, 원문 주소만 보여 줍니다. 사진은 언론사 주소의 것을 그대로 씁니다. RSS를 상업적으로 써도 되는지는 언론사마다 다릅니다.

## 라이브러리 라이선스

모두 상업적으로 쓸 수 있는 것입니다(MIT · BSD · Apache 2.0 · ISC). 알아 둘 것은 둘입니다.

- **lightweight-charts**(TradingView, Apache 2.0) — 차트에 붙는 TradingView 로고와 연결을 지우지 않는 것이 조건입니다.
- **psycopg2**(LGPL) — 고치지 않고 라이브러리로 쓰는 데는 제한이 없습니다.

전체 목록은 이렇게 봅니다.

```bash
cd frontend && npx license-checker --production --summary
cd backend  && pip install pip-licenses && pip-licenses
```

## 6. 넘긴 뒤 확인

- [ ] 화면이 새 서버를 부른다(브라우저 개발자 도구 › 네트워크)
- [ ] `/docs` 가 닫혀 있다(404)
- [ ] 새 관리자로 관리자 화면이 열리고, 옛 관리자로는 안 열린다
- [ ] 관리자 화면 › 시스템에 새 열쇠로 받은 기록이 뜬다
- [ ] 백업 작업이 '받기·암호화·확인'까지 돈다
- [ ] 옛 운영자의 열쇠와 토큰을 모두 지웠다
