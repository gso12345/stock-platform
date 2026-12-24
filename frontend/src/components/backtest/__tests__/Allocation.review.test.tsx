/**
 * 자산배분 화면 점검 — 사용자: "백테스팅 자산배분 전체코드를 보고 개선할 점과 추가할 점,성능 및 보안점검을 해줘."
 *
 * 점검에서 재현한 것을 고친 그대로 지킨다 —
 *   ① 다시 돌리다 실패하면(앞 결과는 화면에 남는다) '결과 저장'·'결과 공유' 가 실패한 설정을 담았다
 *   ② 도는 중에 실험을 불러오면 앞 답이 불러온 설정 옆에 다시 붙었다 · 진행 막대는 지금 칸의 설정을 적었다
 *   ③ 불러와도 앞 오류 카드가 남았다
 *   ④ 빈 날짜·음수 비중·음수 적립·전부 0% 가 그대로 서버로 갔다 · '다시 시도' 는 검사를 건너뛰었다
 *   ⑤ 0% 자산도 보내서 겹치는 기간을 줄였다(화면은 '결과에 안 들어가요' 라고 적었다)
 *   ⑥ 좁은 화면에서 결과가 오면 초점이 body 로 떨어졌다
 *   ⑦ 진행 상황 묻기가 답을 안 기다리고 0.8초마다 쌓였다
 *   ⑧ 벤치마크가 짧게 재져도 '같은 기간' 이라고 적었다 · 낙폭 그래프에서 벤치마크 바닥이 빠졌다
 *   ⑨ 포트폴리오를 통째로 담아 '몇 개만 담았어요' 가 뜬 뒤, 실험을 불러와도 그 말이 남았다(PortfolioImport.test)
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, act, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

const 상태 = vi.hoisted(() => ({
  응답들: [] as Array<() => Promise<any>>,
  보낸것: [] as any[],
  공유한것: [] as string[],
}));

vi.mock("@/api/stocks", () => ({
  backtestApi: {
    getExperiments: vi.fn(() => Promise.resolve([])),
    runPortfolio: vi.fn((p: any) => {
      상태.보낸것.push(p);
      const f = 상태.응답들.shift();
      return f ? f() : Promise.reject(new Error("준비한 답이 없다"));
    }),
    getPortfolioProgress: vi.fn(() => Promise.resolve(null)),
    getProgress: vi.fn(() => Promise.resolve(null)),
    saveExperiment: vi.fn(() => Promise.resolve({ id: 9 })),
  },
}));
vi.mock("@/store/authStore", () => ({ useAuthStore: () => ({ isLoggedIn: true, userId: 1 }) }));
vi.mock("@/hooks/useStockSearch", () => ({
  useStockSearch: () => ({ query: "", setQuery: vi.fn(), searching: false, results: [] }),
}));
vi.mock("@/utils/share", async (원래) => ({
  ...(await (원래() as Promise<object>)),
  글공유: vi.fn((주소: string) => { 상태.공유한것.push(주소); return Promise.resolve("복사"); }),
}));

import { backtestApi } from "@/api/stocks";
import 자산배분탭, { 보낼것, 돌릴것 } from "../AllocationTab";
import { 첫설정, 못돌리는이유 } from "@/components/backtest/allocation/settings";
import 자산배분결과화면 from "../AllocationResult";
import { 낙폭칸 } from "@/components/backtest/allocation/Drawdown";
import { 공유읽기, 공유열쇠 } from "../shareResult";
import { 진행막대 } from "../ProgressBar";

const 설정A = {
  ...첫설정(new Date(2026, 10, 4)), initial_amount: 20_000_000,
  assets: [{ symbol: "SPY", market: "US" as const, name: "S&P 500", weight: 60 },
           { symbol: "TLT", market: "US" as const, name: "미국 장기국채", weight: 40 }],
};
const 결과A = {
  start_date: "2016-11-04", end_date: "2026-11-04", years: 10, contributed: 20_000_000, final_value: 50_000_000,
  profit: 30_000_000, total_return: 150, twr_annual: 9.6, irr_annual: 9.6, mdd: 20, volatility: 15, sharpe: 0.7,
  dividends: null, yearly: [{ year: 2017, return: 10 }], monthly: [{ month: "2017-02", return: 1.5 }],
  curve: [], drawdown: [], drawdowns: [], crises: [], currency: "KRW",
  assets: [{ symbol: "SPY", market: "US", name: "S&P 500", weight: 0.6 },
           { symbol: "TLT", market: "US", name: "미국 장기국채", weight: 0.4 }],
  skipped: [], fx_skipped: [], costs_included: false, costs: null, cost_rate: null, risk_free_rate: 0, cash_rate: 0,
  benchmark: null, extended_from: {},
};
const 실험QQQ = {
  id: 7, name: "나스닥만", currency: "KRW", initial_amount: 1_000_000, start_date: "2015-01-02", end_date: "2025-01-02",
  assets: [{ symbol: "QQQ", market: "US", name: "나스닥 100", weight: 100 }],
  contribution_period: "none", contribution_amount: 0, rebalance_period: "none", total_return: true, created_at: "",
};
const 오류400 = () => Promise.reject(Object.assign(new Error("400"),
  { response: { status: 400, data: { detail: "겹치는 기간이 너무 짧습니다" } } }));

let qc: QueryClient;
const 감싸기 = (el: React.ReactElement) => (
  <MemoryRouter><QueryClientProvider client={qc}>{el}</QueryClientProvider></MemoryRouter>
);

/** 넓은 화면(설정과 결과가 나란히) 흉내 */
function 넓게() {
  const 원래 = window.matchMedia;
  window.matchMedia = ((q: string) => ({ matches: /min-width/.test(q), media: q, onchange: null,
    addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {},
    dispatchEvent: () => false })) as any;
  return () => { window.matchMedia = 원래; };
}

