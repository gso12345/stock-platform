/**
 * 앱 설정 하나가 기준 — 사용자: "다크모드의 다크모드 화이트모드의 다크모드 다크모드의 화이트 모드 등 색깔이 다달라 /
 * 시스템설정과 앱설정이 통일이 되지 않아 / 심지어 같은 다크모드여도 색깔이 달라".
 *
 * 브라우저에 `color-scheme: dark light`(둘 다 된다)라고만 알려서, 브라우저가 기기 설정을 보고 색 모드를 골랐다 —
 * 브라우저 부품(달력·고르기 목록)과 크롬 '웹사이트 어둡게' 의 덧칠이 기기 설정을 따라, 같은 앱 다크인데 테두리가
 * 하얗게 바뀌고 앱 라이트는 새까만 가짜 다크가 됐다(실제 화면으로 찍어 확인). 이제 앱이 고른 밝기를 그대로 알린다.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { readFileSync } from "fs";
import { resolve } from "path";
import { 테마적용, 상태줄색, 메타색모드, 상태줄, 삼성인터넷인가 } from "@/utils/테마";

const 뿌리 = resolve(__dirname, "../../..");
const indexHtml = readFileSync(resolve(뿌리, "index.html"), "utf8");
const 시작스크립트 = indexHtml.match(/<script>\s*([\s\S]*?)<\/script>/)![1];
const css = readFileSync(resolve(뿌리, "src/index.css"), "utf8");
const 매니페스트 = JSON.parse(readFileSync(resolve(뿌리, "public/manifest.json"), "utf8"));

/** 테스트 문서를 index.html 처음 모습으로 — html 은 다크 클래스, 머리에 색 모드·상태 표시줄 메타 */
function 처음문서() {
  const html = document.documentElement;
  html.className = "dark";
  document.head.innerHTML = '<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#101114">';
}
const 지금 = () => ({
  클래스: [...document.documentElement.classList].filter((c) => c === "light" || c === "dark").sort().join(" "),
  예전디자인: document.documentElement.classList.contains("design-classic"),
  색모드: document.querySelector('meta[name="color-scheme"]')!.getAttribute("content"),
  상태줄: document.querySelector('meta[name="theme-color"]')!.getAttribute("content"),
});

beforeEach(() => { localStorage.clear(); 처음문서(); });

describe("테마적용 — 클래스·상태 표시줄을 한꺼번에(메타 색 모드는 늘 '둘 다')", () => {
  it("다크", () => {
    테마적용(false);
    expect(지금()).toEqual({ 클래스: "dark", 예전디자인: false, 색모드: 메타색모드, 상태줄: 상태줄색.dark });
  });

  it("라이트 — 메타 색 모드는 그대로 둔다(그리는 색 모드는 CSS 가 클래스를 따라 정한다)", () => {
    테마적용(true);
    expect(지금()).toEqual({ 클래스: "light", 예전디자인: false, 색모드: 메타색모드, 상태줄: 상태줄색.light });
    expect(document.documentElement.classList.contains("dark"), "라이트인데 dark 클래스가 남았다").toBe(false);
  });

  it("오가도 남는 것이 없다", () => {
    테마적용(true); 테마적용(false);
    expect(지금()).toEqual({ 클래스: "dark", 예전디자인: false, 색모드: 메타색모드, 상태줄: 상태줄색.dark });
  });

  it("예전 디자인 — design-classic 을 붙이고, 상태 표시줄은 예전 머리 줄 색(밝은 화면·다크 둘 다)", () => {
    테마적용(true, true);
    expect(지금()).toEqual({ 클래스: "light", 예전디자인: true, 색모드: 메타색모드, 상태줄: 상태줄색.예전light });
    테마적용(false, true);
    expect(지금()).toEqual({ 클래스: "dark", 예전디자인: true, 색모드: 메타색모드, 상태줄: 상태줄색.예전dark });
    // 새 디자인으로 돌아오면 클래스가 남지 않는다
    테마적용(true, false);
    expect(지금()).toEqual({ 클래스: "light", 예전디자인: false, 색모드: 메타색모드, 상태줄: 상태줄색.light });
  });

  it("메타가 없어도 터지지 않는다", () => {
    document.head.innerHTML = "";
    expect(() => 테마적용(true)).not.toThrow();
    expect(document.documentElement.classList.contains("light")).toBe(true);
  });
});

