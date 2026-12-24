/**
 * 팩터 전략 백테스트 — 사용자: "팩터전략백테스트 만들어줘".
 *
 *   · 글귀 — 수익·차이는 부호와 긴 빼기표로, 신호 값은 그 단위로, 결과 한 줄은 앞섰나·진 해·꾸준했나
 *   · 탭 — 기본 설정(국내 시총 상위 100 · 모멘텀(12-1) · 위쪽 20% · 매달 · 10년 · 0.15%), 묶음을 바꾸면 비용도,
 *     보내는 값 그대로, 도는 동안 진행 막대, 결과(한 줄·큰 숫자·주의·해마다·지금 고른 종목), 서버의 까닭
 *   · 백테스트 화면의 넷째 탭
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const 상태 = vi.hoisted(() => ({ 결과: null as unknown, 실패: null as unknown, 기다림: false }));

vi.mock("@/api/stocks", () => ({
  backtestApi: {
    runFactor: vi.fn(() => (상태.기다림 ? new Promise(() => {})
      : 상태.실패 ? Promise.reject(상태.실패) : Promise.resolve(상태.결과))),
    getProgress: vi.fn(() => Promise.resolve(null)),
  },
}));
vi.mock("@/components/chart/ChartFrame", () => ({
  default: ({ height }: { height: number }) => <div data-testid="그래프" style={{ height }} />,
}));

import 팩터탭 from "../FactorTab";
import { backtestApi, type 팩터결과 } from "@/api/stocks";
import {
  퍼센트, 포인트, 신호값글, 결과한줄, 팩터못돌리는이유, 기본비용, 첫팩터설정, 보낼팩터, 팩터요약,
} from "../factors";
import { 기간에서날짜 } from "../settingValues";

const api = vi.mocked(backtestApi);

function 결과(덧: Partial<팩터결과> = {}, 견줌: Partial<팩터결과["versus"]> = {}): 팩터결과 {
  return {
    universe: "KR_TOP", universe_label: "국내 시가총액 상위 100 (오늘 기준)", market: "KR",
    factor: "mom_12_1", factor_label: "모멘텀(12-1)", factor_desc: "지난 12개월 많이 오른 종목(최근 1개월은 빼고)",
    pick_pct: 20, rebalance: "monthly", cost_rate: 0.15, symbols_total: 100, symbols_used: 97,
    curve: [{ date: "2016-11-30", top: 100, bottom: 100, all: 100 },
            { date: "2026-11-13", top: 680.5, bottom: 190.2, all: 420.1 }],
    stats: {
      top: { total: 5.805, cagr: 0.2112, vol: 0.31, mdd: -0.412, sharpe: 0.8 },
      bottom: { total: 0.902, cagr: 0.066, vol: 0.27, mdd: -0.38, sharpe: 0.3 },
      all: { total: 3.201, cagr: 0.154, vol: 0.24, mdd: -0.27, sharpe: 0.7 },
    },
    versus: { excess: 0.0572, excess_bottom: -0.088, months_won: 0.546, years_won: 6, years: 10,
              first_half: 0.081, second_half: 0.034, turnover: 0.183, cost_drag: 0.0066, ...견줌 },
    years: [{ year: 2016, top: 0.012, bottom: -0.01, all: 0.004, months: 1 },
            { year: 2017, top: 0.31, bottom: 0.05, all: 0.22, months: 12 },
            { year: 2018, top: -0.21, bottom: -0.12, all: -0.15, months: 12 }],
    picks: { date: "2026-11-13", items: Array.from({ length: 12 }, (_, i) => (
      { symbol: `00${i}000.KS`, name: `회사${i}`, value: 1.5 - i / 10 })) },
    months: 120, rebalances: 120, avg_eligible: 96.2, avg_picked: 19.2,
    생존편향: "종목 100개는 오늘 기준 목록이에요. 그동안 상장폐지되거나 밀려난 회사는 처음부터 빠져 있어서, 실제로 그때 돌렸을 때보다 결과가 좋게 나와요.",
    ...덧,
  };
}

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><팩터탭 /></QueryClientProvider>);
}

beforeEach(() => {
  vi.clearAllMocks();
  상태.결과 = 결과(); 상태.실패 = null; 상태.기다림 = false;
});

describe("글귀", () => {
  it("수익·차이 — 부호, 내림은 긴 빼기표, 0 은 부호 없이, 못 잰 값은 —", () => {
    expect(퍼센트(0.0661)).toBe("+6.6%");
    expect(퍼센트(-0.051)).toBe("−5.1%");
    expect(퍼센트(0.00004)).toBe("0.0%");
    expect(퍼센트(-0.412, 0)).toBe("−41%");
    expect(퍼센트(null)).toBe("—");
    expect(퍼센트(Number.NaN)).toBe("—");
    expect(포인트(0.0572)).toBe("+5.7%p");
    expect(포인트(-0.088)).toBe("−8.8%p");
    expect(포인트(undefined)).toBe("—");
  });

  it("지금 고른 종목의 신호 값 — 그 단위로", () => {
    expect(신호값글("mom_12_1", 0.852)).toBe("12개월 +85.2%");
    expect(신호값글("mom_6_1", -0.1)).toBe("6개월 −10.0%");
    expect(신호값글("high_52w", 0.973)).toBe("52주 고점의 97%");
    expect(신호값글("low_vol", 0.184)).toBe("연 변동성 18%");
    expect(신호값글("reversal_1m", -0.123)).toBe("지난 1개월 −12.3%");
    expect(신호값글("mom_12_1", Number.NaN)).toBe("—");
  });

  it("결과 한 줄 — 앞섰으면 진 해까지, 뒤졌으면 그렇다고, 거의 같으면, 앞뒤 절반이 반대면 꾸준하지 않다고", () => {
    expect(결과한줄(결과())).toBe("위쪽 20%가 기준보다 연 5.7%p 앞섰어요 — 그래도 10해 가운데 4해는 졌어요");
    expect(결과한줄(결과({}, { years_won: 10 }))).toBe("위쪽 20%가 기준보다 연 5.7%p 앞섰어요");
    expect(결과한줄(결과({}, { excess: -0.031 }))).toBe("위쪽 20%가 기준보다 연 3.1%p 뒤졌어요");
    expect(결과한줄(결과({}, { excess: 0.004 }))).toBe("위쪽 20%는 기준과 거의 같았어요(연 +0.4%p)");
    expect(결과한줄(결과({ pick_pct: 10 }, { first_half: 0.09, second_half: -0.02 })))
      .toBe("위쪽 10%가 기준보다 연 5.7%p 앞섰어요 — 그래도 10해 가운데 4해는 졌어요. 앞 절반과 뒤 절반의 결과가 반대라 꾸준하지 않았어요");
    // 반대여도 차이가 아주 작으면 말하지 않는다
    expect(결과한줄(결과({}, { first_half: 0.005, second_half: -0.004 }))).not.toContain("꾸준하지");
  });

  it("못 돌리는 까닭 — 기간 · 비용", () => {
    const s = 첫팩터설정(new Date("2026-11-13T12:00:00"));
    expect(팩터못돌리는이유(s)).toBeNull();
    expect(팩터못돌리는이유({ ...s, start_date: "" })).toBe("기간을 골라 주세요");
    expect(팩터못돌리는이유({ ...s, start_date: "2026-11-13", end_date: "2026-01-01" }))
      .toBe("끝나는 날이 시작하는 날보다 뒤여야 해요");
    expect(팩터못돌리는이유({ ...s, start_date: "2025-11-13", end_date: "2026-11-13" }))
      .toBe("기간이 너무 짧아요 — 1년 넘게 잡아 주세요");
    expect(팩터못돌리는이유({ ...s, start_date: "2025-10-08", end_date: "2026-11-13" })).toBeNull();
    expect(팩터못돌리는이유({ ...s, cost_rate: 6 })).toBe("거래 비용은 0~5% 사이로 넣어 주세요");
    expect(팩터못돌리는이유({ ...s, cost_rate: -0.1 })).toBe("거래 비용은 0~5% 사이로 넣어 주세요");
  });

  it("첫 설정·보낼 값·요약", () => {
    const s = 첫팩터설정(new Date("2026-11-13T12:00:00"));
    const 기간 = 기간에서날짜(10, new Date("2026-11-13T12:00:00"));
    expect(s).toEqual({ universe: "KR_TOP", factor: "mom_12_1", pick_pct: 20, rebalance: "monthly",
                        start_date: 기간.start_date, end_date: 기간.end_date, cost_rate: 0.15, years: 10 });
    expect(기본비용("SP500")).toBe(0.05);
    expect(보낼팩터({ ...s, cost_rate: "" as unknown as number })).toEqual({
      universe: "KR_TOP", factor: "mom_12_1", pick_pct: 20, rebalance: "monthly",
      start_date: 기간.start_date, end_date: 기간.end_date, cost_rate: 0 });
    expect(팩터요약({ ...s, universe: "SP500", factor: "low_vol", rebalance: "quarterly", pick_pct: 30 }))
      .toEqual(["낮은 변동성 위쪽 30%", `미국 대형주 318 · ${기간.start_date.slice(0, 4)}~${기간.end_date.slice(0, 4)} · 석 달마다 갈아타기`]);
  });
});

describe("팩터 탭", () => {
  it("기본 설정 — 국내 시총 상위 100 · 모멘텀(12-1) · 위쪽 20% · 매달 · 10년 · 비용 0.15%, 가치는 아직 없다고", () => {
    그리기();
    expect(screen.getByRole("button", { name: "국내 시가총액 상위 100 (오늘 기준)" })).toHaveAttribute("aria-pressed", "true");
    expect(within(screen.getByRole("group", { name: "팩터" })).getByRole("button", { name: "모멘텀(12-1)" }))
      .toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "위쪽 20%" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "매달" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "10년" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByLabelText("거래 비용 (%, 사고팔 때마다)")).toHaveValue(0.15);
    expect(screen.getByTestId("팩터설명")).toHaveTextContent("지난 12개월 많이 오른 종목을 사요");
    expect(screen.getByText(/가치\(PER·PBR\) 전략은 지난 실적이 그날그날 있어야 해서 아직 없어요/)).toBeInTheDocument();
    expect(screen.getByText("팩터를 고르고 ‘팩터 백테스트’ 를 눌러 보세요")).toBeInTheDocument();
  });

  it("고른 대로 보낸다 — 묶음을 바꾸면 비용도 그 시장 어림으로, 진행 열쇠를 함께", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: "미국 대형주 318 (오늘 기준)" }));
    expect(screen.getByLabelText("거래 비용 (%, 사고팔 때마다)")).toHaveValue(0.05);
    await userEvent.click(screen.getByRole("button", { name: "낮은 변동성" }));
    expect(screen.getByTestId("팩터설명")).toHaveTextContent("지난 1년 하루하루 덜 출렁인 종목을 사요");
    await userEvent.click(screen.getByRole("button", { name: "위쪽 30%" }));
    await userEvent.click(screen.getByRole("button", { name: "석 달마다" }));
    await userEvent.click(screen.getByRole("button", { name: "5년" }));
    const 비용 = screen.getByLabelText("거래 비용 (%, 사고팔 때마다)");
    await userEvent.clear(비용);
    await userEvent.type(비용, "0.2");
    await userEvent.click(screen.getByRole("button", { name: "팩터 백테스트" }));
    const 기간 = 기간에서날짜(5);
    expect(api.runFactor).toHaveBeenCalledTimes(1);
    const 보낸 = api.runFactor.mock.calls[0][0];
    expect(보낸).toEqual({ universe: "SP500", factor: "low_vol", pick_pct: 30, rebalance: "quarterly",
                          start_date: 기간.start_date, end_date: 기간.end_date, cost_rate: 0.2,
                          progress_key: expect.any(String) });
    expect(보낸.progress_key!.length).toBeGreaterThanOrEqual(8);
  });

  it("도는 동안은 진행 막대 — 무엇을 하는지 말로", async () => {
    상태.기다림 = true;
    그리기();
    await userEvent.click(screen.getByRole("button", { name: "팩터 백테스트" }));
    expect(await screen.findByRole("progressbar", { name: "계산 진행률" })).toBeInTheDocument();
    expect(screen.getByText(/100종목쯤의 시세를 받아요/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /분석 중/ })).toBeDisabled();
  });

  it("결과 — 한 줄, 큰 숫자, 주의, 그래프, 작은 숫자, 해마다, 지금 고른 종목(처음 10곳·모두 보기), 배당 뺐다고", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: "팩터 백테스트" }));
    expect(await screen.findByTestId("팩터한줄"))
      .toHaveTextContent("위쪽 20%가 기준보다 연 5.7%p 앞섰어요 — 그래도 10해 가운데 4해는 졌어요");
    expect(screen.getByText("모멘텀(12-1) · 위쪽 20%")).toBeInTheDocument();
    expect(screen.getByText("97/100종목 · 매달 갈아타기")).toBeInTheDocument();
    expect(screen.getByText(/오늘 기준 목록이에요/)).toBeInTheDocument();
    const 큰 = (이름: string) => screen.getByText(이름).parentElement!;
    expect(큰("위쪽 20% 연 수익")).toHaveTextContent("+21.1%기준 +15.4%");
    expect(큰("기준보다")).toHaveTextContent("+5.7%p아래쪽은 −8.8%p");
    expect(큰("가장 크게 빠진 폭")).toHaveTextContent("−41%기준 −27%");
    expect(screen.getByTestId("그래프")).toBeInTheDocument();
    expect(큰("기준을 이긴 해")).toHaveTextContent("6/10");
    expect(큰("기준을 이긴 달")).toHaveTextContent("55%");
    expect(큰("앞 절반 → 뒤 절반")).toHaveTextContent("+8.1%p → +3.4%p");
    expect(큰("갈아탈 때 바뀐 몫")).toHaveTextContent("18%종목 19.2곳쯤 들고 있어요");
    expect(큰("거래 비용(연)")).toHaveTextContent("−0.66%한쪽 0.15%");
    expect(큰("출렁임(연)")).toHaveTextContent("31%기준 24%");
    const 표 = screen.getByRole("table", { name: "해마다 수익" });
    const 줄들 = within(표).getAllByRole("row").slice(1).map((r) => r.textContent);
    expect(줄들).toEqual(["2016 (1개월)+1.2% 이김+0.4%−1.0%", "2017+31.0% 이김+22.0%+5.0%", "2018−21.0%−15.0%−12.0%"]);
    const 고른 = screen.getByRole("list", { name: "지금 신호로 고른 종목" });
    expect(within(고른).getAllByRole("listitem")).toHaveLength(10);
    expect(within(고른).getAllByRole("listitem")[0]).toHaveTextContent("회사012개월 +150.0%");
    expect(screen.getByText(/2026\.11\.13 종가까지로 고른 위쪽 20%예요. 참고만 하세요/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "모두 보기 (12곳)" }));
    expect(within(고른).getAllByRole("listitem")).toHaveLength(12);
    await userEvent.click(screen.getByRole("button", { name: "접기" }));
    expect(within(고른).getAllByRole("listitem")).toHaveLength(10);
    expect(screen.getByText(/배당은 빼고 주가로만 셈했어요/)).toBeInTheDocument();
  });

  it("고른 종목이 없으면 그 카드를 그리지 않는다 · 석 달마다면 그렇게", async () => {
    상태.결과 = 결과({ picks: { date: "2026-11-13", items: [] }, rebalance: "quarterly" });
    그리기();
    await userEvent.click(screen.getByRole("button", { name: "팩터 백테스트" }));
    await screen.findByTestId("팩터한줄");
    expect(screen.queryByRole("list", { name: "지금 신호로 고른 종목" })).toBeNull();
    expect(screen.getByText("97/100종목 · 석 달마다 갈아타기")).toBeInTheDocument();
  });

  it("서버가 막으면 그 까닭을 — 다시 할 수 있게", async () => {
    상태.실패 = { response: { status: 422, data: { detail: "팩터를 셀 수 있는 기간이 1년이 안 돼요 — 기간을 늘려 주세요" } } };
    그리기();
    await userEvent.click(screen.getByRole("button", { name: "팩터 백테스트" }));
    expect(await screen.findByText(/1년이 안 돼요/)).toBeInTheDocument();
    상태.실패 = null;
    await userEvent.click(screen.getByRole("button", { name: /다시 시도/ }));
    expect(await screen.findByTestId("팩터한줄")).toBeInTheDocument();
  });

  it("기간이 1년이 안 되면 단추를 막고 까닭을 단추 위에", async () => {
    그리기();
    await userEvent.click(screen.getByRole("button", { name: "1년" }));
    expect(screen.getByRole("button", { name: "팩터 백테스트" })).toBeDisabled();
    expect(screen.getByText("기간이 너무 짧아요 — 1년 넘게 잡아 주세요")).toBeInTheDocument();
    await waitFor(() => expect(api.runFactor).not.toHaveBeenCalled());
  });
});
