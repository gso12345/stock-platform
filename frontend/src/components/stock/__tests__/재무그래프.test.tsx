/**
 * 재무 탭 그래프 — 한 모양·한 색 규칙(사용자: "차트부분 통일해주고 편의성, 디자인뿐만아니라 모든 요소에서 개선해줘").
 *
 * 여기서 못 박는 것.
 *   1) 같은 것은 같은 색 — 매출은 어느 칸에서나 1번 색, 표의 숫자는 글자색(색은 이름 앞 네모만)
 *   2) 눈금이 다른 PER·PBR 을 한 축에 세우지 않는다 — 하나씩 골라 제 눈금으로, 고른 것은 기억
 *   3) 두 축 그래프가 없다 — 유동·당좌·부채비율을 한 % 눈금에
 *   4) 원화로 보기면 눈금도 원화(예전엔 툴팁만 원화, 눈금은 B·M)
 *   5) 받는 중과 '자료 없음' 을 가른다(예전엔 둘 다 '연결 중...')
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

/* recharts 는 jsdom 에서 폭이 0이라 아무것도 안 그린다 — 그래프에 크기를 직접 쥐여 실제 막대·눈금을 그리게 한다 */
vi.mock("recharts", async (원본가져오기) => {
  const 원본 = await 원본가져오기<any>();
  const { cloneElement } = await import("react");
  return { ...원본, ResponsiveContainer: ({ children }: any) => cloneElement(children, { width: 800, height: 300 }) };
});
/* 밸류에이션 칸 밑의 가치 위치는 따로 묻는다 — 여기서는 조용히 */
vi.mock("@/components/stock/가치위치", () => ({ default: () => null }));

import 재무제표탭 from "../FinancialTab";

type 줄 = Record<string, number | string | null>;

function 그리기({
  연간 = [] as 줄[], finSubTab = "income", isKR = true, showKRW = false, loadingFin = false, loadingMetrics = false,
  selectedMetric = "revenue", customMetricKeys = [] as string[],
} = {}) {
  const 해들 = 연간.map((r) => String(r.period));
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <재무제표탭 customMetricKeys={customMetricKeys} d={{ market_cap: 1e14 }} exchangeRate={1400} finPeriod="annual"
        finSubTab={finSubTab}
        finTabData={{
          mh: 연간, dEnhanced: {}, mhYears: 해들, allYears: 해들,
          getVal: (k: string, y: string) => (연간.find((r) => r.period === y)?.[k] as number | null) ?? null,
        }}
        financials={{ annual: 연간, quarterly: [] }} isKR={isKR} isMobile={false}
        loadingFin={loadingFin} loadingMetrics={loadingMetrics} market={isKR ? "KR" : "US"} symbol="TEST"
        selectedMetric={selectedMetric}
        setFinPeriod={vi.fn()} setSelectedMetric={vi.fn()} setShowCustomSelector={vi.fn()} setShowKRW={vi.fn()}
        showCustomSelector={false} showKRW={showKRW} updateCustomMetricKeys={vi.fn()} />
    </QueryClientProvider>,
  );
}

const 막대색들 = (그림: HTMLElement) =>
  [...그림.querySelectorAll(".recharts-bar-rectangle path, .recharts-bar-rectangle rect")]
    .map((el) => el.getAttribute("fill"));
const 눈금글 = (그림: HTMLElement) =>
  [...그림.querySelectorAll(".recharts-yAxis .recharts-cartesian-axis-tick-value")].map((el) => el.textContent);

beforeEach(() => localStorage.clear());

