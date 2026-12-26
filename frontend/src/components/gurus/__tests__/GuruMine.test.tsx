/**
 * 투자 대가 › 내 종목 — 내 자산·관심종목의 해외 종목을 어느 대가가 가졌고 이번 분기에 샀는지 팔았는지.
 *   1) 로그인하지 않으면 왜 로그인해야 하는지 말한다(서버에 묻지 않는다)
 *   2) 해외(미국 상장) 종목의 기호만, 겹치면 하나로 묻는다 — 국내 종목·국내 ETF·달러 현금은 빼고
 *   3) 가진 대가가 없는 종목은 한 줄로 · 이번 분기에 다 판 종목은 판 사람을
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import type { 대가목록, 모두의종목 } from "@/api/gurus";

const 가짜 = vi.hoisted(() => ({
  stocks: vi.fn(),
  보유: { data: undefined as unknown, isLoading: false, isError: false, error: null, refetch: vi.fn() },
  관심: { data: undefined as unknown, isLoading: false, isError: false, error: null, refetch: vi.fn() },
}));
vi.mock("@/api/gurus", async (원본) => ({ ...(await 원본<object>()), gurusApi: { stocks: 가짜.stocks } }));
const 꺼짐 = { data: undefined, isLoading: false, isError: false, error: null, refetch: () => {} };
vi.mock("@/hooks/usePortfolioItems", () => ({ use보유목록: (켜짐: boolean) => (켜짐 ? 가짜.보유 : 꺼짐) }));
vi.mock("@/hooks/useWatchlistItems", () => ({ use관심목록: (켜짐: boolean) => (켜짐 ? 가짜.관심 : 꺼짐) }));

import 내종목, { 해외종목들 } from "../GuruMine";

const 목록 = {
  basis_period: "2026-09-30", refreshing: false, failed: false,
  gurus: [{ id: "buffett", name: "워런 버핏", loaded: true, period: "2026-09-30", stale: false },
          { id: "ackman", name: "빌 애크먼", loaded: true, period: "2026-12-31", stale: false },
          { id: "burry", name: "마이클 버리", loaded: true, period: "2025-09-30", stale: true }],
  consensus: { held: [], bought: [], sold: [] },
} as unknown as 대가목록;

function 줄(symbol: string, display: string, 덧: Partial<모두의종목> = {}) {
  return { symbol, market: "US", display, count: 1, weight_sum: 1, holders: 1, net: 1, who: ["buffett"],
           moves: { new: [], add: ["buffett"], same: [], reduce: [], sold: [] }, asked: [symbol], ...덧 };
}

function 주소() {
  const { pathname, search } = useLocation();
  return <p data-testid="주소">{pathname + search}</p>;
}

function 그리기(곳 = "/gurus?tab=mine") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[곳]}>
        <Routes>
          <Route path="/gurus" element={<내종목 data={목록} />} />
          <Route path="*" element={null} />
        </Routes>
        <주소 />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  가짜.stocks.mockReset().mockResolvedValue({ rows: [], basis_period: "2026-09-30", loaded: true });
  가짜.보유 = { ...가짜.보유, data: [], isLoading: false, isError: false };
  가짜.관심 = { ...가짜.관심, data: [], isLoading: false, isError: false };
  useAuthStore.setState({ isLoggedIn: true });
});

describe("물을 종목 고르기", () => {
  it("해외 종목만, 같은 종목은 하나로 — 국내 ETF 는 시장이 ETF 여도 뺀다, 달러 현금도", () => {
    const 표 = 해외종목들([
      { symbol: "AAPL", market: "US", name: "애플" },
      { symbol: "aapl", market: "US", name: "Apple" },
      { symbol: "BRK.B", market: "US", name: "버크셔 해서웨이" },
      { symbol: "SPY", market: "ETF", name: "SPDR S&P 500" },
      { symbol: "069500", market: "ETF", name: "KODEX 200" },
      { symbol: "005930", market: "KR", name: "삼성전자" },
      { symbol: "USD", market: "US", name: "달러 예수금", assetClass: "현금" },
      { symbol: "NONAME", market: "US", name: "" },
    ]);
    expect([...표]).toEqual([
      ["AAPL", "애플"], ["BRK-B", "버크셔 해서웨이"], ["SPY", "SPDR S&P 500"], ["NONAME", "NONAME"],
    ]);
  });
});

describe("내 종목 탭", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("PC 는 내 자산과 관심종목을 나란히 — 한쪽만 비어 있어도", async () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("min-width"), addEventListener() {}, removeEventListener() {} }));
    가짜.보유.data = [{ symbol: "AAPL", market: "US", name: "애플" }];
    가짜.stocks.mockResolvedValue({ basis_period: "2026-09-30", loaded: true, rows: [줄("AAPL", "애플")] });
    그리기();
    expect(await within(screen.getByRole("region", { name: "내 자산" })).findByRole("link", { name: "애플" })).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "관심종목" })).getByText("관심종목에 해외 종목이 없어요")).toBeInTheDocument();
    expect(screen.queryByRole("tab")).toBeNull();
    expect(가짜.stocks).toHaveBeenCalledTimes(1);
  });

  it("로그인하지 않으면 까닭과 로그인 단추 — 서버에 묻지 않는다", () => {
    useAuthStore.setState({ isLoggedIn: false });
    그리기();
    expect(screen.getByText("내 종목을 어느 대가가 가졌는지 보려면 로그인이 필요합니다")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /로그인/ })).toHaveAttribute("href", "/login");
    expect(가짜.stocks).not.toHaveBeenCalled();
  });

  it("내 자산의 해외 종목 기호만 보내고, 가진 사람 수·순매수와 가진 대가가 없는 종목을 보인다", async () => {
    가짜.보유.data = [
      { symbol: "MSFT", market: "US", name: "마이크로소프트", shares: 10, avgPrice: 400 },
      { symbol: "AAPL", market: "US", name: "애플", shares: 3, avgPrice: 200 },
      { symbol: "005930", market: "KR", name: "삼성전자" },
      { symbol: "PLTR", market: "US", name: "팔란티어" },
      { symbol: "KVUE", market: "US", name: "켄뷰" },
    ];
    가짜.stocks.mockResolvedValue({ basis_period: "2026-09-30", loaded: true, rows: [
      줄("AAPL", "애플", { count: 2, holders: 2, net: -1, who: ["buffett", "ackman"],
                           moves: { new: [], add: [], same: ["ackman"], reduce: ["buffett"], sold: [] } }),
      줄("MSFT", "마이크로소프트"),
      줄("KVUE", "켄뷰", { count: 0, holders: 0, net: -2, who: [], gone: true,
                           moves: { new: [], add: [], same: [], reduce: [], sold: ["buffett", "ackman"] } }),
    ] });
    그리기();
    const 애플 = (await screen.findByRole("link", { name: "애플" })).closest("li")!;
    // 기호만 — 몇 주 가졌는지, 평단이 얼마인지는 보내지 않는다. 차례도 정해 두어 같은 종목이면 다시 묻지 않는다
    expect(가짜.stocks).toHaveBeenCalledTimes(1);
    expect(가짜.stocks).toHaveBeenCalledWith(["AAPL", "KVUE", "MSFT", "PLTR"]);
    expect(within(애플).getByText("2명")).toBeInTheDocument();
    expect(within(애플).getByText("순매도 1명")).toBeInTheDocument();
    expect(screen.getByText("2026년 3분기 공시를 낸 2명 기준(그중 1명은 2026년 4분기 공시) · 순매수 = 신규·추가 − 축소·매도")).toBeInTheDocument();
    // 다 판 종목 — 가진 사람이 없으니 판 사람을
    const 켄뷰 = screen.getByText("켄뷰").closest("li")!;
    expect(within(켄뷰).getByText("0명")).toBeInTheDocument();
    expect(within(켄뷰).getByRole("button", { name: "매도 워런 버핏 · 빌 애크먼" })).toBeInTheDocument();
    expect(screen.getByText("가진 대가가 없는 종목 1개 · 팔란티어")).toBeInTheDocument();
  });

  it("관심종목으로 바꿔 보고, 고른 것은 주소에 남는다", async () => {
    가짜.관심.data = [{ symbol: "NVDA", market: "US", name: "엔비디아" }];
    가짜.stocks.mockResolvedValue({ basis_period: "2026-09-30", loaded: true, rows: [줄("NVDA", "엔비디아")] });
    그리기();
    expect(await screen.findByText("내 자산에 해외 종목이 없어요")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "관심종목" }));
    expect(await screen.findByRole("link", { name: "엔비디아" })).toBeInTheDocument();
    expect(가짜.stocks).toHaveBeenCalledWith(["NVDA"]);
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus?tab=mine&mine=watch");
    await userEvent.click(screen.getByRole("tab", { name: "내 자산" }));
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus?tab=mine");
  });

  it("해외 종목이 없으면 담으러 가는 단추 — 빈 목록을 서버에 묻지 않는다", async () => {
    가짜.보유.data = [{ symbol: "005930", market: "KR", name: "삼성전자" }];
    그리기();
    await userEvent.click(await screen.findByRole("button", { name: "내 자산으로" }));
    expect(screen.getByTestId("주소")).toHaveTextContent("/portfolio");
    expect(가짜.stocks).not.toHaveBeenCalled();
  });

  it("못 받으면 다시 — 목록을 받는 동안은 자리만", async () => {
    가짜.보유.data = [{ symbol: "AAPL", market: "US", name: "애플" }];
    가짜.stocks.mockRejectedValueOnce(new Error("x"))
      .mockResolvedValue({ basis_period: "2026-09-30", loaded: true, rows: [줄("AAPL", "애플")] });
    그리기();
    await userEvent.click(await screen.findByRole("button", { name: /다시/ }));
    expect(await screen.findByRole("link", { name: "애플" })).toBeInTheDocument();
  });

  it("열 종목을 먼저, 나머지는 더 보기로 · 가진 대가가 없는 종목이 많으면 이름은 열두 개까지", async () => {
    가짜.보유.data = Array.from({ length: 30 }, (_, i) => ({ symbol: `S${String.fromCharCode(65 + i % 26)}${i}`, market: "US", name: `종목${i}` }));
    가짜.stocks.mockImplementation((기호: string[]) => Promise.resolve({
      basis_period: "2026-09-30", loaded: true, rows: 기호.slice(0, 14).map((s) => 줄(s, s)),
    }));
    그리기();
    await userEvent.click(await screen.findByRole("button", { name: "4개 더 보기" }));
    expect(document.querySelectorAll("ol > li")).toHaveLength(14);
    expect(screen.getByText(/^가진 대가가 없는 종목 16개 · .* 외 4개$/)).toBeInTheDocument();
  });
});
