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
import { render, screen, waitFor, fireEvent, within } from "@testing-library/react";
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

  it("1개월~3년은 일봉이다", () => {
    for (const g of 기간표.filter((x) => ["1개월", "3개월", "1년", "3년"].includes(x.id))) {
      expect(g.간격).toBe("1d");
    }
  });

  it("10년은 주봉, 전체는 월봉이다 — 지수 칩과 같은 규칙", () => {
    /* 일봉 전체는 미국 대형주면 1만 줄(약 1MB)인데, 모양만 보는 그래프라 어차피 줄여 그렸다(점검) */
    expect(찾기("10년").간격).toBe("1wk");
    expect(찾기("전체").간격).toBe("1mo");
    expect(지수기간표.find((g) => g.id === "10년")?.간격).toBe("1wk");
    expect(지수기간표.find((g) => g.id === "전체")?.간격).toBe("1mo");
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

/** 그림 위 x 자리를 가리킨다 — jsdom 은 넓이를 0 으로 재므로 그림은 기본 넓이(320)로 그려진다 */
const 가리키기 = (x: number) => fireEvent.pointerMove(screen.getByTestId("흐름그림"), { clientX: x, clientY: 10 });

describe("종목 흐름 화면", () => {
  beforeEach(() => {
    /* 고른 기간은 이 기기(localStorage)에 남는다 — 앞 시험이 누른 칩이 다음 시험의 처음이 되지 않게 비운다 */
    localStorage.clear();
    vi.mocked(stocksApi.getOHLCV).mockReset();
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue(
      [봉(날(60), 100_000), 봉(날(30), 110_000), 봉(날(1), 120_000)] as never,
    );
  });

  it("이 화면에 온 이유를 제일 크게 적는다", async () => {
    그리기();
    expect(await screen.findByTestId("기간수익")).toHaveTextContent("+20.00%");
  });

  it("처음에는 3개월을 본다", async () => {
    그리기();
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "005930", "3mo", "1d"));
  });

  it("캐시 열쇠는 종목상세와 같은 (시장, 심볼, 간격, 기간) — 같은 봉을 두 번 받지 않는다", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter><PriceTrend market="KR" symbol="005930" /></MemoryRouter>
      </QueryClientProvider>,
    );
    await screen.findByTestId("흐름그림");
    expect(qc.getQueryData(["stock-ohlcv", "KR", "005930", "1d", "3mo"])).toHaveLength(3);
    expect(qc.getQueryData(["stock-ohlcv", "KR", "005930", "3mo", "1d"])).toBeUndefined();
  });

  it("기간을 바꾸면 그 기간으로 다시 물어본다", async () => {
    그리기();
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "1년" }));
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "005930", "1y", "1d"));
  });

  it("10년은 주봉, 전체는 월봉으로 받는다", async () => {
    그리기();
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "10년" }));
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "005930", "10y", "1wk"));
    await userEvent.click(screen.getByRole("button", { name: "전체" }));
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "005930", "max", "1mo"));
  });

  it("고른 칩을 눌린 것으로 알린다", async () => {
    그리기();
    await screen.findByTestId("흐름그림");
    expect(screen.getByRole("button", { name: "3개월" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "1년" })).toHaveAttribute("aria-pressed", "false");
  });

  it("점마다 그린다 — SVG 로 직접(그래프 묶음 없이)", async () => {
    그리기();
    const 그림 = await screen.findByTestId("흐름그림");
    expect(그림.tagName.toLowerCase()).toBe("svg");
    expect(그림).toHaveAttribute("data-points", "3");
  });

  it("%로 그린다 — 가리키면 그날의 %와 값이 같이 나온다", async () => {
    그리기();
    await screen.findByTestId("흐름그림");
    /* 점 셋이 좌우 여백 4 를 빼고 고르게 놓인다: 4 · 160 · 316 */
    가리키기(160);
    const 툴팁 = await screen.findByTestId("흐름툴팁");
    expect(툴팁).toHaveTextContent("+10.00%");
    expect(툴팁).toHaveTextContent("₩110,000");
    가리키기(316);
    expect(screen.getByTestId("흐름툴팁")).toHaveTextContent("+20.00%");
  });

  it("손을 떼면 툴팁이 사라진다", async () => {
    그리기();
    await screen.findByTestId("흐름그림");
    가리키기(160);
    expect(await screen.findByTestId("흐름툴팁")).toBeInTheDocument();
    fireEvent.pointerLeave(screen.getByTestId("흐름그림"));
    expect(screen.queryByTestId("흐름툴팁")).toBeNull();
  });

  it("최고·최저에 줄을 긋고 아래에 적는다", async () => {
    그리기();
    expect(await screen.findByText(/최고 \+20\.00% · 최저 \+0\.00%/)).toBeInTheDocument();
    expect(screen.getAllByTestId("기준선").map((l) => l.getAttribute("data-y"))).toEqual(["20.00", "0.00"]);
  });

  it("오르면 오름색, 내리면 내림색으로 긋는다", async () => {
    const { unmount } = 그리기();
    const 오른선 = (await screen.findByTestId("흐름선")).getAttribute("data-stroke");
    unmount();
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue([봉(날(60), 120_000), 봉(날(1), 100_000)] as never);
    그리기();
    const 내린선 = (await screen.findByTestId("흐름선")).getAttribute("data-stroke");
    expect(오른선).toBeTruthy();
    expect(내린선).toBeTruthy();
    expect(오른선).not.toBe(내린선);
  });

  it("화면 읽기에는 그림 대신 설명을 준다", async () => {
    그리기({ 이름: "삼성전자" });
    await screen.findByTestId("흐름그림");
    expect(screen.getByRole("img", { name: /삼성전자 3개월 흐름 — \+20\.00%, 최고 \+20\.00%, 최저 \+0\.00%/ })).toBeInTheDocument();
  });

  it("국내는 원 — 종목 상세 어디서나 같은 '₩' 모양", async () => {
    그리기();
    expect(await screen.findByText("₩120,000")).toBeInTheDocument();
    expect(screen.queryByText(/120,000원/)).toBeNull();
  });

  it("해외 종목은 달러, 원화로 보면 환율을 곱한 원(%는 그대로)", async () => {
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue([봉(날(60), 100), 봉(날(1), 120)] as never);
    const { unmount } = 그리기({ market: "US", symbol: "AAPL", 통화: "USD" });
    expect(await screen.findByText("$120.00")).toBeInTheDocument();
    unmount();
    그리기({ market: "US", symbol: "AAPL", 통화: "USD", 환율: 1400 });
    expect(await screen.findByText("₩168,000")).toBeInTheDocument();
    expect(screen.getByTestId("기간수익")).toHaveTextContent("+20.00%");
  });

  it("'자세히' 를 누르면 알려 준다 — 갈 곳이 없으면 그 버튼을 안 그린다", async () => {
    const 눌림 = vi.fn();
    const { unmount } = 그리기({ 자세히: 눌림 });
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "자세히" }));
    expect(눌림).toHaveBeenCalled();
    unmount();
    그리기();
    await screen.findByTestId("흐름그림");
    expect(screen.queryByRole("button", { name: "자세히" })).toBeNull();
  });

  it("'자세히' 는 기간 칩과 같은 머리줄의 맨 오른쪽에 있다", async () => {
    /* 캔들 쪽 '간단히' 와 같은 자리 — 오갈 때마다 버튼이 화면 반대편으로 뛰면 다시 찾아야 한다 */
    그리기({ 자세히: vi.fn() });
    await screen.findByTestId("흐름그림");
    const 버튼 = screen.getByRole("button", { name: "자세히" });
    const 머리줄 = 버튼.parentElement!;
    expect(머리줄.contains(screen.getByRole("button", { name: "3개월" }))).toBe(true);
    expect(within(머리줄).getByRole("heading", { name: "흐름" })).toBeInTheDocument();
    expect(머리줄.lastElementChild).toBe(버튼);
  });

  it("그릴 값이 없으면 무엇을 기다리는지 말한다", async () => {
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue([] as never);
    그리기();
    expect(await screen.findByText("이 기간에 그릴 값이 없어요")).toBeInTheDocument();
  });

  it("못 불러오면 화면 안에서 알리고, 다시 물을 길을 준다", async () => {
    vi.mocked(stocksApi.getOHLCV).mockRejectedValue(new Error("끊김"));
    그리기();
    const 다시 = await screen.findByRole("button", { name: "다시 시도" });
    expect(screen.queryByTestId("흐름그림")).toBeNull();
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue([봉(날(60), 100_000), 봉(날(1), 120_000)] as never);
    await userEvent.click(다시);
    expect(await screen.findByTestId("흐름그림")).toBeInTheDocument();
  });
});

