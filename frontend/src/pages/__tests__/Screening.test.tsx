/**
 * 스크리닝 화면 — 참고한 스크리너처럼 **열자마자 시가총액 순으로 보이고, 칸 제목으로 세우고,
 * 적은 조건이 그대로 서버에 닿는가.**
 *
 * 예전에 숨어 있던 문제들(지금도 지킨다):
 *   · 시가총액 칸 이름은 '(억)' 인데 숫자를 그대로 보냈다 → 1000 을 적으면 '시총 1000원 이상'
 *   · 섹터는 받은 100개 안에서 화면이 걸렀다 → '시총 위 100곳 중 기술주' 가 나왔다.
 *     야후에 없는 이름("Financials")도 있어서 금융은 늘 0개였다
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";

const 상태 = vi.hoisted(() => ({ 로그인: false }));
/* 환율 — 시험마다 늦게 오게도 한다 */
const 환율 = vi.hoisted(() => ({ 받기: (): Promise<unknown> => Promise.resolve({ value: 1400 }) }));
const run = vi.fn();
const getPresets = vi.fn();
const savePreset = vi.fn();
const deletePreset = vi.fn();
const 관심 = vi.hoisted(() => ({
  목록: [] as any[],
  폴더: [] as any[],
  addItem: null as any,
  removeItem: null as any,
}));
vi.mock("@/api/stocks", async (원본) => ({
  ...(await 원본<any>()),
  screeningApi: {
    run: (...a: any[]) => run(...a),
    getPresets: (...a: any[]) => getPresets(...a),
    savePreset: (...a: any[]) => savePreset(...a),
    deletePreset: (...a: any[]) => deletePreset(...a),
  },
  watchlistApi: {
    getItemsWithCachedPrices: () => Promise.resolve(관심.목록),
    addItem: (...a: any[]) => 관심.addItem(...a),
    removeItem: (...a: any[]) => 관심.removeItem(...a),
  },
  watchlistFolderApi: { getFolders: () => Promise.resolve(관심.폴더) },
  dashboardApi: { getExchangeRate: () => 환율.받기(), getUSRates: () => Promise.resolve([]) },
}));
vi.mock("@/store/authStore", () => ({
  useAuthStore: (sel?: any) => { const s = { isLoggedIn: 상태.로그인 }; return sel ? sel(s) : s; },
}));

import Screening, { SECTORS, 보낼조건 } from "../Screening";
import { 조건글, 같은조건, 칸들, 처음칸, 쓰는칸인가 } from "@/components/screening/screeningDefs";

const 줄 = (o: Record<string, any>) => ({ market: "US", currency: "USD", price: 10, ...o });

const 기본줄들 = [
  줄({ symbol: "NVDA", name: "NVIDIA Corporation", market_cap: 4.46e12, price: 183.2, change_rate: 2.49, per: 52.1,
       domain: "nvidia.com", fin_years: [2022, 2023, 2024], rev_hist: [27e9, -5e9, 130.5e9], eps_hist: [1.19, 2.94, 2.99] }),
  줄({ symbol: "TSM", name: "Taiwan Semiconductor", market_cap: 1.55e12, change_rate: -1.5, revenue: 112.56e9,
       fin_currency: "TWD", fin_years: [2024, 2025], rev_hist: [2894e9, 3631e9], eps_hist: [45.25, 61.0] }),
  줄({ symbol: "XYZ", name: "Xyz Holdings", market_cap: 1e9 }),
];

function 응답(results = 기본줄들, o: Record<string, any> = {}) {
  return { results, total: results.length, facets: { country: ["Taiwan", "United States"], sector: ["Energy", "Technology"], industry: ["Semiconductors"] }, ...o };
}

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/screening"]}>
        <Routes>
          <Route path="/screening" element={<Screening />} />
          <Route path="/login" element={<p>로그인 화면</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const 마지막 = () => run.mock.calls[run.mock.calls.length - 1][0];
/** 해외 주식 탭에 처음 보이는 칸 수 — 총보수는 ETF 에만 있다 */
const 처음수 = 처음칸.filter((k) => 쓰는칸인가(k, "US")).length;
/** 그 종목 줄의 칸 */
const 표칸 = (이름: string, 제목: string) =>
  screen.getByText(이름).closest("tr")!
    .querySelectorAll("td")[screen.getAllByRole("columnheader").map((h) => h.textContent).indexOf(제목)];

beforeEach(() => {
  상태.로그인 = false;
  관심.목록 = [];
  관심.폴더 = [];
  관심.addItem = vi.fn(() => Promise.resolve({ id: 99 }));
  관심.removeItem = vi.fn(() => Promise.resolve({}));
  localStorage.clear();
  환율.받기 = () => Promise.resolve({ value: 1400 });
  run.mockReset();
  run.mockImplementation(() => Promise.resolve(응답()));
  getPresets.mockReset();
  getPresets.mockResolvedValue([]);
  savePreset.mockReset();
  savePreset.mockResolvedValue({ id: 9 });
  deletePreset.mockReset();
  deletePreset.mockResolvedValue({});
});

describe("열자마자", () => {
  it("단추를 누르지 않아도 시가총액 큰 순으로 묻고 보인다", async () => {
    그리기();
    expect(await screen.findByText("NVIDIA Corporation")).toBeTruthy();
    expect(run).toHaveBeenCalledTimes(1);
    expect(마지막()).toEqual({ market: "US", filters: {}, sort_by: "market_cap", sort_order: "desc", limit: 50, offset: 0, q: "" });
    expect(screen.queryByRole("button", { name: "스크리닝 실행" })).toBeNull();
    expect(screen.getByText("시가총액 높은 순")).toBeTruthy();
  });

  it("조건에 맞는 수는 서버의 전체 수로 말한다", async () => {
    run.mockResolvedValue(응답(기본줄들, { total: 250 }));
    그리기();
    await screen.findByText("NVIDIA Corporation");
    expect(screen.getByText("250")).toBeTruthy();
    expect(screen.getByText(/곳 중 1~3위/)).toBeTruthy();
  });

  it("서버가 준 결과를 화면이 다시 거르거나 세우지 않는다", async () => {
    run.mockResolvedValue(응답([줄({ symbol: "BBB", name: "비비 회사" }), 줄({ symbol: "AAA", name: "에이 회사", sector: "Energy" })]));
    그리기();
    await screen.findByText("비비 회사");
    const 이름들 = screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("link")[0].textContent);
    expect(이름들).toEqual(["비비 회사BBB", "에이 회사AAA"]);
  });
});

describe("칸 제목으로 세우기", () => {
  it("누르면 그 칸 높은 순, 한 번 더 누르면 낮은 순 — 서버가 세운다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: "PER" }));
    await waitFor(() => expect(마지막()).toMatchObject({ sort_by: "per", sort_order: "desc" }));
    expect(screen.getByText("PER 높은 순")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "PER" }));
    await waitFor(() => expect(마지막()).toMatchObject({ sort_by: "per", sort_order: "asc" }));
    expect(screen.getByRole("columnheader", { name: "PER" }).getAttribute("aria-sort")).toBe("ascending");
    // 다른 칸으로 옮기면 그 칸은 높은 순부터 — 앞 칸의 '낮은 순' 을 물려받지 않는다
    fireEvent.click(screen.getByRole("button", { name: "현재가" }));
    await waitFor(() => expect(마지막()).toMatchObject({ sort_by: "price", sort_order: "desc" }));
  });

  it("흐름·글 칸은 세울 수 없다 — 서버가 숫자로만 세운다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    expect(screen.getByRole("columnheader", { name: "매출 흐름" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "매출 흐름" })).toBeNull();
  });

  it("세우는 동안 앞 결과를 그대로 둔다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    run.mockImplementation(() => new Promise(() => {}));
    fireEvent.click(screen.getByRole("button", { name: "PER" }));
    await waitFor(() => expect(마지막().sort_by).toBe("per"));
    expect(screen.getByText("NVIDIA Corporation")).toBeTruthy();
  });
});

