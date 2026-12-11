/**
 * 종목 상세의 차트 탭 — 먼저 나올 것과 나중에 나올 것.
 *
 * 종목 상세를 열면 캔들이 먼저 나왔다. 그런데 대부분은 그 화면에서
 * '얼마나 올랐나' 하나를 보러 온다. 캔들에서 그걸 알려면 첫 봉과
 * 마지막 봉을 눈으로 찾아 암산해야 한다.
 *
 * 여기서 못 박는 것 —
 *   · 기본은 흐름(내 자산의 자산 흐름과 같은 모양)
 *   · '자세히' 를 누르면 원래 캔들이 그대로 나온다
 *   · 되돌아갈 길이 있다
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { 흐름만들기, 기간표, 짧은날, 지수기간표, 분봉인가 } from "@/components/stock/PriceTrend";

const 봉 = (date: string, close: number) =>
  ({ date, open: close, high: close, low: close, close, volume: 1 });

/** 오늘로부터 며칠 전 — 기간 자르기가 오늘을 기준으로 돈다 */
const 날 = (며칠전: number) => {
  const d = new Date();
  d.setDate(d.getDate() - 며칠전);
  return d.toISOString().slice(0, 10);
};

describe("흐름만들기", () => {
  it("첫날 대비 %로 바꾼다", () => {
    /* 세로축을 숨겼으므로 값 자체는 어차피 안 보인다. 보이는 것은
       모양뿐이고, 그 모양을 읽을 자를 하나로 맞춘다 */
    const 점들 = 흐름만들기([봉(날(10), 100), 봉(날(5), 110), 봉(날(1), 90)], 30);
    expect(점들.map((p) => p.수익)).toEqual([0, 10, -10]);
  });

  it("종가도 같이 들고 간다 — 툴팁이 얼마인지 말해야 한다", () => {
    const 점들 = 흐름만들기([봉(날(10), 100), 봉(날(1), 120)], 30);
    expect(점들[1].close).toBe(120);
  });

  it("날짜순으로 세운다", () => {
    /* 원천이 거꾸로 줄 수도 있다. 그대로 그리면 선이 뒤로 간다 */
    const 점들 = 흐름만들기([봉(날(1), 120), 봉(날(10), 100)], 30);
    expect(점들[0].day).toBe(날(10));
    expect(점들[1].수익).toBeCloseTo(20);
  });

  it("고른 기간 밖은 자른다", () => {
    const 점들 = 흐름만들기([봉(날(90), 50), 봉(날(10), 100), 봉(날(1), 110)], 30);
    expect(점들).toHaveLength(2);
    expect(점들[0].수익).toBe(0);          // 기준이 90일 전이 아니라 10일 전
  });

  it("받아 온 것이 짧으면 있는 대로 다 보여 준다", () => {
    /* 잘라서 둘 이하가 되면 '기간을 늘렸는데 선이 사라졌다' 가 된다 */
    const 점들 = 흐름만들기([봉(날(300), 100), 봉(날(280), 120)], 30);
    expect(점들).toHaveLength(2);
  });

  it("값이 하나뿐이면 안 그린다", () => {
    /* 점 하나짜리 선은 그리면 고장으로 보인다 */
    expect(흐름만들기([봉(날(1), 100)], 30)).toEqual([]);
    expect(흐름만들기([], 30)).toEqual([]);
    expect(흐름만들기(undefined, 30)).toEqual([]);
  });

  it("0원이나 없는 종가는 버린다", () => {
    /* 0으로 나누면 Infinity 가 나오고 그래프가 통째로 찌그러진다 */
    const 점들 = 흐름만들기(
      [봉(날(10), 100), 봉(날(5), 0), { ...봉(날(3), 1), close: NaN }, 봉(날(1), 110)], 30);
    expect(점들).toHaveLength(2);
    expect(점들[1].수익).toBeCloseTo(10);
  });
});

