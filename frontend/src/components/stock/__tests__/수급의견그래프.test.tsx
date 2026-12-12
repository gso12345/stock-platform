/**
 * 수급·투자의견 그래프 — 다른 그래프와 같은 모양·색 규칙(사용자: "차트부분 통일해주고 편의성, 디자인뿐만아니라
 * 모든 요소에서 개선해줘").
 *
 * 수급
 *   1) 일별은 날마다 한 막대 — 산 쪽 위, 판 쪽 아래로 쌓는다(예전엔 하루 세 막대라 120일이면 안 보였다)
 *   2) 누적 흐름(선)으로도 본다 · 고른 기간·보기는 기억한다
 *   3) 기간을 바꾸는 동안 앞 그림을 옅게 둔다 · 실패하면 다시 누를 수 있다
 *   4) 숫자는 글자색, 누구인지는 색 네모
 * 투자의견
 *   5) 매수·매도는 사용자의 오름·내림 색, 보유는 회색(가운데)
 *   6) 받는 중은 자리, 컨센서스는 '받는 중' 과 '없음' 을 가른다 · 연간/분기는 같은 칩
 *   7) 컨센서스 그래프 여백이 실제로 먹는다(margin= 으로) · 계열 색 토큰
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useSettingsStore } from "@/store/settingsStore";

vi.mock("recharts", async (원본가져오기) => {
  const 원본 = await 원본가져오기<any>();
  const { cloneElement } = await import("react");
  return { ...원본, ResponsiveContainer: ({ children }: any) => cloneElement(children, { width: 800, height: 300 }) };
});

const getSupplyDemand = vi.fn();
vi.mock("@/api/stocks", async (원본가져오기) => {
  const 원본 = await 원본가져오기<any>();
  return { ...원본, stocksApi: { ...원본.stocksApi, getSupplyDemand: (...a: any[]) => getSupplyDemand(...a) } };
});

import SupplyDemandTab from "../SupplyDemandTab";
import 투자의견탭 from "../AnalystTab";
import 투자의견원문 from "../AnalystTab.tsx?raw";

const 감싸기 = (ui: React.ReactNode) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, retryDelay: 0 } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
};
const 하루 = (date: string, foreign: number, institution: number, individual: number) =>
  ({ date, foreign, institution, individual, total: foreign + institution + individual });

beforeEach(() => {
  getSupplyDemand.mockReset();
  localStorage.clear();
  useSettingsStore.setState({ colorScheme: "green-red" } as any);
});

describe("수급 — 일별은 날마다 한 막대", () => {
  it("산 쪽은 위, 판 쪽은 아래로 쌓는다 — 하루에 막대 자리 하나", async () => {
    getSupplyDemand.mockResolvedValue([
      하루("2026-08-05", 3e9, -1e9, -2e9),
      하루("2026-08-06", -1e9, 2e9, -1e9),
    ]);
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    const 그림 = await screen.findByRole("img", { name: /외국인·기관·개인 일별 순매수, 최근 20일/ });
    // 쌓은 막대 — 세 계열이 같은 x 자리를 나눠 쓴다(나란히 세 개가 아니다)
    const 첫날 = [...그림.querySelectorAll(".recharts-bar-rectangle path")]
      .map((p) => Number(p.getAttribute("x")));
    expect(new Set(첫날).size).toBe(2);
    const 색들 = new Set([...그림.querySelectorAll(".recharts-bar-rectangle path")].map((p) => p.getAttribute("fill")));
    expect(색들).toEqual(new Set(["var(--chart-1)", "var(--chart-2)", "var(--chart-3)"]));
    // 설명에 누적 숫자가 들어 있다 — 그림을 못 보는 사람도 결과를 듣는다
    expect(그림.getAttribute("aria-label")).toMatch(/외국인 \+20억/);
  });

  it("누적 흐름으로 바꾸면 선 셋 — 고른 보기는 기억한다", async () => {
    getSupplyDemand.mockResolvedValue([하루("2026-08-05", 1e9, -5e8, -5e8), 하루("2026-08-06", 2e9, -1e9, -1e9)]);
    const { unmount } = 감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "누적 흐름" }));
    const 그림 = await screen.findByRole("img", { name: /누적 순매수 흐름/ });
    expect(그림.querySelectorAll(".recharts-line").length).toBe(3);
    unmount();
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    expect(await screen.findByRole("img", { name: /누적 순매수 흐름/ })).toBeTruthy();
  });

  it("고른 기간을 기억한다 — 다시 열어도 60일로 묻는다", async () => {
    getSupplyDemand.mockResolvedValue([하루("2026-08-05", 1, 1, 1)]);
    const { unmount } = 감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "60일" }));
    await waitFor(() => expect(getSupplyDemand).toHaveBeenCalledWith("005930", 60));
    unmount();
    getSupplyDemand.mockClear();
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    await waitFor(() => expect(getSupplyDemand).toHaveBeenCalledWith("005930", 60));
    expect(getSupplyDemand).not.toHaveBeenCalledWith("005930", 20);
  });

  it("기간을 바꾸는 동안 앞 그림을 옅게 둔다 — 빈 화면으로 번쩍이지 않는다", async () => {
    getSupplyDemand.mockResolvedValueOnce([하루("2026-08-05", 1e9, 0, -1e9)]);
    let 풀기!: (v: unknown) => void;
    getSupplyDemand.mockReturnValueOnce(new Promise((r) => { 풀기 = r; }));
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "60일" }));
    const 그림 = await screen.findByRole("img", { name: /일별 순매수/ });
    await waitFor(() => expect(그림.closest("[aria-busy]")).not.toBeNull());
    expect(screen.queryByRole("status", { name: "수급 불러오는 중" })).toBeNull();
    풀기([하루("2026-08-05", 1e9, 0, -1e9), 하루("2026-08-06", 1e9, 0, -1e9)]);
    await waitFor(() => expect(screen.getByRole("img", { name: /일별 순매수/ }).closest("[aria-busy]")).toBeNull());
  });

  it("받는 동안엔 같은 자리를 옅게 — 기간 칩은 그대로", async () => {
    getSupplyDemand.mockReturnValue(new Promise(() => {}));
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    expect(await screen.findByRole("status", { name: "수급 불러오는 중" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "20일" })).toHaveAttribute("aria-pressed", "true");
  });

  it("못 받으면 '다시 시도' 로 다시 묻는다", async () => {
    getSupplyDemand.mockRejectedValueOnce({ response: { status: 500 } }).mockRejectedValueOnce({ response: { status: 500 } })
      .mockResolvedValue([하루("2026-08-05", 1e9, 0, -1e9)]);
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "다시 시도" }, { timeout: 4000 }));
    expect(await screen.findByText("누적 순매수")).toBeTruthy();
  });

  it("누적 숫자는 글자색 — 누구인지는 그래프와 같은 색 네모", async () => {
    getSupplyDemand.mockResolvedValue([하루("2026-08-05", 3e8, -1e8, -2e8)]);
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    const 숫자 = await screen.findByText("+3억");
    expect(숫자.className).toMatch(/text-text-primary/);
    expect(숫자.getAttribute("style") ?? "").not.toMatch(/color/);
    const 칸 = 숫자.parentElement!;
    expect(within(칸).getByTestId("계열점")).toHaveStyle({ background: "var(--chart-1)" });
  });
});

const 의견자료 = {
  price_targets: { current: 100, mean: 120, high: 150, low: 80 },
  consensus: { strong_buy: 5, buy: 4, hold: 3, sell: 2, strong_sell: 1 },
  reports: [],
};

function 의견그리기(덧: Partial<React.ComponentProps<typeof 투자의견탭>> = {}) {
  return 감싸기(
    <투자의견탭 analystData={의견자료} analystSubTab="opinion" consensusPeriod="annual" exchangeRate={1400}
      forecasts={undefined} isKR isMobile={false} loadingAnalyst={false}
      setAnalystSubTab={vi.fn()} setConsensusPeriod={vi.fn()} setShowKRW={vi.fn()} showKRW={false} {...덧} />,
  );
}
const 막대색 = (키: string) =>
  (screen.getByTestId(`의견-${키}`).querySelector(".h-full") as HTMLElement).style.background;

describe("투자의견 — 매수·매도는 오름·내림 색, 보유는 회색", () => {
  it("초록/빨강: 매수 초록 · 매도 빨강 · 보유 회색(노랑 아님)", () => {
    의견그리기();
    expect(막대색("strong_buy")).toMatch(/#10b981|rgb\(16, 185, 129\)/);
    expect(막대색("strong_sell")).toMatch(/#ef4444|rgb\(239, 68, 68\)/);
    expect(막대색("hold")).toBe("var(--chart-other)");
  });

  it("빨강/파랑: 매수 빨강 · 매도 파랑", () => {
    useSettingsStore.setState({ colorScheme: "red-blue" } as any);
    의견그리기();
    expect(막대색("strong_buy")).toMatch(/#ef4444|rgb\(239, 68, 68\)/);
    expect(막대색("strong_sell")).toMatch(/#3b82f6|rgb\(59, 130, 246\)/);
  });

  it("목표가의 평균·최고·최저 숫자는 글자색 — 초록·빨강으로 '좋다·나쁘다' 를 말하지 않는다", () => {
    의견그리기();
    for (const 값 of ["₩120", "₩150", "₩80"]) {
      expect(screen.getByText(값).className).toMatch(/text-text-primary/);
    }
    expect(screen.getByRole("img", { name: /목표가 범위 ₩80 ~ ₩150, 현재가 ₩100, 평균 목표가 ₩120/ })).toBeTruthy();
  });

  it("리포트 액션 — 오른 것은 오름 색, 내린 것은 내림 색, '신규' 는 방향 없는 색", () => {
    /* 신규를 파랑으로 칠하면 빨강=오름 설정에서 '내림' 으로 읽혔다 */
    useSettingsStore.setState({ colorScheme: "red-blue" } as any);
    의견그리기({ analystData: { ...의견자료, reports: [
      { date: "2026-12-05", firm: "가증권", from_grade: "Hold", to_grade: "Buy", action: "up", price_action: "Raises", target: 130 },
      { date: "2026-12-04", firm: "나증권", to_grade: "Overweight", action: "main", price_action: "Lowers", target: 110 },
      { date: "2026-12-03", firm: "다증권", to_grade: "Underweight", action: "init", price_action: "Announces", target: 90 },
    ] } as any });
    expect(screen.getByText("등급↑ · 목표가↑").className).toMatch(/text-accent-red/);
    expect(screen.getByText("목표가↓").className).toMatch(/text-accent-blue/);
    const 신규 = screen.getByText("신규");
    expect(신규.className).not.toMatch(/accent-(blue|red|green)/);
    expect(신규.className).toMatch(/text-text-primary/);
    // 등급은 한국어로
    expect(screen.getByText("비중확대")).toBeTruthy();
    expect(screen.getByText("비중축소")).toBeTruthy();
  });

  it("받는 동안엔 카드 자리 — 가운데 도는 원이 아니라", () => {
    const { container } = 의견그리기({ loadingAnalyst: true });
    expect(screen.getByRole("status", { name: "투자의견 불러오는 중" })).toBeTruthy();
    expect(container.querySelector(".animate-spin")).toBeNull();
  });
});