describe("시장", () => {
  it("시장을 바꾸면 앞 시장의 종목을 보이지 않는다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    run.mockImplementation(() => new Promise(() => {}));
    fireEvent.click(screen.getByRole("tab", { name: "국내" }));
    await waitFor(() => expect(마지막().market).toBe("KR"));
    expect(screen.queryByText("NVIDIA Corporation")).toBeNull();
    expect(screen.getByRole("status", { name: "불러오는 중" })).toBeTruthy();
  });

  it("ETF 는 ETF 에 값이 있는 칸과 조건 묶음만 — 시가총액 자리는 순자산", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("tab", { name: "ETF" }));
    await waitFor(() => expect(마지막().market).toBe("ETF"));
    expect(await screen.findByRole("button", { name: "순자산" })).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "매출 흐름" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    expect(screen.getByRole("button", { name: /^고배당/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^저PER 우량주/ })).toBeNull();
    // 조건 판도 — ETF 엔 매출이 없다
    fireEvent.click(screen.getByRole("button", { name: "조건" }));
    expect(screen.getByRole("spinbutton", { name: "배당수익률 (%) 최소" })).toBeTruthy();
    expect(screen.queryByRole("spinbutton", { name: "매출 (억달러) 최소" })).toBeNull();
  });

  it("총보수는 ETF 에만 — 처음부터 보이고, 작은 값도 서로 갈리게 넷째 자리까지", async () => {
    run.mockResolvedValue(응답([
      줄({ symbol: "SPY", market: "ETF", name: "SPDR S&P 500", expense_ratio: 0.0945 }),
      줄({ symbol: "VOO", market: "ETF", name: "Vanguard S&P 500", expense_ratio: 0.03 }),
      줄({ symbol: "NEW", market: "ETF", name: "Brand New Fund", why: { expense_ratio: "자료 없음" } }),
    ]));
    그리기();
    await screen.findByText("SPDR S&P 500");
    expect(screen.queryByRole("columnheader", { name: "총보수" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "조건" }));
    expect(screen.queryByRole("spinbutton", { name: "총보수 (%) 최대" }), "주식에 총보수 조건을 걸면 0곳이다").toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "ETF" }));
    expect(await screen.findByRole("columnheader", { name: "총보수" })).toBeTruthy();
    expect(screen.getByRole("spinbutton", { name: "총보수 (%) 최대" })).toBeTruthy();
    expect(표칸("SPDR S&P 500", "총보수").textContent).toBe("0.0945%");
    expect(표칸("Vanguard S&P 500", "총보수").textContent).toBe("0.03%");
    expect(표칸("Brand New Fund", "총보수").textContent).toBe("자료 없음");
  });

  it("국내 ETF 는 PER 을 알려 주는 곳이 없다 — 칸도 조건도 없고, PER 순으로 보던 것은 시가총액 순으로", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("tab", { name: "ETF" }));
    fireEvent.click(await screen.findByRole("button", { name: "PER" }));
    await waitFor(() => expect(마지막()).toMatchObject({ market: "ETF", sort_by: "per" }));
    fireEvent.click(screen.getByRole("tab", { name: "국내 ETF" }));
    await waitFor(() => expect(마지막()).toMatchObject({ filters: { country: { eq: "대한민국" } }, sort_by: "market_cap" }));
    expect(screen.getByText("순자산 높은 순")).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("columnheader", { name: "PER" })).toBeNull());
    expect(screen.getByRole("columnheader", { name: "배당수익률" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "조건" }));
    expect(screen.queryByRole("spinbutton", { name: "PER 최대" })).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "해외 ETF" }));
    expect(await screen.findByRole("columnheader", { name: "PER" })).toBeTruthy();
  });
});

describe("ETF — 상장된 ETF 전부, 해외·국내를 나눠", () => {
  /* 사용자: "스크리닝에 안나오는 종목들 나오도록 해줘" — ETF 탭이 손으로 적은 23곳뿐이었다. 이제 전부(미국 5천여·국내
     1천2백여)라, 섞으면 원화(국내)와 달러(해외)의 순자산·가격이 한 줄로 세워진다 — 서버의 국가 칸으로 나눠 묻는다 */
  it("처음엔 해외 ETF — 칩을 누르면 국내 ETF 만, 쪽은 첫 쪽부터", async () => {
    // ETF 는 수천 곳 — 쪽이 여럿이다
    run.mockImplementation(() => Promise.resolve(응답(기본줄들, { total: 5200 })));
    그리기();
    await screen.findByText("NVIDIA Corporation");
    expect(screen.queryByRole("tablist", { name: "ETF 시장" })).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "ETF" }));
    await waitFor(() => expect(마지막().market).toBe("ETF"));
    expect(마지막().filters).toEqual({ country: { eq: "미국" } });
    const 칩 = screen.getByRole("tablist", { name: "ETF 시장" });
    expect(within(칩).getAllByRole("tab").map((t) => t.textContent)).toEqual(["해외 ETF", "국내 ETF"]);
    expect(within(칩).getByRole("tab", { name: "해외 ETF" }).getAttribute("aria-selected")).toBe("true");
    // 해외 ETF 2쪽을 보다가 국내 ETF 로 — 국내 ETF 의 2쪽이 아니라 첫 쪽
    fireEvent.click(await screen.findByRole("button", { name: "2" }));
    await waitFor(() => expect(마지막().offset).toBe(50));
    fireEvent.click(within(칩).getByRole("tab", { name: "국내 ETF" }));
    await waitFor(() => expect(마지막().filters).toEqual({ country: { eq: "대한민국" } }));
    expect(마지막().offset).toBe(0);
    // 다른 조건과 함께 보낸다
    fireEvent.click(screen.getByRole("button", { name: "조건" }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "배당수익률 (%) 최소" }), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() => expect(마지막().filters).toEqual({ dividend_yield: { min: 3 }, country: { eq: "대한민국" } }));
  });

  it("주식 탭에는 국가 칩이 없고 국가로 거르지도 않는다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    expect(마지막().filters).toEqual({});
    fireEvent.click(screen.getByRole("tab", { name: "국내" }));
    await waitFor(() => expect(마지막().market).toBe("KR"));
    expect(마지막().filters).toEqual({});
    expect(screen.queryByRole("tablist", { name: "ETF 시장" })).toBeNull();
  });
});

describe("한 회사의 여러 종류 주식", () => {
  /* 사용자: "알파벳 A와 C같은 거는 합쳐야되는 거 아닌가?" — 서버가 한 줄로 묶어 보내고(share_classes), 화면은 티커 옆에
     함께 상장된 종류를 적는다 */
  it("묶은 줄은 티커 옆에 다른 종류 — 하나뿐이면 아무것도 안 붙인다", async () => {
    run.mockResolvedValue(응답([
      줄({ symbol: "GOOGL", name: "알파벳", market_cap: 3.7e12, share_classes: ["GOOGL", "GOOG"] }),
      줄({ symbol: "LBTYA", name: "리버티 글로벌", market_cap: 3.5e9, share_classes: ["LBTYA", "LBTYK", "LBTYB"] }),
      줄({ symbol: "AAPL", name: "애플", market_cap: 5.1e12, share_classes: ["AAPL"] }),
    ]));
    그리기();
    const 알파벳 = (await screen.findByRole("link", { name: /알파벳/ }));
    expect(알파벳.textContent).toBe("알파벳GOOGL · , 함께 상장된 종류 GOOG");
    expect(within(알파벳).getByTitle(/같은 회사의 다른 종류 주식 GOOG 도 상장돼 있어요 — 가격·거래량은 GOOGL 의 것/)).toBeTruthy();
    expect(screen.getByRole("link", { name: /리버티 글로벌/ }).textContent).toContain("LBTYK · LBTYB");
    expect(screen.getByRole("link", { name: /애플/ }).textContent).toBe("애플AAPL");
  });
});

