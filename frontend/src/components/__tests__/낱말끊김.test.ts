/**
 * 한글 낱말이 중간에서 끊기던 것.
 *
 * 브라우저는 한글을 글자마다 줄을 바꿀 수 있는 것으로 다뤄, 줄 끝에서 '내 종 / 목을', '삼성 / 전자는'처럼
 * 낱말 한가운데서 꺾였다(사용자: "보기 불편한 거" 둘러보기에서 '낱말 끊김' 고르기). 화면마다 break-keep 을
 * 붙여 왔지만 빠진 곳이 남아, 앱 전체(html)에 한 번에 둔다.
 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";

const 뿌리 = path.resolve(__dirname, "../../..");
const css = () => fs.readFileSync(path.join(뿌리, "src/index.css"), "utf-8");

/** @layer base 안의 맨 처음 `html { … }` 덩어리 */
function html규칙(): string {
  const s = css();
  const 바탕 = s.slice(s.indexOf("@layer base"));
  const i = 바탕.search(/\n\s*html\s*\{/);
  expect(i, "@layer base 안에 html 규칙이 있어야 한다").toBeGreaterThan(-1);
  const 열림 = 바탕.indexOf("{", i);
  let 깊이 = 0;
  for (let j = 열림; j < 바탕.length; j++) {
    if (바탕[j] === "{") 깊이++;
    if (바탕[j] === "}" && --깊이 === 0) return 바탕.slice(열림, j + 1);
  }
  throw new Error("html 규칙이 닫히지 않음");
}

const 주석빼기 = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "");

describe("한글 낱말을 중간에서 끊지 않는다", () => {
  it("앱 전체(html)가 띄어쓰기에서만 줄을 바꾼다 — word-break: keep-all", () => {
    expect(주석빼기(html규칙())).toMatch(/word-break:\s*keep-all\s*;/);
  });

  it("줄보다 긴 낱말만 끊는다 — overflow-wrap: anywhere(칸이 낱말 폭 때문에 화면 밖으로 밀리지 않게)", () => {
    /* break-word 는 칸의 최소 폭을 낱말 폭으로 키워, 좁은 줄(제목 + 단추 넷)에서 화면 밖으로 밀어낼 수 있다 */
    expect(주석빼기(html규칙())).toMatch(/overflow-wrap:\s*anywhere\s*;/);
  });

  it("PC 왼쪽 메뉴의 'StockPlatform'·'BETA'가 낱말 안에서 꺾이지 않는다 — 모자라면 배지만 통째로 아랫줄로", () => {
    /* 예전엔 PC(1280)에서 'StockPlatfor / m', 'BET / A' 로 꺾였다(글칸 119px < 이름+배지 124px) */
    const 틀 = fs.readFileSync(path.join(뿌리, "src/components/layout/Layout.tsx"), "utf-8");
    const 이름 = 틀.match(/<span className="([^"]*)">StockPlatform<\/span>/);
    const 배지 = 틀.match(/<span className="([^"]*)">BETA<\/span>/);
    expect(이름?.[1]).toMatch(/\bwhitespace-nowrap\b/);
    expect(배지?.[1]).toMatch(/\bwhitespace-nowrap\b/);
    const 앞 = 틀.slice(0, 틀.indexOf(">StockPlatform</span>"));
    const 줄 = 앞.slice(앞.lastIndexOf("<div className=\""));
    expect(줄, "이름·배지 줄은 배지를 아랫줄로 보낼 수 있어야 한다").toMatch(/\bflex-wrap\b/);
  });

  it("다른 전역 규칙이 이것을 도로 풀지 않는다 — body·#root·* 에 word-break: normal/break-all 없음", () => {
    const s = 주석빼기(css());
    for (const 고르개 of ["body", "#root", "\\*"]) {
      const 덩어리들 = s.match(new RegExp(`(^|[\\n},])\\s*${고르개}\\s*\\{[^}]*\\}`, "g")) ?? [];
      for (const d of 덩어리들) {
        expect(d, `${고르개} 규칙`).not.toMatch(/word-break:\s*(normal|break-all)/);
        expect(d, `${고르개} 규칙`).not.toMatch(/overflow-wrap:\s*normal/);
      }
    }
  });
});
