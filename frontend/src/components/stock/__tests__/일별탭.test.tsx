/**
 * 일별 탭 — '더보기(+1개월)' 를 누를 때마다 정말 한 달씩 늘어나야 한다.
 *
 * 점검: 개월 수를 1mo·3mo·6mo·1y 로 반올림해 물어서, 여섯 번 중 세 번은 같은 기간을 다시 물어 아무 일도 없었다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/api/stocks", () => ({ stocksApi: { getOHLCV: vi.fn() } }));
import { stocksApi } from "@/api/stocks";
import { useSettingsStore } from "@/store/settingsStore";
import DailyTab, { 받을기간, 일별보기, 몇달전, 일별최대개월 } from "@/components/stock/DailyTab";

/** 마지막 날부터 거꾸로 n 개의 평일 */
function 일봉들(개수: number, 마지막 = "2026-12-10") {
  const 결과: { date: string; open: number; high: number; low: number; close: number; volume: number }[] = [];
  const d = new Date(`${마지막}T00:00:00Z`);
  while (결과.length < 개수) {
    const 요일 = d.getUTCDay();
    if (요일 !== 0 && 요일 !== 6) {
      const c = 100 + 결과.length;
      결과.unshift({ date: d.toISOString().slice(0, 10), open: c, high: c + 1, low: c - 1, close: c, volume: 1000 });
    }
    d.setUTCDate(d.getUTCDate() - 1);
  }
  return 결과;
}

describe("받을기간 — 보여 줄 개월 수를 덮는 가장 짧은 기간", () => {
  it("1~3개월은 3mo, 4~6은 6mo, 7~12는 1y, 그 위는 2y", () => {
    expect([1, 3, 4, 6, 7, 12, 13, 24, 30].map((n) => 받을기간(n).기간))
      .toEqual(["3mo", "3mo", "6mo", "6mo", "1y", "1y", "2y", "2y", "2y"]);
  });
});

describe("몇달전", () => {
  it("달을 빼고, 날을 더할 수 있다", () => {
    expect(몇달전("2026-12-10", 1)).toBe("2026-11-10");
    expect(몇달전("2026-12-10", 12)).toBe("2025-12-10");
    expect(몇달전("2026-12-10", 3, 14)).toBe("2026-09-24");
  });
});

describe("일별보기 — 한 번 누를 때마다 한 달씩", () => {
  const 석달 = 일봉들(520).filter((r) => r.date > 몇달전("2026-12-10", 3));
  it("개월이 늘면 보이는 행이 꼭 늘어난다(헛도는 클릭이 없다)", () => {
    const 수 = [1, 2, 3].map((n) => 일별보기(석달 as never, n).보일.length);
    expect(수[1]).toBeGreaterThan(수[0]);
    expect(수[2]).toBeGreaterThan(수[1]);
  });
  it("2년(최대)이면 더보기가 없다", () => {
    expect(일별보기(일봉들(520) as never, 일별최대개월).더있음).toBe(false);
  });
  it("상장한 지 얼마 안 된 종목 — 받은 것을 다 보이면 더보기가 없다", () => {
    const 짧은 = 일봉들(15);
    expect(일별보기(짧은 as never, 1).더있음).toBe(false);
  });
  it("받은 것을 다 채웠으면(오래된 종목) 더 긴 기간이 있을 수 있다", () => {
    expect(일별보기(석달 as never, 3).더있음).toBe(true);
  });
  it("빈 자료", () => {
    expect(일별보기([], 1)).toEqual({ 보일: [], 더있음: false });
  });
});

