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
    재무: { annual: [], quarterly: [] } as Record<string, unknown>,
  };
});

vi.mock("@/api/stocks", () => ({
  stocksApi: {
    getMetricsHistory: () => Promise.resolve(가짜.이력),
    getFundamentals: () => Promise.resolve({}),
    getForecasts: () => { 가짜.불림.전망++; return Promise.resolve(가짜.전망); },
  },
  financialsApi: { get: () => Promise.resolve(가짜.재무) },
}));
vi.mock("@/api/valuation", () => ({ valuationApi: { get: () => new Promise(() => {}) } }));

import 재무탭묶음 from "../FinancialTabContainer";

function 그리기({ isKR = true, symbol = "005930", setShowKRW = vi.fn() } = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <재무탭묶음 market={isKR ? "KR" : "US"} symbol={symbol} isKR={isKR} isMobile={false} d={{ price: 6000 }}
        showKRW={false} setShowKRW={setShowKRW} exchangeRate={1400} />
    </QueryClientProvider>,
  );
}

/** 표 머리의 해들 */
const 표머리 = () => screen.getAllByRole("columnheader").map((th) => th.textContent?.trim()).filter((t) => t && t !== "지표");

beforeEach(() => {
  localStorage.clear();
  가짜.불림.전망 = 0;
  가짜.재무 = { annual: [], quarterly: [] };
});

describe("연도 고르기", () => {
  it("처음·끝을 고르면 표가 그 해만 — 기본 지표에서도", async () => {
    그리기();
    const 줄 = await screen.findByTestId("연도범위");
    await waitFor(() => expect(표머리()).toEqual(["2021", "2022", "2023", "2024", "2025", "2026E"]));
    // 예상 해는 표 머리·그래프와 같은 글('2026E') · 이름표나 '6/6개 보는 중' 같은 글은 없다(한 줄에 들어가게)
    expect(within(within(줄).getByLabelText("끝 해")).getByText("2026E")).toBeTruthy();
    expect(줄.textContent).not.toMatch(/보는 중|연도/);

    fireEvent.change(within(줄).getByLabelText("처음 해"), { target: { value: "2023" } });
    fireEvent.change(within(줄).getByLabelText("끝 해"), { target: { value: "2025" } });
    expect(표머리()).toEqual(["2023", "2024", "2025"]);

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

describe("연도 고르기와 원화환산이 한 줄에", () => {
  /* 사용자: "재무제표에서 연도선택과 원화환산 버튼 1줄로 오도록 해줘" */
  it("해외 — 같은 줄 오른쪽 끝에 단추 하나, 눌러서 바꾼다", async () => {
    const setShowKRW = vi.fn();
    그리기({ isKR: false, symbol: "AAPL", setShowKRW });
    const 줄 = await screen.findByTestId("연도범위");
    await waitFor(() => expect(within(줄).getByLabelText("처음 해")).toBeTruthy());
    const 단추들 = screen.getAllByRole("button", { name: "₩ 원화환산" });
    expect(단추들).toHaveLength(1);
    expect(줄.contains(단추들[0])).toBe(true);
    expect(단추들[0].className).toMatch(/\bml-auto\b/);
    fireEvent.click(단추들[0]);
    expect(setShowKRW).toHaveBeenCalled();
  });

  it("국내 — 원화 단추가 없다", async () => {
    그리기();
    await screen.findByTestId("연도범위");
    expect(screen.queryByRole("button", { name: /원화환산/ })).toBeNull();
  });
});

describe("달러로 장부를 쓰지 않는 회사", () => {
  it("TSMC — 어느 돈을 바꾼 값인지 표 밑에 한 줄. 금액이 없는 항목에는 안 적는다", async () => {
    가짜.재무 = { annual: [{ period: "2025-12-31", revenue: 114e9 }], quarterly: [], fin_fx: "TWD" };
    그리기({ isKR: false, symbol: "TSM" });
    expect((await screen.findByTestId("장부돈")).textContent).toBe("대만 달러 장부를 지금 환율로 바꾼 값이에요");
    expect(screen.getByTestId("연도범위").contains(screen.getByTestId("장부돈"))).toBe(false);   // 연도·원화 줄은 한 줄로
    for (const 항목 of ["수익성", "재무건전성"]) {
      fireEvent.click(screen.getByRole("tab", { name: 항목 }));
      expect(screen.queryByTestId("장부돈")).toBeNull();
    }
    fireEvent.click(screen.getByRole("tab", { name: "현금흐름" }));
    expect(screen.getByTestId("장부돈")).toBeTruthy();
  });

  it("달러 회사에는 없다", async () => {
    가짜.재무 = { annual: [{ period: "2025-12-31", revenue: 416e9 }], quarterly: [], fin_fx: null };
    그리기({ isKR: false, symbol: "AAPL" });
    await waitFor(() => expect(표머리()).toContain("2026E"));
    expect(screen.queryByTestId("장부돈")).toBeNull();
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
