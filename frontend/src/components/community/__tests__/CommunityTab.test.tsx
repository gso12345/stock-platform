/** 종목 상세의 '종목 토론' — 글 하나의 모양과 하는 일은 피드와 같다. 여기서 보는 것은 목록을 받는 법(종목·차례·쪽)이다. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

const 이동 = vi.hoisted(() => vi.fn());
vi.mock("react-router-dom", async () => ({ ...(await vi.importActual<object>("react-router-dom")), useNavigate: () => 이동 }));
vi.mock("@/store/authStore", () => ({
  useAuthStore: (sel?: (s: unknown) => unknown) => {
    const s = { isLoggedIn: true, userId: 1, username: "pcview" };
    return sel ? sel(s) : s;
  },
}));
const api = vi.hoisted(() => ({ getPosts: vi.fn(), createPost: vi.fn(), togglePostLike: vi.fn(), getMyProfile: vi.fn() }));
vi.mock("@/api/stocks", async (원본) => ({ ...(await 원본<object>()), communityApi: api }));

import CommunityTab from "../CommunityTab";
import type { 글자료 } from "../types";

const 글 = (id: number, 덧: Partial<글자료> = {}): 글자료 => ({
  id, symbol: "005930", market: "KR", name: "삼성전자", user_id: 2, username: "주식고수", avatar_color: 0, title: `글 ${id}`, body: "본문",
  images: [], poll: null, tags: [], portfolio: null, like_count: 1, comment_count: 0, view_count: 0, liked: false,
  created_at: new Date().toISOString(), is_mine: false, ...덧,
});
const 틀 = (qc: QueryClient, symbol: string, 길 = "/stock/KR/005930") => (
  <QueryClientProvider client={qc}>
    <MemoryRouter initialEntries={[길]}><CommunityTab market="KR" symbol={symbol} /></MemoryRouter>
  </QueryClientProvider>
);
const 새창고 = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

beforeEach(() => {
  vi.clearAllMocks();
  api.getPosts.mockImplementation((_m: string, s: string, page: number, sort: string) =>
    Promise.resolve({ items: s === "005930" ? [글(page * 10, { title: `${sort} ${page}쪽` })] : [], total: s === "005930" ? 45 : 0, page }));
  api.getMyProfile.mockResolvedValue({ user_id: 1, username: "pcview", nickname: "피씨뷰", avatar_color: 1, avatar_url: null });
});

describe("종목 토론", () => {
  it("피드와 같은 글 모양 — 사진과 저장 단추까지. 종목 칩은 뺀다(그 종목의 화면이다)", async () => {
    api.getPosts.mockResolvedValue({ items: [글(1, { images: ["/community/posts/1/images/a"] })], total: 1, page: 1 });
    render(틀(새창고(), "005930"));
    await screen.findByText("글 1");
    expect(screen.getByRole("button", { name: /사진 .*크게|크게.*사진/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^저장/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "삼성전자" })).toBeNull();
  });

  // PC 에서 종목 상세의 너비(1,200px)만큼 늘어나 피드(628px)와 딴 모양이었다
  it("너비는 피드와 같다", async () => {
    api.getPosts.mockResolvedValue({ items: [글(1)], total: 1, page: 1 });
    const { container } = render(틀(새창고(), "005930"));
    const 글자 = await screen.findByText("글 1");
    const 판 = container.querySelector(".max-w-2xl.mx-auto");
    expect(판).toContainElement(글자);
    expect(판).toContainElement(screen.getByRole("button", { name: /의견 남기기/ }));
  });

  it("차례와 쪽을 바꾸면 그것으로 다시 받는다 — 차례를 바꾸면 첫 쪽부터", async () => {
    render(틀(새창고(), "005930"));
    await screen.findByText("latest 1쪽");
    await userEvent.click(screen.getByRole("button", { name: "2" }));
    await screen.findByText("latest 2쪽");
    await userEvent.click(screen.getByRole("button", { name: /정렬 바꾸기 — 지금 최신순/ }));
    await screen.findByText("likes 1쪽");
    expect(api.getPosts).toHaveBeenLastCalledWith("KR", "005930", 1, "likes");
  });

  it("다른 종목으로 옮기면 앞 종목의 글을 남겨 두지 않는다", async () => {
    const qc = 새창고();
    const { rerender } = render(틀(qc, "005930"));
    await screen.findByText("latest 1쪽");
    api.getPosts.mockReturnValue(new Promise(() => {}));
    rerender(틀(qc, "000660"));
    await waitFor(() => expect(screen.queryByText("latest 1쪽")).toBeNull());
    expect(screen.queryByText("아직 의견이 없어요")).toBeNull();      // 받는 중이지, 없는 것이 아니다
  });

  it("주소에 글 번호가 있으면 그 글로 보낸다(옛 알림의 길)", async () => {
    render(틀(새창고(), "005930", "/stock/KR/005930?tab=community&post=77"));
    await waitFor(() => expect(이동).toHaveBeenCalledWith("/post/77"));
  });

  it("못 받으면 다시 시도 — 글이 없는 것처럼 보이지 않게", async () => {
    api.getPosts.mockRejectedValueOnce({ response: { status: 500 } });
    render(틀(새창고(), "005930"));
    expect(await screen.findByText("의견을 불러올 수 없습니다")).toBeInTheDocument();
    expect(screen.queryByText("아직 의견이 없어요")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(await screen.findByText("latest 1쪽")).toBeInTheDocument();
  });
});
