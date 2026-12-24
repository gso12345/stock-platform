/**
 * 자료만 바뀌면 차트를 새로 만들지 않는다 — 값만 갈아 끼우고 보던 자리를 지킨다.
 *
 * 예전엔 data 가 차트 만들기 effect 의 의존성이라, 분봉이 15초마다 새로 올 때도, 왼쪽 끝에서 옛 봉을 더
 * 받을 때도 차트를 부수고 다시 만들었다. 캔버스가 비었다 다시 그려지며 깜빡였고, 보던 확대·스크롤이
 * 처음(마지막 100봉)으로 돌아갔다 — 옛 봉을 보려고 끌고 간 사람이 받자마자 오늘로 튕겨 나왔다.
 *
 * 그리기 라이브러리는 부른 것을 적어 두는 가짜로 바꾼다. 사용자가 끄는 것은 가짜 차트의 '끌기' 로 흉내 낸다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, within } from "@testing-library/react";

const 기록 = vi.hoisted(() => ({ 차트들: [] as any[] }));

vi.mock("lightweight-charts", () => {
  const 시리즈만들기 = (종류: string, 설정: any) => {
    const s: any = { 종류, 설정, 자료: [] as any[] };
    s.setData = vi.fn((d: any[]) => { s.자료 = d; });
    s.applyOptions = vi.fn();
    s.createPriceLine = vi.fn(() => ({}));
    s.removePriceLine = vi.fn();
    return s;
  };
  const 차트만들기 = () => {
    const c: any = { 시리즈들: [] as any[], 범위구독: [] as ((r: unknown) => void)[], 범위: null };
    const 더하기 = (종류: string) => (설정: any) => {
      const s = 시리즈만들기(종류, 설정);
      c.시리즈들.push(s);
      return s;
    };
    c.addCandlestickSeries = 더하기("캔들");
    c.addLineSeries = 더하기("선");
    c.addAreaSeries = 더하기("면");
    c.addHistogramSeries = 더하기("막대");
    c.addCustomSeries = (_뷰: unknown, 설정: any) => 더하기("구름")(설정);
    c.ts = {
      fitContent: vi.fn(),
      setVisibleLogicalRange: vi.fn((r: any) => { c.범위 = r; }),
      getVisibleLogicalRange: () => c.범위,
      subscribeVisibleLogicalRangeChange: (f: (r: unknown) => void) => { c.범위구독.push(f); },
      subscribeVisibleTimeRangeChange: () => {},
      getVisibleRange: () => null,
      setVisibleRange: () => {},
    };
    c.timeScale = () => c.ts;
    c.priceScale = () => ({ applyOptions: () => {}, width: () => 0 });
    c.subscribeCrosshairMove = () => {};
    c.applyOptions = vi.fn();
    c.remove = vi.fn();
    /** 사용자가 끌어서 보는 구간을 바꾼 것처럼 — 차트가 구독자에게 알린다 */
    c.끌기 = (r: { from: number; to: number }) => { c.범위 = r; c.범위구독.forEach((f: (r: unknown) => void) => f(r)); };
    return c;
  };
  return {
    createChart: () => { const c = 차트만들기(); 기록.차트들.push(c); return c; },
    customSeriesDefaultOptions: {},
    ColorType: { Solid: "solid" },
    CrosshairMode: { Normal: 0, Magnet: 1 },
    LineStyle: { Solid: 0, Dotted: 1, Dashed: 2, LargeDashed: 3, SparseDotted: 4 },
    PriceScaleMode: { Normal: 0, Logarithmic: 1, Percentage: 2, IndexedTo100: 3 },
  };
});

/* RSI 를 몇 번 셈하는지 센다 — 값은 진짜 함수가 낸다 */
vi.mock("@/components/chart/indicators", async (원래) => {
  const 모듈 = await 원래<typeof import("@/components/chart/indicators")>();
  return { ...모듈, calcRSI: vi.fn(모듈.calcRSI) };
});