describe("기간표", () => {
  const 찾기 = (id: string) => 기간표.find((g) => g.id === id)!;

  it("하루·몇 해짜리 기간이 있다", () => {
    /* 자산 흐름의 기간표(1개월·3개월·1년·올해·전체)를 그대로 쓰고
       있었다. 종목 차트에서 보고 싶은 기간은 다르다 — 오늘 하루가
       어땠는지, 몇 해에 걸쳐 어떤 자리에 와 있는지 */
    expect(기간표.map((g) => g.id)).toEqual(
      ["1일", "1개월", "3개월", "1년", "3년", "10년", "전체"]);
  });

  it("1일은 분봉으로 받는다", () => {
    /* 일봉으로는 점이 하나뿐이라 선이 안 그려진다 */
    expect(찾기("1일").간격).toBe("5m");
    expect(찾기("1일").기간).toBe("1d");
  });

  it("나머지는 일봉이다", () => {
    for (const g of 기간표.filter((x) => x.id !== "1일")) {
      expect(g.간격).toBe("1d");
    }
  });

  it("서버가 아는 기간만 쓴다", () => {
    /* yfinance PERIOD_MAP 에 없는 값을 보내면 조용히 1년으로 떨어진다 —
       눌렀는데 1년치가 그대로 나오면 그 칩이 뭔지 알 수가 없다 */
    const 아는것 = ["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "3y", "5y", "10y", "max"];
    for (const g of 기간표) expect(아는것).toContain(g.기간);
  });

  it("기간이 길수록 일수도 길다", () => {
    const 일수들 = 기간표.map((g) => g.일수);
    expect(일수들).toEqual([...일수들].sort((a, b) => a - b));
  });
});

describe("지수기간표 — 대시보드 지수의 간단한 차트", () => {
  it("지수 길이 받는 기간·간격만 쓴다", () => {
    /* 지수 길(backend dashboard._PERIOD_PATTERN · _INTERVAL_PATTERN)은 이것 밖이면 422 로 막는다 — 칩을 눌렀는데
       그래프가 안 나온다 */
    const 기간들 = ["1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "max"];
    const 간격들 = ["1d", "1wk", "1mo", "1y"];
    for (const g of 지수기간표) {
      expect(기간들).toContain(g.기간);
      expect(간격들).toContain(g.간격);
    }
  });

  it("분봉 칩(1일)은 없다 — 지수 길이 분봉을 안 받는다", () => {
    expect(지수기간표.map((g) => g.id)).toEqual(["1개월", "3개월", "1년", "3년", "10년", "전체"]);
    expect(지수기간표.some((g) => 분봉인가(g.간격))).toBe(false);
  });

  it("받는 기간이 보여 줄 일수보다 짧지 않다 — 3년은 5년을 받아 자른다", () => {
    const 받는일수: Record<string, number> = { "1mo": 31, "3mo": 92, "1y": 366, "5y": 1830, "10y": 3660, "max": Infinity };
    for (const g of 지수기간표) expect(받는일수[g.기간]).toBeGreaterThanOrEqual(g.일수);
  });

  it("기간이 길수록 일수도 길다", () => {
    const 일수들 = 지수기간표.map((g) => g.일수);
    expect(일수들).toEqual([...일수들].sort((a, b) => a - b));
  });
});

describe("분봉인가", () => {
  it("분 단위만 분봉이다 — 주봉(1wk)·월봉(1mo)은 아니다", () => {
    expect(분봉인가("5m")).toBe(true);
    expect(분봉인가("15m")).toBe(true);
    for (const 간격 of ["1d", "1wk", "1mo", "1y"]) expect(분봉인가(간격)).toBe(false);
  });
});

describe("분봉을 뭉개지 않는다", () => {
  const 분봉 = (시각: string, close: number) =>
    ({ date: `2026-08-26T${시각}:00`, open: close, high: close, low: close, close, volume: 1 });

  it("하루 안의 점이 다 남는다", () => {
    /* 날짜만 남기면 하루치가 전부 같은 값이 되어 점이 하나로 뭉친다 —
       '1일' 칩이 빈 화면이 되는 이유가 그것이다 */
    const 것들 = 흐름만들기(
      [분봉("09:30", 100), 분봉("10:00", 110), 분봉("11:00", 120)] as never, 1, true);
    expect(것들).toHaveLength(3);
    expect(것들.map((p) => p.day)).toEqual([
      "2026-08-26T09:30:00", "2026-08-26T10:00:00", "2026-08-26T11:00:00"]);
  });

  it("일봉으로 보면 날짜가 하나로 뭉친다 — 그래서 분봉 표시가 필요하다", () => {
    /* 줄 수가 주는 게 아니라 **가로 자리**가 겹친다. 세 점이 전부
       같은 날짜라 그래프에서 한 자리에 쌓이고, 축 눈금도 같은 글자가
       세 번 찍힌다 */
    const 것들 = 흐름만들기(
      [분봉("09:30", 100), 분봉("10:00", 110), 분봉("11:00", 120)] as never, 1, false);
    expect(new Set(것들.map((p) => p.day)).size).toBe(1);
    // 분봉으로 보면 셋이 다 다르다
    const 분봉으로 = 흐름만들기(
      [분봉("09:30", 100), 분봉("10:00", 110), 분봉("11:00", 120)] as never, 1, true);
    expect(new Set(분봉으로.map((p) => p.day)).size).toBe(3);
  });

  it("분봉도 첫 값 대비 %로 낸다", () => {
    const 것들 = 흐름만들기([분봉("09:30", 100), 분봉("15:20", 105)] as never, 1, true);
    expect(것들[1].수익).toBeCloseTo(5);
  });
});

describe("짧은날", () => {
  it("일봉은 월/일", () => {
    expect(짧은날("2026-08-26")).toBe("8/26");
  });

  it("분봉은 시각", () => {
    /* 하루치인데 날짜만 적으면 모든 눈금이 같은 글자가 된다 */
    expect(짧은날("2026-08-26T09:30:00")).toBe("09:30");
    expect(짧은날("2026-08-26 14:05:00")).toBe("14:05");
  });
});

/* ── 화면 ── */

vi.mock("@/api/stocks", () => ({
  stocksApi: { getOHLCV: vi.fn() },
}));
/* 자산 흐름 검사와 같은 목을 쓴다. 그리지 않고 트리만 훑어서 어떤
   props 를 넘겼는지 본다 — 렌더 순서에 안 기댄다 */
vi.mock("@/components/chart/ChartFrame", () => {
  type 마디 = { type?: unknown; props?: Record<string, unknown> } | 마디[] | null | undefined;
  const 모으기 = (node: 마디, out: Record<string, Record<string, unknown>[]>) => {
    if (!node) return;
    if (Array.isArray(node)) { node.forEach((n) => 모으기(n, out)); return; }
    if (typeof node !== "object") return;
    const t = node.type as { displayName?: string; name?: string } | string | undefined;
    const 이름 = typeof t === "string" ? t : (t?.displayName || t?.name);
    if (이름) (out[이름] ??= []).push(node.props ?? {});
    모으기(node.props?.children as 마디, out);
  };

  return {
    그래프미리받기: vi.fn(),
    default: ({ children }: { children: (R: never) => unknown }) => {
      const 만들기 = (이름: string) => {
        const C = () => null;
        C.displayName = 이름;
        return C;
      };
      const R = new Proxy({}, { get: (_t, k: string) => 만들기(k) }) as never;
      const 담김: Record<string, Record<string, unknown>[]> = {};
      모으기(children(R) as 마디, 담김);
      const 차트 = (담김.AreaChart?.[0] ?? {}) as { data?: { 수익: number }[] };
      const 면들 = (담김.Area ?? []) as { dataKey?: string; stroke?: string }[];
      const 기준선 = (담김.ReferenceLine ?? []) as { y?: number }[];
      return (
        <div data-testid="차트">
          <span data-testid="점수">{차트.data?.length ?? 0}</span>
          <span data-testid="선들">{면들.map((a) => a.dataKey).join(",")}</span>
          <span data-testid="선색들">{면들.map((a) => `${a.dataKey}=${a.stroke}`).join(" ")}</span>
          <span data-testid="수익들">
            {(차트.data ?? []).map((p) => p.수익.toFixed(2)).join(" ")}
          </span>
          <span data-testid="기준선">{기준선.map((l) => `${l.y}`).join(" ")}</span>
        </div>
      );
    },
  };
});

import { stocksApi } from "@/api/stocks";
import PriceTrend from "@/components/stock/PriceTrend";

function 그리기(props: Partial<Parameters<typeof PriceTrend>[0]> = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <PriceTrend market="KR" symbol="005930" {...props} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("종목 흐름 화면", () => {
  beforeEach(() => {
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue(
      [봉(날(60), 100_000), 봉(날(30), 110_000), 봉(날(1), 120_000)] as never,
    );
  });

  it("이 화면에 온 이유를 제일 크게 적는다", async () => {
    /* 캔들에서 '얼마나 올랐나' 를 알려면 첫 봉과 마지막 봉을 눈으로
       찾아 암산해야 한다 */
    그리기();
    expect(await screen.findByTestId("기간수익")).toHaveTextContent("+20.00%");
  });

  it("처음에는 3개월을 본다", async () => {
    그리기();
    await waitFor(() => expect(stocksApi.getOHLCV)
      .toHaveBeenCalledWith("KR", "005930", "3mo", "1d"));
  });

  it("캐시 열쇠는 종목상세와 같은 (시장, 심볼, 간격, 기간) — 같은 봉을 두 번 받지 않는다", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter><PriceTrend market="KR" symbol="005930" /></MemoryRouter>
      </QueryClientProvider>,
    );
    await screen.findByTestId("차트");
    expect(qc.getQueryData(["stock-ohlcv", "KR", "005930", "1d", "3mo"])).toHaveLength(3);
    expect(qc.getQueryData(["stock-ohlcv", "KR", "005930", "3mo", "1d"])).toBeUndefined();
  });

  it("기간을 바꾸면 그 기간으로 다시 물어본다", async () => {
    그리기();
    await screen.findByTestId("차트");
    await userEvent.click(screen.getByRole("button", { name: "1년" }));
    await waitFor(() => expect(stocksApi.getOHLCV)
      .toHaveBeenCalledWith("KR", "005930", "1y", "1d"));
  });

  it("%로 그린다 — 자산 흐름과 같은 자다", async () => {
    그리기();
    await waitFor(() => expect(screen.getByTestId("수익들"))
      .toHaveTextContent("0.00 10.00 20.00"));
  });

  it("최고·최저에 줄을 긋고 아래에 적는다", async () => {
    /* 세로 눈금이 없어서, 선이 오르내리는 모양은 보여도 얼마나
       오르내렸는지는 안 보인다 */
    그리기();
    expect(await screen.findByText(/최고 \+20\.00% · 최저 \+0\.00%/)).toBeInTheDocument();
  });

  it("국내는 원, 해외는 달러로 적는다", async () => {
    그리기();
    expect(await screen.findByText(/120,000원/)).toBeInTheDocument();
  });

  it("해외 종목은 달러", async () => {
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue(
      [봉(날(60), 100), 봉(날(1), 120)] as never);
    그리기({ market: "US", symbol: "AAPL", 통화: "USD" });
    expect(await screen.findByText(/\$120/)).toBeInTheDocument();
  });

  it("'자세히' 를 누르면 알려 준다", async () => {
    const 눌림 = vi.fn();
    그리기({ 자세히: 눌림 });
    await screen.findByTestId("차트");
    await userEvent.click(screen.getByRole("button", { name: "자세히" }));
    expect(눌림).toHaveBeenCalled();
  });

  it("갈 곳이 없으면 그 버튼을 안 그린다", async () => {
    그리기();
    await screen.findByTestId("차트");
    expect(screen.queryByRole("button", { name: "자세히" })).toBeNull();
  });

  it("'자세히' 는 기간 칩과 같은 줄에 있다", async () => {
    /* 캔들 쪽 '간단히' 는 머리줄 오른쪽 끝에 있다. 이 버튼이 카드
       맨 아래에 있으면 오갈 때마다 버튼이 화면 반대편으로 뛴다 —
       되돌아오려고 눈으로 다시 찾아야 한다. 같은 일을 하는 버튼은
       같은 자리에 있어야 한다. */
    그리기({ 자세히: vi.fn() });
    await screen.findByTestId("차트");
    const 버튼 = screen.getByRole("button", { name: "자세히" });
    const 칩 = screen.getByRole("button", { name: "3개월" });
    // 칩 묶음과 버튼이 같은 부모(머리줄) 안에 있다
    expect(버튼.parentElement).toBe(칩.parentElement?.parentElement);
  });

  it("머리줄 안에서 맨 오른쪽이다", async () => {
    그리기({ 자세히: vi.fn() });
    await screen.findByTestId("차트");
    const 버튼 = screen.getByRole("button", { name: "자세히" });
    expect(버튼.parentElement?.lastElementChild).toBe(버튼);
  });

  it("그릴 값이 없으면 무엇을 기다리는지 말한다", async () => {
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue([] as never);
    그리기();
    expect(await screen.findByText("이 기간에 그릴 값이 없어요")).toBeInTheDocument();
  });

  it("못 불러오면 화면 안에서 알린다", async () => {
    vi.mocked(stocksApi.getOHLCV).mockRejectedValue(new Error("끊김"));
    그리기();
    await waitFor(() => expect(screen.queryByTestId("차트")).toBeNull());
  });
});

describe("종목 상세에 실제로 붙어 있는가", () => {
  /* 컴포넌트만 맞고 화면이 안 쓰면 아무 소용이 없다 */
  it("차트 탭 기본이 흐름이고, 자세히로 넘어갈 수 있다", async () => {
    const fs = await import("fs");
    const path = await import("path");
    const 소스 = fs.readFileSync(
      path.resolve(__dirname, "../../../pages/StockDetail.tsx"), "utf-8");
    expect(소스).toContain('mainTab==="chart" && !자세한차트');
    expect(소스).toContain('mainTab==="chart" && 자세한차트');
    expect(소스).toContain("자세히={() => set자세한차트(true)}");
    // 되돌아갈 길이 없으면 한 번 누른 사람은 흐름을 다시 못 본다
    expect(소스).toContain("set자세한차트(false)");
    // 고른 것은 이 기기에 남는다
    expect(소스).toContain('use저장된값<boolean>("자세한차트", false)');
  });
});


/**
 * 아직 오는 중인가, 원래 없는가.
 *
 * 기본정보(통계)의 PER·EPS 는 detail → fundamentals → metrics-history 로
 * 이어 받는다. 앞 칸이 비면 다음 칸을 부르는 구조라 값이 늦게 채워지는
 * 것이 정상이다. 그런데 그동안 화면에는 '—' 만 있었다 — 사용자에게는
 * '이 종목은 PER 이 없다' 와 구분이 안 된다.
 *
 * 기다리면 나오는 것과 기다려도 안 나오는 것은 완전히 다른 이야기다.
 */
describe("기본정보도 불러오는 중인 걸 알린다", () => {
  const 소스 = () => {
    const fs = require("fs") as typeof import("fs");
    const path = require("path") as typeof import("path");
    return fs.readFileSync(
      path.resolve(__dirname, "../../../pages/StockDetail.tsx"), "utf-8");
  };

  it("PER·EPS 가 오는 중인지 표시한다", () => {
    const s = 소스();
    // 두 보완 질의의 진행 상태를 실제로 본다
    expect(s).toContain("isFetching: 보완받는중");
    expect(s).toContain("isFetching: 지표받는중");
    expect(s).toContain("const 지표오는중 = (보완받는중 || 지표받는중)");
  });

  it("값이 이미 있으면 오는 중이라고 안 한다", () => {
    /* 값이 있는데도 띠를 그리면 숫자가 깜빡이며 사라진다 */
    const s = 소스();
    expect(s).toContain("받는중: 기본PER == null && 지표오는중");
    expect(s).toContain("받는중: 기본EPS == null && 지표오는중");
  });

  it("통계 칸에서 오는 중 띠를 그린다", () => {
    /* 예전에는 'app' 과 'classic' 두 벌이 있어 둘 다 봐야 했다. 'classic'(기본)
       화면 모양을 없앤 뒤로는 차트 아래 '통계' 한 벌뿐이다 */
    const s = 소스();
    expect(s.match(/item\.받는중 \? <오는중띠 \/> :/g) ?? []).toHaveLength(1);
  });

  it("상세를 받는 동안 통계 자리를 잡아 둔다", () => {
    /* 예전에는 d 가 올 때까지 통계 묶음이 통째로 없었다. 위 시세만
       동그라미를 돌리고 있어서, 아래에 숫자가 더 온다는 것을 알
       방법이 없었다 */
    const s = 소스();
    expect(s).toContain('mainTab === "chart" && !d && loadingDetail');
    expect(s).toContain("불러오는 중");
  });

  it("띠에 이름을 붙인다 — 화면 읽어주는 기능도 알아야 한다", () => {
    const s = 소스();
    expect(s).toContain('role="status" aria-label="불러오는 중"');
  });
});

describe("그래프 코드는 데이터와 같이 받는다", () => {
  it("가격을 묻는 동안 그래프 코드도 미리 받기 시작한다", async () => {
    const { 그래프미리받기 } = await import("@/components/chart/ChartFrame");
    vi.mocked(그래프미리받기).mockClear();
    vi.mocked(stocksApi.getOHLCV).mockReturnValue(new Promise(() => {}) as never);   // 데이터는 아직
    그리기();
    expect(그래프미리받기).toHaveBeenCalledTimes(1);
  });
});
