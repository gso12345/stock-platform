/**
 * 차트 높이 — 폰에서 화면을 내릴 때(주소창이 숨고 나옴) 차트가 늘었다 줄었다 하지 않는다.
 *
 * 사용자: "모바일에서 종목상세탭 차트 봉 갑자기 확대되는거 하지 말아줘(PC처럼 해줘)". 폰은 주소창이 숨었다 나올
 * 때마다 창 높이가 바뀌어 resize 가 오는데, 그때마다 차트 높이를 다시 재서 봉이 갑자기 커졌다. PC 는 창을 내려도
 * 높이가 그대로라 그런 일이 없었다.
 */
import { describe, it, expect, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { use차트높이, 차트높이계산, 차트높이다시잴까 } from "@/hooks/useChartHeight";

const 원래 = { w: window.innerWidth, h: window.innerHeight };
function 창(w: number, h: number, 알림 = true) {
  Object.defineProperty(window, "innerWidth", { value: w, configurable: true, writable: true });
  Object.defineProperty(window, "innerHeight", { value: h, configurable: true, writable: true });
  if (알림) act(() => { window.dispatchEvent(new Event("resize")); });
}
afterEach(() => 창(원래.w, 원래.h, false));

describe("차트높이다시잴까", () => {
  it("폰에서 높이만 바뀌면 다시 재지 않는다", () => {
    expect(차트높이다시잴까(390, 390)).toBe(false);
  });
  it("폰을 돌리면(가로가 바뀌면) 다시 잰다", () => {
    expect(차트높이다시잴까(390, 844)).toBe(true);
    expect(차트높이다시잴까(844, 390)).toBe(true);
  });
  it("넓은 화면은 늘 다시 잰다", () => {
    expect(차트높이다시잴까(1280, 1280)).toBe(true);
  });
});

describe("use차트높이", () => {
  it("폰 — 주소창이 숨었다 나와도(높이만 바뀜) 차트 높이가 그대로다", () => {
    창(390, 664, false);
    const { result } = renderHook(() => use차트높이());
    const 처음 = result.current;
    expect(처음).toBe(차트높이계산(390, 664));
    창(390, 745);            // 주소창이 숨었다
    expect(result.current).toBe(처음);
    창(390, 664);            // 다시 나왔다
    expect(result.current).toBe(처음);
  });

  it("폰을 돌리면 새로 잰다", () => {
    창(390, 664, false);
    const { result } = renderHook(() => use차트높이());
    창(844, 390);
    expect(result.current).toBe(차트높이계산(844, 390));
  });

  it("PC — 창 높이를 바꾸면 따라간다(예전 그대로)", () => {
    창(1280, 900, false);
    const { result } = renderHook(() => use차트높이());
    expect(result.current).toBe(차트높이계산(1280, 900));
    창(1280, 700);
    expect(result.current).toBe(차트높이계산(1280, 700));
    expect(차트높이계산(1280, 700)).not.toBe(차트높이계산(1280, 900));
  });
});
