/**
 * 설정 → 디자인 — 새 디자인(A. 맑음)과 예전 디자인 가운데 고른다.
 * 사용자: "설정에서 전에 버전이랑 이번버전이랑 설정할 수 있도록 만들어주고".
 *
 * 기능은 같고 겉모습만 다르다. 예전 디자인은 html 의 design-classic 클래스 하나로 켠다 —
 *   · 색·글꼴: index.css 의 html.design-classic · html.light.design-classic(새 디자인 전의 값)
 *   · 모양: 화면 조각마다 classic: 클래스(tailwind.config.js 의 classic 변형)
 * 여기서 못 박는 것 — 고르는 칸, 저장, 예전 값이 그대로인지, classic 변형이 우선순위를 지키는지.
 */
import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { readFileSync } from "fs";
import { resolve } from "path";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
// @ts-expect-error — 설정 파일은 JS 라 타입이 없다. 글자로 읽지 않고 실제로 불러, classic 변형을 직접 등록해 본다
import 설정 from "../../../tailwind.config.js";
import { Badge, Button, MarketBadge, SectionTitle } from "@/components/ui";

const KEY = "portfolio_settings";
const css = readFileSync(resolve(__dirname, "../../index.css"), "utf8");

beforeEach(() => { try { localStorage.clear(); } catch { /* 무시 */ } });

async function 새로불러오기() {
  vi.resetModules();
  return (await import("@/store/settingsStore")).useSettingsStore;
}

describe("저장 — 기본은 새 디자인, 고른 것은 다음에 열어도 그대로", () => {
  it("처음은 새 디자인", async () => {
    expect((await 새로불러오기()).getState().design).toBe("new");
  });

  it("예전 디자인을 고르면 저장되고, 다시 열어도 예전 디자인", async () => {
    (await 새로불러오기()).getState().setDesign("classic");
    expect(JSON.parse(localStorage.getItem(KEY)!).design).toBe("classic");
    expect((await 새로불러오기()).getState().design).toBe("classic");
  });

  it("이상한 저장값은 새 디자인으로", async () => {
    localStorage.setItem(KEY, JSON.stringify({ design: "옛날", theme: "dark" }));
    const s = (await 새로불러오기()).getState();
    expect(s.design).toBe("new");
    expect(s.theme).toBe("dark");
  });
});

describe("설정 창 — 디자인 칸", () => {
  it("두 칸 가운데 고른 것이 눌려 있고, 누르면 바로 바뀐다", async () => {
    const store = await 새로불러오기();
    const SettingsModal = (await import("../account/SettingsModal")).default;
    render(<QueryClientProvider client={new QueryClient()}><MemoryRouter>
      <SettingsModal onClose={() => {}} />
    </MemoryRouter></QueryClientProvider>);
    const 묶음 = screen.getByRole("radiogroup", { name: "디자인" });
    expect(묶음).toBeInTheDocument();
    const 새것 = screen.getByRole("radio", { name: /새 디자인/ });
    const 예전것 = screen.getByRole("radio", { name: /예전 디자인/ });
    expect(새것).toHaveAttribute("aria-checked", "true");
    expect(예전것).toHaveAttribute("aria-checked", "false");

    fireEvent.click(예전것);
    expect(store.getState().design).toBe("classic");
    expect(예전것).toHaveAttribute("aria-checked", "true");
    expect(새것).toHaveAttribute("aria-checked", "false");

    fireEvent.click(새것);
    expect(store.getState().design).toBe("new");
  });
});