beforeEach(() => {
  vi.clearAllMocks();
  상태.응답들 = []; 상태.보낸것 = []; 상태.공유한것 = [];
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});
afterEach(() => { vi.useRealTimers(); });

describe("① 저장·공유는 화면의 결과를 낸 설정", () => {
  it("다시 돌리다 실패해도 '결과 저장'·'결과 공유' 는 2,000만원(결과를 낸 것)을 담는다", async () => {
    상태.응답들 = [() => Promise.resolve(결과A), 오류400];
    render(감싸기(<자산배분탭 공유받은설정={설정A as any} />));
    await screen.findByRole("tablist", { name: "결과 보기" });
    await userEvent.click(screen.getByRole("button", { name: "설정 바꾸기" }));
    await userEvent.click(screen.getByLabelText("500만원"));
    await userEvent.click(screen.getByRole("button", { name: "결과 확인" }));
    await screen.findByText(/겹치는 기간이 너무 짧습니다/);
    expect(상태.보낸것[1].initial_amount, "500만원으로 다시 돌리긴 했다").toBe(5_000_000);
    // 앞 결과(2,000만원)는 그대로 화면에 있다
    expect(screen.getByText("₩50,000,000")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "결과 저장" }));
    await userEvent.type(screen.getByLabelText("이름"), "{Enter}");
    await waitFor(() => expect(backtestApi.saveExperiment).toHaveBeenCalledTimes(1));
    expect((vi.mocked(backtestApi.saveExperiment).mock.calls[0][0] as any).initial_amount).toBe(20_000_000);

    await userEvent.click(screen.getByRole("button", { name: "결과 공유" }));
    await waitFor(() => expect(상태.공유한것).toHaveLength(1));
    const 공유한것 = 공유읽기(new URL(상태.공유한것[0]).searchParams.get(공유열쇠)) as any;
    expect(공유한것.설정.initial_amount).toBe(20_000_000);
  });
});

describe("② 도는 중에 실험을 불러오면 앞 답은 버린다", () => {
  it("불러온 설정 옆에 앞 결과가 다시 붙지 않는다 — 막대도 바로 내려가고 빈 화면 안내가 나온다", async () => {
    const 되돌리기 = 넓게();
    try {
      let 풀기!: (v: unknown) => void;
      상태.응답들 = [() => new Promise((res) => { 풀기 = res; })];
      const { rerender } = render(감싸기(<자산배분탭 공유받은설정={설정A as any} />));
      await screen.findByRole("progressbar");
      rerender(감싸기(<자산배분탭 공유받은설정={설정A as any} 고른실험={실험QQQ as any} />));
      await screen.findByText("나스닥 100");
      expect(screen.queryByRole("progressbar"), "버린 계산의 막대가 남았다").toBeNull();
      await act(async () => { 풀기(결과A); });
      expect(screen.queryByRole("tablist", { name: "결과 보기" }), "앞 답이 불러온 설정 옆에 붙었다").toBeNull();
      expect(screen.getByText(/자산을 고르고/)).toBeInTheDocument();
    } finally {
      되돌리기();
    }
  });

  it("진행 막대는 도는 설정을 적는다 — 돌리는 사이 칸을 고쳐도", async () => {
    const 되돌리기 = 넓게();
    try {
      상태.응답들 = [() => new Promise(() => {})];
      render(감싸기(<자산배분탭 공유받은설정={설정A as any} />));
      await screen.findByRole("progressbar");
      expect(screen.getByText(/자산 2개 · 벤치마크까지 계산하고 있어요/)).toBeInTheDocument();
      // 넓은 화면은 도는 동안에도 설정 칸이 열려 있다 — 하나를 뺀다
      await userEvent.click(screen.getByRole("button", { name: "미국 장기국채 빼기" }));
      expect(screen.getByText(/자산 2개 · 벤치마크까지 계산하고 있어요/)).toBeInTheDocument();
    } finally {
      되돌리기();
    }
  });
});

