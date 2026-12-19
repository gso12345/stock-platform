/**
 * 관심종목 시장 탭 — 국내 ETF 는 'ETF' 탭에 있어야 한다.
 *
 * 국내 ETF 는 시장이 'KR' 로 담긴다(값·차트를 국내에서 받으므로). 탭이 시장 값만 보고 갈랐더니
 * 배지는 'ETF' 인데 '국내' 탭에 섞여 나왔다(사용자: "관심종목에서 분류할 때 아직도 ETF 국내표시로
 * 처리되고 있어"). 배지와 같은 기준(시장글)으로 갈라야 한다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

vi.mock("react-router-dom", async () => {
  const 실제 = await vi.importActual<any>("react-router-dom");
  return { ...실제, useNavigate: () => vi.fn() };
});

vi.mock("@/store/authStore", () => ({
  useAuthStore: (sel?: any) => {
    const s = { isLoggedIn: true, userId: 7, username: "나" };
    return sel ? sel(s) : s;
  },
}));

const 담은것 = [
  { id: 1, symbol: "005930", market: "KR", name: "삼성전자", folder_id: 3, position: 0 },
  { id: 2, symbol: "069500", market: "KR", name: "KODEX 200", folder_id: 3, position: 1 },
  { id: 3, symbol: "QQQ", market: "ETF", name: "인베스코 QQQ", folder_id: 3, position: 2 },
  { id: 4, symbol: "AAPL", market: "US", name: "애플", folder_id: 3, position: 3 },
];

vi.mock("@/api/stocks", async (원본가져오기) => {
  const 원본 = await 원본가져오기<any>();
  return {
    ...원본,
    watchlistApi: {
      ...원본.watchlistApi,
      getItemsWithCachedPrices: vi.fn(() => Promise.resolve({ items: 담은것, prices: [] })),
      getWatchlist: vi.fn(() => Promise.resolve(담은것)),
      getPrices: vi.fn(() => Promise.resolve([])),
    },
    watchlistFolderApi: {
      ...원본.watchlistFolderApi,
      getFolders: vi.fn(() => Promise.resolve([{ id: 3, name: "모아둔 것" }])),
    },
    portfolioApi: {
      ...원본.portfolioApi,
      getPortfolios: vi.fn(() => Promise.resolve([])),
      getItems: vi.fn(() => Promise.resolve([])),
    },
    screeningApi: { ...원본.screeningApi, getTable: vi.fn(() => Promise.resolve({ rows: [] })) },
    dashboardApi: { ...원본.dashboardApi, getExchangeRate: vi.fn(() => Promise.resolve({ value: 1300 })) },
  };
});

vi.mock("@/hooks/useWebSocket", () => ({
  usePricesStream: () => ({ status: "idle", send: () => {} }),
}));

import Watchlist from "../Watchlist";

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter><Watchlist /></MemoryRouter>
    </QueryClientProvider>,
  );
}

async function 시장탭누르기(이름: string) {
  const 탭줄 = await screen.findByRole("tablist", { name: "시장" });
  await userEvent.click(within(탭줄).getByRole("tab", { name: 이름 }));
}

beforeEach(() => { localStorage.clear(); });

describe("관심종목 시장 탭", () => {
  it("국내 ETF 는 'ETF' 탭에 나온다 — 미국 ETF 와 함께", async () => {
    그리기();
    expect((await screen.findAllByText("KODEX 200")).length).toBeGreaterThan(0);
    await 시장탭누르기("ETF");
    expect(screen.getAllByText("KODEX 200").length).toBeGreaterThan(0);
    expect(screen.getAllByText("인베스코 QQQ").length).toBeGreaterThan(0);
    expect(screen.queryByText("삼성전자")).toBeNull();
    expect(screen.queryByText("애플")).toBeNull();
  });

  it("'국내' 탭에는 국내 ETF 가 섞이지 않는다", async () => {
    그리기();
    expect((await screen.findAllByText("삼성전자")).length).toBeGreaterThan(0);
    await 시장탭누르기("국내");
    expect(screen.getAllByText("삼성전자").length).toBeGreaterThan(0);
    expect(screen.queryByText("KODEX 200")).toBeNull();
    expect(screen.queryByText("인베스코 QQQ")).toBeNull();
  });

  it("'해외' 탭은 그대로다 — 미국 주식만", async () => {
    그리기();
    expect((await screen.findAllByText("애플")).length).toBeGreaterThan(0);
    await 시장탭누르기("해외");
    expect(screen.getAllByText("애플").length).toBeGreaterThan(0);
    expect(screen.queryByText("KODEX 200")).toBeNull();
    expect(screen.queryByText("삼성전자")).toBeNull();
  });
});
