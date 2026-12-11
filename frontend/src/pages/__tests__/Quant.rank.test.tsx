/**
 * 퀀트 비교 표의 등급 — 등급은 이제 **시장 안 순위**다(서버 quant_score.RANK_GRADES). 그 순위를 등급 칸에 같이
 * 적고, 등급 기준 도움말도 순위로 말한다. 등급을 안 매겼으면(지표가 적다) 까닭을 칸에 걸어 둔다.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

vi.mock("react-router-dom", async () => {
  const 실제 = await vi.importActual<any>("react-router-dom");
  return { ...실제, useNavigate: () => vi.fn() };
});

vi.mock("@/store/authStore", () => ({
  useAuthStore: (sel?: any) => {
    const s = { isLoggedIn: true, user: { id: 1 } };
    return sel ? sel(s) : s;
  },
}));

const 관심종목 = [{ id: 1, symbol: "AAPL", market: "US", name: "애플", folder_id: null },
                  { id: 2, symbol: "RIVN", market: "US", name: "리비안", folder_id: null }];
const 점수 = {
  items: [
    { symbol: "AAPL", market: "US", total_score: 66.2, grade: "A", rank_pct: 8.4,
      universe: { label: "미국 상장 주식", n: 4980 },
      factors: [{ key: "value", score: 30 }, { key: "quality", score: 90 }, { key: "momentum", score: 60 },
                { key: "growth", score: 70 }, { key: "risk", score: 65 }] },
    { symbol: "RIVN", market: "US", total_score: 31.0, grade: null, rank_pct: null,
      grade_note: "쓸 수 있는 지표가 적어 등급을 매기지 않았어요",
      factors: [{ key: "value", score: 0 }, { key: "momentum", score: 20 }] },
  ],
};

vi.mock("@/api/stocks", async (원본가져오기) => ({
  ...(await 원본가져오기<any>()),
  quantScoreApi: {
    getWeights: vi.fn(() => Promise.resolve({ weights: null, enabled_metrics: null })),
    compare: vi.fn(() => Promise.resolve(점수)),
  },
  watchlistApi: {
    getItems: vi.fn(() => Promise.resolve(관심종목)),
    getItemsWithCachedPrices: vi.fn(() => Promise.resolve(관심종목)),
    getPrices: vi.fn(() => Promise.resolve([])),
  },
  watchlistFolderApi: { getFolders: vi.fn(() => Promise.resolve([])) },
  portfolioApi: {
    getPortfolios: vi.fn(() => Promise.resolve([])),
    getItems: vi.fn(() => Promise.resolve([])),
  },
}));

vi.mock("@/utils/recentlyViewed", () => ({ getRecentlyViewed: () => [] }));

import Quant from "../Quant";

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter><Quant /></MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("퀀트 비교 표 — 등급은 시장 안 순위", () => {
  it("등급 칸에 상위 N% 를 같이 적는다", async () => {
    그리기();
    await screen.findByText("애플");
    expect(screen.getByText("상위 8.4%")).toBeInTheDocument();
  });

  it("등급을 안 매긴 종목은 '—' 이고 까닭을 칸에 건다", async () => {
    그리기();
    await screen.findByText("리비안");
    const 칸 = screen.getAllByTitle("쓸 수 있는 지표가 적어 등급을 매기지 않았어요");
    expect(칸).toHaveLength(1);
    expect(칸[0].textContent).toBe("—");
  });

  it("등급 기준 도움말도 순위로 말한다", async () => {
    const u = userEvent.setup();
    그리기();
    await screen.findByText("애플");
    await u.click(screen.getByRole("button", { name: "등급 기준 보기" }));
    expect(screen.getByText("상위 5% 안")).toBeInTheDocument();
    expect(screen.getByText("하위 5%")).toBeInTheDocument();
    expect(screen.queryByText("90 ~ 100점")).toBeNull();
  });
});
