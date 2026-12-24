/**
 * 실적발표 — '뉴스/공시' 탭의 '공시·실적' 칸. 사용자: "실적발표일을 공시쪽으로 옮겨줘".
 * 예전엔 종목 이름 밑 배지('실적 D-12')와 뉴스 80건 아래 카드, 두 군데였다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/api/stocks", () => ({ stocksApi: { getNews: vi.fn(), getEarnings: vi.fn() } }));
vi.mock("@/components/stock/EtfHoldingsTab", () => ({ DisclosurePanel: () => <div>최근 공시 목록</div> }));

import NewsTab from "../NewsTab";
import { 남은날 } from "../EarningsCard";
import { stocksApi } from "@/api/stocks";

const 날 = (며칠뒤: number) => {
  const d = new Date();
  d.setDate(d.getDate() + 며칠뒤);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function 그리기({ isKR = false, isETF = false } = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <NewsTab market={isKR ? "KR" : "US"} symbol={isKR ? "005930" : "AAPL"} isKR={isKR} isETF={isETF}
        돈={{ isKR, 원화로: false, 환율: 1400 }} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.mocked(stocksApi.getNews).mockReset().mockResolvedValue([] as never);
  vi.mocked(stocksApi.getEarnings).mockReset().mockResolvedValue({
    history: [{ period: "2024", revenue: 391e9, earnings: 94e9 }, { period: "2025", revenue: 416e9, earnings: 112e9 }],
    upcoming: [날(36)], eps_estimate: 2.67, revenue_estimate: 138.4e9,
  } as never);
});

describe("공시·실적 칸", () => {
  it("뉴스를 보는 동안엔 묻지 않고, 뉴스 밑에도 없다 — 칸을 열면 발표일·D-day·예상치·지난 실적", async () => {
    그리기();
    await screen.findByText("최근 뉴스가 없어요");
    expect(stocksApi.getEarnings).not.toHaveBeenCalled();
    expect(screen.queryByText("실적발표")).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    expect(await screen.findByRole("heading", { name: "실적발표" })).toBeInTheDocument();
    expect(screen.getByText("다음 발표일")).toBeInTheDocument();
    expect(screen.getByText(날(36))).toBeInTheDocument();
    expect(screen.getByText("D-36")).toBeInTheDocument();
    expect(screen.getByText(/EPS 예상: \$2\.67/)).toBeInTheDocument();
    expect(screen.getByText(/매출 예상/)).toBeInTheDocument();
    expect(screen.getByText("과거 실적")).toBeInTheDocument();
    // 일정이 있으면 '국내 종목만' 이라는 말은 필요 없다
    expect(screen.queryByText(/국내 종목만/)).toBeNull();
  });

  it("국내 — 실적발표가 위, 공시 목록이 아래", async () => {
    그리기({ isKR: true });
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    const 실적 = await screen.findByRole("heading", { name: "실적발표" });
    const 공시 = screen.getByText("최근 공시 목록");
    expect(실적.compareDocumentPosition(공시) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("지난 날짜뿐이면 '지난 발표일' — D-day 도 예상치도 없다", async () => {
    vi.mocked(stocksApi.getEarnings).mockResolvedValue({ history: [], upcoming: [날(-50)], eps_estimate: 1 } as never);
    그리기();
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    expect(await screen.findByText("지난 발표일")).toBeInTheDocument();
    expect(screen.getByText(날(-50))).toBeInTheDocument();
    expect(screen.queryByText(/^D-/)).toBeNull();
    expect(screen.queryByText(/EPS 예상/)).toBeNull();
  });

  it("오늘이면 '오늘', 날짜가 둘이면(아직 안 정해짐) 둘 다 — 며칠은 앞의 것에만", async () => {
    vi.mocked(stocksApi.getEarnings).mockResolvedValue({ history: [], upcoming: [날(4), 날(0)] } as never);
    그리기();
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    expect(await screen.findByText("오늘")).toBeInTheDocument();
    expect(screen.getByText(날(4))).toBeInTheDocument();
    expect(screen.queryByText("D-4")).toBeNull();
  });

  it("일정도 실적도 없으면 — 해외는 그렇다고, 국내는 공시 목록만", async () => {
    vi.mocked(stocksApi.getEarnings).mockResolvedValue({ history: [], upcoming: [] } as never);
    const { unmount } = 그리기();
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    expect(await screen.findByText("실적발표 일정이 아직 없어요")).toBeInTheDocument();
    unmount();
    그리기({ isKR: true });
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    expect(await screen.findByText("최근 공시 목록")).toBeInTheDocument();
    expect(screen.queryByText("실적발표")).toBeNull();
  });

  it("서버가 아직 받는 중이면 '없음' 대신 불러오는 중 — 알아서 다시 물어 채운다", async () => {
    vi.mocked(stocksApi.getEarnings)
      .mockResolvedValueOnce({ history: [], upcoming: [], pending: true } as never)
      .mockResolvedValue({ history: [], upcoming: [날(36)] } as never);
    그리기();
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    expect(await screen.findByRole("status", { name: "실적발표 불러오는 중" })).toBeInTheDocument();
    await vi.waitFor(() => expect(stocksApi.getEarnings).toHaveBeenCalledTimes(1));
    expect(screen.queryByText("실적발표 일정이 아직 없어요")).toBeNull();
    expect(await screen.findByText("D-36", {}, { timeout: 4000 })).toBeInTheDocument();
    expect(stocksApi.getEarnings).toHaveBeenCalledTimes(2);
  });

  it("못 받았으면 다시 시도", async () => {
    vi.mocked(stocksApi.getEarnings).mockRejectedValue(new Error("x"));
    그리기();
    await userEvent.click(screen.getByRole("tab", { name: /공시·실적/ }));
    expect(await screen.findByRole("button", { name: /다시/ }, { timeout: 4000 })).toBeInTheDocument();
  });

  it("ETF 는 실적이 없다 — 이름도 '공시', 묻지도 않는다", async () => {
    그리기({ isETF: true });
    await userEvent.click(screen.getByRole("tab", { name: "공시" }));
    expect(screen.getByText("공시는 국내 종목만 볼 수 있어요")).toBeInTheDocument();
    expect(stocksApi.getEarnings).not.toHaveBeenCalled();
  });
});

describe("남은날", () => {
  it("사는 곳의 날짜로 센다 — 밤 11시에도 내일은 하루 남음", () => {
    const 밤 = new Date(2026, 11, 23, 23, 30);
    expect(남은날("2026-12-23", 밤)).toBe(0);
    expect(남은날("2026-12-24", 밤)).toBe(1);
    expect(남은날("2026-12-22", 밤)).toBe(-1);
    expect(남은날("2027-01-28T21:00:00", 밤)).toBe(36);
    expect(남은날("", 밤)).toBeNull();
    expect(남은날(undefined, 밤)).toBeNull();
  });
});