describe("화면을 그리기 전(index.html 첫 스크립트)도 같은 규칙", () => {
  function 돌리기(앱설정: string | null, 기기가라이트: boolean, 디자인?: string) {
    처음문서();
    localStorage.clear();
    if (앱설정 || 디자인) localStorage.setItem("portfolio_settings", JSON.stringify({ theme: 앱설정, design: 디자인 }));
    window.matchMedia = ((q: string) => ({ matches: 기기가라이트 && q.includes("light") })) as never;
    new Function(시작스크립트)();
    return 지금();
  }
  /** 테마적용 이 같은 밝기(와 디자인)로 칠한 결과 */
  function 기대(밝음: boolean, 예전디자인 = false) {
    처음문서();
    테마적용(밝음, 예전디자인);
    return 지금();
  }

  it.each([
    ["dark", false], ["light", true],
  ] as const)("앱 설정 %s — 기기가 라이트든 다크든 똑같다", (앱설정, 밝음) => {
    const 기기라이트 = 돌리기(앱설정, true);
    const 기기다크 = 돌리기(앱설정, false);
    expect(기기라이트, "같은 앱 설정인데 기기 설정에 따라 달라진다").toEqual(기기다크);
    expect(기기라이트, "Layout(테마적용)과 다르게 칠한다").toEqual(기대(밝음));
  });

  it("예전 디자인을 고른 사람은 그리기 전부터 예전 디자인 — 안 그러면 열 때마다 새 디자인이 잠깐 보인다", () => {
    expect(돌리기("light", false, "classic")).toEqual(기대(true, true));
    expect(돌리기("dark", true, "classic")).toEqual(기대(false, true));
    expect(돌리기("system", true, "classic")).toEqual(기대(true, true));
    // 새 디자인·이상한 값·없는 값은 새 디자인
    expect(돌리기("light", false, "new")).toEqual(기대(true, false));
    expect(돌리기("light", false, "옛날")).toEqual(기대(true, false));
    expect(돌리기("light", false)).toEqual(기대(true, false));
  });

  it("'시스템' 이면(저장값이 없어도) 기기를 따른다", () => {
    expect(돌리기("system", true)).toEqual(기대(true));
    expect(돌리기("system", false)).toEqual(기대(false));
    expect(돌리기(null, true)).toEqual(기대(true));
  });

  it("상태 표시줄 색 글자가 테마적용 과 같다 — 메타 색 모드는 건드리지 않는다", () => {
    for (const 색 of Object.values(상태줄색)) expect(시작스크립트).toContain(`"${색}"`);
    expect(시작스크립트, "스크립트가 메타 색 모드를 바꾼다 — '둘 다' 로 둬야 삼성 인터넷이 덧칠을 멈춘다").not.toMatch(/name="color-scheme"/);
  });

  it("메타가 스크립트보다 먼저 있다 — 나중에 있으면 스크립트가 못 바꾼다", () => {
    const 메타 = indexHtml.indexOf('<meta name="color-scheme"');
    expect(메타).toBeGreaterThan(-1);
    expect(메타).toBeLessThan(indexHtml.indexOf("<script>"));
    expect(indexHtml.indexOf('<meta name="theme-color"')).toBeLessThan(indexHtml.indexOf("<script>"));
  });

  it("메타 색 모드는 '둘 다 있다'(light dark) 하나 — 삼성 인터넷 다크 모드가 이걸 보고 덧칠을 멈춘다", () => {
    expect(indexHtml).toContain(`<meta name="color-scheme" content="${메타색모드}" />`);
    expect(indexHtml.match(/<meta name="color-scheme"/g)).toHaveLength(1);
    expect(indexHtml.match(/<meta name="theme-color"/g)).toHaveLength(1);
    expect(indexHtml, "처음 상태 표시줄 색은 새 디자인 다크").toContain(`<meta name="theme-color" content="${상태줄색.dark}" />`);
  });
});