describe("③ 불러오면 앞 오류도 내린다", () => {
  it("'겹치는 기간이 너무 짧습니다' 가 불러온 설정 위에 남지 않는다", async () => {
    상태.응답들 = [오류400];
    const { rerender } = render(감싸기(<자산배분탭 공유받은설정={설정A as any} />));
    await screen.findByText(/겹치는 기간이 너무 짧습니다/);
    rerender(감싸기(<자산배분탭 공유받은설정={설정A as any} 고른실험={실험QQQ as any} />));
    await screen.findByText("나스닥 100");
    expect(screen.queryByText(/겹치는 기간이 너무 짧습니다/)).toBeNull();
    expect(screen.getByText(/자산을 고르고/)).toBeInTheDocument();
  });
});

describe("④ 못 돌릴 설정은 보내기 전에 막는다", () => {
  const ok = { ...설정A };

  it.each([
    ["빈 시작일", { start_date: "" }, /시작일과 종료일을/],
    ["빈 종료일", { end_date: "" }, /시작일과 종료일을/],
    ["음수 비중", { assets: [{ ...ok.assets[0], weight: -10 }, ok.assets[1]] }, /0~100%/],
    ["100 넘는 비중", { assets: [{ ...ok.assets[0], weight: 150 }, ok.assets[1]] }, /0~100%/],
    ["숫자가 아닌 비중", { assets: [{ ...ok.assets[0], weight: NaN }, ok.assets[1]] }, /0~100%/],
    ["전부 0%", { assets: ok.assets.map((a) => ({ ...a, weight: 0 })) }, /비중을 적거나/],
    ["음수 적립", { contribution_period: "monthly", contribution_amount: -100 }, /추가 납입 금액/],
  ])("%s", (_n, 바꿀, 말) => {
    expect(못돌리는이유({ ...ok, ...(바꿀 as object) } as any)).toMatch(말);
  });

  it("되는 것은 그대로 된다 — 0% 가 섞여도, '동일 비중' 이면 전부 0% 여도, 100% 딱", () => {
    expect(못돌리는이유(ok)).toBeNull();
    expect(못돌리는이유({ ...ok, assets: [{ ...ok.assets[0], weight: 100 }, { ...ok.assets[1], weight: 0 }] })).toBeNull();
    expect(못돌리는이유({ ...ok, equal_weight: true, assets: ok.assets.map((a) => ({ ...a, weight: 0 })) })).toBeNull();
    expect(못돌리는이유({ ...ok, contribution_period: "monthly", contribution_amount: 500_000 })).toBeNull();
  });

  it("오류 카드의 '다시 시도' 도 같은 검사를 거친다 — 자산을 다 빼면 보내지 않고 이유를 말한다", async () => {
    상태.응답들 = [오류400, 오류400];
    render(감싸기(<자산배분탭 공유받은설정={설정A as any} />));
    await screen.findByText(/겹치는 기간이 너무 짧습니다/);
    await userEvent.click(screen.getByRole("button", { name: "S&P 500 빼기" }));
    await userEvent.click(screen.getByRole("button", { name: "미국 장기국채 빼기" }));
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(상태.보낸것, "막혀 있던 설정이 서버로 갔다").toHaveLength(1);
    expect(screen.getAllByText(/테스트할 자산을 하나 이상 골라 주세요/).length).toBeGreaterThan(0);
  });

  it("'다시 시도' 는 고칠 것이 없으면 다시 보낸다", async () => {
    상태.응답들 = [오류400, () => Promise.resolve(결과A)];
    render(감싸기(<자산배분탭 공유받은설정={설정A as any} />));
    await screen.findByText(/겹치는 기간이 너무 짧습니다/);
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    await screen.findByRole("tablist", { name: "결과 보기" });
    expect(상태.보낸것).toHaveLength(2);
  });
});