describe("찾기", () => {
  it("치는 동안은 묻지 않고 멈추면 마지막 말로 묻는다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    const 칸 = screen.getByRole("searchbox", { name: "티커나 이름으로 찾기" });
    fireEvent.change(칸, { target: { value: "n" } });
    fireEvent.change(칸, { target: { value: "nvda, apple " } });
    await waitFor(() => expect(마지막().q).toBe("nvda, apple"));
    expect(run.mock.calls.some((c) => c[0].q === "n")).toBe(false);
    expect(screen.getByText("찾기: nvda, apple")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "찾기 빼기" }));
    // 찾기 전 결과는 이미 받아 둔 것이라 다시 묻지 않고 그대로 보인다
    await waitFor(() => expect(screen.queryByText("찾기: nvda, apple")).toBeNull());
    expect((칸 as HTMLInputElement).value).toBe("");
  });

  it("'모두 지우기' 는 찾는 말도 지운다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    const 칸 = screen.getByRole("searchbox", { name: "티커나 이름으로 찾기" });
    fireEvent.change(칸, { target: { value: "tsm" } });
    await waitFor(() => expect(마지막().q).toBe("tsm"));
    fireEvent.click(screen.getByRole("button", { name: "모두 지우기" }));
    expect((칸 as HTMLInputElement).value).toBe("");
    await waitFor(() => expect(screen.queryByText("찾기: tsm")).toBeNull());
  });
});

describe("조건", () => {
  const 조건열기 = () => fireEvent.click(screen.getByRole("button", { name: "조건" }));

  it("적고 '적용' 을 눌러야 보낸다 — 돈 조건은 억 단위를 원래 단위로", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    조건열기();
    fireEvent.change(screen.getByRole("spinbutton", { name: "매출 (억달러) 최소" }), { target: { value: "1000" } });
    fireEvent.change(screen.getByRole("spinbutton", { name: "PER 최대", exact: true } as any), { target: { value: "20" } });
    expect(run).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() => expect(마지막().filters).toEqual({ revenue: { min: 1000 * 1e8 }, per: { max: 20 } }));
    expect(screen.getByText("매출 ≥ 1,000억달러")).toBeTruthy();
    expect(screen.getByText("PER ≤ 20")).toBeTruthy();
    expect(screen.getByRole("button", { name: "조건 2" })).toBeTruthy();
  });

  it("한국은 억원으로 적는다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("tab", { name: "국내" }));
    조건열기();
    fireEvent.change(screen.getByRole("spinbutton", { name: "시가총액 (억원) 최소" }), { target: { value: "5000" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() => expect(마지막()).toMatchObject({ market: "KR", filters: { market_cap: { min: 5000 * 1e8 } } }));
    expect(screen.getByText("시가총액 ≥ 5,000억원")).toBeTruthy();
  });

  it("최소가 최대보다 크면 보내지 않고 알린다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    조건열기();
    fireEvent.change(screen.getByRole("spinbutton", { name: "PBR 최소" }), { target: { value: "5" } });
    fireEvent.change(screen.getByRole("spinbutton", { name: "PBR 최대" }), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    expect(screen.getByRole("alert").textContent).toMatch(/PBR.*최소가 최대보다 커요/);
    expect(run).toHaveBeenCalledTimes(1);
  });

  it("국가·섹터·산업은 서버가 그 시장에서 모아 준 값으로 고른다 — 야후의 이름 그대로 보낸다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    조건열기();
    const 섹터 = screen.getByRole("combobox", { name: /섹터/ }) as HTMLSelectElement;
    expect([...섹터.options].map((o) => o.textContent)).toEqual(["전체", "에너지", "기술"]);
    fireEvent.change(섹터, { target: { value: "Technology" } });
    fireEvent.change(screen.getByRole("combobox", { name: /국가/ }), { target: { value: "Taiwan" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() => expect(마지막().filters).toEqual({ sector: { eq: "Technology" }, country: { eq: "Taiwan" } }));
    expect(screen.getByText("섹터: 기술")).toBeTruthy();
    expect(screen.getByText("국가: 대만")).toBeTruthy();
  });

  it("칩의 × 로 그 조건만 빼고, '모두 지우기' 로 다 뺀다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    조건열기();
    fireEvent.change(screen.getByRole("spinbutton", { name: "ROE (%) 최소" }), { target: { value: "15" } });
    fireEvent.change(screen.getByRole("spinbutton", { name: "배당수익률 (%) 최소" }), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() => expect(Object.keys(마지막().filters)).toHaveLength(2));
    fireEvent.click(screen.getByRole("button", { name: "ROE ≥ 15% 조건 빼기" }));
    await waitFor(() => expect(마지막().filters).toEqual({ dividend_yield: { min: 2 } }));
    expect(screen.queryByText("ROE ≥ 15%")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "모두 지우기" }));
    // 조건 없는 결과는 처음에 받아 둔 것 — 칩이 다 빠지고 '조건' 단추에 수가 없다
    await waitFor(() => expect(screen.queryByText("배당수익률 ≥ 2%")).toBeNull());
    expect(screen.getByRole("button", { name: "조건" })).toBeTruthy();
  });

  it("다시 열면 걸린 조건이 적혀 있다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    조건열기();
    fireEvent.change(screen.getByRole("spinbutton", { name: "RSI (14) 최대" }), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    await waitFor(() => expect(마지막().filters).toEqual({ rsi: { max: 30 } }));
    fireEvent.click(screen.getByRole("button", { name: "조건 1" }));
    expect((screen.getByRole("spinbutton", { name: "RSI (14) 최대" }) as HTMLInputElement).value).toBe("30");
  });
});

describe("조건 묶음", () => {
  it("Esc 나 같은 단추로 판을 닫는다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    expect(screen.getByText("자주 쓰는 조건")).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByText("자주 쓰는 조건")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    expect(screen.queryByText("자주 쓰는 조건")).toBeNull();
  });

  it("누르면 조건과 정렬을 한 번에 건다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    fireEvent.click(screen.getByRole("button", { name: /^고배당/ }));
    await waitFor(() => expect(마지막()).toMatchObject({
      filters: { dividend_yield: { min: 4 } }, sort_by: "dividend_yield", sort_order: "desc",
    }));
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    expect(screen.getByRole("button", { name: /^고배당/ }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: /^과매도/ }).getAttribute("aria-pressed")).toBe("false");
  });

  it("저장한 보기를 열면 시장·조건·정렬·칸이 그대로 돌아온다", async () => {
    상태.로그인 = true;
    getPresets.mockResolvedValue([{ id: 1, name: "내 보기", market: "KR", filters: { per: { max: 10 } },
      sort_by: "per", sort_order: "asc", columns: ["price", "per"] }]);
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    fireEvent.click(await screen.findByRole("button", { name: /^내 보기 ·/ }));
    await waitFor(() => expect(마지막()).toMatchObject({
      market: "KR", filters: { per: { max: 10 } }, sort_by: "per", sort_order: "asc",
    }));
    await screen.findByText("NVIDIA Corporation");
    const 제목들 = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(제목들).toEqual(["종목", "현재가", "PER", "관심종목"]);
  });

  it("저장한 보기를 지울 수 있다", async () => {
    상태.로그인 = true;
    getPresets.mockResolvedValue([{ id: 7, name: "지울 보기", market: "US", filters: {}, sort_by: "per", sort_order: "desc" }]);
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    fireEvent.click(await screen.findByRole("button", { name: "지울 보기 보기 지우기" }));
    await waitFor(() => expect(deletePreset).toHaveBeenCalledWith(7));
  });
});