import StockChart from "@/components/chart/StockChart";
import { 같은봉들, 보던구간옮김 } from "@/components/chart/stock/seriesData";
import { calcRSI } from "@/components/chart/indicators";
import { useSettingsStore } from "@/store/settingsStore";

/** i 번째 날의 봉. i 가 음수면 그보다 옛날 — 앞에 붙는 옛 봉 */
const 봉 = (i: number) => {
  const 날 = new Date(Date.UTC(2020, 0, 1 + i)).toISOString().slice(0, 10);
  return { date: 날, open: 1000 + i, high: 1002 + i, low: 998 + i, close: 1000 + i, volume: 100 + i };
};
const 봉들 = (n: number, 시작 = 0) => Array.from({ length: n }, (_, i) => 봉(시작 + i));
/** 본 차트(아래 칸이 있으면 그 뒤에 만들어진다) */
const 본차트 = () => 기록.차트들[0];
const 캔들 = () => 본차트().시리즈들.find((s: any) => s.종류 === "캔들");

beforeEach(() => {
  기록.차트들.length = 0;
  localStorage.clear();
  document.documentElement.className = "dark";
  useSettingsStore.getState().setColorScheme("red-blue");
  vi.mocked(calcRSI).mockClear();
});

describe("같은봉들 — 폴링이 같은 값을 또 실어 왔나", () => {
  const 묶음 = 봉들(5).map((b) => ({ ...b, time: b.date }));
  const 고친 = (칸: number, 바꿀: object) => 묶음.map((b, i) => (i === 칸 ? { ...b, ...바꿀 } : { ...b }));

  it("같은 봉이면 같다 — 새 배열이어도", () => {
    expect(같은봉들(묶음, 묶음.map((b) => ({ ...b })))).toBe(true);
    expect(같은봉들([], [])).toBe(true);
  });

  it("길이가 다르면 다르다 — 새 봉이 붙었다", () => {
    expect(같은봉들(묶음, 묶음.slice(0, 4))).toBe(false);
  });

  it("마지막 봉의 종가가 바뀌면 다르다 — 지금 봉은 거기서 움직인다", () => {
    expect(같은봉들(묶음, 고친(4, { close: 묶음[4].close + 1 }))).toBe(false);
  });

  it("마지막 봉의 고가·저가·거래량·때가 바뀌어도 다르다", () => {
    expect(같은봉들(묶음, 고친(4, { high: 9999 }))).toBe(false);
    expect(같은봉들(묶음, 고친(4, { low: 1 }))).toBe(false);
    expect(같은봉들(묶음, 고친(4, { volume: 1 }))).toBe(false);
    expect(같은봉들(묶음, 고친(4, { time: "2099-01-01" }))).toBe(false);
  });

  it("첫 봉의 때가 다르면 다르다 — 앞에서 하나 빠지고 뒤에 하나 붙은 창", () => {
    expect(같은봉들(묶음, 고친(0, { time: "1999-01-01" }))).toBe(false);
  });

  it("거래량이 없으면 0 으로 본다", () => {
    const 량없음 = 묶음.map(({ volume: _, ...b }) => b);
    const 끝만0 = 량없음.map((b, i) => (i === 4 ? { ...b, volume: 0 } : b));
    expect(같은봉들(량없음, 끝만0)).toBe(true);
  });
});

