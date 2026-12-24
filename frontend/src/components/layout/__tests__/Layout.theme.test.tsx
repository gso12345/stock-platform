/**
 * 앱 틀(Layout)이 테마를 브라우저에도 알리는가 — 설정을 바꾸면 클래스·색 모드·상태 표시줄 색이 한꺼번에 바뀌고,
 * 기기(시스템) 설정은 '시스템' 을 골랐을 때만 본다(사용자: "시스템설정과 앱설정이 통일이 되지 않아").
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";

vi.mock("@/components/layout/SearchBar", () => ({ default: () => null }));
vi.mock("@/components/layout/LoadingProgressOverlay", () => ({ default: () => null }));
vi.mock("@/components/community/NotificationBell", () => ({ default: () => null }));
vi.mock("@/components/layout/InstallAppButton", () => ({ default: () => null }));
vi.mock("@/components/account/SettingsModal", () => ({ default: () => null }));
vi.mock("@/api/client", async (원본) => ({
  ...(await 원본<any>()),
  default: { get: vi.fn((주소: string) => Promise.resolve({ data: 주소.includes("popups") ? [] : null })) },
}));
vi.mock("@/routes/pages", () => ({ 화면미리받기: () => {} }));
vi.mock("@/utils/whenIdle", () => ({ 한가할때: () => () => {}, 아껴쓰는중: () => true }));

import Layout from "../Layout";
import { useSettingsStore } from "@/store/settingsStore";
import { 상태줄색, 메타색모드 } from "@/utils/appTheme";

/** 기기 설정 흉내 — 라이트인가, 그리고 바뀜을 알릴 수 있게 듣는 쪽을 모아 둔다 */
let 기기라이트 = false;
const 듣는쪽: ((e: { matches: boolean }) => void)[] = [];
function 기기바꾸기(라이트: boolean) {
  기기라이트 = 라이트;
  듣는쪽.forEach((f) => f({ matches: 라이트 }));
}

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<Layout />}>
            <Route index element={<div>내용</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const 지금 = () => ({
  클래스: [...document.documentElement.classList].filter((c) => c === "light" || c === "dark").sort().join(" "),
  색모드: document.querySelector('meta[name="color-scheme"]')!.getAttribute("content"),
  상태줄: document.querySelector('meta[name="theme-color"]')!.getAttribute("content"),
});
/* 메타 색 모드는 늘 '둘 다'(삼성 인터넷이 덧칠을 멈추게 — utils/appTheme.ts). 그리는 색 모드는 CSS 가 클래스를 따라 정한다 */
const 다크 = { 클래스: "dark", 색모드: 메타색모드, 상태줄: 상태줄색.dark };
const 라이트 = { 클래스: "light", 색모드: 메타색모드, 상태줄: 상태줄색.light };

beforeEach(() => {
  localStorage.clear();
  document.documentElement.className = "dark";
  document.head.innerHTML = '<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#101114">';
  기기라이트 = false;
  듣는쪽.length = 0;
  window.matchMedia = ((q: string) => ({
    matches: q.includes("prefers-color-scheme: light") ? 기기라이트 : false,
    media: q,
    addEventListener: (_: string, f: (e: { matches: boolean }) => void) => { if (q.includes("prefers-color-scheme")) 듣는쪽.push(f); },
    removeEventListener: () => {},
  })) as never;
});

describe("설정을 바꾸면 브라우저에도 알린다", () => {
  it("라이트 ↔ 다크 — 클래스·색 모드·상태 표시줄 색이 함께", async () => {
    useSettingsStore.getState().setTheme("dark");
    그리기();
    expect(지금()).toEqual(다크);
    await act(async () => { useSettingsStore.getState().setTheme("light"); });
    expect(지금()).toEqual(라이트);
    await act(async () => { useSettingsStore.getState().setTheme("dark"); });
    expect(지금()).toEqual(다크);
  });

  it("다크를 골랐으면 기기가 라이트로 바뀌어도 그대로 다크", async () => {
    useSettingsStore.getState().setTheme("dark");
    그리기();
    await act(async () => { 기기바꾸기(true); });
    expect(지금(), "앱 다크인데 기기 설정을 따라갔다").toEqual(다크);
  });

  it("라이트를 골랐으면 기기가 다크여도 그대로 라이트", async () => {
    useSettingsStore.getState().setTheme("light");
    그리기();
    await act(async () => { 기기바꾸기(false); });
    expect(지금()).toEqual(라이트);
  });

  it("'시스템' 이면 기기를 따라 바뀐다", async () => {
    useSettingsStore.getState().setTheme("system");
    그리기();
    expect(지금()).toEqual(다크);
    await act(async () => { 기기바꾸기(true); });
    expect(지금()).toEqual(라이트);
    await act(async () => { 기기바꾸기(false); });
    expect(지금()).toEqual(다크);
  });
});

describe("디자인(새 디자인 · 예전 디자인)도 같이 알린다", () => {
  /* 사용자: "설정에서 전에 버전이랑 이번버전이랑 설정할 수 있도록 만들어주고" — 설정 창에서 고르면 그 자리에서
     앱 전체가 바뀐다(html 의 design-classic 이 예전 색·글꼴·모양을 켠다). 밝은 화면은 머리 줄 색이 달라
     상태 표시줄 색도 같이 바뀐다 */
  const 예전인가 = () => document.documentElement.classList.contains("design-classic");

  it("고르는 즉시 바뀌고, 돌아오면 남는 것이 없다", async () => {
    useSettingsStore.getState().setTheme("light");
    useSettingsStore.getState().setDesign("new");
    그리기();
    expect(예전인가()).toBe(false);
    expect(지금()).toEqual(라이트);

    await act(async () => { useSettingsStore.getState().setDesign("classic"); });
    expect(예전인가()).toBe(true);
    expect(지금()).toEqual({ ...라이트, 상태줄: 상태줄색.예전light });

    // 테마를 바꿔도 디자인은 그대로 — 예전 다크는 예전 남색 머리 줄 색
    await act(async () => { useSettingsStore.getState().setTheme("dark"); });
    expect(예전인가()).toBe(true);
    expect(지금()).toEqual({ ...다크, 상태줄: 상태줄색.예전dark });

    await act(async () => { useSettingsStore.getState().setDesign("new"); });
    expect(예전인가()).toBe(false);
    expect(지금()).toEqual(다크);
  });
});