describe("칸 고르기", () => {
  it("끈 칸은 표에서 빠지고, 다시 열어도 그대로다", async () => {
    const { unmount } = 그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: `칸 ${처음수}` }));
    expect(screen.getByText(`${처음수}/${칸들.filter((c) => 쓰는칸인가(c.key, "US")).length}`)).toBeTruthy();
    fireEvent.click(screen.getByRole("checkbox", { name: "PER" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "ROE" }));
    expect(screen.queryByRole("columnheader", { name: "PER" })).toBeNull();
    expect(screen.getByRole("columnheader", { name: "ROE" })).toBeTruthy();
    unmount();
    그리기();
    await screen.findByText("NVIDIA Corporation");
    expect(screen.queryByRole("columnheader", { name: "PER" })).toBeNull();
    expect(screen.getByRole("columnheader", { name: "ROE" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^칸 \d+$/ }));
    fireEvent.click(screen.getByRole("button", { name: "처음대로" }));
    expect(screen.getByRole("columnheader", { name: "PER" })).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "ROE" })).toBeNull();
  });

  it.each([["{망가짐"], ["[]"], ['["없는칸"]']])("남겨 둔 값이 %s 이면 처음 칸으로 연다", async (값) => {
    localStorage.setItem("screening_cols_v3", 값);
    그리기();
    await screen.findByText("NVIDIA Corporation");
    expect(screen.getByRole("button", { name: `칸 ${처음수}` })).toBeTruthy();
  });

  it("총보수 칸이 생기기 전에 고른 칸은 그대로 두고 총보수만 보탠다 — 끄면 다시 안 붙는다", async () => {
    localStorage.setItem("screening_cols_v2", JSON.stringify(["price", "volume"]));
    const { unmount } = 그리기();
    await screen.findByText("NVIDIA Corporation");
    const 제목들 = () => screen.getAllByRole("columnheader").map((h) => h.textContent).slice(1, -1);
    expect(제목들()).toEqual(["현재가", "거래량"]);
    fireEvent.click(screen.getByRole("tab", { name: "ETF" }));
    await waitFor(() => expect(제목들()).toEqual(["현재가", "총보수", "거래량"]));
    fireEvent.click(screen.getByRole("button", { name: "칸 3" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "총보수" }));
    expect(제목들()).toEqual(["현재가", "거래량"]);
    unmount();
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("tab", { name: "ETF" }));
    await waitFor(() => expect(마지막().market).toBe("ETF"));
    await screen.findByText("NVIDIA Corporation");
    expect(제목들()).toEqual(["현재가", "거래량"]);
  });
});

