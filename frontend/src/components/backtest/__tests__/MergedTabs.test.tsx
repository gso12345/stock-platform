/**
 * 백테스트 탭 합치기와 전체 점검 — 사용자: "단일종목 유니버스 팩터 합칠 수 있으면 합쳐주고 모두 오류 없는지 디자인은
 * 괜찮으지 성능은 괜찮은지 전체적으로 점검하고 업데이트해줘".
 *
 * 여기서 못 박는 것 —
 *   1) 한 번 돌린 탭(자산배분·팩터)은 다른 탭을 보고 와도 결과·도는 계산이 남는다. 안 돌린 탭은 예전처럼 내린다
 *   2) 서버가 말한 까닭을 결과 자리에 그대로 — 글을 오류 객체처럼 읽어 '서버에 연결하지 못했습니다' 가 되지 않게.
 *      유니버스는 실패해도 빈 화면이 떴다
 *   3) 유니버스에 '국내 시가총액 상위 100' — 국내 시장으로 보내고, 저장·공유한 것도 다시 열린다
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within, waitFor, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

const 상태 = vi.hoisted(() => ({
  팩터: null as unknown,
  전략들: [] as unknown[],
}));

vi.mock("@/api/stocks", () => ({
  backtestApi: {
    getStrategies: vi.fn(() => Promise.resolve(상태.전략들)),
    getExperiments: vi.fn(() => Promise.resolve([])),
    getProgress: vi.fn(() => Promise.resolve(null)),
    run: vi.fn(() => new Promise(() => {})),
    runUniverse: vi.fn(() => new Promise(() => {})),
    runPortfolio: vi.fn(() => new Promise(() => {})),
    runFactor: vi.fn(() => Promise.resolve(상태.팩터)),
    saveStrategy: vi.fn(), saveExperiment: vi.fn(), deleteStrategy: vi.fn(), deleteExperiment: vi.fn(),
  },
}));
vi.mock("@/store/authStore", () => ({ useAuthStore: () => ({ isLoggedIn: true, userId: 1 }) }));
vi.mock("@/hooks/useStockSearch", () => ({
  useStockSearch: () => ({ query: "", setQuery: vi.fn(), searching: false, results: [] }),
}));
vi.mock("@/components/chart/ChartFrame", () => ({
  default: ({ height }: { height: number }) => <div data-testid="그래프" style={{ height }} />,
}));

import Backtest from "@/pages/Backtest";
import { backtestApi, type 팩터결과 } from "@/api/stocks";
import { 못불러옴 } from "@/components/ui";
import { 부드럽게가기 } from "../SettingParts";
import { 공유읽기, 공유주소, type 유니버스설정 } from "../shareResult";
import { 돌린설정읽기 } from "../resultAnalysis";
import { 돌린말 } from "../LoadSavedModal";
import { 첫설정 } from "@/components/backtest/allocation/settings";
import { 탭으로 } from "./backtestTabs";

const api = vi.mocked(backtestApi);

const 팩터결과예 = (): 팩터결과 => ({
  universe: "KR_TOP", universe_label: "국내 시가총액 상위 100 (오늘 기준)", market: "KR",
  factor: "mom_12_1", factor_label: "모멘텀(12-1)", factor_desc: "",
  pick_pct: 20, rebalance: "monthly", cost_rate: 0.15, symbols_total: 100, symbols_used: 97,
  curve: [{ date: "2016-11-30", top: 100, bottom: 100, all: 100 },
          { date: "2026-11-13", top: 680.5, bottom: 190.2, all: 420.1 }],
  stats: {
    top: { total: 5.805, cagr: 0.2112, vol: 0.31, mdd: -0.412, sharpe: 0.8 },
    bottom: { total: 0.902, cagr: 0.066, vol: 0.27, mdd: -0.38, sharpe: 0.3 },
    all: { total: 3.201, cagr: 0.154, vol: 0.24, mdd: -0.27, sharpe: 0.7 },
  },
  versus: { excess: 0.0572, excess_bottom: -0.088, months_won: 0.546, years_won: 6, years: 10,
            first_half: 0.081, second_half: 0.034, turnover: 0.183, cost_drag: 0.0066 },
  years: [{ year: 2017, top: 0.31, bottom: 0.05, all: 0.22, months: 12 }],
  picks: { date: "2026-11-13", items: [{ symbol: "005930", name: "삼성전자", value: 0.42 }] },
  months: 120, rebalances: 120, avg_eligible: 96.2, avg_picked: 19.2,
  생존편향: "종목 100개는 오늘 기준 목록이에요.",
});

const 거절 = (status: number, detail: unknown) => Object.assign(new Error("요청 실패"), { response: { status, data: { detail } } });

function 그리기(주소 = "/backtest") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={[주소]}>
      <QueryClientProvider client={qc}><Backtest /></QueryClientProvider>
    </MemoryRouter>,
  );
}

/** 자산배분을 돌린 채로 연다 — 공유받은 주소는 넣고 바로 돌린다(기본 설정은 자산·금액이 비어 못 돌린다) */
const 배분설정 = { ...첫설정(new Date(2026, 10, 4)), initial_amount: 20_000_000 as const,
  assets: [{ symbol: "SPY", market: "US" as const, name: "S&P 500", weight: 60 },
           { symbol: "TLT", market: "US" as const, name: "미국 장기국채", weight: 40 }] };
