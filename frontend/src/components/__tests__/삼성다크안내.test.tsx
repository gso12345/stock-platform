/**
 * 삼성 인터넷 덧칠 안내 — 사용자: "핸드폰 설정 … 앱설정 … 경우의 수가 4개야. 2개로 줄여줘", 고친 뒤에도 "아직도
 * 4가지 색임". 삼성 인터넷의 기본 다크 모드는 사이트가 끌 수 없어, 그 사람(삼성 인터넷 + 휴대폰 다크)에게만 끄는
 * 길을 알리고, 닫으면 다시 안 띄운다.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, fireEvent, cleanup, act } from "@testing-library/react";
import 삼성다크안내, { 닫음열쇠 } from "../layout/삼성다크안내";
import { 삼성덧칠끄는길 } from "@/utils/테마";

const 삼성 = "Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36";
const 크롬 = "Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36";

let 다크 = false;
let 듣는것: Array<(e: { matches: boolean }) => void> = [];
const 원래 = globalThis.matchMedia;

function 기기(ua: string, 다크로: boolean) {
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(ua);
  다크 = 다크로;
}

beforeEach(() => {
  localStorage.clear();
  듣는것 = [];
  globalThis.matchMedia = ((q: string) => ({
    get matches() { return q.includes("dark") ? 다크 : !다크; },
    media: q, onchange: null,
    addListener() {}, removeListener() {},
    addEventListener: (_: string, f: (e: { matches: boolean }) => void) => { if (q.includes("dark")) 듣는것.push(f); },
    removeEventListener: (_: string, f: (e: { matches: boolean }) => void) => { 듣는것 = 듣는것.filter((g) => g !== f); },
    dispatchEvent: () => false,
  })) as unknown as typeof globalThis.matchMedia;
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); globalThis.matchMedia = 원래; });

describe("삼성 인터넷 덧칠 안내", () => {
  it("삼성 인터넷 + 휴대폰 다크면 끄는 길(두 가지)을 알린다", () => {
    기기(삼성, true);
    render(<삼성다크안내 />);
    const 안내 = screen.getByRole("note", { name: "삼성 인터넷 다크 모드 안내" });
    expect(안내.textContent).toContain(삼성덧칠끄는길);
    expect(삼성덧칠끄는길).toContain("다크 모드 강제 적용");
    expect(삼성덧칠끄는길).toContain("Labs");
  });

  it("닫으면 사라지고, 다시 열어도 안 뜬다", () => {
    기기(삼성, true);
    const { unmount } = render(<삼성다크안내 />);
    fireEvent.click(screen.getByRole("button", { name: "안내 닫기" }));
    expect(screen.queryByRole("note")).toBeNull();
    expect(localStorage.getItem(닫음열쇠)).toBe("1");
    unmount();
    render(<삼성다크안내 />);
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("크롬은 앱 설정을 따르므로(덧칠을 거절하는 표시를 지킨다) 안 띄운다", () => {
    기기(크롬, true);
    render(<삼성다크안내 />);
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("휴대폰이 밝은 모드면 안 띄우고, 다크로 바꾸면 그때 띄운다", () => {
    기기(삼성, false);
    render(<삼성다크안내 />);
    expect(screen.queryByRole("note")).toBeNull();
    act(() => { 다크 = true; 듣는것.forEach((f) => f({ matches: true })); });
    expect(screen.getByRole("note")).toBeTruthy();
  });
});