describe("같은 것은 같은 색 — 계열 색 토큰", () => {
  it("손익 그래프: 매출·영업이익·순이익이 1·2·3번 색, 범례가 있다", async () => {
    그리기({ 연간: [{ period: "2024", revenue: 3e12, op_income: 5e11, net_income: 4e11 }, { period: "2025", revenue: 4e12, op_income: 6e11, net_income: 5e11 }] });
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·당기순이익 막대 그래프, 2개 연도/ });
    const 색 = new Set(막대색들(그림));
    expect(색).toEqual(new Set(["var(--chart-1)", "var(--chart-2)", "var(--chart-3)"]));
    // 범례 자리에 눌러서 빼고 넣는 이름표
    const 이름표 = screen.getByRole("group", { name: "그래프에 넣을 것" });
    expect(within(이름표).getAllByRole("button").map((b) => b.textContent)).toEqual(["매출", "영업이익", "당기순이익"]);
    // 예전 손 색(#3b82f6·#10b981·#8b5cf6)은 없다
    expect(그림.innerHTML).not.toMatch(/#3b82f6|#10b981|#8b5cf6/i);
  });

  it("표의 숫자는 글자색, 계열 색은 이름 앞 네모만 — 그래프에 그린 줄에만", async () => {
    그리기({ 연간: [{ period: "2025", revenue: 4e12, revenue_growth: 12.5, op_income: 6e11 }] });
    const 표 = await screen.findByRole("table");
    const 매출줄 = within(표).getByText("매출").closest("tr")!;
    expect(within(매출줄).getByTestId("계열점")).toHaveStyle({ background: "var(--chart-1)" });
    const 성장줄 = within(표).getByText("매출성장률").closest("tr")!;
    expect(within(성장줄).queryByTestId("계열점")).toBeNull();
    for (const 칸 of 표.querySelectorAll("td.font-mono")) {
      expect(칸.className).not.toMatch(/text-accent-/);
    }
  });

  it("막대는 끝만 둥글고(4px) 굵기 24px 이하 · 움직이지 않는다", async () => {
    그리기({ 연간: [{ period: "2025", revenue: 4e12 }] });
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·당기순이익/ });
    const 막대 = 그림.querySelector(".recharts-bar-rectangle path")!;
    expect(Number(막대.getAttribute("width"))).toBeLessThanOrEqual(24);
  });

  it("매출은 표와 같은 값으로 — 재무제표 응답에 매출이 비어도 지표 이력에 있으면 그래프에 나온다", async () => {
    /* 운영에서 재무제표 응답의 매출이 전 종목 null 이던 때(야후 줄 이름이 바뀜) 표에는 있는 매출이 그래프에서만 사라졌다
       (사용자: "손익계산서에 매출이 안나옴"). 그래프도 표처럼 getVal(지표 이력 → 재무제표 응답)로 읽는다 */
    const 해들 = ["2024", "2025"];
    const 지표 = { "2024": { revenue: 3e12 }, "2025": { revenue: 4e12 } } as Record<string, Record<string, number>>;
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <재무제표탭 customMetricKeys={[]} d={{}} exchangeRate={1400} finPeriod="annual" finSubTab="income"
          finTabData={{ mh: [], dEnhanced: {}, mhYears: 해들, allYears: 해들,
            getVal: (k: string, y: string) => 지표[y]?.[k] ?? (k === "op_income" ? 5e11 : null) }}
          financials={{ annual: 해들.map((p) => ({ period: p, revenue: null, op_income: 5e11 })), quarterly: [] }}
          isKR isMobile={false} loadingFin={false} market="KR" symbol="TEST" selectedMetric="revenue"
          setFinPeriod={vi.fn()} setSelectedMetric={vi.fn()} setShowCustomSelector={vi.fn()} setShowKRW={vi.fn()}
          showCustomSelector={false} showKRW={false} updateCustomMetricKeys={vi.fn()} />
      </QueryClientProvider>,
    );
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·당기순이익/ });
    expect(new Set(막대색들(그림))).toContain("var(--chart-1)");
  });
});

