/**
 * 처음 여는 종목의 재무제표 — 서버가 아직 받는 중이면 빈 표로 끝내지 않는다.
 *
 * 아무도 안 연 종목을 열면 서버가 그때 야후에 묻는다. 늦으면 있는 것만 먼저 주고(pending) 뒤에서 마저 받는데, 화면은
 * 그것을 다 온 것으로 알아 '자료가 없어요' 를 15분 동안 두었다. 새로고침하면 나왔다(운영 점검에서 봤다).
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const 가짜 = vi.hoisted(() => ({ 재무: vi.fn(), 지표: vi.fn(), 이력: vi.fn() }));

vi.mock("@/api/stocks", () => ({
  stocksApi: {
    getMetricsHistory: 가짜.이력,
    getFundamentals: 가짜.지표,
    getForecasts: () => Promise.resolve({ annual: [], quarterly: [] }),
  },
  financialsApi: { get: 가짜.재무 },
}));
vi.mock("@/api/valuation", () => ({ valuationApi: { get: () => new Promise(() => {}) } }));

import 재무탭묶음 from "../FinancialTabContainer";
import { 덜온답_주기, 덜온답_횟수 } from "@/utils/refetch";

const 연간 = [2023, 2024, 2025].map((y, i) => ({
  period: `${y}-12-31`, revenue: (i + 1) * 100e8, op_income: (i + 1) * 10e8, net_income: (i + 1) * 8e8,
}));
const 빈답 = { annual: [], quarterly: [] };

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <재무탭묶음 market="US" symbol="ONON" isKR={false} isMobile={false} d={{ price: 60 }}
        showKRW={false} setShowKRW={vi.fn()} exchangeRate={1400} />
    </QueryClientProvider>,
  );
}

const 지나기 = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };
const 받는중 = () => screen.queryAllByRole("status", { name: /불러오는 중/ }).length > 0;
const 없다는글 = () => screen.queryAllByText(/자료가 없어요|자료가 아직 없어요/).length > 0;
const 표머리 = () => screen.queryAllByRole("columnheader").map((th) => th.textContent?.trim());

beforeEach(() => {
  vi.useFakeTimers();
  localStorage.clear();
  가짜.재무.mockReset();
  가짜.지표.mockReset().mockResolvedValue({ per: 40 });
  가짜.이력.mockReset().mockResolvedValue(빈답);
});
afterEach(() => { vi.useRealTimers(); });

describe("서버가 아직 받는 중이라며 빈 재무제표를 줬을 때", () => {
  it("'자료 없음' 대신 불러오는 중 — 곧 다시 물어 새로고침 없이 채운다", async () => {
    가짜.재무.mockResolvedValueOnce({ ...빈답, pending: true }).mockResolvedValue({ annual: 연간, quarterly: [] });
    그리기();
    await 지나기(50);
    expect(가짜.재무).toHaveBeenCalledTimes(1);
    expect(받는중()).toBe(true);
    expect(없다는글()).toBe(false);

    await 지나기(덜온답_주기);
    expect(가짜.재무).toHaveBeenCalledTimes(2);
    expect(표머리()).toEqual(expect.arrayContaining(["2023", "2024", "2025"]));

    await 지나기(60_000);                                        // 다 왔다 — 더 안 묻는다
    expect(가짜.재무).toHaveBeenCalledTimes(2);
  });

  it("공시 일괄 자료라도 먼저 왔으면 그것을 보이고, 뒤에서 마저 받아 바꾼다", async () => {
    가짜.재무
      .mockResolvedValueOnce({ annual: 연간.slice(1), quarterly: [], source: "SEC", pending: true })
      .mockResolvedValue({ annual: 연간, quarterly: [] });
    그리기();
    await 지나기(50);
    expect(표머리()).toEqual(expect.arrayContaining(["2024", "2025"]));
    expect(표머리()).not.toContain("2023");
    await 지나기(덜온답_주기);
    expect(표머리()).toEqual(expect.arrayContaining(["2023", "2024", "2025"]));
  });

  it("끝내 안 오면 뼈대를 걷고 '없다' 고 한다 — 끝없이 돌지 않는다", async () => {
    가짜.재무.mockResolvedValue({ ...빈답, pending: true });
    그리기();
    await 지나기(50);
    expect(받는중()).toBe(true);
    await 지나기(덜온답_주기 * (덜온답_횟수 + 2));
    expect(가짜.재무).toHaveBeenCalledTimes(덜온답_횟수 + 1);
    expect(받는중()).toBe(false);
    expect(없다는글()).toBe(true);
    await 지나기(120_000);
    expect(가짜.재무).toHaveBeenCalledTimes(덜온답_횟수 + 1);
  });
});

describe("다 온 답이면 예전과 같다", () => {
  it("재무제표가 원래 없는 종목은 바로 '없다' 고 하고 다시 안 묻는다", async () => {
    가짜.재무.mockResolvedValue(빈답);
    그리기();
    await 지나기(50);
    expect(없다는글()).toBe(true);
    expect(받는중()).toBe(false);
    await 지나기(120_000);
    expect(가짜.재무).toHaveBeenCalledTimes(1);
  });

  it("투자지표도 받는 중이면 다시 묻는다", async () => {
    가짜.재무.mockResolvedValue({ annual: 연간, quarterly: [] });
    가짜.지표.mockReset().mockResolvedValueOnce({ pending: true }).mockResolvedValue({ per: 40 });
    그리기();
    await 지나기(50);
    expect(가짜.지표).toHaveBeenCalledTimes(1);
    await 지나기(덜온답_주기);
    expect(가짜.지표).toHaveBeenCalledTimes(2);
    await 지나기(60_000);
    expect(가짜.지표).toHaveBeenCalledTimes(2);
  });
});