const 배분돌리며열기 = () => 그리기(`/backtest?${new URL(공유주소({ 탭: "alloc", 설정: 배분설정 }, "https://x.test")).search.slice(1)}`);

/** 지금 보이는(숨긴 탭 밖의) 것만 */
const 보이는것 = (els: HTMLElement[]) => els.filter((el) => !el.closest("[hidden]"));

beforeEach(() => {
  vi.clearAllMocks();
  상태.팩터 = 팩터결과예(); 상태.전략들 = [];
});

describe("1) 한 번 돌린 탭은 다른 탭을 보고 와도 남는다", () => {
  it("팩터 결과 — 자산배분을 보고 와도 그대로, 다시 돌리지 않는다", async () => {
    그리기();
    await 탭으로("팩터");
    await userEvent.click(screen.getByRole("button", { name: "팩터 백테스트" }));
    expect(await screen.findByTestId("팩터한줄")).toBeVisible();
    // 같은 '종목 전략' 안의 다른 칩 — 팩터 결과는 숨고 단일 종목만 보인다
    await 탭으로("단일 종목");
    expect(screen.getByTestId("팩터한줄")).not.toBeVisible();
    expect(screen.getByRole("button", { name: /백테스트 실행/ })).toBeVisible();
    expect(screen.queryByRole("button", { name: "팩터 백테스트" })).toBeNull();
    await 탭으로("팩터");
    expect(screen.getByTestId("팩터한줄")).toBeVisible();
    await 탭으로("자산배분");
    // 숨겨 둘 뿐 — 보이지 않고, 읽어 주는 사람에게도 안 읽힌다
    expect(screen.getByTestId("팩터한줄")).not.toBeVisible();
    expect(screen.queryByRole("heading", { name: /팩터/ })).toBeNull();
    await 탭으로("종목 전략");
    expect(screen.getByRole("tab", { name: "팩터" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByTestId("팩터한줄")).toBeVisible();
    expect(api.runFactor).toHaveBeenCalledTimes(1);
  });

  it("팩터 — 도는 중에 다른 탭을 봐도 계산이 이어지고, 돌아오면 결과가 있다", async () => {
    let 끝내기: (v: 팩터결과) => void = () => {};
    api.runFactor.mockImplementationOnce(() => new Promise<팩터결과>((r) => { 끝내기 = r; }));
    그리기();
    await 탭으로("팩터");
    await userEvent.click(screen.getByRole("button", { name: "팩터 백테스트" }));
    await 탭으로("단일 종목");
    끝내기(팩터결과예());
    await 탭으로("팩터");
    expect(await screen.findByTestId("팩터한줄")).toBeVisible();
    expect(api.runFactor).toHaveBeenCalledTimes(1);
  });

  it("자산배분 — 도는 중에 종목 전략을 보고 와도 그 계산이 그대로(새로 돌리지 않는다)", async () => {
    배분돌리며열기();
    await waitFor(() => expect(api.runPortfolio).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("button", { name: /분석 중|계산 중|결과 확인/ })).toBeDisabled();
    await 탭으로("단일 종목");
    // 숨긴 자산배분의 칸은 보이지 않는다 — 보이는 '시작일' 은 단일 종목의 것 하나
    expect(보이는것(screen.getAllByLabelText("시작일"))).toHaveLength(1);
    await 탭으로("자산배분");
    expect(screen.getByRole("button", { name: /분석 중|계산 중|결과 확인/ })).toBeDisabled();
    expect(api.runPortfolio).toHaveBeenCalledTimes(1);
  });

  it("안 돌린 탭은 내린다 — 같은 이름표가 화면에 겹치지 않는다", async () => {
    그리기();
    await 탭으로("팩터");
    expect(screen.getAllByLabelText("시작일")).toHaveLength(1);
    await 탭으로("단일 종목");
    expect(screen.getAllByLabelText("시작일")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "팩터 백테스트" })).toBeNull();
  });

  it("기간 칸의 이름표는 칸마다 따로 — 숨긴 탭의 칸을 가리키지 않는다", async () => {
    배분돌리며열기();                                    // 돌린 자산배분은 숨겨 둔다
    await waitFor(() => expect(api.runPortfolio).toHaveBeenCalledTimes(1));
    await 탭으로("단일 종목");
    const 칸들 = screen.getAllByLabelText("시작일");
    expect(칸들).toHaveLength(2);
    expect(new Set(칸들.map((x) => x.id)).size, "두 칸이 같은 id 다").toBe(2);
    const 보이는칸 = 보이는것(칸들)[0];
    fireEvent.change(보이는칸, { target: { value: "2021-01-04" } });
    expect((보이는칸 as HTMLInputElement).value).toBe("2021-01-04");
  });

  it("숨긴 탭의 계산이 끝나도 화면이 그 자리로 튀지 않는다", () => {
    const 숨김 = document.createElement("div");
    숨김.hidden = true;
    const 안 = document.createElement("div");
    숨김.appendChild(안);
    document.body.appendChild(숨김);
    const 보이는 = document.createElement("div");
    document.body.appendChild(보이는);
    const 가기 = vi.fn();
    안.scrollIntoView = 가기;
    보이는.scrollIntoView = 가기;
    부드럽게가기(안);
    expect(가기).not.toHaveBeenCalled();
    부드럽게가기(보이는);
    expect(가기).toHaveBeenCalledTimes(1);
    부드럽게가기(null);
    expect(가기).toHaveBeenCalledTimes(1);
    숨김.remove(); 보이는.remove();
  });
});

