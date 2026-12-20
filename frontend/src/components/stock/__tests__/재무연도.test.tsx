/**
 * 재무 탭 — 연도 고르기·선행PER·예상 열.
 *
 * 사용자: "선행 PER은 과거 자료가 없는 거야? 사용자설정에서 선행PER이 안나와서 허전해 / 예상 매출액나오는 건 좋은데
 * 다른 지표는 없어서 허전해. 재무제표 연도설정 가능하도록 만들어줘"
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, within, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const 가짜 = vi.hoisted(() => {
  const 연간 = [2021, 2022, 2023, 2024, 2025].map((y, i) => ({
    period: `${y}-12-31`, revenue: (i + 1) * 100e8, op_income: (i + 1) * 10e8, net_income: (i + 1) * 8e8,
    eps: (i + 1) * 100, per: 10, period_close: (i + 1) * 1000,
  }));
  return {
    이력: { annual: 연간, quarterly: [] },
    전망: {
      annual: [{ period: "2026", type: "forecast", source: "naver", revenue_est: 900e8, op_income_est: 120e8,
                 net_income_est: 90e8, eps_est: 800, per_est: 7.5, pbr_est: 1.1, roe_est: 12.3, op_margin_est: 13.3 }],
      quarterly: [],
    },
    불림: { 전망: 0 },
  };
});

vi.mock("@/api/stocks", () => ({
  stocksApi: {
    getMetricsHistory: () => Promise.resolve(가짜.이력),
    getFundamentals: () => Promise.resolve({}),
    getForecasts: () => { 가짜.불림.전망++; return Promise.resolve(가짜.전망); },
  },
  financialsApi: { get: () => Promise.resolve({ annual: [], quarterly: [] }) },
}));
vi.mock("@/api/valuation", () => ({ valuationApi: { get: () => new Promise(() => {}) } }));

import 재무탭묶음 from "../재무탭묶음";

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <재무탭묶음 market="KR" symbol="005930" isKR isMobile={false} d={{ price: 6000 }}
        showKRW={false} setShowKRW={vi.fn()} exchangeRate={1400} />
    </QueryClientProvider>,
  );
}

/** 표 머리의 해들 */
const 표머리 = () => screen.getAllByRole("columnheader").map((th) => th.textContent?.trim()).filter((t) => t && t !== "지표");

beforeEach(() => {
  localStorage.clear();
  가짜.불림.전망 = 0;
});

describe("연도 고르기", () => {
  it("처음·끝을 고르면 표가 그 해만 — 기본 지표에서도", async () => {
    그리기();
    const 줄 = await screen.findByTestId("연도범위");
    await waitFor(() => expect(표머리()).toEqual(["2021", "2022", "2023", "2024", "2025", "2026E"]));
    expect(within(줄).getByText("6/6개 보는 중")).toBeTruthy();
    // 예상 해는 고르는 칸에서 '(예상)' 으로
    expect(within(within(줄).getByLabelText("끝 해")).getByText("2026(예상)")).toBeTruthy();

    fireEvent.change(within(줄).getByLabelText("처음 해"), { target: { value: "2023" } });
    fireEvent.change(within(줄).getByLabelText("끝 해"), { target: { value: "2025" } });
    expect(표머리()).toEqual(["2023", "2024", "2025"]);
    expect(within(줄).getByText("3/6개 보는 중")).toBeTruthy();

    fireEvent.click(within(줄).getByRole("button", { name: "전체" }));
    expect(표머리()).toHaveLength(6);
    expect(within(줄).queryByRole("button", { name: "전체" })).toBeNull();
  });

  it("고른 것은 이 기기에 남아 다시 열어도(다른 종목이어도) 그대로", async () => {
    const { unmount } = 그리기();
    const 줄 = await screen.findByTestId("연도범위");
    await waitFor(() => expect(표머리()).toHaveLength(6));
    fireEvent.change(within(줄).getByLabelText("처음 해"), { target: { value: "2024" } });
    expect(JSON.parse(localStorage.getItem("내자산:재무연도:annual")!)).toEqual({ 시작: "2024", 끝: null });
    unmount();
    그리기();
    await waitFor(() => expect(표머리()).toEqual(["2024", "2025", "2026E"]));
  });

  it("담긴 것이 망가졌으면 전체로", async () => {
    localStorage.setItem("내자산:재무연도:annual", JSON.stringify({ 시작: 2024, 끝: { x: 1 } }));
    그리기();
    await waitFor(() => expect(표머리()).toHaveLength(6));
  });
});

describe("예상 열·선행PER", () => {
  it("기본 지표에서도 컨센서스를 받아 예상 열을 채운다 — 영업이익·이익률까지", async () => {
    그리기();
    await waitFor(() => expect(표머리()).toContain("2026E"));
    expect(가짜.불림.전망).toBeGreaterThan(0);
    const 영업이익줄 = screen.getByText("영업이익", { selector: "td, th, span" }).closest("tr")!;
    const 칸들 = within(영업이익줄).getAllByRole("cell");
    expect(칸들[칸들.length - 1].textContent).not.toBe("—");
  });

  it("밸류에이션 — 선행PER 줄에 지난 해 값, 밑에 셈 설명", async () => {
    그리기();
    fireEvent.click(await screen.findByRole("tab", { name: "밸류에이션" }));
    await waitFor(() => expect(표머리()).toContain("2026E"));
    const 줄 = screen.getByText("선행PER", { selector: "td, th, span" }).closest("tr")!;
    const 칸들 = within(줄).getAllByRole("cell").slice(1).map((c) => c.textContent);
    // 2021 말 주가 1000 ÷ 2022 EPS 200 = 5배 … 2025 말 5000 ÷ 2026 예상 800 = 6.25배, 2026E = 지금 6000 ÷ 800 = 7.5배
    expect(칸들[0]).toMatch(/^5(\.00)?배$/);
    expect(칸들[4]).toMatch(/^6\.25배$/);
    expect(칸들[5]).toMatch(/^7\.5(0)?배$/);
    expect(screen.getByTestId("선행PER설명").textContent).toContain("다음 해 EPS");
  });
});