describe("예전 디자인의 색·글꼴 — 새 디자인 전의 값 그대로", () => {
  const 덩어리 = (머리: string) => {
    const i = css.indexOf(머리);
    expect(i, `${머리} 를 못 찾았다`).toBeGreaterThan(-1);
    return css.slice(i, css.indexOf("}", i));
  };
  const 값 = (d: string, 이름: string) => d.match(new RegExp(`${이름}:\\s*([^;]+);`))?.[1].trim().toLowerCase();

  it("밝은 화면 — 바닥·카드·테두리·글자", () => {
    const d = 덩어리("html.light.design-classic {");
    expect({
      base: 값(d, "--bg-base"), primary: 값(d, "--bg-primary"), elevated: 값(d, "--bg-elevated"), hover: 값(d, "--bg-hover"),
      border: 값(d, "--border-default"), text: 값(d, "--text-primary"), muted: 값(d, "--text-muted"),
    }).toEqual({
      base: "#f0f4f8", primary: "#f8fafc", elevated: "#f1f5f9", hover: "#e2e8f0",
      border: "#cbd5e1", text: "#0f172a", muted: "#64748b",
    });
  });

  it("다크 — 예전 남색 그대로(새 디자인의 다크는 먹색으로 바뀌었다)", () => {
    const d = 덩어리("html.design-classic:not(.light) {");
    expect({
      base: 값(d, "--bg-base"), primary: 값(d, "--bg-primary"), secondary: 값(d, "--bg-secondary"), card: 값(d, "--bg-card"),
      elevated: 값(d, "--bg-elevated"), hover: 값(d, "--bg-hover"), raised: 값(d, "--bg-raised"),
      border: 값(d, "--border-default"), light: 값(d, "--border-light"), subtle: 값(d, "--border-subtle"),
      text: 값(d, "--text-primary"), secondary글자: 값(d, "--text-secondary"), muted: 값(d, "--text-muted"), dim: 값(d, "--text-dim"),
      scrollbar: 값(d, "--scrollbar-thumb"),
    }).toEqual({
      base: "#0b0e17", primary: "#0f1117", secondary: "#141824", card: "#1a1f2e",
      elevated: "#1e2438", hover: "#232840", raised: "#2d3352",
      border: "#232840", light: "#2d3352", subtle: "#1a1f2e",
      text: "#e2e8f0", secondary글자: "#94a3b8", muted: "#64748b", dim: "#475569",
      scrollbar: "#1e2235",
    });
    // 새 디자인의 다크는 남색이 아니다
    expect(값(덩어리(":root {"), "--bg-card")).not.toBe("#1a1f2e");
  });

  it("고른 것의 색 — 새 디자인 다크만 파랑, 밝은 화면·예전 디자인은 그 전 값(흰 알약·회색 칠·먹색 글자)", () => {
    const 다크 = 덩어리(":root {");
    expect(값(다크, "--select-pill")).toContain("var(--accent-blue)");
    expect(값(다크, "--select-nav")).toContain("var(--accent-blue)");
    expect(값(다크, "--select-ink")).toMatch(/^#[0-9a-f]{6}$/);
    const 그전 = { pill: "var(--bg-raised)", nav: "var(--bg-hover)", ink: "var(--text-primary)" };
    for (const 머리 of ["html.light {", "html.design-classic {"]) {
      const d = 덩어리(머리);
      expect({ pill: 값(d, "--select-pill"), nav: 값(d, "--select-nav"), ink: 값(d, "--select-ink") }, 머리).toEqual(그전);
    }
    // 예전 디자인 덩어리가 밝은 화면 덩어리보다 뒤 — 우선순위가 같아 뒤에 있는 쪽이 이긴다
    expect(css.indexOf("html.design-classic {")).toBeGreaterThan(css.indexOf("html.light {"));
  });

  it("밝은 화면의 강조색·그림자는 다크(:root)와 같은 값 — 예전엔 밝은 화면에 따로 두지 않았다", () => {
    const d = 덩어리("html.light.design-classic {");
    const 다크 = 덩어리(":root {");
    for (const 이름 of ["--accent-blue", "--accent-green", "--accent-red", "--accent-yellow", "--accent-purple",
                        "--accent-cyan", "--accent-orange", "--accent-amber", "--shadow-card", "--shadow-float", "--shadow-modal"]) {
      expect(값(d, 이름), 이름).toBe(값(다크, 이름));
    }
  });

  it("글꼴 — 영문·숫자는 고정폭(JetBrains Mono), 자리 폭 맞춘 숫자는 끈다", () => {
    const d = 덩어리("html.design-classic {");
    expect(값(d, "--font-num")).toMatch(/^"jetbrains mono"/);
    expect(값(d, "font-family")).toMatch(/^"jetbrains mono"/);
    expect(값(d, "font-variant-numeric")).toBe("normal");
    // 새 디자인은 숫자도 본문 글꼴 — font-mono·font-sans 가 이 변수를 쓴다
    expect(값(덩어리(":root {"), "--font-num")).toMatch(/^"pretendard variable"/);
    expect((설정 as any).theme.extend.fontFamily.mono).toEqual(["var(--font-num)"]);
    expect((설정 as any).theme.extend.fontFamily.sans).toEqual(["var(--font-sans)"]);
  });

  it("고르기 칸 화살표 — 예전 밝은 화면의 --text-muted 로", () => {
    const i = css.indexOf("html.light.design-classic select:not([multiple])");
    expect(i).toBeGreaterThan(-1);
    const 흐림 = 값(덩어리("html.light.design-classic {"), "--text-muted")!;
    expect(css.slice(i, css.indexOf("}", i)).toLowerCase()).toContain(흐림.replace("#", "%23"));
  });
});

describe("classic 변형 — 예전 디자인을 고른 사람에게만, 우선순위는 보통 클래스와 같게", () => {
  it(":where(html.design-classic) 아래에서만 먹는다", () => {
    const 등록: [string, string][] = [];
    for (const p of (설정 as any).plugins) p({ addVariant: (이름: string, 선택자: string) => 등록.push([이름, 선택자]) });
    /* :where 로 감싸야 우선순위가 보통 클래스와 같다 — classic: 은 (뒤에 나와서) 같은 성질의 보통 클래스는 이기고,
       hover: 처럼 상태가 붙은 클래스에는 진다. 감싸지 않으면 예전 디자인에서 hover 가 안 먹는다 */
    expect(등록).toEqual([["classic", ":where(html.design-classic) &"]]);
  });
});

describe("새 디자인에서 모양을 바꾼 공용 부품은 예전 모양도 같이 적었다", () => {
  const 예전 = (el: Element) => el.className.split(/\s+/).filter((t) => t.startsWith("classic:")).map((t) => t.slice(8));

  it("배지·시장 배지 — 예전엔 테두리", () => {
    render(<><Badge variant="blue">배지</Badge><MarketBadge market="KR" /></>);
    expect(예전(screen.getByText("배지"))).toEqual(expect.arrayContaining(["border", "border-accent-blue/30"]));
    expect(예전(screen.getByText("KR"))).toEqual(expect.arrayContaining(["border", "border-accent-blue/30"]));
  });

  it("묶음 제목 — 예전엔 흐린 작은 대문자", () => {
    render(<SectionTitle>지수</SectionTitle>);
    expect(예전(screen.getByText("지수"))).toEqual(expect.arrayContaining(["text-sm", "text-text-muted", "uppercase"]));
  });

  it("보조·지우기 단추 — 예전엔 테두리", () => {
    render(<><Button variant="secondary">보조</Button><Button variant="danger">지우기</Button></>);
    expect(예전(screen.getByRole("button", { name: "보조" }))).toEqual(expect.arrayContaining(["border", "border-border"]));
    expect(예전(screen.getByRole("button", { name: "지우기" }))).toEqual(expect.arrayContaining(["border", "border-accent-red/30"]));
  });
});
