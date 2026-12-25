/** 글 고치기 창 — 제목·본문뿐 아니라 사진·투표·종목 태그까지, 어느 화면에서든 그 자리에서. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const updatePost = vi.hoisted(() => vi.fn());
vi.mock("@/api/stocks", async (원본) => ({ ...(await 원본<object>()), communityApi: { updatePost } }));
vi.mock("@/utils/image", () => ({ compressImage: (f: File) => Promise.resolve(`data:${f.name}`) }));

import 글고치기창 from "../PostEditor";
import type { 글자료 } from "../../types";

const 글: 글자료 = {
  id: 6, symbol: "005930", market: "KR", name: "삼성전자", user_id: 1, username: "나", avatar_color: 0, title: "제목", body: "본문",
  images: ["/community/posts/6/images/aaa", "/community/posts/6/images/bbb"], poll: null,
  tags: [{ symbol: "005930", market: "KR", name: "삼성전자" }], portfolio: null, like_count: 0, comment_count: 0, view_count: 0,
  liked: false, created_at: "2026-12-26T00:00:00Z", is_mine: true,
};
const 닫기 = vi.fn();
const 고쳤다 = vi.fn();
const 그리기 = (덧: Partial<글자료> = {}) => render(
  <QueryClientProvider client={new QueryClient()}><글고치기창 글={{ ...글, ...덧 }} 닫기={닫기} 고쳤다={고쳤다} /></QueryClientProvider>,
);
const 저장 = () => userEvent.click(screen.getByRole("button", { name: "저장" }));

beforeEach(() => { vi.clearAllMocks(); updatePost.mockResolvedValue({ ...글, title: "새 제목" }); });

describe("글 고치기", () => {
  it("지금 글로 채워 열고, 고친 것을 서버에 보낸 뒤 돌아온 글을 넘긴다", async () => {
    그리기();
    const 제목 = screen.getByRole("textbox", { name: "제목 고치기" });
    expect(제목).toHaveValue("제목");
    await userEvent.clear(제목);
    await userEvent.type(제목, "새 제목 ");
    await 저장();
    await waitFor(() => expect(고쳤다).toHaveBeenCalledWith({ ...글, title: "새 제목" }));
    expect(updatePost).toHaveBeenCalledWith("KR", "005930", 6, "새 제목", "본문",
      [{ symbol: "005930", market: "KR", name: "삼성전자" }], undefined, 글.images);
  });

  it("붙어 있던 사진은 하나씩 빼고 새 사진을 더한다 — 남긴 것은 주소 그대로 보낸다", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: "사진 1 빼기" }));
    await userEvent.upload(screen.getByLabelText("붙일 사진"), new File(["x"], "새것", { type: "image/jpeg" }));
    await screen.findByRole("button", { name: "사진 2 빼기" });
    await 저장();
    await waitFor(() => expect(updatePost).toHaveBeenCalled());
    expect(updatePost.mock.calls[0][7]).toEqual(["/community/posts/6/images/bbb", "data:새것"]);
  });

  it("이미 붙은 투표는 못 바꾼다고 말하고, 투표 단추를 내지 않는다", () => {
    그리기({ poll: { question: "살까요?", options: ["네", "아니요"], counts: [1, 0], total: 1, my_vote: null } });
    expect(screen.getByText(/투표는 고칠 수 없어요 — 살까요\?/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "투표 만들기" })).toBeNull();
  });

  it("본문이 비면 저장할 수 없다", async () => {
    그리기();
    await userEvent.clear(screen.getByRole("textbox", { name: "내용 고치기" }));
    expect(screen.getByRole("button", { name: "저장" })).toBeDisabled();
  });

  it("못 하면 까닭을 말하고 쓰던 글을 남긴다", async () => {
    updatePost.mockRejectedValue({ response: { status: 500 } });
    그리기();
    await userEvent.type(screen.getByRole("textbox", { name: "내용 고치기" }), " 더");
    await 저장();
    expect(await screen.findByRole("alert")).toHaveTextContent("고친 글을 저장하지 못했어요");
    expect(screen.getByRole("textbox", { name: "내용 고치기" })).toHaveValue("본문 더");
    expect(고쳤다).not.toHaveBeenCalled();
  });
});
