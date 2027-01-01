# 안드로이드 앱

사이트를 그대로 띄우는 작은 앱입니다(`android/`). 화면은 웹과 같은 것이라 **사이트에 배포하면 앱에도 바로 나타납니다.** 앱을 다시 올릴 일은 이름·아이콘·위젯처럼 앱 쪽을 고쳤을 때뿐입니다.

## 웹에 없는 것

| 무엇 | 어떻게 |
|---|---|
| 홈 화면 위젯 | 관심종목(폴더마다 하나씩), 주요 지수·환율. 누르면 그 종목으로 들어갑니다 |
| 아이콘 길게 누르기 | 관심종목 · 내 자산 · 공모주 · 위젯 추가 |
| 공유 · 파일 저장 | 휴대폰의 공유 창, 다운로드 폴더 |
| 화면 방향 고정 | 전체 화면으로 바꾸지 않아도 고정됩니다 |
| 인터넷이 끊겼을 때 | 앱의 안내 화면과 다시 시도 |

휴대폰 알림(웹 푸시)은 앱에서 오지 않습니다. 앱 안의 웹 화면(WebView)이 웹 푸시를 받지 못해서이고, 받으려면 Firebase 프로젝트를 만들어 붙여야 합니다.

## 이름과 주소

`android/gradle.properties` 한 곳에서 고칩니다. 주소 둘은 비어 있습니다. GitHub에서 만들 때는 저장소 변수를 쓰고, 내 컴퓨터에서 만들 때만 여기에 적습니다.

| 이름 | 뜻 |
|---|---|
| `app.id` | 앱의 고유 이름. **구글플레이에 한 번 올리면 못 바꿉니다** |
| `app.name` | 휴대폰에 보이는 이름 |
| `app.site` · `app.server` | 앱이 여는 사이트, 위젯이 시세를 받는 서버. `https://` 부터 적고 끝에 `/` 를 붙이지 않습니다. 비어 있으면 만들다가 멈춥니다 |
| `app.versionCode` · `app.versionName` | 새로 올릴 때마다 앞의 것을 1씩 올립니다 |

아이콘은 `android/app/src/main/res/drawable/` 의 `ic_*` 입니다(`frontend/public/favicon.svg` 와 같은 그림).

## 만들기

내 컴퓨터에 아무것도 깔지 않아도 됩니다. 저장소 Settings › Secrets and variables › Actions › **Variables** 에 `SITE_URL`(사이트 주소)과 `BACKEND_URL`(서버 주소)을 한 번 넣어 두고, GitHub › Actions › **안드로이드 앱** › Run workflow 를 누르면(`.github/workflows/android.yml`) 두 파일이 나옵니다.

| 파일 | 쓰는 곳 |
|---|---|
| `app-release.apk` | 휴대폰에 바로 깔기 |
| `app-release.aab` | 구글플레이에 올리기 |

서명 열쇠를 저장소 비밀값(Settings › Secrets and variables › Actions)으로 넣어 두면 서명된 채 나옵니다. 없으면 이름에 `unsigned` 가 붙은, 서명하지 않은 파일이 나옵니다.

| 비밀값 | 넣을 것 |
|---|---|
| ANDROID_KEYSTORE_BASE64 | `base64 -w0 my.jks` 가 내놓는 글 |
| ANDROID_KEYSTORE_PASSWORD · ANDROID_KEY_PASSWORD | 열쇠 비밀번호 |
| ANDROID_KEY_ALIAS | 열쇠 이름 |

내 컴퓨터에서 만들 때는 JDK 21 과 안드로이드 SDK 가 있어야 합니다.

```bash
cd android
./gradlew testDebugUnitTest lintDebug      # 시험과 검사
./gradlew assembleRelease bundleRelease    # app/build/outputs/ 에 나옵니다
```

## 서명

서명 열쇠는 **저장소에 두지 않습니다.** 잃어버리면 이미 깐 앱을 새 판으로 바꿀 수 없으니, 열쇠 파일과 비밀번호를 따로 보관합니다.

```bash
# 열쇠 만들기(처음 한 번)
keytool -genkeypair -v -keystore my.jks -alias app -keyalg RSA -keysize 4096 -validity 10000

# 만들면서 서명하기 — 환경변수 네 개를 주면 서명된 파일이 나옵니다
export ANDROID_KEYSTORE=/길/my.jks ANDROID_KEYSTORE_PASSWORD=… ANDROID_KEY_ALIAS=app ANDROID_KEY_PASSWORD=…
./gradlew assembleRelease bundleRelease

# 또는 받은 파일에 서명하기
apksigner sign --ks my.jks --out app.apk app-release-unsigned.apk      # 바로 깔 파일
jarsigner -keystore my.jks app-release.aab app                         # 구글플레이에 올릴 파일
```

## 사이트 주소를 눌렀을 때 앱으로 열기

사이트가 "이 앱이 내 앱" 이라고 알려 주면 휴대폰이 사이트 주소를 앱으로 엽니다. 그 글이 `frontend/public/.well-known/assetlinks.json` 입니다. 두 칸이 앱과 맞아야 합니다.

| 칸 | 값 |
|---|---|
| `package_name` | `app.id` 와 같은 이름 |
| `sha256_cert_fingerprints` | 서명 열쇠의 SHA-256 지문. `keytool -list -v -keystore my.jks` 에 나옵니다 |

구글플레이로 내보내면 구글이 다시 서명합니다. 플레이 콘솔 › 앱 무결성에 나오는 지문을 **하나 더** 넣습니다(먼저 것도 그대로 둡니다).

## 코드

| 자리 | 하는 일 |
|---|---|
| `android/app/src/main/kotlin/kr/stockplatform/app/MainActivity.kt` | 사이트를 띄우는 화면 — 바깥 주소, 사진 고르기, 뒤로 가기, 끊겼을 때 |
| `android/app/src/main/assets/bridge.js` · `Bridge.kt` | 웹과 앱의 통로 — 공유·저장·화면 방향·관심종목 |
| `android/app/src/main/kotlin/kr/stockplatform/app/widget/` | 위젯 — `Quotes.kt`(받은 것 읽기), `QuoteJob.kt`(언제 받나), `QuoteWidget.kt`(그리기) |
| `frontend/src/utils/nativeApp.ts` | 웹에서 앱 안인지 알아보기 |

지킬 것이 넷 있습니다.

- **로그인 정보는 앱에 넘기지 않습니다.** 위젯은 관심종목의 이름표만 받아, 누구나 볼 수 있는 시세 주소(`/api/v1/watchlist/prices`)에 묻습니다.
- 통로는 우리 사이트의 맨 바깥 화면에만 열립니다. 다른 사이트는 앱 밖 브라우저로 나갑니다.
- 위젯은 30분마다 받고, 주말에는 쉽니다. 서버가 방문자 수로 세지 않도록 이름표(`StockPlatform-Widget`)를 붙입니다.
- `bridge.js` 를 고치면 `frontend/src/__tests__/androidBridge.test.ts` 가 사이트의 실제 코드와 맞는지 봅니다.
