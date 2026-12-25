/**
 * 최근 활동 — 내 프로필과 다른 사람 프로필이 같이 쓴다.
 *
 * 활동 글을 화면을 열자마자 전부 미리 받지 않는다. 글 하나를 받을 때마다 서버가 조회수를 올리고 DB 를 오간다 —
 * 예전에는 프로필을 열 때마다 최대 15개를 한꺼번에 받아, 열어 보지도 않은 글의 조회수가 올라갔다.
 */
import { beforeEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

const 이동 = vi.fn();
vi.mock("react-router-dom", async () => ({ ...(await vi.importActual<object>("react-router-dom")), useNavigate: () => 이동 }));
const getPost = vi.fn();
vi.mock("@/api/stocks", () => ({ communityApi: { getPost: (...a: unknown[]) => getPost(...a) } }));

import 최근활동, { type 활동 } from "../RecentActivity";
import { 화면원문 } from "@/test/screenSource";

const 지금 = new Date().toISOString();
const 것들: 활동[] = [
  { type: "post", id: 11, symbol: "005930.KS", market: "KR", name: "삼성전자", title: "반도체 이야기", body: "본문", created_at: 지금 },
  { type: "comment", id: 5, post_id: 22, symbol: "AAPL", market: "US", name: "애플", content: "저도 그렇게 봐요", created_at: 지금 },
];

let qc: QueryClient;
const 그리기 = (값: 활동[] | undefined) => render(
  <QueryClientProvider client={qc}><MemoryRouter><최근활동 것들={값} /></MemoryRouter></QueryClientProvider>,
);
beforeEach(() => {
  vi.clearAllMocks();
  getPost.mockResolvedValue({ id: 11 });
  qc = new QueryClient();
});

it("종목은 코드가 아니라 이름으로 적는다", () => {
  그리기(것들);
  expect(screen.getByText(/삼성전자 · /)).toBeInTheDocument();
  expect(screen.getByText(/애플 · /)).toBeInTheDocument();
  expect(screen.queryByText(/005930|AAPL/)).toBeNull();
});

it("화면을 여는 것만으로는 아무것도 받지 않는다. 누를 낌새가 보일 때 그 글만, 한 번만", () => {
  그리기(것들);
  expect(getPost).not.toHaveBeenCalled();
  const 줄 = screen.getByRole("button", { name: "반도체 이야기" });
  fireEvent.pointerEnter(줄);
  fireEvent.pointerDown(줄);
  expect(getPost).toHaveBeenCalledTimes(1);
  expect(getPost).toHaveBeenCalledWith(11);
});

it("글은 그 글로, 댓글은 댓글이 달린 글로 간다", async () => {
  그리기(것들);
  await userEvent.click(screen.getByRole("button", { name: "반도체 이야기" }));
  expect(이동).toHaveBeenLastCalledWith("/post/11");
  await userEvent.click(screen.getByRole("button", { name: "저도 그렇게 봐요" }));
  expect(이동).toHaveBeenLastCalledWith("/post/22");
});

it("없으면 없다고", () => {
  그리기([]);
  expect(screen.getByText("활동 내역이 없습니다")).toBeInTheDocument();
});

it.each(["pages/MyPage.tsx", "pages/UserProfile.tsx"])("%s 가 이것을 쓴다", (길) => {
  expect(화면원문(길)).toContain("<최근활동 ");
});