describe("'1일' 은 전일 종가와 견준다", () => {
  /* 첫 5분봉에 견주면 오늘 시가의 갭이 빠져, 머리의 등락률(전일 종가 대비)과 다른 숫자가 됐다(점검) */
  const 오늘 = 날(0);
  const 분 = (시각: string, close: number) =>
    ({ date: `${오늘}T${시각}:00`, open: close, high: close, low: close, close, volume: 1 });

  beforeEach(() => {
    localStorage.clear();
    vi.mocked(stocksApi.getOHLCV).mockReset();
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue([분("09:00", 105), 분("10:00", 104), 분("11:00", 110)] as never);
  });

  const 하루로 = async () => {
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "1일" }));
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "005930", "1d", "5m"));
  };

  it("전일 종가를 주면 그것이 0% 다 — 갭이 수익에 들어간다", async () => {
    그리기({ 기준값: 100, 기억열쇠: "흐름기간:시험1" });
    await 하루로();
    await waitFor(() => expect(screen.getByTestId("기간수익")).toHaveTextContent("+10.00%"));
    expect(screen.getByText(/전일 종가 대비/)).toBeInTheDocument();
    expect(screen.getByTestId("전일선")).toBeInTheDocument();
  });

  it("전일 종가가 없으면 첫 봉이 기준이다", async () => {
    그리기({ 기억열쇠: "흐름기간:시험2" });
    await 하루로();
    await waitFor(() => expect(screen.getByTestId("기간수익")).toHaveTextContent("+4.76%"));
    expect(screen.queryByTestId("전일선")).toBeNull();
  });

  it("몇 달짜리는 전일 종가를 안 쓴다 — 그 기간의 첫 값이 기준이다", async () => {
    vi.mocked(stocksApi.getOHLCV).mockResolvedValue([봉(날(60), 100_000), 봉(날(1), 120_000)] as never);
    그리기({ 기준값: 50_000, 기억열쇠: "흐름기간:시험3" });
    expect(await screen.findByTestId("기간수익")).toHaveTextContent("+20.00%");
    expect(screen.queryByTestId("전일선")).toBeNull();
  });
});

