/** 내 글 모아 보기 — 내가 쓴 글 · 좋아요한 글 · 저장한 글. 글 하나의 모양과 하는 일은 피드와 같다. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";

const 로그인 = vi.hoisted(() => ({ 됨: true }));
vi.mock("@/store/authStore", () => ({
  useAuthStore: (sel?: (s: unknown) => unknown) => {
    const s = { isLoggedIn: 로그인.됨, userId: 로그인.됨 ? 1 : null, username: "pcview" };
    return sel ? sel(s) : s;
  },
}));
const api = vi.hoisted(() => ({ getMyPosts: vi.fn(), savePost: vi.fn(), togglePostLike: vi.fn(), getPost: vi.fn(), getMyProfile: vi.fn() }));
vi.mock("@/api/stocks", async (원본) => ({ ...(await 원본<object>()), communityApi: api }));

import MyPosts from "../MyPosts";
import type { 글자료 } from "@/components/community/types";

const 글 = (id: number, 덧: Partial<글자료> = {}): 글자료 => ({
  id, symbol: "005930", market: "KR", name: "삼성전자", user_id: 2, username: "주식고수", avatar_color: 0, title: `글 ${id}`, body: "본문",
  images: [], poll: null, tags: [], portfolio: null, like_count: 1, comment_count: 0, view_count: 0, liked: true, saved: true,
  created_at: new Date().toISOString(), is_mine: false, ...덧,
});
const 쪽 = (items: 글자료[], total = items.length, page = 1) => ({ items, total, page });

const 지금길 = { 값: "" };
function 길표시() { const l = useLocation(); 지금길.값 = l.pathname + l.search; return null; }
const 그리기 = (길 = "/feed/mine") => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={["/feed", 길]} initialIndex={1}>
      <길표시 />
      <main><Routes><Route path="/feed/mine" element={<MyPosts />} /><Route path="*" element={<p>다른 화면</p>} /></Routes></main>
    </MemoryRouter>
  </QueryClientProvider>,
);

beforeEach(() => {
  vi.clearAllMocks();
  로그인.됨 = true;
  api.getMyPosts.mockImplementation((종류: string) => Promise.resolve(쪽(종류 === "posts" ? [글(1, { is_mine: true })] : 종류 === "likes" ? [글(2), 글(3)] : [])));
  api.getMyProfile.mockResolvedValue({ user_id: 1, username: "pcview", nickname: "피씨뷰", avatar_color: 1, avatar_url: null });
});

describe("내 글 모아 보기", () => {
  it("탭 셋 — 고른 탭만 받고, 주소에 남긴다", async () => {
    그리기();
    expect(await screen.findByText("글 1")).toBeInTheDocument();
    expect(api.getMyPosts.mock.calls).toEqual([["posts", 1]]);
    const 탭 = within(screen.getByRole("tablist", { name: "내 글 종류" }));
    expect(탭.getAllByRole("tab").map((t) => t.textContent)).toEqual(["쓴 글", "좋아요", "저장"]);

    await userEvent.click(탭.getByRole("tab", { name: "좋아요" }));
    expect(await screen.findByText("글 3")).toBeInTheDocument();
    expect(screen.queryByText("글 1")).toBeNull();
    expect(지금길.값).toBe("/feed/mine?tab=likes");
  });

  it("주소에 적힌 탭으로 열리고, 모르는 탭이면 쓴 글", async () => {
    const { unmount } = 그리기("/feed/mine?tab=likes");
    expect(await screen.findByText("글 2")).toBeInTheDocument();
    unmount();
    그리기("/feed/mine?tab=이상한것");
    expect(await screen.findByText("글 1")).toBeInTheDocument();
  });

  it("비어 있으면 어떻게 모이는지 말하고 갈 곳을 준다", async () => {
    그리기("/feed/mine?tab=saved");
    expect(await screen.findByText("저장한 글이 없어요")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "피드 보기" }));
    expect(지금길.값).toBe("/feed");
  });

  it("저장을 빼도 보던 줄이 바로 사라지지 않는다 — 잘못 눌렀으면 그 자리에서 다시 누른다", async () => {
    api.getMyPosts.mockResolvedValue(쪽([글(4)]));
    api.savePost.mockResolvedValue({ saved: false });
    그리기("/feed/mine?tab=saved");
    await screen.findByText("글 4");
    await userEvent.click(screen.getByRole("button", { name: /저장/, pressed: true }));
    await waitFor(() => expect(api.savePost).toHaveBeenCalledWith(4, false));
    expect(screen.getByText("글 4")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /저장/, pressed: false })).toBeInTheDocument();
  });

  it("다음 쪽을 이어 받고, 끝에 닿으면 전체 수를 말한다", async () => {
    api.getMyPosts.mockImplementation((_: string, page: number) => Promise.resolve(쪽(page === 1 ? [글(1), 글(2)] : [글(3)], 3, page)));
    그리기();
    await screen.findByText("글 1");
    await userEvent.click(screen.getByRole("button", { name: "더 보기" }));
    expect(await screen.findByText("글 3")).toBeInTheDocument();
    expect(screen.getByText("글 3개를 모두 봤어요")).toBeInTheDocument();
  });

  it("못 받으면 까닭과 다시 시도", async () => {
    api.getMyPosts.mockRejectedValueOnce({ response: { status: 500 } });
    그리기();
    await userEvent.click(await screen.findByRole("button", { name: /다시/ }));
    expect(await screen.findByText("글 1")).toBeInTheDocument();
  });

  it("로그인 전에는 받지 않고 로그인을 권한다", () => {
    로그인.됨 = false;
    그리기();
    expect(screen.getByText("내 글을 모아 보려면 로그인이 필요합니다")).toBeInTheDocument();
    expect(api.getMyPosts).not.toHaveBeenCalled();
  });
});