describe("표의 칸", () => {
  it("매출 흐름은 해마다 막대로, 적자 해는 빨간 막대 — 값은 설명에 다 적는다", async () => {
    그리기();
    const 막대 = await screen.findByRole("img", { name: /NVIDIA Corporation 매출 흐름/ });
    expect(막대.getAttribute("aria-label")).toContain("2022 $27.00B · 2023 -$5.00B · 2024 $130.50B");
    expect(막대.querySelectorAll("rect")).toHaveLength(3);
    expect(막대.querySelectorAll("rect.fill-accent-red")).toHaveLength(1);
  });

  it("값이 없는 해는 막대 자리를 비운다", async () => {
    run.mockResolvedValue(응답([줄({ symbol: "GAP", name: "Gap Year", fin_years: [2022, 2023, 2024], rev_hist: [5e9, null, 7e9] })]));
    그리기();
    const 막대 = await screen.findByRole("img", { name: /Gap Year 매출 흐름/ });
    expect(막대.querySelectorAll("rect")).toHaveLength(2);
    expect(막대.getAttribute("aria-label")).toContain("2023 —");
  });

  it("서버가 환율을 몰라 장부 돈 그대로 보낸 흐름은 그 돈으로 적는다", async () => {
    그리기();
    const 막대 = await screen.findByRole("img", { name: /Taiwan Semiconductor 매출 흐름/ });
    expect(막대.getAttribute("aria-label")).toContain("2025 TWD 3.63T");
    expect(막대.getAttribute("aria-label")).not.toContain("→달러");
  });

  it("서버가 달러로 바꾼 흐름은 달러로 적고 바꿨다고 적는다 — 사용자: \"스크리닝 TSMC가 대만달러로 나와\"", async () => {
    run.mockResolvedValue(응답([
      줄({ symbol: "TSM", name: "Taiwan Semiconductor", fin_currency: "USD", fin_fx: "TWD", eps_basis: "ordinary",
           fin_years: [2024, 2025], rev_hist: [86.82e9, 108.93e9], eps_hist: [1.36, 1.83] }),
      /* SEC 가 낸 흐름 — 달러로 바꾸고 ADR 1주로 맞췄다 */
      줄({ symbol: "ASML", name: "ASML Holding", fin_currency: "USD", fin_fx: "EUR",
           fin_years: [2025], rev_hist: [35e9], eps_hist: [25.5] }),
    ]));
    그리기();
    const 매출 = await screen.findByRole("img", { name: /Taiwan Semiconductor 매출 흐름/ });
    expect(매출.getAttribute("aria-label")).toBe(
      "Taiwan Semiconductor 매출 흐름: 2024 $86.82B · 2025 $108.93B (TWD→달러, 지금 환율)");
    const eps = screen.getByRole("img", { name: /Taiwan Semiconductor EPS 흐름/ });
    expect(eps.getAttribute("aria-label")).toBe(
      "Taiwan Semiconductor EPS 흐름: 2024 1.36 · 2025 1.83 (TWD→달러, 지금 환율 · 원주 1주 기준)");
    expect(screen.getByRole("img", { name: /ASML Holding EPS 흐름/ }).getAttribute("aria-label")).toBe(
      "ASML Holding EPS 흐름: 2025 25.50 (EUR→달러, 지금 환율)");
    expect(screen.getByText(/지금 환율로 달러로 바꾼 값이에요. EPS 가 ADR 1주가 아닌 원주 1주 기준이면/)).toBeTruthy();
  });

  it("올해 상장한 종목에는 '올해 상장' — 첫 연간 공시 전이라 재무 칸이 비는 까닭(스페이스X)", async () => {
    const 올해 = new Date().getFullYear();
    run.mockResolvedValue(응답([
      줄({ symbol: "SPCX", name: "SpaceX", ipo_year: 올해, market_cap: 2e12 }),
      줄({ symbol: "OLDI", name: "Old Ipo", ipo_year: 올해 - 1 }),
      줄({ symbol: "NOIP", name: "No Ipo Year" }),
    ]));
    그리기();
    const 표시 = await screen.findByText("올해 상장");
    expect(표시.getAttribute("title")).toBe(
      `${올해}년 상장 — 첫 연간 공시(10-K·20-F) 전이라 매출·이익·PER 같은 재무 지표가 아직 비어 있을 수 있어요`);
    expect(표시.closest("tr")?.textContent).toContain("SpaceX");
    expect(screen.getAllByText("올해 상장")).toHaveLength(1);
  });

  it("달러로 적는 해외 회사도 EPS 가 원주 1주 기준이면 그렇다고만 적는다", async () => {
    run.mockResolvedValue(응답([줄({ symbol: "SHEL", name: "Shell", eps_basis: "ordinary",
      fin_years: [2025], rev_hist: [3e11], eps_hist: [2.5] })]));
    그리기();
    expect((await screen.findByRole("img", { name: /Shell EPS 흐름/ })).getAttribute("aria-label"))
      .toBe("Shell EPS 흐름: 2025 2.50 (원주 1주 기준)");
    expect(screen.getByRole("img", { name: /Shell 매출 흐름/ }).getAttribute("aria-label"))
      .toBe("Shell 매출 흐름: 2025 $300.00B");
  });

  it("EPS 를 주식 종류별로만 내는 회사(알파벳)는 순이익으로 어림한 흐름이라고 적는다", async () => {
    run.mockResolvedValue(응답([줄({ symbol: "GOOG", name: "Alphabet Inc. Class C", eps_basis: "implied",
      fin_years: [2024, 2025], rev_hist: [350e9, 400e9], eps_hist: [8.13, 10.5] })]));
    그리기();
    expect((await screen.findByRole("img", { name: /Alphabet Inc. Class C EPS 흐름/ })).getAttribute("aria-label"))
      .toBe("Alphabet Inc. Class C EPS 흐름: 2024 8.13 · 2025 10.50 (순이익 ÷ 지금 주식 수로 어림)");
    expect(screen.getByRole("img", { name: /Alphabet Inc. Class C 매출 흐름/ }).getAttribute("aria-label"))
      .not.toContain("어림");
  });

  it("값이 없는 칸은 '—' 대신 서버가 적은 까닭 — 사용자: \"스크리닝에 안나오는 지표 없도록 해줘\"", async () => {
    run.mockResolvedValue(응답([
      줄({ symbol: "INTC", name: "Intel Corporation", forward_per: 25.1, rev_hist: [null, null], fin_years: [2024, 2025],
           why: { per: "적자", forward_eps_growth: "흑자 예상", rev_hist: "매출 없음", eps_hist: "첫 공시 전" } }),
      줄({ symbol: "NONE", name: "No Numbers", why: { per: "받는 중" } }),
    ]));
    그리기();
    await screen.findByText("Intel Corporation");
    expect(표칸("Intel Corporation", "PER").textContent).toBe("적자");
    expect(표칸("Intel Corporation", "PER").querySelector("span")?.getAttribute("title")).toContain("셀 수 없어요");
    expect(표칸("Intel Corporation", "예상 PER").textContent, "값이 있으면 값").toBe("25.10");
    expect(표칸("Intel Corporation", "예상 EPS 성장률").textContent).toBe("흑자 예상");
    expect(표칸("Intel Corporation", "매출 흐름").textContent, "흐름 칸도 — 빈 해만 있는 것은 없는 것이다").toBe("매출 없음");
    expect(표칸("Intel Corporation", "EPS 흐름").textContent).toBe("첫 공시 전");
    expect(표칸("Intel Corporation", "매출(1년)").textContent, "서버가 까닭을 안 적은 칸").toBe("—");
    expect(표칸("No Numbers", "PER").textContent, "아직 안 물어본 칸").toBe("받는 중");
    expect(표칸("No Numbers", "PER").querySelector("span")?.getAttribute("title")).toContain("받고 있어요");
  });

  it("원화로 바꿔 봐도 까닭은 그대로, CSV 에는 숫자 칸을 비워 둔다", async () => {
    const { 원화로, 스크리닝CSV } = await import("@/components/screening/screeningDefs");
    const 적자줄 = 줄({ symbol: "INTC", name: "Intel Corporation", why: { per: "적자" } });
    expect(원화로(적자줄, 1400).why).toEqual({ per: "적자" });
    expect(스크리닝CSV([적자줄], new Set(["price", "per"]))[1]).toEqual([1, "INTC", "Intel Corporation", "US", 10, undefined]);
  });

  it("달러로 바꾼 흐름은 원화 보기에서 원화로 — 예전엔 대만 달러라 그대로 남았다", async () => {
    const { 원화로 } = await import("@/components/screening/screeningDefs");
    const 바뀐 = 원화로({ currency: "USD", price: 2, fin_currency: "USD", fin_fx: "TWD", rev_hist: [10, null] }, 1000);
    expect(바뀐).toMatchObject({ currency: "KRW", fin_currency: "KRW", rev_hist: [10000, null] });
  });

  it("넓은 화면에서도 다른 메뉴와 같은 비율로 — 표만 따로 키우지 않고, 흐름 막대는 rem 이라 같이 커진다", async () => {
    /* 사용자: "스크리닝 PC버전에서 축소가 너무 많이돼" → "스크리닝뿐만 아니라 다른 메뉴들도 고려해줘".
       넓은 화면은 뿌리 글자를 올려(index.css) 모든 메뉴를 같은 비율로 키운다. 표에 lg: 로 따로 크기를 주면
       스크리닝만 한 눈금 더 커져 메뉴마다 들쭉날쭉해진다 */
    그리기();
    const 이름 = await screen.findByText("NVIDIA Corporation");
    const 표 = 이름.closest("table")!;
    expect(표.className).toContain("text-xs");
    expect(표.className, "표만 따로 키웠다").not.toMatch(/\blg:text-/);
    expect(이름.className).not.toMatch(/\blg:text-/);
    const 막대 = screen.getByRole("img", { name: /NVIDIA Corporation 매출 흐름/ });
    expect(막대.getAttribute("class"), "막대 크기를 rem 으로 — px 이면 글자만 커지고 막대는 그대로").toMatch(/w-\[[\d.]+rem\]/);
    expect(막대.getAttribute("class")).toMatch(/h-\[[\d.]+rem\]/);
    expect(막대.getAttribute("width"), "크기를 박아 두면 넓은 화면에서도 그 크기").toBeNull();
  });

  it("흐름을 아직 못 받은 종목은 막대 대신 —", async () => {
    그리기();
    await screen.findByText("Xyz Holdings");
    expect(screen.queryByRole("img", { name: /Xyz Holdings 매출 흐름/ })).toBeNull();
  });

  it("오늘 등락은 ▲▼ 와 설정의 오름·내림 색", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    const 오름 = screen.getByText("2.49%", { exact: false });
    expect(오름.textContent).toContain("▲");
    expect(오름.className).toContain("text-accent-red");
    const 내림 = screen.getByText("1.50%", { exact: false });
    expect(내림.textContent).toContain("▼");
    expect(내림.className).toContain("text-accent-blue");
  });

  it("로고는 회사 누리집의 아이콘 — 못 받으면 첫 글자", async () => {
    const { container } = 그리기();
    await screen.findByText("NVIDIA Corporation");
    const 그림 = container.querySelector('img[src*="nvidia.com"]') as HTMLImageElement;
    expect(그림).toBeTruthy();
    fireEvent.error(그림);
    expect(container.querySelector('img[src*="nvidia.com"]')).toBeNull();
    const 이름칸 = screen.getByText("NVIDIA Corporation").closest("td")!;
    expect(이름칸.textContent).toContain("N");
    // 누리집을 모르는 회사도 자리를 비우지 않는다
    expect(screen.getByText("Xyz Holdings").closest("td")!.textContent).toMatch(/^3X/);
  });

  it("이름을 누르면 상세 화면으로 간다", async () => {
    그리기();
    const 이름 = await screen.findByText("NVIDIA Corporation");
    expect(이름.closest("a")!.getAttribute("href")).toBe("/stocks/US/NVDA");
  });

  /* "상장된 모든 종목을 대상으로 해줘" — 수천 곳이라 서버에서 한 쪽(50곳)씩 받아 넘긴다 */
  describe("쪽 넘기기", () => {
    const 쪽응답 = (req: any) => {
      const 앞 = req.offset ?? 0;
      const 수 = Math.max(0, Math.min(50, 120 - 앞));
      return Promise.resolve(응답(Array.from({ length: 수 }, (_, i) => 줄({ symbol: `S${앞 + i}`, name: `회사${앞 + i}` })),
        { total: 120, offset: 앞 }));
    };
    const 순위들 = () => screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0].textContent!.match(/^\d+/)?.[0]);

    it("다음 쪽은 서버에 그 자리부터 묻고, 순위는 이어서 센다", async () => {
      run.mockImplementation(쪽응답);
      그리기();
      await screen.findByText("회사0");
      expect(screen.getAllByRole("row")).toHaveLength(51);
      expect(screen.getByText(/곳 중 1~50위/)).toBeTruthy();
      expect(screen.getByRole("button", { name: "1" }).getAttribute("aria-current")).toBe("page");
      fireEvent.click(screen.getByRole("button", { name: "다음 쪽" }));
      expect(await screen.findByText("회사50")).toBeTruthy();
      expect(마지막()).toMatchObject({ offset: 50, limit: 50 });
      expect(순위들()[0]).toBe("51");
      expect(screen.getByText(/곳 중 51~100위/)).toBeTruthy();
      // 마지막 쪽은 남은 20곳
      fireEvent.click(screen.getByRole("button", { name: "3" }));
      expect(await screen.findByText("회사119")).toBeTruthy();
      expect(screen.getAllByRole("row")).toHaveLength(21);
      expect((screen.getByRole("button", { name: "다음 쪽" }) as HTMLButtonElement).disabled).toBe(true);
    });

    it("정렬·조건·찾기·시장을 바꾸면 첫 쪽부터 — 바뀐 목록으로 앞 쪽 자리를 묻지 않는다", async () => {
      run.mockImplementation(쪽응답);
      그리기();
      await screen.findByText("회사0");
      fireEvent.click(screen.getByRole("button", { name: "2" }));
      await screen.findByText("회사50");
      const 앞수 = run.mock.calls.length;
      fireEvent.click(screen.getByRole("button", { name: "PER" }));
      await waitFor(() => expect(마지막().sort_by).toBe("per"));
      const 뒤 = run.mock.calls.slice(앞수).map((c) => c[0]);
      expect(뒤.every((r) => r.offset === 0), JSON.stringify(뒤)).toBe(true);
      await screen.findByText("회사0");
      expect(순위들()[0]).toBe("1");
      fireEvent.click(screen.getByRole("button", { name: "2" }));
      await screen.findByText("회사50");
      fireEvent.change(screen.getByRole("searchbox", { name: "티커나 이름으로 찾기" }), { target: { value: "회사" } });
      await waitFor(() => expect(마지막()).toMatchObject({ q: "회사", offset: 0 }));
    });

    it("한 쪽에 다 들어가면 쪽 단추가 없다", async () => {
      그리기();
      await screen.findByText("NVIDIA Corporation");
      expect(screen.queryByRole("button", { name: "다음 쪽" })).toBeNull();
    });

    it("표가 새로 만들어져 그 쪽이 사라졌으면 마지막 쪽으로 — '맞는 종목이 없어요' 가 아니라", async () => {
      run.mockImplementation(쪽응답);
      그리기();
      await screen.findByText("회사0");
      // 1쪽을 본 뒤 서버 표가 다시 만들어지며 종목이 60곳으로 줄었다 — 3쪽(100번째부터)은 비어 온다
      run.mockImplementation((req: any) => {
        const 앞 = req.offset ?? 0;
        const 수 = Math.max(0, Math.min(50, 60 - 앞));
        return Promise.resolve(응답(Array.from({ length: 수 }, (_, i) => 줄({ symbol: `T${앞 + i}`, name: `새회사${앞 + i}` })),
          { total: 60, offset: 앞 }));
      });
      fireEvent.click(screen.getByRole("button", { name: "3" }));
      await waitFor(() => expect(run.mock.calls.some((c) => c[0].offset === 100)).toBe(true));
      expect(await screen.findByText("새회사59")).toBeTruthy();
      expect(마지막()).toMatchObject({ offset: 50 });
      expect(screen.queryByText("조건에 맞는 종목이 없어요")).toBeNull();
      expect(screen.getByRole("button", { name: "2" }).getAttribute("aria-current")).toBe("page");
    });
  });
});

