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
import { 화면원문 } from "@/test/screenSource";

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

  it("비중·증감 숫자는 좁은 칸에서도 한 줄 — '−12.1 / %', '100.0 / %' 로 갈리지 않는다", () => {
    /* 휴대폰(글자 바탕 14px)에서 w-10 은 35px 라 '100.0%'(41px)가, w-11 은 39px 라 '−12.1%'(41px)가 두 줄이 됐다 */
    for (const 파일 of ["pages/Portfolio.tsx", "components/portfolio/PortfolioChart.tsx"]) {
      const s = 화면원문(파일);
      const 칸들 = [...s.matchAll(/className="([^"]*\bfont-semibold\b[^"]*\btext-right\b[^"]*)">\s*\{(?:pct\.toFixed|entry\.value > 0 \? `\$\{pct)/g)];
      expect(칸들, `${파일} 의 비중 칸`).toHaveLength(1);
      expect(칸들[0][1]).toMatch(/\bwhitespace-nowrap\b/);
      expect(칸들[0][1]).toMatch(/\bw-12\b/);
    }
    const 대가 = fs.readFileSync(path.join(뿌리, "src/components/gurus/GuruCommon.tsx"), "utf-8");
    const 증감 = 대가.slice(대가.indexOf("export function 변화표시"), 대가.indexOf("export function 비중막대"));
    const 글칸 = [...증감.matchAll(/<span className=(?:"([^"]*)"|\{`([^`]*)`\})/g)].map((m) => m[1] ?? m[2]);
    expect(글칸.length).toBeGreaterThanOrEqual(5);
    for (const c of 글칸.filter((c) => c !== "text-xs text-text-dim")) expect(c).toMatch(/\bwhitespace-nowrap\b/);   // '—' 한 글자는 꺾일 것이 없다
    expect(대가).toContain('export const 변화칸 = "w-12 sm:w-16 shrink-0";');
    for (const 파일 of ["src/components/gurus/GuruHoldings.tsx", "src/components/gurus/StockGuruHolders.tsx"]) {
      const s = fs.readFileSync(path.join(뿌리, 파일), "utf-8");
      const 앞 = s.slice(0, s.indexOf("<변화표시"));
      expect(앞.slice(앞.lastIndexOf("<div className=")), 파일).toMatch(/^<div className=\{cn\(변화칸, "flex justify-end"\)\}>/);
    }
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
