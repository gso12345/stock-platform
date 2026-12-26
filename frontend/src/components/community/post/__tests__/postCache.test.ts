/**
 * 받아 둔 글을 한곳에서 고친다 — 같은 글이 피드(차례·시장마다)·종목 토론·내 글 모아 보기·글 하나에 따로 담겨 있다.
 * 한 자리만 고치면 화면을 옮기는 순간 옛 하트와 옛 글이 다시 보인다.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryObserver } from "@tanstack/react-query";

const getPost = vi.fn();
vi.mock("@/api/stocks", () => ({ communityApi: { getPost: (...a: unknown[]) => getPost(...a) } }));

import {
  그사람글빼기, 글목록다시, 글모두고치기, 글모두다시, 글미리받기, 글열쇠, 내글열쇠, 목록의글, 받던것멈추기, 받아둔글, 종목글열쇠,
} from "../postCache";
import type { 글자료 } from "../../types";

const 글 = (id: number, 덧: Partial<글자료> = {}): 글자료 => ({
  id, symbol: "005930", market: "KR", name: "삼성전자", user_id: 2, username: "가", avatar_color: 0, title: `제목 ${id}`, body: "본문",
  images: [], poll: null, tags: [], portfolio: null, like_count: 0, comment_count: 0, view_count: 0, liked: false,
  created_at: "2026-12-26T00:00:00Z", is_mine: false, ...덧,
});
const 피드 = ["feed", "latest", "ALL", "all", ""];
const 종목 = [...종목글열쇠("KR", "005930"), 1, "latest"];
const 저장 = 내글열쇠("saved");
const 이어진 = (...쪽들: 글자료[][]) => ({
  pages: 쪽들.map((items, i) => ({ items, total: 쪽들.flat().length, page: i + 1 })), pageParams: 쪽들.map((_, i) => i + 1),
});

let qc: QueryClient;
beforeEach(() => {
  getPost.mockReset();
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  qc.setQueryData(피드, 이어진([글(1), 글(2)], [글(3)]), { updatedAt: 1000 });
  qc.setQueryData(종목, { items: [글(2)], total: 1, page: 1 }, { updatedAt: 2000 });
  qc.setQueryData(저장, 이어진([글(2)]), { updatedAt: 3000 });
  qc.setQueryData(글열쇠(2), 글(2), { updatedAt: 4000 });
});

const 하트들 = (id: number) => ({
  피드: 목록의글첫(피드, id)?.liked, 종목: (qc.getQueryData(종목) as { items: 글자료[] }).items.find((p) => p.id === id)?.liked,
  저장: 목록의글첫(저장, id)?.liked, 하나: (qc.getQueryData(글열쇠(id)) as 글자료 | undefined)?.liked,
});
const 목록의글첫 = (열쇠: unknown[], id: number) =>
  (qc.getQueryData(열쇠) as { pages: { items: 글자료[] }[] }).pages.flatMap((p) => p.items).find((p) => p.id === id);

describe("글모두고치기", () => {
  it("담긴 자리를 모두 고치고, 다른 글은 그대로 둔다", () => {
    const 앞의하나 = 목록의글첫(피드, 1);
    글모두고치기(qc, 2, (p) => ({ ...p, liked: true }));
    expect(하트들(2)).toEqual({ 피드: true, 종목: true, 저장: true, 하나: true });
    expect(목록의글첫(피드, 1)).toBe(앞의하나);
  });

  it("받은 때를 바꾸지 않는다 — 하트 하나로 오래된 목록이 새것이 되면 안 된다", () => {
    글모두고치기(qc, 2, (p) => ({ ...p, liked: true }));
    expect([피드, 종목, 저장, 글열쇠(2)].map((k) => qc.getQueryState(k)?.dataUpdatedAt)).toEqual([1000, 2000, 3000, 4000]);
  });

  it("null 을 주면 목록에서 빼고 전체 수도 하나 줄인다", () => {
    글모두고치기(qc, 2, () => null);
    const 뒤 = qc.getQueryData(피드) as ReturnType<typeof 이어진>;
    expect(뒤.pages.map((p) => p.items.map((x) => x.id))).toEqual([[1], [3]]);
    expect(뒤.pages.map((p) => p.total)).toEqual([2, 2]);        // 쪽마다 적힌 전체 수 — 다음 쪽이 있는지를 마지막 쪽 것으로 본다
    expect(qc.getQueryData(종목)).toMatchObject({ items: [], total: 0 });
  });

  it("돌려준 함수로 처음 그대로 되돌린다(받은 때까지)", () => {
    const 앞 = qc.getQueryData(피드);
    const 되돌리기 = 글모두고치기(qc, 2, () => null);
    되돌리기();
    expect(qc.getQueryData(피드)).toEqual(앞);
    expect(qc.getQueryState(피드)?.dataUpdatedAt).toBe(1000);
  });

  it("담긴 데가 없는 글이면 아무 일도 하지 않는다", () => {
    const 고치기 = vi.fn();
    글모두고치기(qc, 99, 고치기);
    expect(고치기).not.toHaveBeenCalled();
  });
});

describe("목록의글 · 받아둔글", () => {
  it("여러 목록에 있으면 가장 새로 받은 것을 준다", () => {
    qc.setQueryData(종목, { items: [글(2, { title: "새 제목" })], total: 1, page: 1 }, { updatedAt: 9000 });
    expect(목록의글(qc, 2)?.title).toBe("새 제목");
  });
  it("글 하나로 받아 둔 것이 있으면 그것이 먼저", () => {
    expect(받아둔글(qc, 2)).toBe(qc.getQueryData(글열쇠(2)));
    expect(받아둔글(qc, 3)?.id).toBe(3);        // 피드에만 있는 글
    expect(받아둔글(qc, 99)).toBeUndefined();
  });
});

describe("받던것멈추기", () => {
  it("이 글을 담은 자리만 멈추고, 끝나면 다시 받게 한다", async () => {
    const 답 = vi.fn(() => new Promise<{ items: 글자료[]; total: number }>(() => {}));
    const 보기 = new QueryObserver(qc, { queryKey: 종목, queryFn: 답, staleTime: 0 });
    const 끄기 = 보기.subscribe(() => {});
    void 보기.refetch();
    expect(qc.getQueryState(종목)?.fetchStatus).toBe("fetching");

    const 다시 = await 받던것멈추기(qc, 2);
    expect(qc.getQueryState(종목)?.fetchStatus).toBe("idle");
    expect(qc.getQueryData(종목)).toMatchObject({ total: 1 });      // 있던 값은 남는다

    const 앞 = 답.mock.calls.length;
    다시();
    expect(답.mock.calls.length).toBe(앞 + 1);
    끄기();
  });
});

describe("글미리받기", () => {
  it("받아 둔 글은 다시 받지 않는다 — 받을 때마다 서버를 오간다", () => {
    글미리받기(qc, 2);
    expect(getPost).not.toHaveBeenCalled();
    getPost.mockResolvedValue(글(7));
    글미리받기(qc, 7);
    글미리받기(qc, 7);                            // 받는 중에 또 스쳐도 한 번
    expect(getPost).toHaveBeenCalledTimes(1);
  });
});

describe("다시 받게 하기", () => {
  it("새 글을 올린 뒤 — 목록만. 막거나 푼 뒤 — 글과 댓글까지", () => {
    const 낡음 = (k: unknown[]) => qc.getQueryState(k)?.isInvalidated;
    qc.setQueryData(["post-comments", 2], []);
    글목록다시(qc);
    expect([피드, 종목, 저장].map(낡음)).toEqual([true, true, true]);
    expect([글열쇠(2), ["post-comments", 2]].map(낡음)).toEqual([false, false]);
    글모두다시(qc);
    expect([글열쇠(2), ["post-comments", 2]].map(낡음)).toEqual([true, true]);
  });
});

describe("차단한 사람의 글", () => {
  const 번호들 = (열쇠: unknown[]) => (qc.getQueryData(열쇠) as ReturnType<typeof 이어진>).pages.map((p) => p.items.map((x) => x.id));

  it("새로 받을 때까지 기다리지 않고 모든 목록에서 곧바로 빠진다 — 전체 수도 빠진 만큼", () => {
    qc.setQueryData(피드, 이어진([글(1, { user_id: 7 }), 글(2)], [글(3, { user_id: 7 }), 글(4)]), { updatedAt: 1000 });
    qc.setQueryData(종목, { items: [글(1, { user_id: 7 })], total: 1, page: 1 }, { updatedAt: 2000 });
    그사람글빼기(qc, 7);
    expect(번호들(피드)).toEqual([[2], [4]]);
    expect((qc.getQueryData(피드) as ReturnType<typeof 이어진>).pages.map((p) => p.total)).toEqual([2, 2]);
    expect(qc.getQueryData(종목)).toMatchObject({ items: [], total: 0 });
    expect([피드, 종목].map((k) => qc.getQueryState(k)?.dataUpdatedAt)).toEqual([1000, 2000]);
  });

  it("그 사람 글이 없는 목록은 건드리지 않고, 댓글은 비워 글을 열 때 새로 받는다", () => {
    const 앞 = qc.getQueryData(저장);
    qc.setQueryData(["post-comments", 2], { items: [] });
    그사람글빼기(qc, 7);
    expect(qc.getQueryData(저장)).toBe(앞);
    expect(qc.getQueryData(["post-comments", 2])).toBeUndefined();
  });
});
