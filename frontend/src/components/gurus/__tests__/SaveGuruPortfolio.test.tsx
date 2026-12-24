/**
 * 투자 대가의 포트폴리오를 관심종목·내 포트폴리오에 담기 — 사용자: "투자 대가의 포트폴리오를 관심종목이나 내 포트폴리오에
 * 추가하는 기능 만들어줘".
 *   · 관심종목: 대가 이름의 폴더에(없으면 만들고, 있으면 거기)
 *   · 내 포트폴리오: 넣을 돈을 고른 종목의 비중대로 나눠 오늘 시세로 — 대가의 수천만 주를 그대로 담을 수는 없다
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";

vi.mock("@/api/stocks", () => ({
  watchlistApi: { addItemsBulk: vi.fn(), getPrices: vi.fn() },
  watchlistFolderApi: { getFolders: vi.fn(), createFolder: vi.fn() },
  portfolioApi: { addItemsBulk: vi.fn(), getPortfolios: vi.fn() },
}));
vi.mock("@/hooks/useExchangeRate", () => ({ useExchangeRate: () => 1400 }));

import 대가담기, { 대가담을것, 금액나누기, 담을줄, 대가폴더이름, 대가포트폴리오이름, 한번에최대 } from "../SaveGuruPortfolio";
import { watchlistApi, watchlistFolderApi, portfolioApi } from "@/api/stocks";
import type { 대가종목 } from "@/api/gurus";
import { useAuthStore } from "@/store/authStore";

const 줄 = (symbol: string | null, weight: number, market: string | null = "US", display = symbol ?? "?"): 대가종목 =>
  ({ cusip: `C${symbol}${weight}`, issuer: display, value: weight * 1e9, weight, symbol, market, display });

const 버핏: 대가종목[] = [
  줄("AAPL", 40, "US", "애플"),
  줄("BAC", 10, "US", "뱅크오브아메리카"),
  줄("AXP", 20, "US", "아메리칸 익스프레스"),
  줄(null, 5, null, "못 이은 회사"),
  줄("SPY", 3, "ETF", "SPDR S&P 500"),
];

function 주소보기() {
  return <p data-testid="주소">{useLocation().pathname}</p>;
}

function 그리기(보유 = 버핏, 이름 = "워런 버핏") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const 새로 = vi.spyOn(qc, "invalidateQueries");
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/gurus/buffett"]}>
        <Routes>
          <Route path="/gurus/buffett" element={<대가담기 이름={이름} 보유={보유} />} />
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
  vi.mocked(watchlistFolderApi.getFolders).mockResolvedValue([{ id: 7, name: "기본 관심목록" }] as any);
  vi.mocked(watchlistFolderApi.createFolder).mockResolvedValue({ id: 21, name: "워런 버핏 포트폴리오", position: 1, count: 0 });
  vi.mocked(watchlistApi.addItemsBulk).mockResolvedValue({ folder_id: 21, added: [{}, {}, {}, {}] as any, skipped: [] });
  vi.mocked(watchlistApi.getPrices).mockResolvedValue([
    { symbol: "AAPL", price: 200 }, { symbol: "AXP", price: 300 }, { symbol: "BAC", price: 40 }, { symbol: "SPY", price: null },
  ] as any);
  vi.mocked(portfolioApi.getPortfolios).mockResolvedValue([{ id: 3, name: "내 자산", count: 4 }]);
  vi.mocked(portfolioApi.addItemsBulk).mockResolvedValue({
    portfolio: { id: 11, name: "워런 버핏 따라하기", count: 3 }, added: [{ symbol: "AAPL" }, { symbol: "AXP" }, { symbol: "BAC" }], skipped: [],
  });
});

describe("담을 것 고르기", () => {
  it("눌러서 갈 수 있는 미국 주식·ETF 만, 비중 큰 순, 겹치면 하나", () => {
    const 것 = 대가담을것([...버핏, 줄("AAPL", 1, "US", "애플 우선주"), 줄("005930", 2, "KR"), 줄("BAD SYM", 2)]);
    expect(것.map((x) => [x.symbol, x.market, x.weight])).toEqual([
      ["AAPL", "US", 40], ["AXP", "US", 20], ["BAC", "US", 10], ["SPY", "ETF", 3],
    ]);
    expect(것[0].name).toBe("애플");
  });

  it("서버가 한 번에 받는 50개까지", () => {
    const 많이 = Array.from({ length: 80 }, (_, i) => 줄(`T${i}`, 80 - i));
    expect(대가담을것(많이)).toHaveLength(한번에최대);
    expect(대가담을것(많이)[49].symbol).toBe("T49");
  });

  it("폴더·포트폴리오 이름 — 대가 이름으로, 길이 제한 안에서", () => {
    expect(대가폴더이름("워런 버핏")).toBe("워런 버핏 포트폴리오");
    expect(대가포트폴리오이름("워런 버핏")).toBe("워런 버핏 따라하기");
    expect(대가폴더이름("가".repeat(80))).toHaveLength(50);
    expect(대가폴더이름("  ")).toBe("투자 대가 포트폴리오");
  });
});

describe("금액나누기 — 넣을 돈을 비중대로, 오늘 시세로", () => {
  const 고른것 = 대가담을것(버핏);
  const 시세 = new Map([["AAPL", 200], ["AXP", 300], ["BAC", 40]]);

  it("시세가 있는 것끼리 비중을 다시 나눈다 — 넷째 자리에서 버려 넣을 돈을 넘지 않는다", () => {
    const { 줄: 나눈, 뺀것 } = 금액나누기(고른것, 시세, 7000);
    // AAPL 40 · AXP 20 · BAC 10 (SPY 는 시세 없음) → 4/7 · 2/7 · 1/7
    expect(나눈.map((x) => [x.symbol, x.shares])).toEqual([["AAPL", 20], ["AXP", 6.6666], ["BAC", 25]]);
    expect(뺀것).toEqual(["SPY"]);
    expect(나눈.reduce((s, x) => s + x.달러, 0)).toBeLessThanOrEqual(7000);
  });

  it("너무 적어 0주가 되는 것은 뺀다 · 돈이 0 이면 다 뺀다", () => {
    const 비싼 = new Map([["AAPL", 200], ["AXP", 1e9], ["BAC", 40]]);
    expect(금액나누기(고른것, 비싼, 70).뺀것).toEqual(["SPY", "AXP"]);
    expect(금액나누기(고른것, 시세, 0)).toEqual({ 줄: [], 뺀것: ["AAPL", "AXP", "BAC", "SPY"] });
  });
});

describe("담을줄 — 고른 통화로 서버에 보낼 한 줄", () => {
  const 줄 = { symbol: "AAPL", market: "US", name: "애플", shares: 1.5, price: 201.37, 달러: 302.055 };
  it("원화 — 평단을 원(시세 × 환율, 원 단위 반올림)으로, 매수 환율 없이", () => {
    expect(담을줄(줄, "KRW", 1387.6)).toEqual({
      symbol: "AAPL", market: "US", name: "애플", shares: 1.5, avg_price: 279421, currency: "KRW", input_exchange_rate: null,
    });
  });
  it("달러 — 평단은 달러 그대로, 매수 환율은 오늘 환율(모르면 비움)", () => {
    expect(담을줄(줄, "USD", 1387.6)).toMatchObject({ avg_price: 201.37, currency: "USD", input_exchange_rate: 1387.6 });
    expect(담을줄(줄, "USD", 0)).toMatchObject({ currency: "USD", input_exchange_rate: null });
  });
});

describe("단추", () => {
  it("담을 수 있는 종목이 없으면 단추도 없다", () => {
    그리기([줄(null, 50, null)]);
    expect(screen.queryByRole("button", { name: /관심종목에 담기/ })).toBeNull();
  });

  it("로그인 안 했으면 로그인 화면으로", async () => {
    useAuthStore.setState({ isLoggedIn: false } as any);
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    expect(screen.getByTestId("주소")).toHaveTextContent("/login");
  });
});

describe("관심종목에 담기", () => {
  it("대가 이름의 폴더를 새로 만들어 고른 종목을 담는다", async () => {
    const { 새로 } = 그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    expect(await within(창()).findByRole("option", { name: "새 폴더: 워런 버핏 포트폴리오" })).toBeInTheDocument();
    // 처음엔 상위 10종목을 골라 둔다 — 여기선 넷 다
    expect(within(창()).getByText("4개 고름 · 포트폴리오의 73.0%")).toBeInTheDocument();
    await userEvent.click(within(창()).getByRole("checkbox", { name: "SPDR S&P 500 담기" }));
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(watchlistFolderApi.createFolder).toHaveBeenCalledWith("워런 버핏 포트폴리오");
    expect(watchlistApi.addItemsBulk).toHaveBeenCalledWith({
      folder_id: 21,
      items: [
        { symbol: "AAPL", market: "US", name: "애플" },
        { symbol: "AXP", market: "US", name: "아메리칸 익스프레스" },
        { symbol: "BAC", market: "US", name: "뱅크오브아메리카" },
      ],
    });
    expect(await within(창()).findByText("4개 담았어요 — 워런 버핏 포트폴리오")).toBeInTheDocument();
    expect(새로).toHaveBeenCalledWith({ queryKey: ["watchlist-folders"] });
    expect(새로).toHaveBeenCalledWith({ queryKey: ["watchlist-items"] });
  });

  it("그 이름의 폴더가 이미 있으면 거기에 — 폴더를 또 만들지 않는다", async () => {
    vi.mocked(watchlistFolderApi.getFolders).mockResolvedValue([
      { id: 7, name: "기본 관심목록" }, { id: 30, name: "워런 버핏 포트폴리오" },
    ] as any);
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /관심종목에 담기/ }));
    const 고르개 = await within(창()).findByRole("combobox", { name: "담을 폴더" });
    await vi.waitFor(() => expect((고르개 as HTMLSelectElement).value).toBe("30"));
    expect(within(창()).queryByRole("option", { name: /새 폴더/ })).toBeNull();
    await userEvent.click(within(창()).getByRole("button", { name: "4개 담기" }));
    expect(watchlistFolderApi.createFolder).not.toHaveBeenCalled();
    expect(vi.mocked(watchlistApi.addItemsBulk).mock.calls[0][0].folder_id).toBe(30);
  });
});

describe("내 포트폴리오에 담기", () => {
  it("넣을 돈(원)을 비중대로 나눠 오늘 시세·오늘 환율로 새 포트폴리오에 — 평단은 원화, 시세 없는 것은 빼고 알린다", async () => {
    const { 새로 } = 그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    expect(watchlistApi.getPrices).toHaveBeenCalledWith(["AAPL", "AXP", "BAC", "SPY"], ["US", "US", "US", "ETF"], expect.anything());
    // 처음은 원화 — 내 자산 종목 추가 창의 '입력 통화'와 같은 단추
    expect(within(창()).getByRole("button", { name: "원화 (₩)" })).toHaveAttribute("aria-pressed", "true");
    expect(within(창()).getByRole("button", { name: "달러 ($)" })).toHaveAttribute("aria-pressed", "false");
    const 돈 = within(창()).getByRole("textbox", { name: "넣을 돈(원)" });
    expect(돈).toHaveValue("10,000,000");
    await userEvent.clear(돈);
    await userEvent.type(돈, "9800000");                       // 1400원 → $7,000
    expect(돈).toHaveValue("9,800,000");
    // 줄마다 몇 주·얼마인지 — AAPL 4/7 × $7,000 = $4,000 → 20주
    expect(await within(창()).findByText("AAPL · 20주 · 5,600,000원")).toBeInTheDocument();
    expect(within(창()).getByText("SPY · 시세 없음")).toBeInTheDocument();
    expect(within(창()).getByRole("textbox", { name: "새 포트폴리오 이름" })).toHaveValue("워런 버핏 따라하기");
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(portfolioApi.addItemsBulk).toHaveBeenCalledWith({
      new_portfolio_name: "워런 버핏 따라하기",
      items: [
        // 원화로 담으면 평단은 원(오늘 시세 × 오늘 환율) — 매수 환율은 없다(내 자산이 원화 평단을 그대로 읽는다)
        { symbol: "AAPL", market: "US", name: "애플", shares: 20, avg_price: 280_000, currency: "KRW", input_exchange_rate: null },
        { symbol: "AXP", market: "US", name: "아메리칸 익스프레스", shares: 6.6666, avg_price: 420_000, currency: "KRW", input_exchange_rate: null },
        { symbol: "BAC", market: "US", name: "뱅크오브아메리카", shares: 25, avg_price: 56_000, currency: "KRW", input_exchange_rate: null },
      ],
    });
    expect(await within(창()).findByText("3개 담았어요 — 워런 버핏 따라하기")).toBeInTheDocument();
    expect(within(창()).getByText("1개는 시세를 못 받았거나 너무 적어 뺐어요")).toBeInTheDocument();
    expect(새로).toHaveBeenCalledWith({ queryKey: ["portfolio-items-all"] });
    await userEvent.click(within(창()).getByRole("button", { name: "내 자산 보기" }));
    expect(screen.getByTestId("주소")).toHaveTextContent("/portfolio");
  });

  it("달러로도 담는다 — 넣을 돈을 달러로 받고, 평단은 달러·매수 환율은 오늘 환율", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    await userEvent.click(within(창()).getByRole("button", { name: "달러 ($)" }));
    expect(within(창()).getByRole("button", { name: "달러 ($)" })).toHaveAttribute("aria-pressed", "true");
    expect(within(창()).queryByRole("textbox", { name: "넣을 돈(원)" })).toBeNull();
    const 돈 = within(창()).getByRole("textbox", { name: "넣을 돈(달러)" });
    expect(돈).toHaveValue("10,000");
    // 원화로 얼마인지 함께 — 1만 달러 × 1400
    expect(within(창()).getByText(/넣을 돈\(약 14,000,000원\)을/)).toBeInTheDocument();
    await userEvent.clear(돈);
    await userEvent.type(돈, "7000");
    // AAPL 4/7 × $7,000 = $4,000 → 20주. 줄의 돈도 달러로
    expect(await within(창()).findByText("AAPL · 20주 · $4,000.00")).toBeInTheDocument();
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(vi.mocked(portfolioApi.addItemsBulk).mock.calls[0][0].items).toEqual([
      { symbol: "AAPL", market: "US", name: "애플", shares: 20, avg_price: 200, currency: "USD", input_exchange_rate: 1400 },
      { symbol: "AXP", market: "US", name: "아메리칸 익스프레스", shares: 6.6666, avg_price: 300, currency: "USD", input_exchange_rate: 1400 },
      { symbol: "BAC", market: "US", name: "뱅크오브아메리카", shares: 25, avg_price: 40, currency: "USD", input_exchange_rate: 1400 },
    ]);
  });

  it("통화를 오가도 적어 둔 돈은 그대로다 — 환율로 바꾸며 반올림이 쌓이지 않게", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    const 원 = within(창()).getByRole("textbox", { name: "넣을 돈(원)" });
    await userEvent.clear(원);
    await userEvent.type(원, "5000000");
    await userEvent.click(within(창()).getByRole("button", { name: "달러 ($)" }));
    expect(within(창()).getByRole("textbox", { name: "넣을 돈(달러)" })).toHaveValue("10,000");
    await userEvent.click(within(창()).getByRole("button", { name: "원화 (₩)" }));
    expect(within(창()).getByRole("textbox", { name: "넣을 돈(원)" })).toHaveValue("5,000,000");
  });

  it("내 포트폴리오를 고르면 거기에 · 돈이 0 이면 담을 수 없다", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: /내 포트폴리오에 담기/ }));
    // 1,000만 원 ÷ 1400 = $7,142.86 → AAPL 4/7 = $4,081.63 → 20.4081주
    expect(await within(창()).findByText(/^AAPL · 20\.4081주/)).toBeInTheDocument();
    await within(창()).findByRole("option", { name: "내 자산" });
    const 돈 = within(창()).getByRole("textbox", { name: "넣을 돈(원)" });
    await userEvent.clear(돈);
    expect(within(창()).getByRole("button", { name: "0개 담기" })).toBeDisabled();
    await userEvent.type(돈, "9800000");
    await userEvent.click(within(창()).getByRole("radio", { name: /내 포트폴리오/ }));
    await userEvent.click(within(창()).getByRole("button", { name: "3개 담기" }));
    expect(vi.mocked(portfolioApi.addItemsBulk).mock.calls[0][0]).toMatchObject({ portfolio_id: 3 });
    expect(vi.mocked(portfolioApi.addItemsBulk).mock.calls[0][0]).not.toHaveProperty("new_portfolio_name");
  });
});