describe("보던구간옮김 — 갈아 끼운 뒤 같은 봉을 같은 자리에", () => {
  const 묶음 = (n: number, 시작 = 0) => 봉들(n, 시작).map((b) => ({ time: b.date }));

  it("오른쪽 끝을 보고 있었으면 늘어난 만큼 따라간다", () => {
    expect(보던구간옮김(묶음(300), 묶음(301), { from: 200, to: 299 })).toBe(1);
    /* 오른쪽에 빈칸을 두고 보고 있어도 끝이다 */
    expect(보던구간옮김(묶음(300), 묶음(302), { from: 205, to: 304.5 })).toBe(2);
  });

  it("가운데를 보고 있었으면 새 봉이 붙어도 그대로", () => {
    expect(보던구간옮김(묶음(300), 묶음(301), { from: 50, to: 150 })).toBe(0);
  });

  it("앞에 옛 봉이 붙으면(더 받기) 붙은 만큼 민다", () => {
    expect(보던구간옮김(묶음(500), 묶음(700, -200), { from: 0, to: 100 })).toBe(200);
  });

  it("앞쪽 봉이 빠지면(분봉 창이 밀림) 빠진 만큼 당긴다", () => {
    expect(보던구간옮김(묶음(300), 묶음(300, 5), { from: 50, to: 150 })).toBe(-5);
  });

  it("이어 볼 봉이 없으면 null — 끝을 보고 있었어도 통째로 바뀐 자료는 따라가지 않는다", () => {
    expect(보던구간옮김(묶음(300), 묶음(300, 1000), { from: 50, to: 150 })).toBeNull();
    expect(보던구간옮김(묶음(300), 묶음(300, 1000), { from: 200, to: 299 })).toBeNull();
    expect(보던구간옮김([], 묶음(3), { from: 0, to: 2 })).toBeNull();
  });
});

describe("자료만 바뀌면 차트를 새로 만들지 않는다", () => {
  it("새 봉이 오면 값만 갈아 끼운다 — 차트는 그대로", () => {
    const { rerender } = render(<StockChart data={봉들(300)} height={300} />);
    expect(기록.차트들).toHaveLength(1);
    expect(캔들().자료).toHaveLength(300);
    rerender(<StockChart data={봉들(301)} height={300} />);
    expect(기록.차트들, "자료가 바뀌었다고 차트를 다시 만들었다").toHaveLength(1);
    expect(본차트().remove).not.toHaveBeenCalled();
    expect(캔들().자료).toHaveLength(301);
  });

  it("같은 봉이 또 오면 다시 채우지 않는다 — 마지막 값이 바뀌면 채운다", () => {
    const 처음 = 봉들(300);
    const { rerender } = render(<StockChart data={처음} height={300} />);
    expect(캔들().setData).toHaveBeenCalledTimes(1);
    rerender(<StockChart data={처음.map((b) => ({ ...b }))} height={300} />);
    expect(캔들().setData).toHaveBeenCalledTimes(1);
    const 움직인 = 처음.map((b, i) => (i === 299 ? { ...b, close: b.close + 3, high: b.high + 3 } : b));
    rerender(<StockChart data={움직인} height={300} />);
    expect(캔들().setData).toHaveBeenCalledTimes(2);
    expect(캔들().자료[299].close).toBe(움직인[299].close);
  });

  it("높이만 바뀌면 크기만 바꾼다", () => {
    const { rerender } = render(<StockChart data={봉들(300)} height={300} />);
    rerender(<StockChart data={봉들(300)} height={500} />);
    expect(기록.차트들).toHaveLength(1);
    expect(본차트().applyOptions).toHaveBeenCalledWith({ height: 500 });
  });

  it("이동평균 기간을 바꾸면 다시 만들지 않고 다시 채운다 — 이름표도 따라 바뀐다", () => {
    render(<StockChart data={봉들(300)} height={300} />);
    fireEvent.click(screen.getByRole("button", { name: "지표 설정" }));
    fireEvent.change(screen.getAllByRole("spinbutton")[0], { target: { value: "25" } });
    expect(기록.차트들).toHaveLength(1);
    const [, , MA선] = 본차트().시리즈들;                 // 캔들 · 거래량 · MA · MA
    expect(MA선.자료).toHaveLength(300 - 25 + 1);
    expect(screen.getByRole("button", { name: "MA25" })).toBeInTheDocument();
  });

  it("한 번 채울 때 RSI 를 한 번만 센다 — 아래 칸과 읽는 줄이 같이 쓴다", () => {
    localStorage.setItem("stkplt_chart_v2", JSON.stringify({ rsi: true }));
    const { rerender } = render(<StockChart data={봉들(300)} height={300} />);
    expect(calcRSI).toHaveBeenCalledTimes(1);
    rerender(<StockChart data={봉들(301)} height={300} />);
    expect(calcRSI).toHaveBeenCalledTimes(2);
  });
});

