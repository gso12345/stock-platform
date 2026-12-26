/** 차단 · 차단 풀기 — 프로필과 대화방이 같은 일을 한다. 막으면 그 사람 글이 곧바로 빠지고, 받아 둔 글·댓글·팔로우·알림을 모두 다시 받는다. */
import { beforeEach, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { act, renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/api/stocks", () => ({ communityApi: {} }));
vi.mock("@/api/dm", async (원본) => ({
  ...(await 원본<typeof import("@/api/dm")>()), dmApi: { block: vi.fn(), unblock: vi.fn() },
}));
import { dmApi } from "@/api/dm";
import { use차단 } from "../useBlock";

const api = vi.mocked(dmApi);
const 달라지는것 = [["feed", "latest"], ["community", "KR", "005930"], ["my-posts", "likes"], ["post", "1"], ["post-comments", 1],
  ["notiList"], ["notiPage", 1], ["notiUnread"], ["userPublicProfile", 7], ["userFollowers", 1], ["userFollowing", 1]];

let qc: QueryClient;
const 묻기 = vi.fn();
const 보이기 = vi.fn();
const 켜기 = () => renderHook(() => use차단(묻기, 보이기), {
  wrapper: ({ children }: { children: ReactNode }) => <QueryClientProvider client={qc}>{children}</QueryClientProvider>,
}).result;
const 낡은것 = () => 달라지는것.filter((k) => qc.getQueryState(k)?.isInvalidated);

beforeEach(() => {
  vi.clearAllMocks();
  qc = new QueryClient();
  달라지는것.forEach((k) => qc.setQueryData(k, {}));
});

it("먼저 묻고, 무엇이 달라지는지 말한다. 그러고 나서 막는다", async () => {
  api.block.mockResolvedValue({} as never);
  qc.setQueryData(["feed", "latest"], { items: [{ id: 1, user_id: 7 }, { id: 2, user_id: 8 }] });
  const 차단 = 켜기();
  차단.current.차단하기(7, "개미왕");
  expect(api.block).not.toHaveBeenCalled();
  const 물음 = 묻기.mock.calls[0][0];
  expect(물음.title).toBe("개미왕님을 차단할까요?");
  expect(물음.message).toContain("글과 댓글이 보이지 않고");
  await act(async () => { await 물음.onConfirm(); });
  expect(api.block).toHaveBeenCalledWith(7);
  expect(qc.getQueryData(["feed", "latest"])).toEqual({ items: [{ id: 2, user_id: 8 }] });     // 새로 받기 전에도 그 사람 글이 안 보인다
  expect(qc.getQueryData(["post-comments", 1])).toBeUndefined();
  expect(낡은것()).toEqual(달라지는것.filter(([첫칸]) => 첫칸 !== "post-comments"));
  expect(보이기).toHaveBeenCalledWith("차단했어요", "success");
});

it("풀어도 모두 다시 받는다", async () => {
  api.unblock.mockResolvedValue({} as never);
  const 차단 = 켜기();
  await act(async () => { await 차단.current.차단풀기(7); });
  expect(api.unblock).toHaveBeenCalledWith(7);
  expect(낡은것()).toEqual(달라지는것);
});

it("못 막으면 받아 둔 글도 그대로", async () => {
  api.block.mockRejectedValue({ response: { status: 500 } });
  const 글들 = { items: [{ id: 1, user_id: 7 }] };
  qc.setQueryData(["feed", "latest"], 글들);
  켜기().current.차단하기(7, "개미왕");
  await act(async () => { await 묻기.mock.calls[0][0].onConfirm(); });
  expect(보이기).toHaveBeenCalledWith("차단하지 못했어요", "error");
  expect(qc.getQueryData(["feed", "latest"])).toEqual(글들);
});

it("못 하면 그렇다고 말하고, 받아 둔 것은 건드리지 않는다", async () => {
  api.unblock.mockRejectedValue({ response: { status: 500 } });
  const 차단 = 켜기();
  await act(async () => { await 차단.current.차단풀기(7); });
  expect(보이기).toHaveBeenCalledWith("차단을 풀지 못했어요", "error");
  expect(낡은것()).toEqual([]);
});
