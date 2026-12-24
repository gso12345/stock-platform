/**
 * 투자 대가 보유는 투자의견 탭에 — 사용자: "투자대가보유를 투자의견쪽에 옮겨줘". 예전엔 차트 탭 맨 아래였다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const 가짜 = vi.hoisted(() => ({ 의견: vi.fn(), 대가: vi.fn() }));
vi.mock("@/api/stocks", () => ({ stocksApi: { getAnalyst: 가짜.의견, getForecasts: () => Promise.resolve({ annual: [], quarterly: [] }) } }));
vi.mock("@/api/gurus", async (원본) => ({ ...(await 원본<object>()), gurusApi: { holders: 가짜.대가 } }));

import 투자의견탭묶음 from "../AnalystTabContainer";
import { 코드만 } from "./stockDetailSource";
import { 화면원문 } from "@/test/screenSource";

const 본문 = 화면원문("pages/StockDetail.tsx");

function 그리기(isKR = false, symbol = "AAPL") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <투자의견탭묶음 market={isKR ? "KR" : "US"} symbol={symbol} isKR={isKR} isMobile={false}
          showKRW={false} setShowKRW={vi.fn()} exchangeRate={1400} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  가짜.의견.mockReset().mockResolvedValue({
    price_targets: { current: 200, mean: 245, high: 300, low: 180 },
    consensus: { strong_buy: 5, buy: 10, hold: 5, sell: 1, strong_sell: 0 },
    recent_reports: [{ firm: "모간스탠리", date: "2026-12-01", rating: "Buy", target_price: 250 }],
  });
  가짜.대가.mockReset().mockResolvedValue({
    symbol: "AAPL", basis_period: "2026-09-30", loaded: true, sold: [],
    holders: [{ id: "buffett", name: "워런 버핏", en: "b", firm: "버크셔", style: "", period: "2026-09-30", stale: false, weight: 24.9, change: "same" }],
  });
});

describe("서버가 아직 받는 중이면", () => {
  it("'자료가 없어요' 대신 불러오는 중 — 알아서 다시 물어 채운다", async () => {
    가짜.의견.mockReset()
      .mockResolvedValueOnce({ pending: true })
      .mockResolvedValue({ price_targets: { current: 200, mean: 245, high: 300, low: 180 } });
    그리기();
    await vi.waitFor(() => expect(가짜.의견).toHaveBeenCalledTimes(1));
    expect(await screen.findByRole("status", { name: /불러오는 중/ })).toBeInTheDocument();
    expect(screen.queryByText("투자의견 자료가 아직 없어요")).toBeNull();
    expect(await screen.findByText("$245.00", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(가짜.의견).toHaveBeenCalledTimes(2);
  });
});

describe("투자 대가 보유 — 투자의견 탭 안", () => {
  it("해외 종목이면 투자의견에 같이 선다 — 추정치 칸에는 없다", async () => {
    그리기();
    expect(await screen.findByRole("heading", { name: "투자 대가 보유" })).toBeInTheDocument();
    expect(가짜.대가).toHaveBeenCalledWith("AAPL");
    await userEvent.click(screen.getByRole("tab", { name: /컨센서스|추정/ }));
    expect(screen.queryByRole("heading", { name: "투자 대가 보유" })).toBeNull();
  });

  it("투자의견 자료가 없거나 못 받아도 대가는 보인다", async () => {
    가짜.의견.mockResolvedValue({ price_targets: null, consensus: null, recent_reports: [] });
    const { unmount } = 그리기();
    expect(await screen.findByText("투자의견 자료가 아직 없어요")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "투자 대가 보유" })).toBeInTheDocument();
    unmount();
    가짜.의견.mockRejectedValue(new Error("x"));
    그리기();
    // 못 받은 것은 한 번 더 물어 보고(1초) 말한다
    expect(await screen.findByRole("heading", { name: "투자 대가 보유" }, { timeout: 4000 })).toBeInTheDocument();
  });

  it("국내 종목은 묻지도 않는다(13F 는 미국 상장 주식만)", async () => {
    그리기(true, "005930");
    await screen.findAllByRole("tab");
    expect(가짜.대가).not.toHaveBeenCalled();
  });

  it("차트 탭에는 없다 — 투자의견 탭이 없는 미국 ETF 만 보유비중 탭에", () => {
    const 코드 = 코드만(본문);
    const 자리들 = [...코드.matchAll(/\{([^{}]*)<이종목대가 symbol=\{sym\} \/>/g)].map((m) => m[1]);
    expect(자리들).toHaveLength(1);
    expect(자리들[0]).toMatch(/mainTab === "holdings" && isETF && !isKR/);
  });
});