describe("컨센서스", () => {
  const 전망 = {
    annual: [
      { period: "2026", type: "forecast", revenue_est: 3e14, op_income_est: 4e13, net_income_est: 3e13, eps_est: 5000 },
      { period: "2027", type: "forecast", revenue_est: 3.3e14, op_income_est: 5e13, net_income_est: 4e13, eps_est: 6000 },
    ],
    quarterly: [],
  } as any;

  it("연간/분기는 예전 단추 · 그래프는 계열 색 · 표 숫자는 글자색", async () => {
    의견그리기({ analystSubTab: "consensus", forecasts: 전망 });
    const 연간 = screen.getByRole("button", { name: "연간" });
    expect(연간).toHaveAttribute("aria-pressed", "true");
    expect(연간.className).toMatch(/bg-accent-blue text-white/);
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·순이익 추정 막대 그래프, 2개 연도/ });
    const 색들 = new Set([...그림.querySelectorAll(".recharts-bar-rectangle path")].map((p) => p.getAttribute("fill")));
    expect(색들).toEqual(new Set(["var(--chart-1)", "var(--chart-2)", "var(--chart-3)"]));
    const 표 = screen.getByRole("table");
    for (const 칸 of 표.querySelectorAll("td.font-mono")) expect(칸.className).not.toMatch(/text-accent-/);
    expect(within(within(표).getByText("매출 추정").closest("tr")!).getByTestId("계열점")).toBeTruthy();
    expect(within(within(표).getByText("EPS 추정").closest("tr")!).queryByTestId("계열점")).toBeNull();
  });

  it("받는 중이면 자리, 다 받았는데 없으면 '없다' — 기간 칩은 그대로", () => {
    const { unmount } = 의견그리기({ analystSubTab: "consensus", forecasts: undefined, loadingForecasts: true });
    expect(screen.getByRole("status", { name: "그래프 불러오는 중" })).toBeTruthy();
    expect(screen.queryByText(/컨센서스 자료가 아직 없어요/)).toBeNull();
    unmount();
    의견그리기({ analystSubTab: "consensus", forecasts: { annual: [], quarterly: [] } as any, consensusPeriod: "quarterly" });
    expect(screen.getByText("분기 컨센서스 자료가 아직 없어요")).toBeTruthy();
    expect(screen.getByRole("button", { name: "분기" })).toHaveAttribute("aria-pressed", "true");
  });

  it("여백을 margin= 으로 넘긴다 — 펼쳐 넘기면 recharts 가 못 알아본다", () => {
    const 코드 = 투자의견원문.replace(/\/\*[\s\S]*?\*\//g, "");
    expect(코드).not.toMatch(/\{\.\.\.cMargin\}/);
    expect(코드).toMatch(/<R\.BarChart data=\{chartData\} margin=\{cMargin\}/);
  });
});