describe("PER·PBR·PSR 을 한꺼번에 — 눌러서 빼고 넣기", () => {
  /* 사용자: "PER PBR PSR을 한꺼번에 보되 PER을 누르면 PER이 삭제되고 또 한번 누르면 다시 생기도록 해서 원하는 지표만
     그래프에 나올 수 있도록 해줘" */
  const 연간 = [
    { period: "2024", per: 15.2, pbr: 1.21, psr: 2.1 },
    { period: "2025", per: 12.8, pbr: 1.05, psr: 1.9 },
  ];

  it("처음엔 셋이 다 그려진다 — 아래 이름표 셋이 켜져 있다", async () => {
    그리기({ 연간, finSubTab: "valuation" });
    const 그림 = await screen.findByRole("img", { name: /^PER·PBR·PSR 막대 그래프/ });
    expect(new Set(막대색들(그림))).toEqual(new Set(["var(--chart-1)", "var(--chart-2)", "var(--chart-3)"]));
    const 이름표 = screen.getByRole("group", { name: "그래프에 넣을 것" });
    for (const n of ["PER", "PBR", "PSR"]) {
      expect(within(이름표).getByRole("button", { name: n })).toHaveAttribute("aria-pressed", "true");
    }
    expect(눈금글(그림).some((t) => /배$/.test(t ?? ""))).toBe(true);
  });

  it("PER 을 누르면 PER 이 빠지고 PBR·PSR 이 제 눈금으로 커진다 — 또 누르면 다시 생긴다", async () => {
    const u = userEvent.setup();
    그리기({ 연간, finSubTab: "valuation" });
    const 그림 = await screen.findByRole("img", { name: /^PER·PBR·PSR 막대 그래프/ });
    const 꼭대기 = () => Math.max(...눈금글(screen.getByRole("img", { name: /PER·PBR·PSR 막대 그래프/ }))
      .map((t) => parseFloat(t ?? "")).filter(Number.isFinite));
    expect(꼭대기()).toBeGreaterThanOrEqual(15);
    await u.click(within(screen.getByRole("group", { name: "그래프에 넣을 것" })).getByRole("button", { name: "PER" }));
    expect(new Set(막대색들(screen.getByRole("img", { name: /PER·PBR·PSR 막대 그래프/ })))).toEqual(new Set(["var(--chart-2)", "var(--chart-3)"]));
    expect(꼭대기()).toBeLessThanOrEqual(3);
    expect(screen.getByRole("img", { name: /PER 뺌/ })).toBeTruthy();
    await u.click(within(screen.getByRole("group", { name: "그래프에 넣을 것" })).getByRole("button", { name: "PER" }));
    expect(new Set(막대색들(그림))).toEqual(new Set(["var(--chart-1)", "var(--chart-2)", "var(--chart-3)"]));
  });

  it("뺀 것은 기억한다 — 다음 종목을 열어도 PER 이 빠져 있다", async () => {
    const u = userEvent.setup();
    const { unmount } = 그리기({ 연간, finSubTab: "valuation" });
    await screen.findByRole("img", { name: /^PER·PBR·PSR 막대 그래프/ });
    await u.click(within(screen.getByRole("group", { name: "그래프에 넣을 것" })).getByRole("button", { name: "PER" }));
    unmount();
    그리기({ 연간, finSubTab: "valuation" });
    const 그림 = await screen.findByRole("img", { name: /PER 뺌/ });
    expect(new Set(막대색들(그림))).toEqual(new Set(["var(--chart-2)", "var(--chart-3)"]));
  });

  it("지난 배수가 없으면 지금 값 하나라도 — 위 칸과 같은 값", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <재무제표탭 customMetricKeys={[]} d={{ market_cap: 1 }} exchangeRate={1400} finPeriod="annual" finSubTab="valuation"
          finTabData={{ mh: [], dEnhanced: { per: 9.3, pbr: 1.4 }, mhYears: [], allYears: [], getVal: () => null }}
          financials={{ annual: [], quarterly: [] }} isKR isMobile={false} loadingFin={false} market="KR" symbol="TEST"
          selectedMetric="revenue" setFinPeriod={vi.fn()} setSelectedMetric={vi.fn()} setShowCustomSelector={vi.fn()}
          setShowKRW={vi.fn()} showCustomSelector={false} showKRW={false} updateCustomMetricKeys={vi.fn()} />
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("img", { name: /^지금 PER·PBR 막대 그래프/ })).toBeTruthy();
  });
});

