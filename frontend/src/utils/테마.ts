/**
 * 앱의 밝기(라이트·다크)를 화면 **밖**에도 알린다 — 앱 설정 하나가 기준이 되게.
 *
 * 사용자: "다크모드의 다크모드 화이트모드의 다크모드 다크모드의 화이트 모드 등 색깔이 다달라 / 시스템설정과 앱설정이
 * 통일이 되지 않아 / 심지어 같은 다크모드여도 색깔이 달라"
 *
 * 앱 색은 html 의 light 클래스로 칠하는데(앱 설정 → 라이트·다크·시스템), 브라우저에는 `color-scheme: dark light`
 * ("둘 다 된다")라고만 알려 두었다. 그러면 브라우저는 **기기 설정**을 보고 색 모드를 고른다 —
 *   · 스크롤바·고르기 목록·날짜 달력·체크박스 같은 브라우저 부품이 기기 설정을 따른다(앱 다크인데 하얀 달력)
 *   · 크롬 '웹사이트 어둡게'·삼성 인터넷 다크 모드가 앱이 칠한 색 위에 제 다크 처리를 덧칠한다 —
 *     앱 라이트가 새까만 '가짜 다크' 가 되고, 앱 다크도 테두리가 하얗게 바뀌었다(같은 다크인데 색이 다르다)
 * 그래서 브라우저 부품의 색 모드는 CSS 가 앱 설정대로 정한다(index.css — html 의 color-scheme: only dark / only light).
 * 'only' 는 '덧칠하지 말라' 는 표시다.
 *
 * 그래도 삼성 인터넷은 덧칠했다(사용자: "핸드폰 설정(화이트, 다크) 앱설정(화이트,다크) 경우의 수가 4개야. 2개로 줄여줘"
 * — 보낸 화면의 색을 재 보니 앱 다크의 남색 카드(#1a1f2e)가 회색(#1f1f1f)으로 바뀌어 있었다). 삼성 인터넷의 다크 모드는
 * 크롬과 다른 제 방식이라, 판(버전)·설정에 따라 사이트의 표시를 보기도 하고 안 보기도 한다. 알려진 신호를 다 준다 —
 *   · 메타 color-scheme 은 'light dark'(둘 다 있다) 하나로 둔다 — 삼성 인터넷의 '맞춰 어둡게(Adaptive Force Dark)' 는
 *     이 메타에 dark 가 있어야 손을 뗀다고 한다. 예전처럼 'dark'·'only light' 로 바꿔 끼우면 앱 라이트 쪽에는 dark 가 없다.
 *     크롬에서는 CSS 의 'only' 가 정하므로 그대로다(강제 다크를 켠 크로뮴에서 찍어 확인 — 예전 값과 결과가 같다).
 *   · CSS 에 prefers-color-scheme 규칙을 둔다(같은 값을 다시 적을 뿐) — '제 다크 화면이 있는 사이트' 로 보게.
 *   · 그래도 덧칠하는 판(사이트가 끌 수 없는 판)을 쓰는 사람에게는 설정 창이 끄는 길을 알려 준다(삼성인터넷인가).
 * 휴대폰 상태 표시줄 색은 앱이 고른 밝기·디자인대로 — 바로 아래 머리 줄(bg-primary)과 같은 색이라야 경계가 안 보인다.
 *
 * 화면이 그려지기 전에는 index.html 의 첫 스크립트가 같은 일을 한다(여기를 못 부른다) — 둘이 같은지는
 * utils/__tests__/테마.test.ts 가 실제로 돌려 본다.
 */
export const 상태줄색 = { light: "#f2f4f7", dark: "#101114", 예전light: "#f8fafc", 예전dark: "#0f1117" } as const;

/** 메타로 알리는 색 모드 — 늘 '둘 다 있다'. 실제로 그리는 색 모드는 CSS 가 앱 설정대로 정한다(위 설명) */
export const 메타색모드 = "light dark";

/** 휴대폰 상태 표시줄 색 — 머리 줄(bg-primary)과 같은 색. 예전 디자인은 머리 줄 색이 달라 따로 */
export function 상태줄(밝음: boolean, 예전디자인 = false): string {
  if (예전디자인) return 밝음 ? 상태줄색.예전light : 상태줄색.예전dark;
  return 밝음 ? 상태줄색.light : 상태줄색.dark;
}

/** 삼성 인터넷인가 — 휴대폰이 다크면 사이트 색을 제 색으로 덧칠하는 판이 있어, 설정 창이 끄는 길을 알려 준다.
 *  홈 화면에 깔아 쓰는 앱(삼성 인터넷으로 설치)도 같은 글자가 붙는다 */
export function 삼성인터넷인가(ua: string = typeof navigator === "undefined" ? "" : navigator.userAgent): boolean {
  return /SamsungBrowser\//i.test(ua);
}

/** 삼성 인터넷의 덧칠을 끄는 길 — 화면 위 안내(layout/삼성다크안내)와 설정 창이 같은 글을 쓴다.
 *  위의 표시들을 다 넣어도 삼성 인터넷의 기본 다크 모드는 판에 따라 그것들을 무시한다(사용자: 고친 뒤에도 "아직도
 *  4가지 색임"). 사이트가 끌 길은 없고 그 브라우저의 설정 둘 가운데 하나뿐이다 — 설정 → (웹페이지 보기) 다크 모드의
 *  'Force dark mode for web content' 끄기, 또는 설정 → Labs → 'Use website dark theme' 켜기(삼성 개발자 포럼·커뮤니티).
 *  메뉴 이름은 판마다 조금 달라 그렇다고 적어 둔다 */
export const 삼성덧칠끄는길 =
  "삼성 인터넷 설정 → 다크 모드에서 '웹 콘텐츠에 다크 모드 강제 적용'을 끄거나, 설정 → Labs → '웹사이트 다크 테마 사용'을 켜 주세요(메뉴 이름은 버전마다 조금 달라요).";

/**
 * 밝기와 디자인을 html·브라우저에 알린다.
 * 예전디자인 — 설정에서 '예전 디자인' 을 골랐는가(store/settingsStore 디자인). html 의 design-classic 클래스가
 * 예전 색·글꼴(index.css)과 예전 모양(classic: 클래스 — tailwind.config.js)을 켠다.
 */
export function 테마적용(밝음: boolean, 예전디자인 = false, 문서: Document = document): void {
  const html = 문서.documentElement;
  html.classList.toggle("light", 밝음);
  html.classList.toggle("dark", !밝음);
  html.classList.toggle("design-classic", 예전디자인);
  // 메타 color-scheme 은 건드리지 않는다 — 늘 '둘 다 있다'(index.html). 그리는 색 모드는 클래스를 따라 CSS 가 정한다
  문서.querySelector('meta[name="theme-color"]')?.setAttribute("content", 상태줄(밝음, 예전디자인));
}
