/** 화면 오류 보내기 — 서버 주소로 간다. 화면을 주는 쪽(같은 주소)으로 보내면 아무도 받지 않는다. */
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({ API_BASE: "https://api.example.com/api/v1" }));
import { 오류보내기 } from "../reportError";

afterEach(() => { vi.unstubAllGlobals(); });

describe("화면 오류 보내기", () => {
  it("서버의 오류 주소로 보낸다", async () => {
    const 보냄 = vi.fn((_주소: string, _글: Blob) => true);
    vi.stubGlobal("navigator", { ...navigator, sendBeacon: 보냄 });
    오류보내기("TypeError", "x is undefined", "/stocks/KR/005930");
    expect(보냄).toHaveBeenCalledTimes(1);
    expect(보냄.mock.calls[0][0]).toBe("https://api.example.com/api/v1/client-errors");
    expect(보냄.mock.calls[0][1].type).toBe("application/json");
  });

  it("브라우저가 못 맡으면(false) 보통 요청으로 — 같은 주소, 떠나도 끊기지 않게", () => {
    vi.stubGlobal("navigator", { ...navigator, sendBeacon: () => false });
    const 부름 = vi.fn((_주소: string, _설정: RequestInit) => Promise.resolve(new Response()));
    vi.stubGlobal("fetch", 부름);
    오류보내기("RangeError", "too big", "/");
    expect(부름.mock.calls[0][0]).toBe("https://api.example.com/api/v1/client-errors");
    expect(부름.mock.calls[0][1]).toMatchObject({ method: "POST", keepalive: true });
  });
});