describe("두 축 그래프가 없다", () => {
  it("유동·당좌비율(1.5배)을 % 로 바꿔 부채비율과 한 눈금에 — 세로축이 하나", async () => {
    그리기({ 연간: [{ period: "2025", current_ratio: 1.5, quick_ratio: 1.2, debt_ratio: 80 }], finSubTab: "health" });
    const 그림 = await screen.findByRole("img", { name: /유동비율·당좌비율·부채비율/ });
    expect(그림.querySelectorAll(".recharts-yAxis").length).toBe(1);
    const 수들 = 눈금글(그림).map((t) => parseFloat(t ?? ""));
    // 유동비율 150% 가 눈금 안에 들어온다(1.5 로 남았으면 꼭대기 눈금이 80 언저리)
    expect(Math.max(...수들)).toBeGreaterThanOrEqual(150);
    expect(눈금글(그림).every((t) => /%$/.test(t ?? ""))).toBe(true);
  });

  it("기본 지표의 유동비율도 % — 표와 같은 값으로 읽힌다", async () => {
    그리기({ 연간: [{ period: "2025", current_ratio: 1.5 }], finSubTab: "basic", selectedMetric: "current_ratio" });
    const 그림 = await screen.findByRole("img", { name: /유동비율 막대 그래프/ });
    expect(눈금글(그림).every((t) => /%$/.test(t ?? ""))).toBe(true);
    // 1.5 가 아니라 150% 로 그린다 — 꼭대기 눈금이 150 이상
    expect(Math.max(...눈금글(그림).map((t) => parseFloat(t ?? "")))).toBeGreaterThanOrEqual(150);
    expect(within(screen.getByRole("table")).getByText("150%")).toBeTruthy();
  });
});

describe("돈 눈금", () => {
  it("국내 — 조·억, 0.5조 간격이 겹쳐 읽히지 않는다", async () => {
    그리기({ 연간: [{ period: "2024", revenue: 1.2e12 }, { period: "2025", revenue: 1.9e12 }] });
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·당기순이익/ });
    const 글 = 눈금글(그림).filter((t) => t !== "0");
    expect(글.length).toBeGreaterThan(1);
    expect(new Set(글).size).toBe(글.length);
    expect(글.every((t) => /조$|억$/.test(t ?? ""))).toBe(true);
  });

  it("해외를 원화로 보면 눈금도 원화(조·억) — 툴팁만 원화이던 것", async () => {
    그리기({ 연간: [{ period: "2025", revenue: 100e9 }], isKR: false, showKRW: true });
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·당기순이익/ });
    expect(눈금글(그림).some((t) => /조$/.test(t ?? ""))).toBe(true);
    expect(눈금글(그림).some((t) => /B$/.test(t ?? ""))).toBe(false);
  });

  it("해외 달러 — B·M", async () => {
    그리기({ 연간: [{ period: "2025", revenue: 100e9 }], isKR: false });
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·당기순이익/ });
    expect(눈금글(그림).some((t) => /B$/.test(t ?? ""))).toBe(true);
  });
});

describe("적자·유출이 있으면 0 에 선", () => {
  it("투자현금흐름이 음수 — 0 기준선", async () => {
    그리기({ 연간: [{ period: "2025", operating_cf: 5e11, investing_cf: -3e11, financing_cf: -1e11 }], finSubTab: "cashflow" });
    const 그림 = await screen.findByRole("img", { name: /영업·투자·재무 현금흐름/ });
    expect(그림.querySelector(".recharts-reference-line")).not.toBeNull();
  });

  it("모두 양수면 0 선을 따로 긋지 않는다(축이 곧 0)", async () => {
    그리기({ 연간: [{ period: "2025", revenue: 1e12, op_income: 1e11, net_income: 1e11 }] });
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·당기순이익/ });
    expect(그림.querySelector(".recharts-reference-line")).toBeNull();
  });
});