describe("서버가 시장을 처음 받는 중", () => {
  /* 배포 직후·처음 여는 시장은 서버에 받아 둔 자료가 없다. 다 받는 데 1~3분 — 예전엔 그동안 표가
     빈 채였다(사용자: "처음에는 아무것도 안나오던데") */
  it("받은 것부터 보이고 얼마나 받았는지 알리며, 다 받을 때까지 다시 묻는다", async () => {
    run.mockResolvedValueOnce(응답(기본줄들.slice(0, 1), { building: { done: 120, total: 315 } }));
    그리기();
    expect(await screen.findByText("NVIDIA Corporation")).toBeTruthy();
    expect(screen.getByRole("status", { name: "시장 전체를 받는 중" }).textContent).toContain("120/315곳");
    expect(screen.getByText(/시장 전체를 받는 중$/)).toBeTruthy();
    // 3초 뒤 다시 묻는다 — 이번엔 다 받았다
    expect(await screen.findByText("Xyz Holdings", {}, { timeout: 5000 })).toBeTruthy();
    expect(run).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("status", { name: "시장 전체를 받는 중" })).toBeNull();
  }, 10000);

  it("서버가 표를 새로 짓는 중이면(한참 만에 열었다) 옛 표를 먼저 보이고, 새 표가 올 때까지 다시 묻는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      run.mockResolvedValueOnce(응답(기본줄들.slice(0, 1), { renewing: true }));
      run.mockResolvedValueOnce(응답(기본줄들.slice(0, 1), { renewing: true }));
      run.mockResolvedValue(응답(기본줄들, { renewing: false }));
      그리기();
      expect(await screen.findByText("NVIDIA Corporation")).toBeTruthy();
      expect(screen.queryByRole("status", { name: "시장 전체를 받는 중" })).toBeNull();
      expect(run).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(10_500);
      expect(run).toHaveBeenCalledTimes(2);
      expect(screen.queryByText("Xyz Holdings")).toBeNull();
      await vi.advanceTimersByTimeAsync(10_500);
      expect(await screen.findByText("Xyz Holdings")).toBeTruthy();
      await vi.advanceTimersByTimeAsync(60_000);
      expect(run).toHaveBeenCalledTimes(3);
    } finally { vi.useRealTimers(); }
  });

  it("서버가 끝내 표를 못 지으면 열두 번에서 그친다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      run.mockResolvedValue(응답(기본줄들, { renewing: true }));
      그리기();
      expect(await screen.findByText("NVIDIA Corporation")).toBeTruthy();
      for (let i = 0; i < 20; i++) await vi.advanceTimersByTimeAsync(10_500);
      expect(run).toHaveBeenCalledTimes(12);
    } finally { vi.useRealTimers(); }
  });

  it("아직 하나도 못 받았으면 '맞는 종목이 없어요' 가 아니라 받는 중", async () => {
    run.mockResolvedValue(응답([], { building: { done: 0, total: 0 } }));
    그리기();
    expect(await screen.findByRole("status", { name: "시장 전체를 받는 중" })).toBeTruthy();
    expect(screen.getByRole("status", { name: "불러오는 중" })).toBeTruthy();
    expect(screen.queryByText("조건에 맞는 종목이 없어요")).toBeNull();
  });

  it("야후에서 한 줄도 못 받았으면 그렇게 알리고 다시 시도하게 한다", async () => {
    run.mockResolvedValue(응답([], { failed: true }));
    그리기();
    expect(await screen.findByText("야후에서 시세를 받지 못했어요")).toBeTruthy();
    expect(screen.queryByText("조건에 맞는 종목이 없어요")).toBeNull();
    run.mockResolvedValue(응답());
    fireEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(await screen.findByText("NVIDIA Corporation")).toBeTruthy();
  });
});

describe("없음과 실패", () => {
  it("맞는 종목이 없으면 그렇게 말하고, 조건을 걸었으면 지우는 단추를 준다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    run.mockResolvedValue(응답([]));
    fireEvent.click(screen.getByRole("button", { name: "조건 묶음" }));
    fireEvent.click(screen.getByRole("button", { name: /^과매도/ }));
    expect(await screen.findByText("조건에 맞는 종목이 없어요")).toBeTruthy();
    run.mockResolvedValue(응답());
    fireEvent.click(screen.getByRole("button", { name: "조건 모두 지우기" }));
    await waitFor(() => expect(마지막().filters).toEqual({}));
  });

  it("못 불러왔으면 '없음' 이 아니라 실패로 알리고 다시 시도하게 한다", async () => {
    run.mockRejectedValue(new Error("Network Error"));
    그리기();
    const 다시 = await screen.findByRole("button", { name: "다시 시도" });
    expect(screen.queryByText("조건에 맞는 종목이 없어요")).toBeNull();
    run.mockResolvedValue(응답());
    fireEvent.click(다시);
    expect(await screen.findByText("NVIDIA Corporation")).toBeTruthy();
  });
});

