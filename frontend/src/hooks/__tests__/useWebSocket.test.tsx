/**
 * 끊긴 실시간 연결에 다시 붙는 박자.
 *
 * 예전엔 끊기면 3초마다 영원히 다시 붙었다. 서버가 깨는 중(20~45초)이거나 연결 수 상한(1008)으로 막았을 때, 열린
 * 화면이 모두 같은 박자로 두드렸다. 이제 두 배씩 늘려 30초까지, 박자가 겹치지 않게 ±25% 흔들고, 1008 이면 1분은
 * 쉰다. 붙으면 처음부터 센다.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useWebSocket, useIndicesStream, 다시붙을때 } from "@/hooks/useWebSocket";
import { useWSStore } from "@/store/wsStore";

class 가짜소켓 {
  static 만든것: 가짜소켓[] = [];
  onopen: null | (() => void) = null;
  onmessage: null | ((e: { data: string }) => void) = null;
  onclose: null | ((e: { code: number }) => void) = null;
  onerror: null | (() => void) = null;
  닫음 = false;
  constructor(public url: string) { 가짜소켓.만든것.push(this); }
  close() { this.닫음 = true; }
}
const 수 = () => 가짜소켓.만든것.length;
const 마지막 = () => 가짜소켓.만든것[가짜소켓.만든것.length - 1];

beforeEach(() => {
  가짜소켓.만든것 = [];
  vi.stubGlobal("WebSocket", 가짜소켓);
  vi.useFakeTimers();
  vi.spyOn(Math, "random").mockReturnValue(0.5);                // 흔들기 없이(×1.0)
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("다시붙을때 — 기다릴 시간", () => {
  it("두 배씩 는다", () => {
    expect(다시붙을때(3_000, 0, undefined, 0.5)).toBe(3_000);
    expect(다시붙을때(3_000, 1, undefined, 0.5)).toBe(6_000);
    expect(다시붙을때(3_000, 2, undefined, 0.5)).toBe(12_000);
    expect(다시붙을때(3_000, 3, undefined, 0.5)).toBe(24_000);
  });

  it("30초에서 멈춘다 — 아무리 많이 끊겨도", () => {
    expect(다시붙을때(3_000, 4, undefined, 0.5)).toBe(30_000);
    expect(다시붙을때(3_000, 1_000, undefined, 0.5)).toBe(30_000);
    expect(Number.isFinite(다시붙을때(3_000, 5_000, undefined, 0.5))).toBe(true);
  });

  it("±25% 흔든다 — 열린 화면들이 같은 박자로 두드리지 않게", () => {
    expect(다시붙을때(3_000, 0, undefined, 0)).toBe(2_250);
    expect(다시붙을때(3_000, 0, undefined, 1)).toBe(3_750);
    expect(다시붙을때(3_000, 4, undefined, 1)).toBe(37_500);
  });

  it("연결 수 상한(1008)으로 막혔으면 1분은 쉰다", () => {
    expect(다시붙을때(3_000, 0, 1008, 0)).toBe(60_000);
    expect(다시붙을때(3_000, 4, 1008, 1)).toBe(60_000);
    expect(다시붙을때(3_000, 0, 1006, 0)).toBe(2_250);
    expect(다시붙을때(3_000, 0, 1000, 0)).toBe(2_250);
  });

  it("흔들기를 안 주면 Math.random 을 쓴다", () => {
    vi.spyOn(Math, "random").mockReturnValue(0);
    expect(다시붙을때(3_000, 0)).toBe(2_250);
  });
});

describe("실제 연결에 붙어 있다", () => {
  it("끊길수록 오래 기다리고, 붙으면 처음부터", () => {
    const { result } = renderHook(() => useWebSocket("ws://x/ws", () => {}));
    expect(수()).toBe(1);
    expect(result.current.status).toBe("connecting");

    act(() => 마지막().onclose!({ code: 1006 }));
    expect(result.current.status).toBe("disconnected");
    act(() => { vi.advanceTimersByTime(2_999); });
    expect(수()).toBe(1);
    act(() => { vi.advanceTimersByTime(1); });
    expect(수()).toBe(2);

    act(() => 마지막().onclose!({ code: 1006 }));              // 두 번째 — 6초
    act(() => { vi.advanceTimersByTime(5_999); });
    expect(수()).toBe(2);
    act(() => { vi.advanceTimersByTime(1); });
    expect(수()).toBe(3);

    act(() => 마지막().onopen!());
    expect(result.current.status).toBe("connected");
    act(() => 마지막().onclose!({ code: 1006 }));              // 붙었다 끊겼으니 다시 3초
    act(() => { vi.advanceTimersByTime(3_000); });
    expect(수()).toBe(4);
  });

  it("1008 로 닫히면 1분 뒤에야", () => {
    renderHook(() => useWebSocket("ws://x/ws", () => {}));
    act(() => 마지막().onclose!({ code: 1008 }));
    act(() => { vi.advanceTimersByTime(59_999); });
    expect(수()).toBe(1);
    act(() => { vi.advanceTimersByTime(1); });
    expect(수()).toBe(2);
  });

  it("화면을 떠나면 닫고 다시 붙지 않는다", () => {
    const { unmount } = renderHook(() => useWebSocket("ws://x/ws", () => {}));
    const 처음 = 마지막();
    unmount();
    expect(처음.닫음).toBe(true);
    act(() => { vi.advanceTimersByTime(120_000); });
    expect(수()).toBe(1);
  });

  it("떠난 뒤에 온 끊김은 다시 붙기를 예약하지 않는다", () => {
    const { unmount } = renderHook(() => useWebSocket("ws://x/ws", () => {}));
    act(() => 마지막().onclose!({ code: 1006 }));             // 3초 뒤로 예약됨
    unmount();
    act(() => { vi.advanceTimersByTime(120_000); });
    expect(수()).toBe(1);
  });
});

describe("브라우저가 주소를 받지 않으면", () => {
  it("실시간 시세만 없을 뿐 화면은 그대로다 — 다시 두드리지도 않는다", () => {
    let 만들려한수 = 0;
    vi.stubGlobal("WebSocket", class { constructor() { 만들려한수++; throw new DOMException("The URL's scheme must be either 'ws' or 'wss'.", "SyntaxError"); } });
    const { result, unmount } = renderHook(() => useWebSocket("https://x/ws", () => {}));
    expect(result.current.status).toBe("disconnected");
    act(() => { vi.advanceTimersByTime(120_000); });
    expect(만들려한수).toBe(1);
    unmount();
  });
});

describe("지수 연결 표시", () => {
  it("연결 상태를 알리고, 대시보드를 떠나면 '끊김' 으로 되돌린다", () => {
    useWSStore.getState().setIndicesStatus("disconnected");
    const { unmount } = renderHook(() => useIndicesStream(() => {}, 30));
    expect(useWSStore.getState().indicesStatus).toBe("connecting");
    act(() => 마지막().onopen!());
    expect(useWSStore.getState().indicesStatus).toBe("connected");
    unmount();
    /* 예전엔 다른 화면으로 가도 사이드바가 '실시간 연결됨' 을 계속 띄웠다(소켓은 0개) */
    expect(useWSStore.getState().indicesStatus).toBe("disconnected");
  });

  it("옛 브라우저도 받는 주소로 붙는다", () => {
    renderHook(() => useIndicesStream(() => {}));
    expect(마지막().url).toMatch(/^wss?:\/\/[^/ ]+\/ws\/indices\?/);
  });

  it("지수 메시지만 넘긴다", () => {
    const 받은것: any[] = [];
    renderHook(() => useIndicesStream((d) => 받은것.push(d), 30));
    act(() => {
      마지막().onmessage!({ data: JSON.stringify({ type: "prices", data: [1] }) });
      마지막().onmessage!({ data: JSON.stringify({ type: "indices", data: { kr: [], us: [] } }) });
      마지막().onmessage!({ data: "깨진 글" });
    });
    expect(받은것).toEqual([{ kr: [], us: [] }]);
  });
});