describe("이름표를 눌러 빼고 넣기 — 수급·컨센서스", () => {
  it("수급: 개인을 빼면 외국인·기관만 쌓는다 — 누적 흐름에서도 빠져 있다(같이 기억)", async () => {
    const u = userEvent.setup();
    getSupplyDemand.mockResolvedValue([하루("2026-08-05", 3e9, -1e9, -2e9), 하루("2026-08-06", -1e9, 2e9, -1e9)]);
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    const 그림 = await screen.findByRole("img", { name: /일별 순매수/ });
    const 이름표 = screen.getByRole("group", { name: "그래프에 넣을 투자자" });
    await u.click(within(이름표).getByRole("button", { name: "개인" }));
    const 색들 = () => new Set([...screen.getByRole("img", { name: /순매수/ }).querySelectorAll(".recharts-bar-rectangle path, .recharts-line-curve")]
      .map((p) => p.getAttribute("fill") === "none" ? p.getAttribute("stroke") : p.getAttribute("fill")));
    expect(색들()).toEqual(new Set(["var(--chart-1)", "var(--chart-2)"]));
    expect(그림).toBeTruthy();
    await u.click(screen.getByRole("button", { name: "누적 흐름" }));
    await screen.findByRole("img", { name: /누적 순매수 흐름/ });
    expect(screen.getByRole("img", { name: /누적 순매수 흐름/ }).querySelectorAll(".recharts-line").length).toBe(2);
    // 누적 숫자 칸은 셋 다 그대로(뺀 것은 그래프에서만)
    expect(screen.getByText("개인", { selector: "span" })).toBeTruthy();
  });

  it("수급 기간 단추는 예전 모양 — 고른 것은 꽉 찬 파랑", async () => {
    getSupplyDemand.mockResolvedValue([하루("2026-08-05", 1, 1, 1)]);
    감싸기(<SupplyDemandTab symbol="005930" isMobile={false} />);
    const 단추 = await screen.findByRole("button", { name: "20일" });
    expect(단추.className).toMatch(/bg-accent-blue text-white/);
    expect(screen.getByRole("button", { name: "60일" }).className).toMatch(/bg-bg-card border border-border/);
  });

  it("컨센서스: 매출을 빼면 영업이익·순이익만", async () => {
    const u = userEvent.setup();
    의견그리기({ analystSubTab: "consensus", forecasts: {
      annual: [
        { period: "2026", type: "forecast", revenue_est: 3e14, op_income_est: 4e13, net_income_est: 3e13 },
        { period: "2027", type: "forecast", revenue_est: 3.3e14, op_income_est: 5e13, net_income_est: 4e13 },
      ], quarterly: [] } as any });
    const 그림 = await screen.findByRole("img", { name: /매출·영업이익·순이익 추정 막대 그래프/ });
    await u.click(within(screen.getByRole("group", { name: "그래프에 넣을 것" })).getByRole("button", { name: "매출" }));
    const 색들 = new Set([...그림.querySelectorAll(".recharts-bar-rectangle path")].map((p) => p.getAttribute("fill")));
    expect(색들).toEqual(new Set(["var(--chart-2)", "var(--chart-3)"]));
  });
});