describe("CSS — 브라우저가 그리는 부품도 앱 설정을 따른다", () => {
  const 다크줄 = /html\s*\{\s*color-scheme:\s*dark;\s*color-scheme:\s*only dark;\s*\}/;
  const 라이트줄 = /html\.light\s*\{\s*color-scheme:\s*light;\s*color-scheme:\s*only light;\s*\}/;

  it("html 에 only dark, html.light 에 only light — 'only' 를 모르는 브라우저용 줄이 먼저", () => {
    expect(css).toMatch(다크줄);
    expect(css).toMatch(라이트줄);
  });

  it("기기 설정 규칙(prefers-color-scheme)은 하나뿐이고, 같은 값을 다시 적을 뿐이다 — 화면이 기기 설정으로 갈리지 않는다", () => {
    const 규칙들 = css.match(/@media[^{]*prefers-color-scheme[^{]*\{/g) ?? [];
    expect(규칙들).toHaveLength(1);
    const 머리 = 규칙들[0]!;
    const 시작 = css.indexOf(머리) + 머리.length;
    // 바깥 } 까지(괄호 짝으로 센다 — 한 줄로 적든 여러 줄로 적든) — 안쪽 규칙 두 개
    let 깊이 = 1;
    let 끝 = 시작;
    for (; 끝 < css.length && 깊이 > 0; 끝++) {
      if (css[끝] === "{") 깊이++;
      else if (css[끝] === "}") 깊이--;
    }
    expect(깊이, "@media 의 괄호가 안 닫혔다").toBe(0);
    const 안 = css.slice(시작, 끝 - 1);
    expect(안).toMatch(다크줄);
    expect(안).toMatch(라이트줄);
    expect(안.replace(다크줄, "").replace(라이트줄, "").trim(), "기기 설정에 따라 다른 값을 칠하는 규칙이 생겼다").toBe("");
  });
});

describe("삼성인터넷인가 — 설정 창이 덧칠 끄는 길을 알려 줄 사람", () => {
  it("삼성 인터넷(설치한 앱 포함)만", () => {
    expect(삼성인터넷인가("Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36")).toBe(true);
    expect(삼성인터넷인가("Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36")).toBe(false);
    expect(삼성인터넷인가("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")).toBe(false);
  });
});

describe("상태 표시줄 색 = 바로 아래 머리 줄(bg-primary)", () => {
  const 값 = (덩어리: string, 이름: string) => 덩어리.match(new RegExp(`${이름}:\\s*(#[0-9a-fA-F]{6})`))![1].toLowerCase();
  const 다크 = css.slice(css.indexOf(":root {"), css.indexOf("}", css.indexOf(":root {")));
  const 라이트 = css.slice(css.indexOf("html.light {"), css.indexOf("}", css.indexOf("html.light {")));

  it("두 테마 모두 머리 줄과 같은 색 — 다르면 휴대폰 위쪽에 경계가 보인다", () => {
    expect(상태줄색.dark).toBe(값(다크, "--bg-primary"));
    expect(상태줄색.light).toBe(값(라이트, "--bg-primary"));
  });

  it("예전 디자인도 그 머리 줄 색 — 밝은 화면·다크(남색) 모두", () => {
    const 덩어리 = (선택자: string) => css.slice(css.indexOf(`${선택자} {`), css.indexOf("}", css.indexOf(`${선택자} {`)));
    expect(상태줄(true, true)).toBe(값(덩어리("html.light.design-classic"), "--bg-primary"));
    expect(상태줄(false, true)).toBe(값(덩어리("html.design-classic:not(.light)"), "--bg-primary"));
    expect(상태줄(false, true), "예전 다크는 예전 남색 그대로").toBe("#0f1117");
  });

  it("설치한 앱의 처음 색도 다크 머리 줄 색", () => {
    expect(매니페스트.theme_color).toBe(상태줄색.dark);
  });
});
