/**
 * 삼성 인터넷 덧칠 안내 — 사용자: "핸드폰 설정 … 앱설정 … 경우의 수가 4개야. 2개로 줄여줘", 고친 뒤에도 "아직도
 * 4가지 색임", 그다음에도 "아직도 4가지색이어 사진은 다크모드 ×다크모드야". 삼성 인터넷의 기본 다크 모드는 사이트가
 * 끌 수 없고, 휴대폰 다크를 페이지에 알리지 않을 수 있어서(그래서 예전 띠가 안 떴다) 삼성 인터넷이면 휴대폰 설정과
 * 상관없이 끄는 길을 알리고, 닫으면 다시 안 띄운다.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import 삼성다크안내, { 닫음열쇠 } from "../layout/삼성다크안내";
import { 삼성덧칠끄는길 } from "@/utils/테마";

const 삼성 = "Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36";
const 크롬 = "Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36";

function 브라우저(ua: string) {
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(ua);
}

beforeEach(() => { localStorage.clear(); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("삼성 인터넷 덧칠 안내", () => {
  it("삼성 인터넷이면 끄는 길(실험실 → 웹사이트 다크 테마 사용, 없으면 어두운 웹페이지 끄기)을 알린다", () => {
    브라우저(삼성);
    render(<삼성다크안내 />);
    const 안내 = screen.getByRole("note", { name: "삼성 인터넷 다크 모드 안내" });
    expect(안내.textContent).toContain(삼성덧칠끄는길);
    expect(안내.textContent).toContain("휴대폰이 다크 모드일 때");
    expect(삼성덧칠끄는길).toContain("실험실(Labs)");
    expect(삼성덧칠끄는길).toContain("'웹사이트 다크 테마 사용'을 켜");
    expect(삼성덧칠끄는길).toContain("'어두운 웹페이지'");
    expect(삼성덧칠끄는길).toContain("삼성 인터넷 앱을 열고");
  });

  it("휴대폰이 밝다고 알려도 띄운다 — 삼성 인터넷의 기본 다크 모드는 덧칠하면서 페이지에는 다크를 안 알릴 수 있다", () => {
    브라우저(삼성);
    const 원래 = globalThis.matchMedia;
    globalThis.matchMedia = ((q: string) => ({
      matches: !q.includes("dark"), media: q, onchange: null,
      addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {}, dispatchEvent: () => false,
    })) as unknown as typeof globalThis.matchMedia;
    try {
      render(<삼성다크안내 />);
      expect(screen.getByRole("note")).toBeTruthy();
    } finally { globalThis.matchMedia = 원래; }
  });

  it("닫으면 사라지고, 다시 열어도 안 뜬다", () => {
    브라우저(삼성);
    const { unmount } = render(<삼성다크안내 />);
    fireEvent.click(screen.getByRole("button", { name: "안내 닫기" }));
    expect(screen.queryByRole("note")).toBeNull();
    expect(localStorage.getItem(닫음열쇠)).toBe("1");
    unmount();
    render(<삼성다크안내 />);
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("예전 띠를 닫은 기기에도 고친 길은 한 번 보여 준다(닫음 열쇠가 새것)", () => {
    브라우저(삼성);
    localStorage.setItem("삼성다크안내_닫음", "1");
    render(<삼성다크안내 />);
    expect(닫음열쇠).not.toBe("삼성다크안내_닫음");
    expect(screen.getByRole("note")).toBeTruthy();
  });

  it("크롬은 앱 설정을 따르므로(덧칠을 거절하는 표시를 지킨다) 안 띄운다", () => {
    브라우저(크롬);
    render(<삼성다크안내 />);
    expect(screen.queryByRole("note")).toBeNull();
  });
});