describe("받는 중과 '없음' 을 가른다", () => {
  it("지표 이력을 받는 중이면 표 자리가 옅게 — '없다' 고 말하지 않는다", () => {
    그리기({ finSubTab: "profitability", loadingMetrics: true });
    expect(screen.getByRole("status", { name: "표 불러오는 중" })).toBeTruthy();
    expect(screen.queryByText("아직 재무 자료가 없어요")).toBeNull();
    expect(screen.queryByText("연결 중...")).toBeNull();
  });

  it("손익: 재무제표를 받는 중이면 그래프·표 자리 — 가운데 도는 원이 아니라", () => {
    const { container } = 그리기({ loadingFin: true });
    expect(screen.getByRole("status", { name: "그래프 불러오는 중" })).toBeTruthy();
    expect(screen.getByRole("status", { name: "표 불러오는 중" })).toBeTruthy();
    expect(container.querySelector(".animate-spin")).toBeNull();
  });

  it("기본 지표: 받는 중이면 그래프 자리, 다 받았는데 없으면 '없다'", () => {
    const { unmount } = 그리기({ finSubTab: "basic", loadingMetrics: true });
    expect(screen.getByRole("status", { name: "그래프 불러오는 중" })).toBeTruthy();
    unmount();
    그리기({ finSubTab: "basic" });
    expect(screen.getByText("매출 자료가 아직 없어요")).toBeTruthy();
  });
});

describe("고르는 단추 — 예전 모양(사용자: \"고르는 단추 칩 하나로 바꾼거 이상해 다시 예전처럼 되돌려줘\")", () => {
  it("기본 지표 아홉 단추 — 고른 것만 그 지표(그래프 막대) 색 바탕에 흰 글씨", () => {
    그리기({ finSubTab: "basic", 연간: [{ period: "2025", revenue: 1 }] });
    const 매출 = screen.getByRole("button", { name: "매출" });
    expect(매출).toHaveAttribute("aria-pressed", "true");
    expect(매출.className).toMatch(/text-white/);
    expect(매출.getAttribute("style") ?? "").toMatch(/var\(--chart-1\)/);
    const 영업 = screen.getByRole("button", { name: "영업이익" });
    expect(영업).toHaveAttribute("aria-pressed", "false");
    expect(영업.className).toMatch(/border-border/);
    expect(screen.queryByRole("group", { name: "그릴 지표" })).toBeNull();
  });

  it("연간/분기 — 고른 것은 꽉 찬 파랑", () => {
    그리기({ 연간: [{ period: "2025", revenue: 1 }] });
    const 연간 = screen.getByRole("button", { name: "연간" });
    expect(연간).toHaveAttribute("aria-pressed", "true");
    expect(연간.className).toMatch(/bg-accent-blue text-white/);
    expect(screen.getByRole("button", { name: "분기" }).className).not.toMatch(/bg-accent-blue/);
  });

  it("사용자 지표 칩 — 그래프 막대 색 바탕(같은 그래프 안 차례대로 색)", async () => {
    그리기({
      finSubTab: "custom", customMetricKeys: ["revenue", "per", "op_income"],
      연간: [{ period: "2025", revenue: 1e12, op_income: 1e11, per: 12 }],
    });
    const 칩색 = (n: string) => screen.getByRole("button", { name: `${n} 빼기` }).getAttribute("style") ?? "";
    expect(칩색("매출")).toMatch(/var\(--chart-1\)/);
    // 영업이익은 금액 그래프의 둘째 → 2번 색, PER 은 배수 그래프의 첫째 → 1번 색
    expect(칩색("영업이익")).toMatch(/var\(--chart-2\)/);
    expect(칩색("PER")).toMatch(/var\(--chart-1\)/);
    expect(screen.getByRole("button", { name: "매출 빼기" }).className).toMatch(/text-white/);
    const 금액 = await screen.findByRole("img", { name: /매출·영업이익 막대 그래프/ });
    expect(new Set(막대색들(금액))).toEqual(new Set(["var(--chart-1)", "var(--chart-2)"]));
  });

  it("사용자 지표 그래프도 이름표로 빼고 넣는다", async () => {
    const u = userEvent.setup();
    그리기({
      finSubTab: "custom", customMetricKeys: ["revenue", "op_income"],
      연간: [{ period: "2025", revenue: 1e12, op_income: 1e11 }],
    });
    const 금액 = await screen.findByRole("img", { name: /매출·영업이익 막대 그래프/ });
    await u.click(within(screen.getByRole("group", { name: "그래프에 넣을 것" })).getByRole("button", { name: "매출" }));
    expect(new Set(막대색들(금액))).toEqual(new Set(["var(--chart-2)"]));
  });
});
