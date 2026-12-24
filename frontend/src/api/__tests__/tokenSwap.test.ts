/**
 * 401 을 받았을 때 — 로그인이 정말 끊긴 것과, 방금 토큰을 바꿔서 옛 토큰이 막힌 것을 가른다.
 *
 * 비밀번호를 바꾸면 서버가 옛 토큰을 막는다. 그때 이미 나가 있던 요청이 받은 401 을 '로그인이 끊겼다' 로 읽으면
 * 방금 비밀번호를 바꾼 사람이 로그인 화면으로 쫓겨난다.
 */
import { describe, it, expect, afterEach, beforeEach, vi } from "vitest";
import api, { AUTH_STORAGE_KEY, 토큰교체 } from "../client";

const 적기 = (token: string) => localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify({ state: { token } }));
const 남은토큰 = () => JSON.parse(localStorage.getItem(AUTH_STORAGE_KEY) ?? "null")?.state?.token ?? null;

/** 부르면 401 로 답하는 요청 하나 — `답하기` 를 부를 때까지 기다린다 */
function 늦은요청() {
  let 답하기!: () => void;
  const 때 = new Promise<void>((r) => { 답하기 = r; });
  vi.stubGlobal("fetch", vi.fn(async () => { await 때; return new Response("{}", { status: 401 }); }));
  const 답 = api.get("/community/notifications/unread-count").catch((e) => e.response.status);
  return { 답하기, 답 };
}

beforeEach(() => {
  localStorage.clear();
  window.history.pushState({}, "", "/login");   // 여기서는 화면을 옮기지 않는다 — 저장된 로그인이 지워지는지만 본다
  vi.spyOn(console, "error").mockImplementation(() => {});
});
afterEach(() => { vi.unstubAllGlobals(); });

describe("401", () => {
  it("지금 토큰이 막혔으면 로그인을 지운다", async () => {
    적기("지금");
    const r = 늦은요청();
    r.답하기();
    expect(await r.답).toBe(401);
    expect(남은토큰()).toBeNull();
  });

  it("토큰을 바꾸는 동안 받은 401 은 넘긴다", async () => {
    적기("옛것");
    const r = 늦은요청();
    await 토큰교체(async () => { r.답하기(); await r.답; });
    expect(남은토큰()).toBe("옛것");
  });

  it("바꾼 뒤에 늦게 온 옛 토큰의 401 도 넘긴다", async () => {
    적기("옛것");
    const r = 늦은요청();
    await 토큰교체(async () => 적기("새것"));
    r.답하기();
    expect(await r.답).toBe(401);
    expect(남은토큰()).toBe("새것");
  });

  it("바꾸다 실패해도 그다음부터는 다시 지운다", async () => {
    적기("지금");
    await 토큰교체(() => Promise.reject(new Error("안 됨"))).catch(() => {});
    const r = 늦은요청();
    r.답하기();
    await r.답;
    expect(남은토큰()).toBeNull();
  });
});