describe("2) 서버가 말한 까닭을 결과 자리에 그대로", () => {
  it("공용 '못불러옴' — 글은 그대로 적고 '서버가 자고 있었다면…' 은 빼고, 오류 객체는 예전처럼 사람 말로", () => {
    const { unmount } = render(<못불러옴 사유="기간이 너무 짧아요 — 1년 넘게 잡아 주세요" 다시={() => {}} />);
    expect(screen.getByText("기간이 너무 짧아요 — 1년 넘게 잡아 주세요")).toBeInTheDocument();
    expect(screen.queryByText("서버에 연결하지 못했습니다")).toBeNull();
    expect(screen.queryByText(/서버가 자고 있었다면/)).toBeNull();
    unmount();
    render(<못불러옴 사유={{ response: { status: 503 } }} />);
    expect(screen.getByText("서버에 문제가 있어 불러오지 못했습니다")).toBeInTheDocument();
    expect(screen.getByText(/서버가 자고 있었다면/)).toBeInTheDocument();
  });

  it("빈 글이면 오류 객체처럼 — '불러오지 못했습니다' 가 아니라 빈칸이 되지 않게", () => {
    render(<못불러옴 사유="  " />);
    expect(screen.getByRole("status").textContent).not.toMatch(/^\s*$/);
  });

  it("자산배분 — 서버의 까닭(422)을 그대로, 다시 돌리는 동안에는 내린다", async () => {
    api.runPortfolio.mockImplementationOnce(() => Promise.reject(거절(422, "시세가 있는 기간이 너무 짧아요")));
    배분돌리며열기();
    expect(await screen.findByText("시세가 있는 기간이 너무 짧아요")).toBeInTheDocument();
    expect(screen.queryByText("서버에 연결하지 못했습니다")).toBeNull();
    // 다시 시도 — 도는 동안에는 앞 오류가 진행 막대와 같이 떠 있지 않다
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    await waitFor(() => expect(api.runPortfolio).toHaveBeenCalledTimes(2));
    expect(screen.queryByText("시세가 있는 기간이 너무 짧아요")).toBeNull();
  });

  it("단일 종목 — 결과 자리에 서버의 까닭(예전엔 '불러오지 못했습니다 · 서버가 자고 있었다면…')", async () => {
    api.run.mockImplementationOnce(() => Promise.reject(거절(422, "고른 기간에 시세가 없어요")));
    그리기();
    await 탭으로("단일 종목");
    await userEvent.click(screen.getByRole("button", { name: /백테스트 실행/ }));
    const 칸 = await screen.findByRole("status");
    expect(within(칸).getByText("고른 기간에 시세가 없어요")).toBeInTheDocument();
    expect(within(칸).queryByText(/서버가 자고 있었다면/)).toBeNull();
    // 같은 말을 설정 칸에 또 적지 않는다
    expect(screen.getAllByText("고른 기간에 시세가 없어요")).toHaveLength(1);
    await userEvent.click(within(칸).getByRole("button", { name: "다시 시도" }));
    expect(api.run).toHaveBeenCalledTimes(2);
  });

  it("유니버스 — 실패하면 빈 화면이 아니라 까닭과 '다시 시도'", async () => {
    api.runUniverse.mockImplementationOnce(() => Promise.reject(거절(400, "종목 목록이 비어있습니다")));
    그리기();
    await 탭으로("유니버스");
    await userEvent.click(screen.getByRole("button", { name: "유니버스 백테스트" }));
    expect(await screen.findByText("종목 목록이 비어있습니다")).toBeInTheDocument();
    expect(screen.queryByText("고른 목록의 모든 종목에 같은 조건을 돌려요")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(api.runUniverse).toHaveBeenCalledTimes(2);
  });

  it("단일 종목의 실패가 유니버스 칩으로 옮겨 가지 않는다", async () => {
    api.run.mockImplementationOnce(() => Promise.reject(거절(422, "고른 기간에 시세가 없어요")));
    그리기();
    await 탭으로("단일 종목");
    await userEvent.click(screen.getByRole("button", { name: /백테스트 실행/ }));
    await screen.findByText("고른 기간에 시세가 없어요");
    await 탭으로("유니버스");
    expect(screen.queryByText("고른 기간에 시세가 없어요")).toBeNull();
    expect(screen.getByText("고른 목록의 모든 종목에 같은 조건을 돌려요")).toBeInTheDocument();
  });
});

describe("3) 유니버스에 '국내 시가총액 상위 100'", () => {
  it("고르면 국내 시장으로 보낸다", async () => {
    그리기();
    await 탭으로("유니버스");
    await userEvent.click(screen.getByRole("button", { name: /국내 시가총액 상위 100/ }));
    await userEvent.click(screen.getByRole("button", { name: "유니버스 백테스트" }));
    expect(api.runUniverse.mock.calls[0][0]).toMatchObject({ universe: "KR_TOP", market: "KR" });
  });

  it("목록 이름에 개수와 '오늘 기준' — 팩터 탭과 같은 이름", async () => {
    그리기();
    await 탭으로("유니버스");
    for (const 이름 of ["미국 대형주 318 (오늘 기준)", "국내 시가총액 상위 100 (오늘 기준)", "KOSPI 대형주 30 (오늘 기준)",
                       "KOSDAQ 15 (오늘 기준)", "글로벌 ETF 23"]) {
      expect(screen.getByRole("button", { name: 이름 })).toBeInTheDocument();
    }
  });

  it("접힌 요약 — '(오늘 기준)' 없이 한 줄에, 고치다 접어도 결과를 낸 설정으로", async () => {
    api.runUniverse.mockImplementationOnce(() => Promise.resolve({
      universe: "KR_TOP", total_symbols: 100, tested: 2,
      results: [{ symbol: "005930", name: "삼성전자", market: "KR", total_return: 40, annual_return: 12, mdd: 20,
                  sharpe_ratio: 0.8, win_rate: 60, total_trades: 10, profit_factor: 1.5 }],
      all_returns: [40, -10],
      생존편향: "종목 100개는 오늘 기준 목록이에요.",
    } as never));
    그리기();
    await 탭으로("유니버스");
    await userEvent.click(screen.getByRole("button", { name: /국내 시가총액 상위 100/ }));
    await userEvent.click(screen.getByRole("button", { name: "유니버스 백테스트" }));
    const 첫줄 = await screen.findByText("국내 시가총액 상위 100 · 상위 20개");
    // 한 줄로 자르지 않는다 — 폰(360)에서 '상위 20개' 가 잘렸다(찍어 보고 찾았다)
    expect(첫줄.className).toMatch(/line-clamp-2/);
    expect(첫줄.className).not.toMatch(/truncate/);
    // 편집 칸을 열어 목록과 개수를 바꾸고(돌리지 않고) 다시 접는다 — 요약은 이 결과를 낸 것 그대로
    await userEvent.click(screen.getByRole("button", { name: "설정 바꾸기" }));
    await userEvent.click(screen.getByRole("button", { name: /KOSPI 대형주 30/ }));
    fireEvent.change(screen.getByLabelText("상위 N개"), { target: { value: "10" } });
    await userEvent.click(screen.getByRole("button", { name: /^설정 접기/ }));
    expect(screen.getByText("국내 시가총액 상위 100 · 상위 20개")).toBeInTheDocument();
    expect(screen.queryByText(/KOSPI 대형주 30 · 상위 10개/)).toBeNull();
    // 저장 이름도 '(오늘 기준)' 없이 — 'KOSPI 대형주 30 (오늘 기준) 전략' 은 어색하다
    await userEvent.click(screen.getByRole("button", { name: "결과 저장" }));
    expect((screen.getByLabelText("이름") as HTMLInputElement).value).toBe("국내 시가총액 상위 100 전략");
  });

  it("단일 종목도 — 고치다 접으면 요약은 결과를 낸 금액·기간 그대로", async () => {
    api.run.mockImplementationOnce(() => Promise.resolve({
      start_date: "2021-11-17", end_date: "2026-11-16", years: 5,
      total_return: 12.3, annual_return: 2.35, mdd: 8.1, sharpe_ratio: 1.7,
      win_rate: 62.5, total_trades: 8, avg_profit: 1.2, avg_loss: -0.8,
      profit_factor: 1.9, costs: 0, cost_rate: 0, risk_free_rate: 0,
      equity_curve: [{ date: "2021-11-17", value: 10_000_000 }, { date: "2026-11-16", value: 11_230_000 }],
      trades: [], buy_and_hold: { total_return: 20.0, annual_return: 3.7, mdd: 30.0 },
    } as never));
    그리기();
    await 탭으로("단일 종목");
    await userEvent.click(screen.getByRole("button", { name: /백테스트 실행/ }));
    const 요약 = await screen.findByText(/^5년 · 1,?000만원 · 진입 1조건 · 청산 1조건$/);
    const 처음 = 요약.textContent;
    await userEvent.click(screen.getByRole("button", { name: "설정 바꾸기" }));
    await userEvent.click(screen.getByLabelText("1억원"));
    await userEvent.click(screen.getByRole("button", { name: "3년" }));
    await userEvent.click(screen.getByRole("button", { name: /^설정 접기/ }));
    expect(screen.getByText(처음!)).toBeInTheDocument();
    expect(screen.queryByText(/^3년 · 1억원/)).toBeNull();
  });

  it("저장한 전략·공유 주소에 실린 KR_TOP 도 다시 열린다", () => {
    const 돌린 = { kind: "universe", start_date: "2021-01-04", end_date: "2026-01-02", capital: 10_000_000,
                   position_size: 95, cost_rate: 0, universe: "KR_TOP", rank_by: "sharpe_ratio", top_n: 10 };
    expect(돌린설정읽기(돌린)).toMatchObject({ universe: "KR_TOP", top_n: 10 });
    expect(돌린말(돌린)).toMatch(/^국내 시총 상위 100 상위 10개/);
    expect(돌린설정읽기({ ...돌린, universe: "NASDAQ" })).toBeNull();
    const 설정: 유니버스설정 = {
      universe: "KR_TOP", rank_by: "total_return", top_n: 20, start_date: "2021-01-04", end_date: "2026-01-02",
      capital: 10_000_000, stop_loss: "", take_profit: "", position_size: 95, cost_rate: 0,
      entry: { logic: "AND", conditions: [{ indicator: "RSI", operator: "<", value: 30, period: 14 }] },
      exit: { logic: "OR", conditions: [{ indicator: "RSI", operator: ">", value: 70, period: 14 }] } };
    const 주소 = 공유주소({ 탭: "universe", 설정 }, "https://x.test");
    const 받은 = 공유읽기(new URL(주소).searchParams.get("bt")!);
    expect(받은).toMatchObject({ 탭: "universe", 설정: { universe: "KR_TOP" } });
  });

  it("불러오기에서 연 KR_TOP 전략은 유니버스 칩에서 그 목록이 골라진 채로", async () => {
    상태.전략들 = [{
      id: 7, name: "국내 RSI", version: 1, market: "KR", created_at: "2026-11-01",
      entry_conditions: { logic: "AND", conditions: [{ indicator: "RSI", operator: "<", value: 30, period: 14 }] },
      exit_conditions: { logic: "OR", conditions: [{ indicator: "RSI", operator: ">", value: 70, period: 14 }] },
      run_settings: { kind: "universe", start_date: "2021-01-04", end_date: "2026-01-02", capital: 10_000_000,
                      position_size: 95, cost_rate: 0, universe: "KR_TOP", rank_by: "total_return", top_n: 20 },
    }];
    그리기("/backtest?strategy=7");
    await waitFor(() => expect(screen.getByRole("tab", { name: "유니버스" }).getAttribute("aria-selected")).toBe("true"));
    expect(screen.getByRole("tab", { name: "종목 전략" }).getAttribute("aria-selected")).toBe("true");
    const 칩 = screen.getByRole("button", { name: /국내 시가총액 상위 100/ });
    expect(칩.className).toMatch(/border-accent-blue/);
  });
});
