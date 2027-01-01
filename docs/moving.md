# 새 계정으로 옮기기

GitHub · Render · Vercel · Supabase · Claude 계정을 모두 새로 만들고, 회원 · 글 · 내 자산은 그대로 가져가는 순서입니다. 운영하는 사람이 바뀌는 것이면 [handover.md](handover.md)를 먼저 봅니다.

단계마다 누가 하는지 적었습니다. **사람**은 계정 주인이 화면에서 누르는 일, **Claude**는 새 저장소에 연결한 Claude Code가 하는 일입니다. Claude는 사람이 할 일을 한 번에 한 단계씩, 누를 단추 이름까지 쉬운 말로 알려 주고, 끝났는지 확인한 뒤 다음으로 갑니다.

## 먼저 알아 둘 것

- **옛 계정은 마지막 단계까지 하나도 지우지 않습니다.** 옛 사이트는 옮기는 날까지 그대로 돕니다. 새 쪽이 잘못돼도 옛 사이트로 계속 쓰면 됩니다.
- 새 계정은 브라우저의 **새 프로필**(크롬이면 오른쪽 위 프로필 그림 › 프로필 추가)에서 만듭니다. 쓰던 창에서 하면 옛 계정에 만들게 됩니다.
- 비밀번호 · 열쇠 · DB 주소는 채팅에 붙이지 않습니다. 옛 화면에서 복사해 새 화면의 칸에 바로 붙입니다.
- 새 저장소는 **비공개**로 만듭니다. 주인과 주인이 허락한 곳(Claude · Render · Vercel)만 코드를 봅니다.
- 옛 저장소가 공개라면 옮기는 날까지 그대로 둡니다. 먼저 비공개로 바꾸면 새 Claude가 코드를 못 받고, 옛 사이트는 국내 분기 재무를 못 받고, 옛 자동 작업은 며칠 만에 한 달 몫을 다 씁니다.
- 도메인은 새 Vercel에서 삽니다. 옛 계정에서 사면 옮길 것이 하나 늘어납니다.
- GitHub 무료 계정은 [한 사람에 하나](https://docs.github.com/en/site-policy/github-terms/github-terms-of-service)가 약관입니다. 둘이 되는 것은 옮기는 동안만이고, 다 옮기면 옛 계정을 지웁니다.
- 옮기는 날까지 새 사이트에서 가입하지 않습니다. 그 전에 쓰는 DB는 시험용이라 다시 켜질 때마다 비워집니다.

## 1. 계정과 저장소 — 사람

1. 새 메일 주소를 만듭니다.
2. **GitHub**에 가입하고 2단계 인증을 켭니다. Settings › Emails에서 **Keep my email addresses private**와 **Block command line pushes that expose my email**을 켭니다. 커밋 기록에 메일이 남지 않습니다.
3. 오른쪽 위 **+ › New repository**. 이름은 `integral`, **Private**, **Add a README file**을 켭니다. 빈 저장소는 Claude가 열지 못합니다.
4. **Claude**에 가입하고 유료 요금제를 고릅니다. [claude.ai/code](https://claude.ai/code)를 열어 GitHub을 연결하고, 3번의 저장소 하나만 허락합니다.
5. 그 저장소로 새 작업을 열고, 옛 저장소의 주소와 가지, 옛 사이트와 서버의 주소를 알려 주며 이 문서대로 해 달라고 합니다. 새 저장소의 `main` 에 바로 올려도 된다고 함께 적습니다.

## 2. 코드 넣기 — Claude

지금 상태만 넣습니다. 옛 이력은 가져오지 않습니다.

```bash
# 새 저장소 폴더 안에서
git config author.name "<주인 아이디>"
git config author.email "<번호>+<주인 아이디>@users.noreply.github.com"
git clone --depth 1 --branch <옛 가지> <옛 저장소 주소> ../old
git -C ../old archive HEAD | tar -x
git add -A && git commit -m "처음" && git push -u origin HEAD:main
```

- 맨 위 두 줄은 커밋의 author를 주인으로 적습니다. Vercel 무료 요금제는 비공개 저장소에서 [계정 주인이 쓴 커밋](https://vercel.com/docs/git)만 올립니다. 주소는 주인의 GitHub › Settings › Emails에 있고, [CLAUDE.md](../CLAUDE.md)의 명령으로도 나옵니다.
- 커밋 글에 `Co-Authored-By` 줄을 넣지 않습니다. 그 줄 때문에 사람이 둘인 줄 알고 [막혔다는 글](https://community.vercel.com/t/vercel-hobby-plan-deployment-blocked-by-claude-code-ai-co-author-attribution/35972)이 있습니다.
- `git ls-files | wc -l` 이 옛 것과 같은지 봅니다. [CLAUDE.md](../CLAUDE.md)의 명령으로 시험을 한 번 돌립니다.
- `main` 에 못 올리면 작업 가지에 올리고, 사람이 GitHub에서 **Compare & pull request › Merge**를 누릅니다.
- 옛 저장소를 못 받으면 사람이 옛 저장소에서 그 가지를 고르고 **Code › Download ZIP**으로 받아 채팅에 붙입니다.
- 올리면 Actions의 **시험**이 저절로 돕니다. 초록인지 봅니다.

## 3. 서버 — 사람

1. **Render**에 새 GitHub으로 가입합니다. 카드를 확인하자고 할 때도 있습니다. 무료로 만들면 돈은 나가지 않습니다.
2. **New › Blueprint**에서 저장소를 고르고 그대로 만듭니다. 저장소가 안 보이면 그 화면에서 GitHub 연결 설정을 열어 `integral` 을 허락합니다. 이름 · 지역 · 요금제는 `render.yaml` 에 적혀 있습니다.
3. 나온 주소 뒤에 `/health` 를 붙여 열면 `healthy` 가 나와야 합니다. 처음에는 5분쯤 걸립니다.
4. `DATABASE_URL` 은 아직 넣지 않습니다. 넣지 않은 동안은 임시 DB로 뜹니다.

설치 기록에 pandas를 못 찾는다고 나오면 파이썬이 3.14로 잡힌 것입니다. Environment에 `PYTHON_VERSION` 이 `3.11.18` 로 있는지 봅니다. 그 판을 못 찾는다고 나오면 `3.11.9` 처럼 조금 낮은 3.11로 바꿉니다.

## 4. 화면 — 사람, Claude

1. **Vercel**에 새 GitHub으로 가입하고 **Add New › Project**에서 저장소를 고릅니다. 안 보이면 목록 아래의 **Adjust GitHub App Permissions**에서 `integral` 을 허락합니다. 빌드 설정은 그대로 둡니다. `vercel.json` 이 정합니다.
2. Environment Variables에 `VITE_API_URL` 을 넣습니다. 값은 3번의 서버 주소이고 끝에 `/` 를 붙이지 않습니다.
3. **Deploy**. 나온 주소를 Render › Environment의 `FRONTEND_URL` 에 넣습니다. 이것이 없으면 화면이 비어 보입니다.
4. 대시보드가 채워지는지 봅니다. 종목 목록과 순위는 몇 분 걸립니다.
5. 화면 주소 뒤에 `/sitemap.xml` 을 붙여 열어 새 주소가 보이는지 봅니다. 안 보이면 Vercel에 `VITE_SITE_URL` 로 화면 주소를 넣고 다시 배포합니다.
6. **Claude** — `main` 에 작은 것을 하나 더 올려 Vercel이 그것도 배포하는지 봅니다. 처음 것은 되고 다음 것부터 막히는 일이 있습니다. **Blocked**로 나오면 이 차례로 해 봅니다.
   1. 커밋의 author가 2단계대로인지, Vercel › Account Settings › Authentication에 같은 GitHub이 이어져 있는지 봅니다.
   2. 작업 가지에 올리고, 사람이 GitHub에서 **Compare & pull request › Merge**를 누릅니다. 합친 커밋은 누른 사람이 쓴 것이 됩니다. 이것으로 되면 배포할 때마다 이렇게 합니다.
   3. 그래도 막히면 저장소를 공개로 바꿀지, Vercel을 유료로 올릴지 사람이 정합니다.

## 5. 자동 작업 — 사람, Claude

1. **사람** — 저장소 Settings › Secrets and variables › Actions › **Variables**에 `BACKEND_URL`(서버 주소)과 `SITE_URL`(화면 주소)을 넣습니다.
2. **Claude** — Actions의 **서버 살펴보기**를 한 번 돌려 초록인지 봅니다.
3. **사람** — Claude가 새 사이트를 직접 열어 볼 수 있게, claude.ai/code의 환경 설정에서 서버와 화면의 주소를 허용 목록에 더합니다.

## 6. DB 옮기기 연습 — 사람

옛 사이트는 켜 둔 채로 합니다. 옛 DB는 읽기만 합니다.

1. **Supabase**에 가입해 새 프로젝트를 만듭니다. 지역은 **West US (Oregon)**, 비밀번호는 **Generate a password**로 만들어 적어 두고, **Data API**는 끕니다. 지역은 나중에 못 바꿉니다.
2. **Connect › Session pooler** 주소를 복사하고 `[YOUR-PASSWORD]` 를 1번의 비밀번호로 바꿉니다.
3. **새** 저장소 Settings › Secrets and variables › Actions › **Secrets**에 둘을 넣습니다.

   | 이름 | 값 |
   |---|---|
   | `MOVE_FROM_DATABASE_URL` | 옛 Render › Environment의 `DATABASE_URL` 그대로 |
   | `MOVE_TO_DATABASE_URL` | 2번의 새 주소 |

4. Actions › **DB 옮기기** › **Run workflow**. 칸은 끈 채로 누릅니다. `연습이 잘 됐어요` 가 나오면 준비가 끝났습니다.

빨갛게 끝나면 적힌 까닭대로 고쳐 다시 합니다. 끝내 안 되면 Supabase의 **Transfer project**로 옛 프로젝트를 새 계정의 조직에 그대로 넘기는 길이 있습니다. 멈추지 않고 옮길 수 있지만 지역은 그대로입니다.

## 7. 이름과 주소를 정하고 알리기 — 옮기기 7일 전까지

1. **사람** — 새 이름을 [KIPRIS](https://www.kipris.or.kr)에서 찾아봅니다(9 · 36 · 42류). 로봇으로 찾는 것은 약관이 막으므로 사람이 직접 합니다. 같은 이름이 있으면 여기서 멈추고 정합니다.
2. **사람** — 새 Vercel › 프로젝트 › Settings › Domains에서 도메인을 삽니다. `FRONTEND_URL` 맨 앞에 새 주소를 더하고 `SITE_URL` 도 바꿉니다([내 주소 쓰기](deploy.md#내-주소도메인-쓰기)).
3. **Claude** — `frontend/src/pages/Privacy.tsx` 와 `Terms.tsx` 의 시행일을 옮기는 날로, 알린 날을 오늘로 고칩니다. 처리방침은 7일 전에 알린다고 약속했습니다. 이름이 바뀐 것도 '고친 내용'에 한 줄 적습니다. 업데이트 내역에도 옮기는 날짜로 한 묶음을 더하고, 옛 사이트에 아직 안 올라갔던 것은 그 묶음에 합칩니다.
4. **사람** — 옛 사이트의 관리자 화면 › 배너·공지에 올립니다(500자까지).

   > ○월 ○일 ○시에 이름과 주소가 바뀌어요.
   > · 새 이름 Integral(인테그랄), 새 주소 https://example.com
   > · 10분쯤 멈춰요. 글 · 관심종목 · 내 자산은 그대로 옮겨져요.
   > · 새 주소에서 한 번 더 로그인해 주세요. 앱으로 설치하셨으면 새 주소에서 다시 설치해 주세요.
   > · 개인정보 처리방침의 서비스 이름이 같은 날부터 바뀌어요. 원하지 않으시면 그 전에 설정에서 탈퇴하실 수 있어요.

## 8. 옮기는 날 — 사람, 30분쯤

사람이 적은 시간에 합니다. 사이트가 멈추는 것은 2번부터 6번까지입니다.

먼저 새 Supabase를 열어 봅니다. 무료 프로젝트는 [일주일쯤 안 쓰면 멈춥니다](https://supabase.com/docs/guides/platform/free-project-pausing). **Paused**로 나오면 **Resume**을 누르고, 6단계의 연습을 한 번 더 돌려 초록인지 봅니다.

1. **옛** GitHub › Actions › **Keep Render Alive** › 오른쪽 `…` › **Disable workflow**. 켜 두면 멈춘 서버를 고장으로 알고 메일을 보냅니다.
2. **옛** Render › Settings 맨 아래의 **Suspend**로 서버를 멈춥니다.
3. **새** GitHub › Actions › **DB 옮기기**를 **서버를 멈췄어요**를 켜고 돌립니다. `표 …개가 모두 같아요` 가 나와야 합니다. 빨갛게 끝나면 넘어가지 않습니다.
4. **새** Render › Environment에 넣고 저장합니다.

   | 넣을 것 | 값 |
   |---|---|
   | `DATABASE_URL` | 새 DB의 주소 |
   | `ADMIN_USERNAME` | 옛 Render에 있는 그대로 |
   | 자료 열쇠(`FINNHUB_API_KEY` · `DART_API_KEY` · `KIS_APP_KEY` …) | 옛 Render에 있는 것만 그대로 |

   옛 `DATABASE_URL` · `FRONTEND_URL` · `OAUTH_REDIRECT_BASE` · `SECRET_KEY` 는 가져오지 않습니다. 로그인 서명 키는 DB와 함께 옮겨졌습니다.
5. 서버가 다시 뜨면 `/health/db` 가 `healthy` 인지, 전에 쓰던 아이디와 비밀번호로 로그인되는지, 내 자산 · 관심종목 · 글 · 관리자 화면이 그대로인지 봅니다.
6. 옛 주소로 온 사람을 새 주소로 넘깁니다. **옛** 저장소의 `vercel.json` 첫 줄 `{` 바로 아래에 이것을 넣고 `main` 에 올립니다. GitHub 화면에서 연필을 눌러 고쳐도 됩니다. 앱으로 설치한 사람도 이것으로 넘어갑니다.

   ```json
   "redirects": [{ "source": "/:path*", "destination": "https://example.com/:path*", "permanent": false }],
   ```

7. 새 사이트의 관리자 화면 › 배너·공지에서 7단계에 올린 글을 지웁니다. 공지도 DB와 함께 옮겨졌습니다.
8. Supabase › SQL Editor에서 `DELETE FROM push_subscriptions;` 를 돌립니다. 옛 주소에서 켠 알림이라, 남겨 두면 새 주소에서 다시 켠 사람에게 두 번씩 갑니다.

**되돌리기** — 6번을 하기 전이면 옛 Render에서 **Resume**만 누르면 전과 같습니다. 옛 DB는 그대로입니다. 6번 뒤라면 그 줄을 지우고 Resume합니다. 새 DB에서 그사이 쓴 글은 옛 DB에 없습니다.

## 9. 마무리

**그날**

- 새 저장소의 비밀값 `MOVE_FROM_DATABASE_URL` · `MOVE_TO_DATABASE_URL` 을 지웁니다.
- 옛 저장소를 비공개로 바꿉니다. Settings 맨 아래의 **Change visibility**입니다. 새 주소로 넘기는 것은 이미 올라가 있어 그대로 됩니다.
- 옮기는 날이 바뀌었으면 처리방침과 약관의 시행일, 업데이트 내역의 날짜를 맞춥니다.
- 네이버와 구글에 [등록](deploy.md#검색에-등록하기)하고, 안드로이드 앱을 새 주소로 [다시 만듭니다](android.md#만들기). 서명 열쇠는 전에 받은 파일을 그대로 씁니다.

**한두 주 뒤 — 사람.** 새 사이트에 탈이 없으면 이 차례로 정리합니다.

1. 옛 Supabase 프로젝트를 지웁니다. 회원 자료가 들어 있으니 빠뜨리지 않습니다.
2. 옛 Render 서비스를 지웁니다.
3. 옛 Vercel은 주소를 넘기는 데 쓰입니다. 몇 달 두었다가 지웁니다. GitHub으로 로그인하던 계정이면 이메일 로그인을 먼저 더해 둡니다.
4. 옛 GitHub 계정을 지웁니다.
5. 옛 Claude 계정의 대화와 아티팩트는 [옮겨지지 않습니다](https://support.claude.com/en/articles/8452276-how-do-i-change-the-email-address-associated-with-my-account). 쓸 것을 내려받고 구독을 해지한 뒤 지웁니다.
