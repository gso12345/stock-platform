/** 글에 붙이는 내 포트폴리오 — 서버에 보내는 사본. 수량과 평균단가는 함께 보이기로 골랐을 때만 보낸다. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const 보유 = vi.hoisted(() => ({ 줄: [] as Record<string, unknown>[], 시세: [] as unknown[] }));
vi.mock("@/hooks/usePortfolioItems", () => ({ use보유목록: () => ({ data: 보유.줄 }) }));
vi.mock("@/hooks/useWebSocket", () => ({ usePricesStream: () => {} }));
vi.mock("@/store/authStore", () => ({ useAuthStore: () => ({ isLoggedIn: true }) }));
vi.mock("@/api/stocks", () => ({
  dashboardApi: { getExchangeRate: () => Promise.resolve({ value: 1_000 }) },
  portfolioApi: { getPortfolios: () => Promise.resolve([{ id: 1, name: "연금" }]) },
  watchlistApi: { getPrices: () => Promise.resolve(보유.시세) },
}));
import { use공유포트폴리오 } from "../useSharedPortfolio";

const 줄 = (id: number, symbol: string, market: string, 덧: Record<string, unknown>) =>
  ({ id, portfolioId: 1, symbol, market, name: `${symbol} 이름`, inputExchangeRate: null, assetClass: null, ...덧 });
const 켜기 = async () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { result } = renderHook(() => use공유포트폴리오(true), {
    wrapper: ({ children }: { children: ReactNode }) => <QueryClientProvider client={qc}>{children}</QueryClientProvider>,
  });
  await waitFor(() => expect(result.current.liveExchangeRate).toBe(1_000));
  await waitFor(() => expect(qc.isFetching()).toBe(0));
  return result.current;
};
const 비중 = (것들: { symbol: string; weight?: number }[]) => 것들.map((x) => [x.symbol, Math.round((x.weight ?? 0) * 100)]);

beforeEach(() => {
  보유.줄 = [
    줄(1, "현금", "KR", { shares: 1, avgPrice: 100_000, currency: "KRW", assetClass: "현금" }),
    줄(2, "AAPL", "US", { shares: 2, avgPrice: 100, currency: "USD" }),
    줄(3, "005930", "KR", { shares: 10, avgPrice: 50_000, currency: "KRW" }),
  ];
  보유.시세 = [{ symbol: "AAPL", price: 150 }, { symbol: "005930", price: 60_000 }];
});

describe("사본", () => {
  it("지금 시세로 낸 비중 — 큰 것부터. 현금처럼 시세가 없으면 적어 둔 값으로", async () => {
    // 삼성 60만 · 애플 150×2×1,000=30만 · 현금 10만
    expect(비중((await 켜기()).사본(false))).toEqual([["005930", 60], ["AAPL", 30], ["현금", 10]]);
  });

  it("고르지 않으면 수량·평균단가·시세를 보내지 않는다", async () => {
    for (const x of (await 켜기()).사본(false)) {
      expect(Object.keys(x).sort()).toEqual(["asset_class", "market", "name", "symbol", "weight"]);
    }
  });

  it("함께 보이기로 고르면 수량과 단가까지", async () => {
    expect((await 켜기()).사본(true)[1]).toMatchObject({ symbol: "AAPL", shares: 2, avg_price: 100, currency: "USD", current_price: 150 });
  });

  it("쉰 종목이 넘으면 비중이 큰 쉰 개만 — 서버가 받는 만큼", async () => {
    보유.줄 = Array.from({ length: 60 }, (_, i) => 줄(i + 1, `S${i + 1}`, "KR", { shares: i + 1, avgPrice: 1_000, currency: "KRW" }));
    보유.시세 = [];
    const 보낼것 = (await 켜기()).사본(false);
    expect(보낼것).toHaveLength(50);
    expect([보낼것[0].symbol, 보낼것[49].symbol]).toEqual(["S60", "S11"]);
  });
});
