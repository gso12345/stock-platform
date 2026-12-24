/**
 * 옛 브라우저에서도 반투명 색이 나오는가 (postcss.config.js).
 *
 * 안드로이드 13 에 처음 깔린 웹뷰(크롬 109)로 관심종목을 열어 보니 줄마다 옅은 회색이어야 할 구분선이 새까맣고, 꼬리표는
 * 바탕 없이 글자만 떠 있었다. color-mix() 를 모르는 브라우저가 그 색을 버려서다. 빌드가 같은 뜻의 rgb(… / n%) 로 바꾼다.
 */
import fs from "fs";
import path from "path";
import { describe, expect, it } from "vitest";
import postcss from "postcss";
// @ts-expect-error — 설정 파일에는 형식 선언이 없다
import { 옛브라우저색 } from "../../postcss.config.js";
import { 벤치마크들 } from "@/components/portfolio/historySeries";
import { 화면원문 } from "@/test/screenSource";

const 바꾸기 = (css: string) => postcss([옛브라우저색()]).process(css, { from: undefined }).css.replace(/\s+/g, " ");

describe("반투명 색을 옛 브라우저도 읽는 글로", () => {
  it("테마마다 다시 적은 색에 숫자를 붙이고, 투명과 섞은 색을 그 숫자의 투명도로 적는다", () => {
    const css = 바꾸기(`
      :root { --blue: #3b82f6; --line: #abc; }
      .dark { --blue: #2563EB; }
      .a { background: color-mix(in srgb, var(--blue) 24%, transparent); }
      .b { border-color: color-mix(in srgb,var(--line) 7.000000000000001%,transparent); }`);
    expect(css).toContain("--blue: #3b82f6; --blue-rgb: 59 130 246");
    expect(css).toContain("--line: #abc; --line-rgb: 170 187 204");
    expect(css).toContain(".dark { --blue: #2563EB; --blue-rgb: 37 99 235");
    expect(css).toContain("background: rgb(var(--blue-rgb) / 24%)");
    expect(css).toContain("border-color: rgb(var(--line-rgb) / 7%)");
    expect(css).not.toContain("color-mix");
  });

  it("다른 색을 가리키는 이름은 그 색을 따라간다", () => {
    const css = 바꾸기(":root { --a: #000000; --b: var(--a) } .x { color: color-mix(in srgb, var(--b) 50%, transparent) }");
    expect(css).toContain("--b-rgb: var(--a-rgb)");
    expect(css).toContain("color: rgb(var(--b-rgb) / 50%)");
  });

  it("숫자로 못 바꾸는 색은 건드리지 않는다 — 한 테마에서라도 모르면 그대로 둔다", () => {
    const 원래 = ":root { --a: #ffffff } .dark { --a: rgba(0, 0, 0, .5) } .x { color: color-mix(in srgb, var(--a) 50%, transparent) } .y { color: color-mix(in srgb, var(--없음) 50%, black) }";
    expect(바꾸기(원래)).toBe(원래);
  });

  it("서로를 가리키는 이름이 있어도 멈추지 않는다", () => {
    expect(바꾸기(":root { --a: var(--b); --b: var(--a) }")).not.toContain("-rgb");
  });
});

describe("화면 코드가 바로 쓰는 숫자 색", () => {
  /* style 속성은 빌드의 스타일 처리를 거치지 않는다. 그래서 화면 코드는 붙여 둔 숫자(--이름-rgb)를 쓰는데,
     이름을 잘못 적으면 색이 조용히 사라진다 */
  const 뿌리 = path.resolve(__dirname, "..");
  const 코드들 = (fs.readdirSync(뿌리, { recursive: true }) as string[])
    .filter((f) => /\.tsx?$/.test(f) && !f.includes("__tests__"))
    .map((f) => [f, fs.readFileSync(path.join(뿌리, f), "utf-8")] as const);

  it("index.css 에 있는 색 이름만 쓴다", () => {
    const 스타일 = 바꾸기(화면원문("index.css"));
    const 쓴것 = 코드들.flatMap(([, 글]) => [...글.matchAll(/var\((--[\w-]+-rgb)\)/g)].map((m) => m[1]));
    expect(쓴것.length).toBeGreaterThan(1);
    for (const 이름 of 쓴것) expect(스타일).toContain(`${이름}:`);
    // 이름을 끼워 넣어 쓰는 곳(자산 흐름의 지수 칩)
    for (const b of 벤치마크들) {
      expect(b.색).toBe(`var(${b.색이름})`);
      expect(스타일).toContain(`${b.색이름}-rgb:`);
    }
  });

  it("color-mix() 를 바로 쓰지 않는다 — 옛 브라우저가 그 색을 통째로 버린다", () => {
    // 클래스에서 '지원할 때만'(supports-[…]) 쓰는 것은 괜찮다
    const 바로쓴곳 = 코드들.filter(([, 글]) => /color-mix\(/.test(글.replace(/^\s*(\*|\/\/|\/\*).*$/gm, "").replace(/supports-\[\S+/g, "")));
    expect(바로쓴곳.map(([f]) => f)).toEqual([]);
  });
});
