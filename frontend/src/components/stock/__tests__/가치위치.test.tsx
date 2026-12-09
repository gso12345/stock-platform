/**
 * 가치 위치 — 주가예측 메뉴를 지우며 종목 상세(재무제표 → 밸류에이션)로 옮긴 카드(사용자: "주가예측메뉴 완전히 삭제(가치
 * 위치 기능만 종목상세탭에 추가)"). 지금 PER·PBR 이 이 종목의 지난날 가운데 어디쯤인지 — 예측이 아니라고 늘 같이 말한다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

vi.mock("@/api/valuation", () => ({ valuationApi: { get: vi.fn() } }));

import 가치위치 from "../가치위치";
import 재무제표탭 from "../FinancialTab";
import { valuationApi, type 가치위치 as 가치위치자료, type 가치자리 } from "@/api/valuation";
import type { Market } from "@/types";

const api = vi.mocked(valuationApi);

const 가치자리값 = (덧: Partial<Extract<가치자리, { why: null }>> = {}): 가치자리 => ({
  now: 9.33, why: null, below: 0.2312, vs_median: 0.85,
  cheapest: { date: "2024-11-14", vs_now: 0.7 }, priciest: { date: "2023-07-03", vs_now: 1.6 },
  from: "2023-03-31", days: 902, excluded: [], basis: { kind: "ttm", end: "2026-06-30" },
  ...덧,
});

const 가치가짜 = (덧: Partial<가치위치자료> = {}): 가치위치자료 => ({
  symbol: "005930", market: "KR", as_of: "2026-11-10",
  per: 가치자리값(),
  pbr: 가치자리값({ now: 2.42, below: 0.8, vs_median: 1.31, cheapest: { date: "2024-01-23", vs_now: 0.62 },
    priciest: { date: "2026-10-30", vs_now: 1.05 }, basis: { kind: "quarter", end: "2026-06-30" } }),
  ...덧,
});

function 감싸기(아이: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{아이}</QueryClientProvider>);
}
const 그리기 = (market: Market = "KR", symbol = "005930") => 감싸기(<가치위치 market={market} symbol={symbol} />);
const 카드 = () => screen.getByRole("region", { name: "가치 위치" });

beforeEach(() => {
  vi.clearAllMocks();
  api.get.mockImplementation(async (market, symbol) => 가치가짜({ market, symbol }));
});

describe("가치 위치 카드", () => {
  it("막대 아래 가장 쌀 때·가운데·가장 비쌀 때의 배수(사용자: \"몇이었는지도 표시해줘\")", async () => {
    그리기();
    /* PER 9.33 — 쌀 때 ×0.7, 가운데 ÷0.85, 비쌀 때 ×1.6 · PBR 2.42 — ×0.62, ÷1.31, ×1.05 */
    const per = await screen.findByTestId("가치-per-끝값");
    expect(per).toHaveTextContent("가장 쌀 때6.5배");
    expect(per).toHaveTextContent("가운데11.0배");
    expect(per).toHaveTextContent("가장 비쌀 때14.9배");
    const pbr = screen.getByTestId("가치-pbr-끝값");
    expect(pbr).toHaveTextContent("가장 쌀 때1.50배");
    expect(pbr).toHaveTextContent("가운데1.85배");
    expect(pbr).toHaveTextContent("가장 비쌀 때2.54배");
  });

  it("공식 값이 없으면 배수는 안 적는다 — 이름만", async () => {
    api.get.mockResolvedValue(가치가짜({ per: 가치자리값({ now: null }) }));
    그리기();
    const per = await screen.findByTestId("가치-per-끝값");
    expect(per.textContent).toBe("가장 쌀 때가운데가장 비쌀 때");
  });

  it("공식 PER·PBR, 지난날 가운데 지금보다 쌌던 날, 가운데 값과 견줌, 가장 쌌던·비쌌던 날, 쓴 실적", async () => {
    그리기();
    const per = await screen.findByTestId("가치-per");
    expect(api.get).toHaveBeenCalledWith("KR", "005930");
    expect(api.get).toHaveBeenCalledTimes(1);
    expect(per).toHaveTextContent("PER (주가 ÷ 순이익)9.3배");
    expect(per).toHaveTextContent("지난 3년 7개월 동안 지금보다 쌌던 날 23%");
    expect(per).toHaveTextContent("지난날의 가운데 값보다 15% 낮아요");
    expect(per).toHaveTextContent("가장 쌌던 날 2024년 11월 14일 · 지금보다 30% 낮았어요");
    expect(per).toHaveTextContent("가장 비쌌던 날 2023년 7월 3일 · 지금보다 60% 높았어요");
    expect(per).toHaveTextContent("지금은 2026년 6월까지 4분기 순이익으로 셈했어요");
    expect(per).not.toHaveTextContent("뺐어요");
    const 막대 = within(per).getByRole("img");
    expect(막대).toHaveAccessibleName("PER 위치 — 왼쪽 끝이 지난 3년 7개월 가운데 가장 쌌던 날, 오른쪽 끝이 가장 비쌌던 날. 지금보다 쌌던 날 23%");
    expect(parseFloat(within(막대).getByText("▼").style.left)).toBeCloseTo(23.12, 6);
    const pbr = screen.getByTestId("가치-pbr");
    expect(pbr).toHaveTextContent("PBR (주가 ÷ 순자산)2.42배");
    expect(pbr).toHaveTextContent("지금보다 쌌던 날 80%");
    expect(pbr).toHaveTextContent("지난날의 가운데 값보다 31% 높아요");
    expect(pbr).toHaveTextContent("지금은 2026년 6월 말 순자산으로 셈했어요");
    expect(카드()).toHaveTextContent("예측이 아니에요 — 싸 보인다고 오르고, 비싸 보인다고 내리는 것은 아니에요");
  });

  it("끝이면 가장 싸다·비싸다고 — 삼각은 막대 안에 들인다", async () => {
    api.get.mockResolvedValue(가치가짜({
      per: 가치자리값({ below: 0, vs_median: 0.5 }), pbr: 가치자리값({ now: 0.6, below: 1, vs_median: 2.4 }),
    }));
    그리기();
    const per = await screen.findByTestId("가치-per");
    expect(per).toHaveTextContent("지난 3년 7개월 동안 지금이 가장 싸요");
    expect(within(per).getByText("▼")).toHaveStyle({ left: "1.5%" });
    const pbr = screen.getByTestId("가치-pbr");
    expect(pbr).toHaveTextContent("지금이 가장 비싸요");
    expect(pbr).toHaveTextContent("지난날의 가운데 값의 2.4배예요");
    expect(within(pbr).getByText("▼")).toHaveStyle({ left: "98.5%" });
  });

  it("셀 수 없으면 까닭을 — 지금 적자면 PER 은 까닭만(공식 값도 없으면 —), PBR 은 그대로", async () => {
    api.get.mockResolvedValue(가치가짜({ per: { now: null, why: "loss" } }));
    그리기();
    const per = await screen.findByTestId("가치-per");
    expect(per).toHaveTextContent("PER (주가 ÷ 순이익)—");
    expect(per).toHaveTextContent("최근 1년 순이익이 적자라 위치를 셀 수 없어요");
    expect(within(per).queryByRole("img")).toBeNull();
    expect(screen.getByTestId("가치-pbr")).toHaveTextContent("지금보다 쌌던 날 80%");
  });

  it.each([
    ["deficit", "순자산이 0 이하(자본잠식)라 위치를 셀 수 없어요"],
    ["short", "실적을 안 날이 1년이 안 돼 위치를 셀 수 없어요"],
    ["nodata", "실적 자료를 받지 못해 위치를 셀 수 없어요"],
  ] as const)("까닭 %s", async (까닭, 글) => {
    api.get.mockResolvedValue(가치가짜({ pbr: { now: 3.1, why: 까닭 } }));
    그리기();
    const pbr = await screen.findByTestId("가치-pbr");
    expect(pbr).toHaveTextContent(글);
    expect(pbr).toHaveTextContent("3.10배");
  });

  it("적자·자본잠식이라 뺀 동안을 알려 준다 — 연간 실적이면 결산이라고", async () => {
    api.get.mockResolvedValue(가치가짜({
      per: 가치자리값({ excluded: [{ from: "2024-04-01", to: "2025-03-28" }], basis: { kind: "annual", end: "2025-12-31" } }),
    }));
    그리기();
    expect(await screen.findByTestId("가치-per")).toHaveTextContent(
      "지금은 2025년 12월 결산 연간 순이익으로 셈했어요 · 적자였던 2024년 4월 ~ 2025년 3월은 뺐어요");
  });

  it("기준일이 없으면 오늘까지로 기간을 센다", async () => {
    vi.useFakeTimers({ now: new Date("2026-11-11T03:00:00Z"), toFake: ["Date"] });
    try {
      api.get.mockResolvedValue(가치가짜({ as_of: null }));
      그리기();
      expect(await screen.findByTestId("가치-per")).toHaveTextContent("지난 3년 7개월 동안");
    } finally {
      vi.useRealTimers();
    }
  });

  it("묻는 동안은 자리만, 못 받으면 카드 안에서 다시", async () => {
    api.get.mockImplementation(() => new Promise(() => {}));
    그리기();
    expect(await screen.findByLabelText("가치 위치를 셈하는 중")).toHaveAttribute("aria-busy", "true");
    cleanup();
    api.get.mockRejectedValueOnce({ response: { status: 500 } }).mockResolvedValue(가치가짜());
    그리기();
    await userEvent.click(await within(await screen.findByRole("region", { name: "가치 위치" })).findByRole("button", { name: /다시 시도/ }));
    expect(await screen.findByTestId("가치-per")).toHaveTextContent("지금보다 쌌던 날 23%");
  });

  it("ETF 는 묻지 않고 카드도 없다", async () => {
    그리기("ETF", "SPY");
    expect(screen.queryByRole("region", { name: "가치 위치" })).toBeNull();
    expect(api.get).not.toHaveBeenCalled();
  });
});