describe("리포트 — 등급은 한국어, 액션은 등급·목표가를 함께, '신규'는 방향 없이", () => {
  const 리포트들 = [
    { date: "2026-11-01", firm: "가증권", action: "up", price_action: "Raises", from_grade: "Neutral", to_grade: "Overweight", target: 245.5, prior_target: 200 },
    { date: "2026-10-20", firm: "나증권", action: "main", price_action: "Lowers", from_grade: "Underweight", to_grade: "Underweight", target: 150, prior_target: 180 },
    { date: "2026-10-02", firm: "다증권", action: "init", price_action: "Announces", from_grade: "", to_grade: "Buy", target: 300 },
  ];
  const 해외의견 = { price_targets: null, consensus: null, reports: 리포트들 };

  it("빨강/파랑: 오른 쪽 빨강 · 내린 쪽 파랑 · '신규'는 오름·내림 색이 아니다", () => {
    useSettingsStore.setState({ colorScheme: "red-blue" } as any);
    의견그리기({ analystData: 해외의견, isKR: false });
    expect(screen.getByText("등급↑ · 목표가↑").className).toMatch(/text-accent-red/);
    expect(screen.getByText("목표가↓").className).toMatch(/text-accent-blue/);
    const 신규 = screen.getByText("신규");
    expect(신규.className).not.toMatch(/accent-(blue|red|green)/);
    expect(신규.className).toMatch(/text-text-primary/);
    expect(신규.className).toMatch(/ring-border/);
  });

  it("등급은 한국어로 — 바뀌었으면 '중립 → 비중확대'", () => {
    의견그리기({ analystData: 해외의견, isKR: false });
    expect(screen.getByText("중립 → 비중확대")).toBeInTheDocument();
    expect(screen.getByText("비중축소")).toBeInTheDocument();
    expect(screen.getByText("매수")).toBeInTheDocument();
    expect(screen.queryByText(/Overweight|Underweight/)).toBeNull();
  });

  it("등급 색 — 매수 쪽 오름 색, 매도 쪽 내림 색(초록/빨강)", () => {
    의견그리기({ analystData: 해외의견, isKR: false });
    expect(screen.getByText("중립 → 비중확대").className).toMatch(/text-accent-green/);
    expect(screen.getByText("비중축소").className).toMatch(/text-accent-red/);
  });

  it("목표가는 소수 둘째 자리까지 — 예전엔 '$245' 로 잘렸다", () => {
    의견그리기({ analystData: 해외의견, isKR: false });
    expect(screen.getByText("$245.50")).toBeInTheDocument();
    expect(screen.queryByText("$245")).toBeNull();
  });

  it("원화로 보기면 환율을 곱한 원", () => {
    의견그리기({ analystData: 해외의견, isKR: false, showKRW: true, exchangeRate: 1400 });
    expect(screen.getByText("₩343,700")).toBeInTheDocument();
  });
});