describe("보기 저장", () => {
  it("로그인하면 시장·조건(적은 단위 그대로)·정렬·칸을 함께 남긴다", async () => {
    상태.로그인 = true;
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: "조건" }));
    fireEvent.change(screen.getByRole("spinbutton", { name: "시가총액 (억달러) 최소" }), { target: { value: "1000" } });
    fireEvent.click(screen.getByRole("button", { name: "적용" }));
    fireEvent.click(screen.getByRole("button", { name: "PER" }));
    fireEvent.click(screen.getByRole("button", { name: "보기 저장" }));
    fireEvent.change(screen.getByRole("textbox", { name: /지금 보기 저장/ }), { target: { value: "  큰 회사  " } });
    fireEvent.click(screen.getByRole("button", { name: "저장" }));
    await waitFor(() => expect(savePreset).toHaveBeenCalled());
    expect(savePreset.mock.calls[0][0]).toEqual({
      name: "큰 회사", market: "US", filters: { market_cap: { min: 1000 } },
      sort_by: "per", sort_order: "desc", columns: 처음칸,
    });
    expect(await screen.findByText(/지금 보기를 저장했어요/)).toBeTruthy();
  });

  it("로그인하지 않았으면 저장 대신 로그인하라고 한다", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    fireEvent.click(screen.getByRole("button", { name: "보기 저장" }));
    expect(screen.getByText(/로그인하면 지금 보기/)).toBeTruthy();
    expect(screen.queryByRole("textbox", { name: /지금 보기 저장/ })).toBeNull();
    expect(getPresets).not.toHaveBeenCalled();
  });
});