describe("종목 상세 — 재무제표 → 밸류에이션에만", () => {
  function 재무(finSubTab: string, market: Market = "KR", allYears: string[] = []) {
    return 감싸기(
      <재무제표탭 customMetricKeys={[]} d={{ market_cap: 4e14 }} exchangeRate={1400} finPeriod="annual" finSubTab={finSubTab}
        finTabData={{ mh: [], dEnhanced: { per: 9.33, pbr: 2.42 }, mhYears: allYears, allYears, getVal: () => 1 }}
        financials={{ annual: [], quarterly: [] }} isKR={market === "KR"} isMobile={false} loadingFin={false}
        market={market} symbol="005930" selectedMetric="revenue"
        setFinPeriod={vi.fn()} setSelectedMetric={vi.fn()} setShowCustomSelector={vi.fn()} setShowKRW={vi.fn()}
        showCustomSelector={false} showKRW={false} updateCustomMetricKeys={vi.fn()} />,
    );
  }

  it("밸류에이션 칸의 연도별 표 밑에 — 그 종목으로 묻는다(사용자: \"가치위치를 표 밑에 해줘\")", async () => {
    재무("valuation", "KR", ["2024", "2025"]);
    expect(await screen.findByTestId("가치-per")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("KR", "005930");
    const 현재 = screen.getByText("PER(현재)");
    const 표 = screen.getByRole("table");
    expect(within(표).getByText("BPS")).toBeInTheDocument();
    expect(현재.compareDocumentPosition(카드()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(표.compareDocumentPosition(카드()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it.each(["basic", "income", "profitability", "health", "cashflow"])("다른 칸(%s)에서는 묻지 않는다", (칸) => {
    재무(칸);
    expect(screen.queryByRole("region", { name: "가치 위치" })).toBeNull();
    expect(api.get).not.toHaveBeenCalled();
  });
});