describe("합의 — 글자와 색이 같은 경계", () => {
  /* 예전 머리 줄은 글자는 3.5·2.5, 색은 4·3 에서 갈려 3.5~4점 '매수' 가 노랑이었다 */
  it("3.6점은 '매수' 에 오름 색 · 3.2점은 '보유' 에 글자색 · 2.4점은 '매도' 에 내림 색", () => {
    const 그려보기 = (consensus: Record<string, number>) => 의견그리기({ analystData: { consensus, reports: [] } });
    const 첫 = 그려보기({ strong_buy: 0, buy: 3, hold: 2, sell: 0, strong_sell: 0 });     // 3.6
    expect(screen.getByText("매수", { selector: "span.text-2xl" }).className).toMatch(/text-accent-green/);
    첫.unmount();
    const 둘 = 그려보기({ strong_buy: 0, buy: 3, hold: 1, sell: 0, strong_sell: 1 });     // 3.2 → 보유
    expect(screen.getByText("보유", { selector: "span.text-2xl" }).className).toMatch(/text-text-primary/);
    둘.unmount();
    그려보기({ strong_buy: 0, buy: 0, hold: 2, sell: 3, strong_sell: 0 });               // 2.4 → 매도
    expect(screen.getByText("매도", { selector: "span.text-2xl" }).className).toMatch(/text-accent-red/);
  });
});

describe("못 받았을 때 — '없다' 가 아니라 '못 불러왔다' 와 다시 시도", () => {
  it("투자의견", async () => {
    const 다시 = vi.fn();
    의견그리기({ analystData: undefined, 의견오류: { response: { status: 500 } }, 의견다시: 다시 });
    expect(screen.queryByText("투자의견 자료가 아직 없어요")).toBeNull();
    expect(screen.getByText("서버에 문제가 있어 불러오지 못했습니다")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(다시).toHaveBeenCalledTimes(1);
  });

  it("컨센서스 — 기간 칩은 그대로", async () => {
    const 다시 = vi.fn();
    의견그리기({ analystSubTab: "consensus", forecasts: undefined, 전망오류: new Error("Network Error"), 전망다시: 다시 });
    expect(screen.queryByText(/컨센서스 자료가 아직 없어요/)).toBeNull();
    expect(screen.getByRole("button", { name: "연간" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(다시).toHaveBeenCalledTimes(1);
  });

  it("자료가 있으면 오류가 있어도 자료를 보인다", () => {
    의견그리기({ 의견오류: { response: { status: 500 } }, 의견다시: vi.fn() });
    expect(screen.queryByRole("button", { name: "다시 시도" })).toBeNull();
    expect(screen.getByText("₩120")).toBeInTheDocument();
  });
});
