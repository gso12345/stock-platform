/**
 * 피드에 공유된 포트폴리오를 관심종목·내 포트폴리오에 담기 — 사용자: "피드 공유 포트폴리오 관심종목이나 내 포트폴리오에 추가".
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";

vi.mock("@/api/stocks", () => ({
  watchlistApi: { addItemsBulk: vi.fn() },
  watchlistFolderApi: { getFolders: vi.fn() },
  portfolioApi: { addItemsBulk: vi.fn(), getPortfolios: vi.fn() },
}));

import 포트폴리오담기, { 관심담을수있나, 보유담을수있나, 새포트폴리오이름 } from "../SaveSharedPortfolio";
import { watchlistApi, watchlistFolderApi, portfolioApi, type 글보유종목 } from "@/api/stocks";
import { useAuthStore } from "@/store/authStore";

const 공유: 글보유종목[] = [
  { symbol: "005930", market: "KR", name: "삼성전자", shares: 10, avg_price: 70000, currency: "KRW" },
  { symbol: "AAPL", market: "US", name: "Apple", shares: 2.5, avg_price: 180.5, currency: "USD", input_exchange_rate: 1380 },
  { symbol: "NVDA", market: "US", name: "NVIDIA", shares: 3, avg_price: 120, currency: "USD" },
  { symbol: "현금", market: "KR", name: "현금", shares: 0, avg_price: 1, asset_class: "현금" },
];

function 주소보기() {
  const l = useLocation();
  return <p data-testid="주소">{l.pathname}</p>;
}

function 그리기(items = 공유, 작성자 = "홍길동") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const 새로 = vi.spyOn(qc, "invalidateQueries");
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/post/1"]}>
        <Routes>
          <Route path="/post/1" element={<포트폴리오담기 items={items} 작성자={작성자} />} />
          <Route path="*" element={<주소보기 />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { 새로 };
}

const 창 = () => screen.getByRole("dialog");

beforeEach(() => {
  vi.clearAllMocks();
  useAuthStore.setState({ isLoggedIn: true, token: "t", userId: 1, username: "me" } as any);
  vi.mocked(watchlistFolderApi.getFolders).mockResolvedValue([
    { id: 7, name: "기본 관심목록" }, { id: 9, name: "피드에서" },
  ] as any);
  vi.mocked(watchlistApi.addItemsBulk).mockResolvedValue({ folder_id: 7, added: [{}, {}] as any, skipped: ["NVDA"] });
  vi.mocked(portfolioApi.getPortfolios).mockResolvedValue([{ id: 3, name: "내 자산", count: 4 }, { id: 4, name: "연금", count: 1 }]);
  vi.mocked(portfolioApi.addItemsBulk).mockResolvedValue({
    portfolio: { id: 11, name: "홍길동님 포트폴리오", count: 3 }, added: [{ symbol: "005930" }, { symbol: "AAPL" }, { symbol: "NVDA" }], skipped: [],
  });
});

describe("담을 수 있는 줄", () => {
  it("관심종목 — 서버가 받는 꼴(영문·숫자·점·빼기)과 시장만", () => {
    expect(관심담을수있나({ symbol: "BRK.B", market: "US" })).toBe(true);
    expect(관심담을수있나({ symbol: "005930", market: "KR" })).toBe(true);
    expect(관심담을수있나({ symbol: "현금", market: "KR" })).toBe(false);
    expect(관심담을수있나({ symbol: "7203", market: "JP" })).toBe(false);
    expect(관심담을수있나({ symbol: "A".repeat(21), market: "US" })).toBe(false);
  });

  it("포트폴리오 — 수량이 0 보다 크고 평단이 0 이상", () => {
    expect(보유담을수있나({ symbol: "AAPL", market: "US", shares: 0.5, avg_price: 0 })).toBe(true);
    expect(보유담을수있나({ symbol: "AAPL", market: "US", shares: 0, avg_price: 1 })).toBe(false);
    expect(보유담을수있나({ symbol: "AAPL", market: "US", avg_price: 1 })).toBe(false);
    expect(보유담을수있나({ symbol: "AAPL", market: "US", shares: 1, avg_price: -1 })).toBe(false);
    expect(보유담을수있나({ symbol: "AAPL", market: "US", shares: Number.NaN, avg_price: 1 })).toBe(false);
  });

  it("새 포트폴리오 이름 — 작성자 이름으로, 없으면 '공유받은 포트폴리오', 100자 안", () => {
    expect(새포트폴리오이름("홍길동")).toBe("홍길동님 포트폴리오");
    expect(새포트폴리오이름("  ")).toBe("공유받은 포트폴리오");
    expect(새포트폴리오이름("가".repeat(120)).length).toBe(100);
  });
});

describe("관심종목에 담기", () => {
  it("로그인 안 했으면 로그인 화면으로", async () => {
    useAuthStore.setState({ isLoggedIn: false, token: null } as any);
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    expect(screen.getByTestId("주소")).toHaveTextContent("/login");
  });

  it("고른 종목을 고른 폴더에 한 번에 — 담을 수 없는 줄은 빼고, 건너뛴 수를 알려 준다", async () => {
    const { 새로 } = 그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    expect(창()).toHaveTextContent("홍길동님이 공유한 3개 종목");
    expect(창()).toHaveTextContent("담을 수 없는 1개(현금 따위)는 뺐어요");
    const 칸 = within(창()).getAllByRole("checkbox");
    expect(칸).toHaveLength(3);
    expect(칸.every((c) => (c as HTMLInputElement).checked)).toBe(true);
    await userEvent.click(within(창()).getByRole("checkbox", { name: "NVIDIA 담기" }));
    await within(창()).findByRole("option", { name: "피드에서" });
    await userEvent.selectOptions(within(창()).getByRole("combobox"), "9");
    await userEvent.click(within(창()).getByRole("button", { name: "2개 담기" }));
    expect(watchlistApi.addItemsBulk).toHaveBeenCalledWith({
      folder_id: 9,
      items: [{ symbol: "005930", market: "KR", name: "삼성전자" }, { symbol: "AAPL", market: "US", name: "Apple" }],
    });
    expect(await within(창()).findByRole("status")).toHaveTextContent("2개 담았어요");
    expect(창()).toHaveTextContent("1개는 이미 있어서 건너뛰었어요");
    expect(새로).toHaveBeenCalledWith({ queryKey: ["watchlist-items"] });
    await userEvent.click(within(창()).getByRole("button", { name: "관심종목 보기" }));
    expect(screen.getByTestId("주소")).toHaveTextContent("/watchlist");
  });

  it("폴더를 안 고르면 '기본 관심목록' 폴더로", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    await within(창()).findByRole("option", { name: "피드에서" });
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(vi.mocked(watchlistApi.addItemsBulk).mock.calls[0][0].folder_id).toBe(7);
  });

  it("하나도 안 고르면 못 누른다 — 모두 풀기·고르기", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    await userEvent.click(within(창()).getByRole("button", { name: "모두 풀기" }));
    expect(within(창()).getByRole("button", { name: "0개 담기" })).toBeDisabled();
    await userEvent.click(within(창()).getByRole("button", { name: "모두 고르기" }));
    expect(within(창()).getByRole("button", { name: "3개 담기" })).toBeEnabled();
  });

  it("못 담으면 창 안에서 까닭을, 로그인이 풀렸으면 로그인 화면으로", async () => {
    vi.mocked(watchlistApi.addItemsBulk).mockRejectedValueOnce({ response: { status: 500, data: { detail: "저장 중 오류가 발생했습니다" } } });
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(await within(창()).findByRole("alert")).toHaveTextContent("저장 중 오류가 발생했습니다");
    vi.mocked(watchlistApi.addItemsBulk).mockRejectedValueOnce({ response: { status: 401 } });
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(await screen.findByTestId("주소")).toHaveTextContent("/login");
  });
});

describe("내 포트폴리오에 담기", () => {
  it("기본은 새 포트폴리오('작성자님 포트폴리오')에 공유한 그대로(수량·평단)", async () => {
    const { 새로 } = 그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    expect(창()).toHaveTextContent("10주 · 평단 70,000원");
    expect(창()).toHaveTextContent("2.5주 · 평단 $180.50");
    expect(within(창()).getByRole("textbox", { name: "새 포트폴리오 이름" })).toHaveValue("홍길동님 포트폴리오");
    expect(창()).toHaveTextContent("공유한 사람의 수량·평단 그대로 담아요");
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(portfolioApi.addItemsBulk).toHaveBeenCalledWith({
      new_portfolio_name: "홍길동님 포트폴리오",
      items: [
        { symbol: "005930", market: "KR", name: "삼성전자", shares: 10, avg_price: 70000, currency: "KRW", input_exchange_rate: null, asset_class: null },
        { symbol: "AAPL", market: "US", name: "Apple", shares: 2.5, avg_price: 180.5, currency: "USD", input_exchange_rate: 1380, asset_class: null },
        { symbol: "NVDA", market: "US", name: "NVIDIA", shares: 3, avg_price: 120, currency: "USD", input_exchange_rate: null, asset_class: null },
      ],
    });
    expect(await within(창()).findByRole("status")).toHaveTextContent("3개 담았어요 — 홍길동님 포트폴리오");
    expect(새로).toHaveBeenCalledWith({ queryKey: ["portfolios"] });
    expect(새로).toHaveBeenCalledWith({ queryKey: ["portfolio-items-all"] });
  });

  it("고른 내 포트폴리오에 — 처음엔 맨 앞 것", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    await within(창()).findByRole("option", { name: "연금" });
    await userEvent.click(within(창()).getByRole("radio", { name: /내 포트폴리오/ }));
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(vi.mocked(portfolioApi.addItemsBulk).mock.calls[0][0]).toMatchObject({ portfolio_id: 3 });
    expect(vi.mocked(portfolioApi.addItemsBulk).mock.calls[0][0]).not.toHaveProperty("new_portfolio_name");
    vi.mocked(portfolioApi.addItemsBulk).mockClear();
  });

  it("다른 포트폴리오를 고르면 그리로", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    await within(창()).findByRole("option", { name: "연금" });
    await userEvent.click(within(창()).getByRole("radio", { name: /내 포트폴리오/ }));
    await userEvent.selectOptions(within(창()).getByRole("combobox", { name: "담을 내 포트폴리오" }), "4");
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(vi.mocked(portfolioApi.addItemsBulk).mock.calls[0][0]).toMatchObject({ portfolio_id: 4 });
  });

  it("새 이름이 비면 못 누른다", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    await userEvent.clear(within(창()).getByRole("textbox", { name: "새 포트폴리오 이름" }));
    expect(within(창()).getByRole("button", { name: "3개 담기" })).toBeDisabled();
  });

  it("공유된 종목이 없으면 단추도 없다", () => {
    그리기([]);
    expect(screen.queryByRole("button", { name: /담기/ })).toBeNull();
  });
});