describe("종목 상세에 실제로 붙어 있는가", () => {
  /* 컴포넌트만 맞고 화면이 안 쓰면 아무 소용이 없다. 차트 탭은 ChartTab 으로 나왔다 */
  it("차트 탭 기본이 흐름이고, 자세히로 넘어갈 수 있다", async () => {
    const fs = await import("fs");
    const path = await import("path");
    const 소스 = fs.readFileSync(path.resolve(__dirname, "../ChartTab.tsx"), "utf-8");
    const 상세 = fs.readFileSync(path.resolve(__dirname, "../../../pages/StockDetail.tsx"), "utf-8");
    expect(상세).toContain("<ChartTab");
    expect(소스).toContain("if (!자세한차트)");
    expect(소스).toContain("<PriceTrend");
    expect(소스).toContain("자세히={() => set자세한차트(true)}");
    expect(소스).toContain("set자세한차트(false)");
    expect(소스).toContain('use저장된값<boolean>("자세한차트", false)');
    expect(소스).toContain("기준값={전일종가 ?? undefined}");
  });
});

/**
 * 아직 오는 중인가, 원래 없는가 — 기본정보(통계)의 PER·EPS 는 detail → fundamentals → metrics-history 로 이어 받는다.
 * 기다리면 나오는 것과 기다려도 안 나오는 것은 완전히 다른 이야기다.
 */
describe("기본정보도 불러오는 중인 걸 알린다", () => {
  const 소스 = () => {
    const fs = require("fs") as typeof import("fs");
    const path = require("path") as typeof import("path");
    return fs.readFileSync(path.resolve(__dirname, "../../../pages/StockDetail.tsx"), "utf-8");
  };
  it("PER·EPS 가 오는 중인지 표시한다", () => {
    const s = 소스();
    expect(s).toContain("isFetching: 보완받는중");
    expect(s).toContain("isFetching: 지표받는중");
    // 서버가 '아직 받는 중'(pending)이라며 덜 온 답을 준 동안도 오는 중이다
    expect(s).toContain("const 지표오는중 = (보완받는중 || 보완오는중 || 지표받는중)");
  });
  it("값이 이미 있으면 오는 중이라고 안 한다", () => {
    const s = 소스();
    expect(s).toContain("받는중: 기본PER == null && 지표오는중");
    expect(s).toContain("받는중: 기본EPS == null && 지표오는중");
  });
  it("통계 칸에서 오는 중 띠를 그린다", () => {
    expect(소스().match(/item\.받는중 \? <오는중띠 \/> :/g) ?? []).toHaveLength(1);
  });
  it("상세를 받는 동안 통계 자리를 잡아 둔다", () => {
    const s = 소스();
    expect(s).toContain('mainTab === "chart" && !d && loadingDetail');
    expect(s).toContain("불러오는 중");
  });
  it("띠에 이름을 붙인다 — 화면 읽어주는 기능도 알아야 한다", () => {
    expect(소스()).toContain('role="status" aria-label="불러오는 중"');
  });
});

describe("흐름은 그래프 묶음 없이 그린다", () => {
  /* 선 하나·옅은 면·점선 둘을 그리려고 recharts(압축 134KB)를 받아야 했다(점검) — SVG 로 직접 그린다 */
  it("recharts 도 ChartFrame 도 들이지 않는다", async () => {
    const fs = await import("fs");
    const path = await import("path");
    const 소스 = fs.readFileSync(path.resolve(__dirname, "../PriceTrend.tsx"), "utf-8");
    expect(소스).not.toMatch(/from\s+["']recharts["']/);
    expect(소스).not.toMatch(/from\s+["']@\/components\/chart\/ChartFrame["']/);
    expect(소스).not.toContain("그래프미리받기");
  });
});