describe("보던 자리를 지킨다", () => {
  const 마지막구간 = () => 본차트().ts.setVisibleLogicalRange.mock.lastCall?.[0];

  it("처음에는 마지막 100봉", () => {
    render(<StockChart data={봉들(300)} height={300} />);
    expect(마지막구간()).toEqual({ from: 200, to: 299 });
  });

  it("오른쪽 끝을 보고 있었으면 새 봉을 따라간다", () => {
    const { rerender } = render(<StockChart data={봉들(300)} height={300} />);
    rerender(<StockChart data={봉들(301)} height={300} />);
    expect(마지막구간()).toEqual({ from: 201, to: 300 });
  });

  it("모양을 바꿔 다시 만들어도 보던 구간을 되살린다(예전엔 마지막 100봉으로 튐)", () => {
    const { rerender } = render(<StockChart data={봉들(300)} height={300} chartType="candle" />);
    act(() => 본차트().끌기({ from: 40, to: 140 }));
    const 전 = 기록.차트들.length;
    rerender(<StockChart data={봉들(300)} height={300} chartType="line" />);
    const 새차트 = 기록.차트들[전];
    expect(새차트, "다시 만들지 않았다 — 시험이 엉뚱한 것을 본다").toBeTruthy();
    expect(새차트.ts.setVisibleLogicalRange.mock.lastCall?.[0]).toEqual({ from: 40, to: 140 });
  });

  it("옛 구간을 보고 있었으면 새 봉이 붙어도 그 자리에 있다", () => {
    const { rerender } = render(<StockChart data={봉들(300)} height={300} />);
    act(() => 본차트().끌기({ from: 50, to: 150 }));
    rerender(<StockChart data={봉들(301)} height={300} />);
    expect(마지막구간()).toEqual({ from: 50, to: 150 });
  });

  it("앞에 옛 봉이 붙으면 붙은 만큼 밀어 보던 봉을 그대로 보여 준다", () => {
    const 처음 = 봉들(500);
    const { rerender } = render(<StockChart data={처음} height={300} />);
    act(() => 본차트().끌기({ from: 2, to: 102 }));
    rerender(<StockChart data={[...봉들(200, -200), ...처음]} height={300} />);
    expect(마지막구간()).toEqual({ from: 202, to: 302 });
  });

  it("자료가 통째로 바뀌면(이어 볼 봉이 없으면) 처음처럼 마지막 100봉", () => {
    const { rerender } = render(<StockChart data={봉들(300)} height={300} />);
    act(() => 본차트().끌기({ from: 50, to: 150 }));
    rerender(<StockChart data={봉들(250, 1000)} height={300} />);
    expect(마지막구간()).toEqual({ from: 150, to: 249 });
  });
});