describe("⑤ 0% 자산은 돌릴 때 안 보낸다(저장·공유는 담은 그대로)", () => {
  const 섞인것 = { ...설정A, assets: [{ ...설정A.assets[0], weight: 100 },
                                      { symbol: "IBIT", market: "US" as const, name: "비트코인", weight: 0 }] };

  it("돌릴 때는 빼고, 저장할 때는 담는다", () => {
    expect(돌릴것(섞인것).assets.map((a) => a.symbol)).toEqual(["SPY"]);
    expect(보낼것(섞인것).assets.map((a) => a.symbol)).toEqual(["SPY", "IBIT"]);
  });

  it("'동일 비중' 이면 다 보낸다 — 적은 비중을 안 보기 때문이다", () => {
    expect(돌릴것({ ...섞인것, equal_weight: true }).assets.map((a) => a.symbol)).toEqual(["SPY", "IBIT"]);
  });

  it("화면에서 돌려도 0% 자산은 요청에 없다", async () => {
    상태.응답들 = [() => Promise.resolve(결과A)];
    render(감싸기(<자산배분탭 공유받은설정={섞인것 as any} />));
    await screen.findByRole("tablist", { name: "결과 보기" });
    expect(상태.보낸것[0].assets.map((a: any) => a.symbol)).toEqual(["SPY"]);
  });

  it("'동일 비중' 이면 '0% 는 결과에 안 들어가요' 라고 적지 않는다", async () => {
    render(감싸기(<자산배분탭 />));
    await userEvent.click(screen.getByRole("button", { name: "주식 60 · 채권 40 담기" }));
    const 비중칸 = screen.getAllByLabelText(/비중 \(%\)/)[0];
    fireEvent.change(비중칸, { target: { value: "0" } });
    expect(screen.getByText(/결과에 안 들어가요/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /고급 설정/ }));
    await userEvent.selectOptions(screen.getByLabelText("배분 기준"), "equal");
    expect(screen.queryByText(/결과에 안 들어가요/)).toBeNull();
  });
});

describe("⑥ 결과가 오면 초점을 결과 자리로", () => {
  it("좁은 화면 — 설정이 접혀 '결과 확인' 이 사라져도 초점이 body 로 떨어지지 않는다", async () => {
    let 풀기!: (v: unknown) => void;
    상태.응답들 = [() => new Promise((res) => { 풀기 = res; })];
    render(감싸기(<자산배분탭 />));
    await userEvent.click(screen.getByRole("button", { name: "주식 60 · 채권 40 담기" }));
    await userEvent.click(screen.getByLabelText("1000만원"));
    screen.getByRole("button", { name: "결과 확인" }).focus();
    await userEvent.keyboard("{Enter}");
    await act(async () => { 풀기(결과A); });
    await screen.findByRole("tablist", { name: "결과 보기" });
    expect(document.activeElement).not.toBe(document.body);
    expect(document.activeElement?.getAttribute("aria-label")).toBe("백테스트 결과");
    expect(screen.getByText("결과가 나왔어요")).toBeInTheDocument();
  });

  it("넓은 화면 — '결과 확인' 에 남은 초점은 뺏지 않는다", async () => {
    const 되돌리기 = 넓게();
    try {
      let 풀기!: (v: unknown) => void;
      상태.응답들 = [() => new Promise((res) => { 풀기 = res; })];
      render(감싸기(<자산배분탭 />));
      await userEvent.click(screen.getByRole("button", { name: "주식 60 · 채권 40 담기" }));
      await userEvent.click(screen.getByLabelText("1000만원"));
      const 단추 = screen.getByRole("button", { name: "결과 확인" });
      단추.focus();
      await userEvent.keyboard("{Enter}");
      await act(async () => { 풀기(결과A); });
      await screen.findByRole("tablist", { name: "결과 보기" });
      expect(document.activeElement).toBe(단추);
    } finally {
      되돌리기();
    }
  });
});