describe("일별 탭 화면", () => {
  beforeEach(() => {
    vi.mocked(stocksApi.getOHLCV).mockReset();
    vi.mocked(stocksApi.getOHLCV).mockImplementation(async (_m, _s, 기간) => {
      const 개월 = 기간 === "3mo" ? 3 : 기간 === "6mo" ? 6 : 기간 === "1y" ? 12 : 24;
      return 일봉들(520).filter((r) => r.date > 몇달전("2026-12-10", 개월)) as never;
    });
  });

  function 그리기() {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <DailyTab market="KR" symbol="005930" isKR 돈={{ isKR: true }} />
      </QueryClientProvider>,
    );
  }
  const 석달 = () => 일봉들(520).filter((r) => r.date > 몇달전("2026-12-10", 3));

  it("처음엔 3개월을 받아(흐름 차트와 같은 열쇠) 한 달을 보인다", async () => {
    그리기();
    await screen.findByText("일별 시세");
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "005930", "3mo", "1d"));
    const 한달 = 일별보기(석달() as never, 1).보일.length;
    await waitFor(() => expect(screen.getAllByRole("row").length - 1).toBe(한달));
  });

  it("한 번 누르면 꼭 한 달만 는다", async () => {
    /* 석 달씩 뛰면 '+1개월' 이라는 글과 다르다 — 보던 자리에서 어디까지 왔는지 놓친다 */
    const 두달 = 일별보기(석달() as never, 2).보일.length;
    그리기();
    await userEvent.click(await screen.findByRole("button", { name: /더보기/ }));
    await waitFor(() => expect(screen.getAllByRole("row").length - 1).toBe(두달));
  });

  it("더보기를 누를 때마다 행이 늘어나고, 석 달을 넘으면 6개월을 받는다", async () => {
    그리기();
    let 앞 = (await screen.findAllByRole("row")).length;
    for (let i = 0; i < 4; i++) {
      await userEvent.click(await screen.findByRole("button", { name: /더보기/ }));
      await waitFor(() => expect(screen.getAllByRole("row").length).toBeGreaterThan(앞));
      앞 = screen.getAllByRole("row").length;
    }
    expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "005930", "6mo", "1d");
  });

  it("다른 종목으로 옮기면 다시 한 달부터", async () => {
    /* 종목 상세는 주소만 바뀌고 화면은 그대로 남는다 — 앞 종목에서 늘린 개월이 따라오면 처음부터 2년치를 받는다 */
    const 한달 = 일별보기(석달() as never, 1).보일.length;
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const 틀 = (종목: string) => (
      <QueryClientProvider client={qc}>
        <DailyTab market="KR" symbol={종목} isKR 돈={{ isKR: true }} />
      </QueryClientProvider>
    );
    const { rerender } = render(틀("005930"));
    await waitFor(() => expect(screen.getAllByRole("row").length - 1).toBe(한달));
    await userEvent.click(await screen.findByRole("button", { name: /더보기/ }));
    await userEvent.click(await screen.findByRole("button", { name: /더보기/ }));
    await waitFor(() => expect(screen.getAllByRole("row").length - 1).toBeGreaterThan(한달));
    rerender(틀("000660"));
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("KR", "000660", "3mo", "1d"));
    await waitFor(() => expect(screen.getAllByRole("row").length - 1).toBe(한달));
  });

  it("고가·저가는 전일 종가와 견준 색(설정을 따른다)", async () => {
    그리기();
    await screen.findByText("일별 시세");
    const 줄들 = await screen.findAllByRole("row");
    // 맨 위(최신) 줄 — 종가 100, 전일 종가 101: 고가(101)는 같아서 글자색, 저가(99)는 낮아서 내림 색
    const 칸 = 줄들[1].querySelectorAll("td");
    expect(칸[6].className).toMatch(/text-text-secondary/);
    expect(칸[7].className).toMatch(/text-accent-(red|blue)/);
  });

  it("등락률 색은 설정의 오름·내림 색을 따른다", async () => {
    // 맨 위(최신) 줄은 종가 100, 전일 종가 101 — 내린 날
    useSettingsStore.setState({ colorScheme: "red-blue" });
    const { unmount } = 그리기();
    let 칸 = (await screen.findAllByRole("row"))[1].querySelectorAll("td");
    expect(칸[2].textContent).toMatch(/^-/);
    expect(칸[2].className).toMatch(/text-accent-blue/);
    unmount();
    useSettingsStore.setState({ colorScheme: "green-red" });
    그리기();
    칸 = (await screen.findAllByRole("row"))[1].querySelectorAll("td");
    expect(칸[2].className).toMatch(/text-accent-red/);
    useSettingsStore.setState({ colorScheme: "red-blue" });
  });

  it("못 받으면 실패로 적고 다시 시도할 수 있다(예전엔 '데이터 없음')", async () => {
    vi.mocked(stocksApi.getOHLCV).mockRejectedValue(new Error("x"));
    그리기();
    /* 탭이 한 번 더 묻는다(retry: 1) — 그 뒤에 실패로 */
    expect(await screen.findByRole("button", { name: /다시/ }, { timeout: 4000 })).toBeInTheDocument();
  });
});