describe("왼쪽 끝에 닿으면 더 받는다", () => {
  it("3칸 앞에서 한 번만 부르고, 자료가 늘면 다시 부를 수 있다", () => {
    const 더받기 = vi.fn();
    const 처음 = 봉들(500);
    const { rerender } = render(<StockChart data={처음} height={300} 더받기={더받기} />);
    act(() => 본차트().끌기({ from: 40, to: 140 }));
    expect(더받기).not.toHaveBeenCalled();
    act(() => 본차트().끌기({ from: 3, to: 103 }));
    expect(더받기).toHaveBeenCalledTimes(1);
    act(() => 본차트().끌기({ from: 0, to: 100 }));
    expect(더받기, "받는 중인데 또 불렀다").toHaveBeenCalledTimes(1);
    rerender(<StockChart data={[...봉들(300, -300), ...처음]} height={300} 더받기={더받기} />);
    expect(기록.차트들).toHaveLength(1);
    act(() => 본차트().끌기({ from: 1, to: 101 }));
    expect(더받기).toHaveBeenCalledTimes(2);
  });

  it("봉이 450개가 안 되면 부르지 않는다 — 더 받을 옛 봉이 없다", () => {
    const 더받기 = vi.fn();
    render(<StockChart data={봉들(449)} height={300} 더받기={더받기} />);
    act(() => 본차트().끌기({ from: 0, to: 100 }));
    expect(더받기).not.toHaveBeenCalled();
  });

  it("더받기를 안 주면 왼쪽 끝에 닿아도 아무 일 없다", () => {
    render(<StockChart data={봉들(500)} height={300} />);
    expect(() => act(() => 본차트().끌기({ from: 0, to: 100 }))).not.toThrow();
  });
});

describe("겹침 범례", () => {
  it("선마다 색 견본이 붙은 단추 — 누르면 그 선만 숨기고, 또 누르면 다시 보인다", () => {
    render(<StockChart data={봉들(300)} height={300} />);
    const [, , MA20선, MA60선] = 본차트().시리즈들;      // 캔들 · 거래량 · MA20 · MA60
    expect([MA20선.종류, MA60선.종류]).toEqual(["선", "선"]);
    const 단추 = screen.getByRole("button", { name: "MA20" });
    expect(단추).toHaveAttribute("aria-pressed", "true");
    expect(단추.querySelector("line")).toHaveAttribute("stroke", MA20선.설정.color);
    fireEvent.click(단추);
    expect(단추).toHaveAttribute("aria-pressed", "false");
    expect(MA20선.applyOptions).toHaveBeenLastCalledWith({ visible: false });
    expect(MA60선.applyOptions).toHaveBeenLastCalledWith({ visible: true });
    fireEvent.click(단추);
    expect(MA20선.applyOptions).toHaveBeenLastCalledWith({ visible: true });
    expect(기록.차트들, "숨기려고 차트를 다시 만들었다").toHaveLength(1);
  });

  it("거래량도 숨길 수 있다", () => {
    render(<StockChart data={봉들(300)} height={300} />);
    const 거래량 = 본차트().시리즈들.find((s: any) => s.종류 === "막대");
    fireEvent.click(screen.getByRole("button", { name: "거래량" }));
    expect(거래량.applyOptions).toHaveBeenLastCalledWith({ visible: false });
  });
});

describe("읽는 줄 색", () => {
  /* 전날 종가 100. 마지막 봉: 시가 100(같음) · 고가 105(높음) · 저가 95(낮음) · 종가 102 */
  const 이틀 = [
    { date: "2026-01-02", open: 99, high: 101, low: 98, close: 100, volume: 10 },
    { date: "2026-01-05", open: 100, high: 105, low: 95, close: 102, volume: 10 },
  ];
  const 색 = (글: string) => within(screen.getByTestId("읽는줄")).getByText(글).className;

  it("시·고·저를 전날 종가와 견준다 — 높으면 오름, 낮으면 내림, 같으면 그냥 글자 색(빨강/파랑)", () => {
    render(<StockChart data={이틀} height={300} />);
    expect(색("$100.00")).toContain("text-text-secondary");
    expect(색("$105.00")).toContain("text-accent-red");
    expect(색("$95.00")).toContain("text-accent-blue");
  });

  it("초록/빨강을 쓰면 그 색으로", () => {
    useSettingsStore.getState().setColorScheme("green-red");
    render(<StockChart data={이틀} height={300} />);
    expect(색("$105.00")).toContain("text-accent-green");
    expect(색("$95.00")).toContain("text-accent-red");
    expect(색("$100.00")).toContain("text-text-secondary");
  });
});