describe("⑦ 진행 상황은 답이 온 뒤에 다시 묻는다", () => {
  it("서버가 답을 안 하면(깨는 중) 요청이 쌓이지 않는다", async () => {
    vi.useFakeTimers();
    const 물어보기 = vi.fn(() => new Promise<null>(() => {}));
    render(<진행막대 열쇠="abcdefgh12" 예상={30} 어림글={() => ""} 아래글={() => ""} 물어보기={물어보기} />);
    await act(async () => { vi.advanceTimersByTime(8_000); });
    expect(물어보기).toHaveBeenCalledTimes(1);
  });

  it("답이 오면 0.8초 뒤에 또 묻는다 — 막대가 멈추지 않게", async () => {
    vi.useFakeTimers();
    const 물어보기 = vi.fn(() => Promise.resolve({ 단계: "시세", done: 1, total: 2, 글: "", percent: 30 }));
    const { unmount } = render(<진행막대 열쇠="abcdefgh12" 예상={30} 어림글={() => ""} 아래글={() => ""}
                                          물어보기={물어보기 as any} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(2_500); });
    expect(물어보기.mock.calls.length).toBeGreaterThanOrEqual(3);
    expect(물어보기.mock.calls.length).toBeLessThanOrEqual(4);
    unmount();
    const 그때 = 물어보기.mock.calls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(5_000); });
    expect(물어보기.mock.calls.length, "화면을 떠난 뒤에도 묻는다").toBe(그때);
  });
});

describe("⑧ 벤치마크 — 기간이 다르면 말하고, 바닥을 빼먹지 않는다", () => {
  const 벤치 = {
    key: "6040", name: "주식 60 · 채권 40", index_only: false, contributed: 20_000_000, final_value: 40_000_000,
    total_return: 100, twr_annual: 7, irr_annual: 7, mdd: 30, volatility: 10, sharpe: 0.6,
    yearly: [{ year: 2017, return: 8 }], curve: [],
  };

  it("벤치마크가 늦게 시작했으면 '같은 기간' 이라 적지 않고 언제부터인지 말한다", () => {
    render(<자산배분결과화면 r={{ ...결과A, benchmark: { ...벤치, start_date: "2019-01-02", end_date: "2026-11-04",
                                                         years: 7.8 } } as never} />);
    expect(screen.getByText("같은 납입 · 기간은 다름")).toBeInTheDocument();
    expect(screen.queryByText("같은 기간 · 같은 납입")).toBeNull();
    expect(screen.getByText(/2019\.01\.02부터 있어서/)).toBeInTheDocument();
    expect(screen.getByText(/내 조합보다 2\.2년 짧아요/)).toBeInTheDocument();
  });

  it("같은 날 시작했거나 옛 서버(기간을 안 줌)면 그대로 '같은 기간'", () => {
    const { unmount } = render(<자산배분결과화면 r={{ ...결과A, benchmark: { ...벤치, start_date: 결과A.start_date } } as never} />);
    expect(screen.getByText("같은 기간 · 같은 납입")).toBeInTheDocument();
    unmount();
    render(<자산배분결과화면 r={{ ...결과A, benchmark: 벤치 } as never} />);
    expect(screen.getByText("같은 기간 · 같은 납입")).toBeInTheDocument();
    expect(screen.queryByText(/부터 있어서/)).toBeNull();
  });

  it("낙폭 — 두 줄의 날을 다 모은다(벤치마크의 바닥 날이 내 날에 없어도 남는다)", async () => {
    /* 차트 안을 들여다보는 대신, 그래프에 넘기는 자료를 잡는다 — recharts 를 가짜로 바꿔 data 를 받는다 */
    const 받은자료: any[][] = [];
    vi.doMock("recharts", async () => {
      const 진짜 = await vi.importActual<any>("recharts");
      return { ...진짜, AreaChart: (p: any) => { 받은자료.push(p.data); return null; },
               ResponsiveContainer: (p: any) => p.children };
    });
    vi.resetModules();
    const { 낙폭칸: 새낙폭칸 } = await import("../allocation/Drawdown");
    render(<새낙폭칸 r={{
      drawdown: [{ date: "2009-01-02", dd: -10 }, { date: "2009-03-02", dd: -30 }, { date: "2009-06-01", dd: -5 }],
      benchmark: { name: "S&P500", drawdown: [{ date: "2009-01-02", dd: -12 }, { date: "2009-03-09", dd: -55 }] },
    }} />);
    await waitFor(() => expect(받은자료.length).toBeGreaterThan(0));
    const 자료 = 받은자료[받은자료.length - 1];
    expect(자료.map((x: any) => x.date)).toEqual(["2009-01-02", "2009-03-02", "2009-03-09", "2009-06-01"]);
    expect(자료.find((x: any) => x.date === "2009-03-09")).toEqual({ date: "2009-03-09", 벤치: -55 });
    expect(자료[0]).toEqual({ date: "2009-01-02", 내것: -10, 벤치: -12 });
    vi.doUnmock("recharts");
    void 낙폭칸;
  });
});