describe("관심종목 별 — 종목 상세처럼 폴더를 골라 담는다", () => {
  /* 사용자: "관심종목 어떤 폴더에 담을지 종목상세탭처럼 해줘". 예전엔 누르면 곧바로 기본 목록에
     담았고, 이미 담긴 종목도 빈 별이라 누르면 '이미 추가된 종목' 오류가 떴다 */
  const 별 = (이름: RegExp) => screen.getByRole("button", { name: 이름 });

  it("빈 별을 누르면 기본과 내 폴더가 펼쳐지고, 고른 폴더에 담는다", async () => {
    상태.로그인 = true;
    관심.폴더 = [{ id: 7, name: "반도체" }, { id: 8, name: "배당" }];
    그리기();
    await screen.findByText("Taiwan Semiconductor");
    fireEvent.click(별(/Taiwan Semiconductor 관심종목에 담기/));
    const 메뉴 = await screen.findByRole("menu", { name: "담을 폴더" });
    expect(within(메뉴).getAllByRole("menuitem").map((b) => b.textContent)).toEqual(["기본 관심목록", "반도체", "배당"]);
    fireEvent.click(within(메뉴).getByRole("menuitem", { name: "반도체" }));
    await waitFor(() => expect(관심.addItem).toHaveBeenCalled());
    expect(관심.addItem.mock.calls[0][0]).toMatchObject({ symbol: "TSM", market: "US", name: "Taiwan Semiconductor", folder_id: 7 });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(await screen.findByText(/Taiwan Semiconductor 관심종목에 담았어요/)).toBeTruthy();
    // 누르자마자 채운다 — 안 눌린 줄 알고 또 누르면 두 줄이 된다
    expect(별(/Taiwan Semiconductor 관심종목에서 빼기/).getAttribute("aria-pressed")).toBe("true");
  });

  it("기본을 고르면 폴더 없이 담는다 — 서버가 '기본 관심목록' 폴더를 만들어 넣는다", async () => {
    상태.로그인 = true;
    그리기();
    await screen.findByText("Xyz Holdings");
    fireEvent.click(별(/Xyz Holdings 관심종목에 담기/));
    fireEvent.click(await screen.findByRole("menuitem", { name: "기본 관심목록" }));
    await waitFor(() => expect(관심.addItem).toHaveBeenCalled());
    expect(관심.addItem.mock.calls[0][0].folder_id).toBeNull();
  });

  it("'기본 관심목록' 폴더가 이미 있으면 맨 위에 한 번만 — 같은 곳이 두 번 보이지 않는다", async () => {
    상태.로그인 = true;
    관심.폴더 = [{ id: 7, name: "반도체" }, { id: 3, name: "기본 관심목록" }];
    그리기();
    await screen.findByText("Xyz Holdings");
    fireEvent.click(별(/Xyz Holdings 관심종목에 담기/));
    const 메뉴 = await screen.findByRole("menu", { name: "담을 폴더" });
    expect(within(메뉴).getAllByRole("menuitem").map((b) => b.textContent)).toEqual(["기본 관심목록", "반도체"]);
    fireEvent.click(within(메뉴).getByRole("menuitem", { name: "기본 관심목록" }));
    await waitFor(() => expect(관심.addItem).toHaveBeenCalled());
    expect(관심.addItem.mock.calls[0][0].folder_id).toBe(3);
  });

  it("이미 담긴 종목은 채운 별이고, 누르면 뺀다", async () => {
    상태.로그인 = true;
    관심.목록 = [{ id: 41, symbol: "NVDA", market: "US", name: "NVIDIA", folder_id: null }];
    그리기();
    await screen.findByText("NVIDIA Corporation");
    const 채운별 = await screen.findByRole("button", { name: /NVIDIA Corporation 관심종목에서 빼기/ });
    expect(채운별.getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(채운별);
    await waitFor(() => expect(관심.removeItem).toHaveBeenCalledWith(41));
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("Esc 나 바깥을 누르면 폴더 목록을 닫는다", async () => {
    상태.로그인 = true;
    그리기();
    await screen.findByText("Xyz Holdings");
    fireEvent.click(별(/Xyz Holdings 관심종목에 담기/));
    await screen.findByRole("menu");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    fireEvent.click(별(/Xyz Holdings 관심종목에 담기/));
    await screen.findByRole("menu");
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("이미 담겨 있었으면 오류가 아니라 담겼다고 한다", async () => {
    상태.로그인 = true;
    관심.addItem = vi.fn(() => Promise.reject({ response: { status: 400, data: { detail: "이미 추가된 종목입니다" } } }));
    그리기();
    await screen.findByText("Xyz Holdings");
    fireEvent.click(별(/Xyz Holdings 관심종목에 담기/));
    fireEvent.click(await screen.findByRole("menuitem", { name: "기본 관심목록" }));
    expect(await screen.findByText("이미 담긴 종목이에요")).toBeTruthy();
  });

  it("로그인하지 않았으면 로그인으로 보낸다", async () => {
    그리기();
    await screen.findByText("Xyz Holdings");
    fireEvent.click(별(/Xyz Holdings 관심종목에 담기/));
    expect(await screen.findByText("로그인 화면")).toBeTruthy();
  });
});

describe("앱의 다른 화면과 같게", () => {
  it("시장 탭은 국내·해외·ETF — 처음엔 해외", async () => {
    그리기();
    await screen.findByText("NVIDIA Corporation");
    const 탭들 = screen.getAllByRole("tab");
    expect(탭들.map((t) => t.textContent)).toEqual(["국내", "해외", "ETF"]);
    expect(screen.getByRole("tab", { name: "해외" }).getAttribute("aria-selected")).toBe("true");
  });

  it("시세가 언제 것인지 밝힌다 — 서버가 5분마다 묶음 시세로 받는다", async () => {
    run.mockResolvedValue(응답(기본줄들, { as_of: Date.now() / 1000 - 120 }));
    그리기();
    await screen.findByText("NVIDIA Corporation");
    expect(screen.getByText(/시세 2분 전/)).toBeTruthy();
  });
});

describe("원화 환산", () => {
  /* 사용자: "스크리닝에 원화환산기능 넣어줘" */
  it("해외 종목의 돈을 원화로 바꿔 보고(서버에 다시 묻지 않는다), 다시 열어도 그대로 — 국내 탭엔 단추가 없다", async () => {
    run.mockResolvedValue(응답([줄({ symbol: "NVDA", name: "엔비디아", price: 10, market_cap: 1e12, revenue: 1e11,
      fin_years: [2024, 2025], rev_hist: [1e9, 2e9], fin_currency: "USD" })]));
    const { unmount } = 그리기();
    await screen.findByText("엔비디아");
    expect(screen.getByText("$10.00")).toBeTruthy();
    const 단추 = screen.getByRole("button", { name: "₩ 원화" });
    expect(단추.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(단추);
    expect(await screen.findByText("₩14,000")).toBeTruthy();
    expect(screen.getByText("1,400조")).toBeTruthy();
    expect(screen.getByText("140조")).toBeTruthy();
    expect(screen.getByRole("img", { name: /엔비디아 매출 흐름/ }).getAttribute("aria-label")).toContain("2024 1.4조 · 2025 2.8조");
    expect(screen.getByText(/원화 환산 1달러 ≈ 1,400원/)).toBeTruthy();
    expect(run).toHaveBeenCalledTimes(1);
    unmount();
    그리기();
    expect(await screen.findByText("₩14,000")).toBeTruthy();
    const 국내부름 = run.mock.calls.length;
    fireEvent.click(screen.getByRole("tab", { name: "국내" }));
    await waitFor(() => expect(마지막().market).toBe("KR"));
    expect(screen.queryByRole("button", { name: "₩ 원화" })).toBeNull();
    // 국내 결과가 온 뒤에도 환산 안내는 없다 — 국내는 이미 원화다
    await waitFor(() => expect(run.mock.calls.length).toBeGreaterThan(국내부름));
    await screen.findAllByText(/곳/);
    expect(screen.queryByText(/원화 환산/)).toBeNull();
  });

  it("환율이 늦게 오면 어림값으로 먼저 바꾸고 '(어림)' 이라 적었다가, 오면 그 값으로 다시 바꾼다", async () => {
    let 풀기: (v: unknown) => void = () => {};
    환율.받기 = () => new Promise((r) => { 풀기 = r; });
    localStorage.setItem("screening_krw_v1", "1");
    run.mockResolvedValue(응답([줄({ symbol: "NVDA", name: "엔비디아", price: 10 })]));
    그리기();
    expect(await screen.findByText("₩13,500")).toBeTruthy();          // DEFAULT_FX 1,350원
    expect(screen.getByText(/1달러 ≈ 1,350원\(어림\)/)).toBeTruthy();
    await act(async () => { 풀기({ value: 1400 }); });
    expect(await screen.findByText("₩14,000")).toBeTruthy();
    expect(screen.queryByText(/\(어림\)/)).toBeNull();
  });

  it("달러가 아닌 돈은 바꾸지 않는다", async () => {
    const { 원화로 } = await import("@/components/screening/screeningDefs");
    const 대만 = 원화로({ currency: "USD", price: 2, fin_currency: "TWD", rev_hist: [10] }, 1000);
    expect(대만).toMatchObject({ currency: "KRW", price: 2000, fin_currency: "TWD", rev_hist: [10] });
    expect(원화로({ currency: "KRW", price: 5 }, 1000)).toMatchObject({ price: 5 });
    expect(원화로({ currency: "EUR", price: 5, market_cap: 10 }, 1000)).toEqual({ currency: "EUR", price: 5, market_cap: 10 });
    expect(원화로({ currency: "USD", price: 5 }, 0)).toMatchObject({ currency: "USD", price: 5 });
    // 흐름의 빈 해는 빈 채로 — 0 으로 바꾸면 막대가 '0원' 으로 선다
    expect(원화로({ currency: "USD", fin_currency: "USD", rev_hist: [null, 2] }, 1000).rev_hist).toEqual([null, 2000]);
  });
});

describe("CSV 단추", () => {
  it("받은 결과를 보이는 칸대로, 쉼표 든 이름까지 감싸서 내려받는다", async () => {
    run.mockResolvedValue(응답([줄({ symbol: "BRK-B", name: "Berkshire Hathaway, Inc.", price: 400, per: 9.5, rev_hist: [1, null, 3] })]));
    const 만든것: Blob[] = [];
    const 원래 = URL.createObjectURL;
    URL.createObjectURL = ((b: Blob) => { 만든것.push(b); return "blob:x"; }) as any;
    URL.revokeObjectURL = (() => {}) as any;
    try {
      그리기();
      await screen.findByText("BRK-B");
      fireEvent.click(screen.getByTitle("CSV 다운로드"));
      expect(만든것).toHaveLength(1);
      const 글 = await 만든것[0].text();
      expect(글).toContain('"Berkshire Hathaway, Inc."');
      expect(글).toContain("1//3");
      expect(글).toContain("9.5");
    } finally {
      URL.createObjectURL = 원래;
    }
  });
});

describe("보낼조건", () => {
  it("돈 조건(시가총액·매출·순이익·FCF·순부채)만 억을 원래 단위로, 나머지는 그대로", () => {
    expect(보낼조건({
      per: { max: 10 }, market_cap: { min: 1, max: 2 }, revenue: { min: 3 }, earnings: { max: 4 },
      fcf: { min: 5 }, net_debt: { max: 0 }, sector: { eq: "Energy" },
    })).toEqual({
      per: { max: 10 }, market_cap: { min: 1e8, max: 2e8 }, revenue: { min: 3e8 }, earnings: { max: 4e8 },
      fcf: { min: 5e8 }, net_debt: { max: 0 }, sector: { eq: "Energy" },
    });
  });
});

describe("조건 글", () => {
  it.each([
    ["dividend_yield", { min: 4 }, "US", "배당수익률 ≥ 4%"],
    ["market_cap", { min: 1000 }, "KR", "시가총액 ≥ 1,000억원"],
    ["revenue", { min: 1000 }, "US", "매출 ≥ 1,000억달러"],
    ["per", { min: 10, max: 20 }, "US", "PER 10 ~ 20"],
    ["ps_ratio", { max: 2 }, "US", "PSR ≤ 2"],
    ["pct_from_52w_high", { min: -5 }, "US", "52주 고점 대비 ≥ -5%"],
    ["sector", { eq: "Technology" }, "US", "섹터: 기술"],
    ["country", { eq: "Taiwan" }, "US", "국가: 대만"],
    ["industry", { eq: "Semiconductors" }, "US", "산업: Semiconductors"],
  ])("%s %j (%s) → %s", (k, v, 시장, 글) => {
    expect(조건글(k, v, 시장)).toBe(글);
  });

  it("같은 조건인지는 열쇠 순서를 가리지 않는다", () => {
    expect(같은조건({ per: { max: 15 }, roe: { min: 15 } }, { roe: { min: 15 }, per: { max: 15 } })).toBe(true);
    expect(같은조건({ per: { max: 15 } }, { per: { max: 16 } })).toBe(false);
    expect(같은조건({ per: { max: 15 } }, { per: { max: 15 }, roe: { min: 1 } })).toBe(false);
  });
});

describe("섹터 목록", () => {
  it("야후가 쓰지 않는 이름을 싣지 않는다", () => {
    const 야후 = new Set([
      "Technology", "Healthcare", "Financial Services", "Consumer Cyclical", "Industrials",
      "Communication Services", "Consumer Defensive", "Energy", "Basic Materials",
      "Real Estate", "Utilities",
    ]);
    for (const s of SECTORS) if (s.value) expect(야후.has(s.value), s.value).toBe(true);
  });
});
