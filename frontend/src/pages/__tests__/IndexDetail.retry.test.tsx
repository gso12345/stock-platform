/**
 * 지수 상세 — 그래프가 빈 채로 오거나 실패할 때 다시 묻는 간격.
 *
 * 예전엔 빈 동안 4초마다 끝없이 물었다. 실패해도(값이 없으니 '비었다') 그대로였다 — 코스피100 처럼 원천이 없는
 * 지수의 상세를 열어 두면 화면 하나가 분당 15번 서버를 두드렸고, 서버는 그때마다 야후·KRX 를 새로 불렀다(점검).
 * 이제 다섯 번만 재촉하고 멈추며, 실패하는 동안은 1분마다다(대시보드 순위·뉴스와 같은 규칙 — utils/refetch).
 */
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";

vi.mock("@/components/chart/StockChart", () => ({ default: () => <div data-testid="차트" /> }));
/* 흐름 차트(기본)는 그리지 않고 자리만 — 재촉 간격만 본다 */
vi.mock("@/components/chart/ChartFrame", () => ({
  그래프미리받기: vi.fn(),
  default: () => <div data-testid="흐름" />,
}));
vi.mock("@/api/stocks", () => ({
  dashboardApi: {
    getIndexDetail: vi.fn(() => Promise.resolve({ index: "KOSPI100", name: "코스피 100", value: 2701.5, change: 1, change_rate: 0.1 })),
    getIndexOHLCV: vi.fn(),
  },
}));

import IndexDetail from "../IndexDetail";
import { dashboardApi } from "@/api/stocks";

const 차트셈 = () => vi.mocked(dashboardApi.getIndexOHLCV).mock.calls.length;
const 지나기 = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };

function 띄우기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/index/KOSPI100"]}>
        <Routes><Route path="/index/:name" element={<IndexDetail />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.mocked(dashboardApi.getIndexOHLCV).mockReset();
  localStorage.clear();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("지수 상세 그래프를 다시 묻는 간격 — 캔들(자세히)", () => {
  /* 캔들은 '자세히' 를 골라 둔 사람에게만 나온다 — 고른 것은 이 기기에 남는다(종목 상세와 같은 칸) */
  beforeEach(() => { localStorage.setItem("내자산:자세한차트", "true"); });

  it("빈 채로 오면 다섯 번만 재촉하고 멈춘다", async () => {
    vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation(() => Promise.resolve([]) as any);
    띄우기();
    await 지나기(10);
    expect(차트셈()).toBe(1);
    await 지나기(4_000 * 5 + 100);                                 // 4·8·12·16·20초
    expect(차트셈()).toBe(6);
    await 지나기(120_000);                                         // 그 뒤로는 안 묻는다
    expect(차트셈()).toBe(6);
  });

  it("실패하는 동안에는 1분마다 — 4초로 두드리지 않는다", async () => {
    vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation(() => Promise.reject(new Error("503")) as any);
    띄우기();
    await 지나기(10);
    expect(차트셈()).toBe(1);
    await 지나기(59_000);
    expect(차트셈()).toBe(1);
    await 지나기(2_000);
    expect(차트셈()).toBe(2);
  });

  it("받으면 더 묻지 않는다", async () => {
    vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation(() => Promise.resolve([
      { date: "2026-12-01", open: 1, high: 2, low: 0.5, close: 1.5, volume: 10 },
    ]) as any);
    띄우기();
    await 지나기(10);
    await 지나기(120_000);
    expect(차트셈()).toBe(1);
  });
});

describe("지수 상세 그래프를 다시 묻는 간격 — 흐름(기본)", () => {
  it("빈 채로 오면 캔들처럼 다섯 번만 재촉하고 멈춘다", async () => {
    vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation(() => Promise.resolve([]) as any);
    띄우기();
    await 지나기(10);
    expect(차트셈()).toBe(1);
    await 지나기(4_000 * 5 + 100);
    expect(차트셈()).toBe(6);
    await 지나기(120_000);
    expect(차트셈()).toBe(6);
    // 흐름 차트의 칩 기간(3개월 일봉)만 물었다 — 캔들의 전체 일봉(max)은 묻지 않는다
    expect(vi.mocked(dashboardApi.getIndexOHLCV).mock.calls.every(([, 기간, 간격]) => 기간 === "3mo" && 간격 === "1d")).toBe(true);
  });

  it("실패하는 동안에는 1분마다", async () => {
    vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation(() => Promise.reject(new Error("503")) as any);
    띄우기();
    await 지나기(10);
    expect(차트셈()).toBe(1);
    await 지나기(59_000);
    expect(차트셈()).toBe(1);
    await 지나기(2_000);
    expect(차트셈()).toBe(2);
  });
});
