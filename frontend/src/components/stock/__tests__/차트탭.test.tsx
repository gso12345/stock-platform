/**
 * 차트 탭 — 캔들은 처음 2년만, 봉 고르기는 한 부품, 전체화면은 창(dialog)으로, 분봉 알림은 탭이 내려가면 되돌린다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/api/stocks", () => ({ stocksApi: { getOHLCV: vi.fn() } }));
/* 캔들 차트(캔버스)는 그리지 않고 무엇을 받았는지만 본다 */
vi.mock("@/components/chart/StockChart", () => ({
  default: (p: { data: unknown[]; height: number; 더받기?: () => void }) => (
    <div data-testid="캔들" data-n={p.data.length} data-h={p.height}>
      {p.더받기 && <button onClick={p.더받기}>왼쪽끝</button>}
    </div>
  ),
}));
import { stocksApi } from "@/api/stocks";
import ChartTab, { 캔들기간, 봉고르기, 지수봉묶음 } from "@/components/stock/ChartTab";
import 원문 from "@/components/stock/ChartTab.tsx?raw";

const 봉 = (i: number) => ({ date: `2025-01-${String((i % 28) + 1).padStart(2, "0")}`, open: 1, high: 1, low: 1, close: 1, volume: 1 });

function 그리기(덧: Record<string, unknown> = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ChartTab market="US" symbol="AAPL" isKR={false} 이름="애플" 차트높이={400} 시세주기={false} 통화="USD" {...덧} />
    </QueryClientProvider>,
  );
}

describe("캔들기간 — 일봉은 처음 2년", () => {
  it("일봉은 2년, 더 받으면 전체", () => {
    expect(캔들기간("1d", false)).toBe("2y");
    expect(캔들기간("1d", true)).toBe("max");
  });
  it("다른 봉은 예전 그대로", () => {
    expect(캔들기간("1wk", false)).toBe("max");
    expect(캔들기간("5m", false)).toBe("60d");
  });
});

describe("차트 탭", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("내자산:자세한차트", "true");
    vi.mocked(stocksApi.getOHLCV).mockReset();
    vi.mocked(stocksApi.getOHLCV).mockImplementation(async (_m, _s, 기간) =>
      Array.from({ length: 기간 === "max" ? 900 : 500 }, (_, i) => 봉(i)) as never);
  });

  it("기본은 흐름 — 캔들은 '자세히' 를 눌러야(그 전엔 캔들을 받지 않는다)", async () => {
    localStorage.setItem("내자산:자세한차트", "false");
    그리기();
    expect(await screen.findByRole("button", { name: "자세히" })).toBeInTheDocument();
    expect(stocksApi.getOHLCV).not.toHaveBeenCalledWith("US", "AAPL", "2y", "1d");
  });

  it("캔들은 2년을 받고, 왼쪽 끝까지 밀면 전체를 받는다", async () => {
    그리기();
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("US", "AAPL", "2y", "1d"));
    expect((await screen.findByTestId("캔들")).getAttribute("data-n")).toBe("500");
    await userEvent.click(screen.getByRole("button", { name: "왼쪽끝" }));
    await waitFor(() => expect(stocksApi.getOHLCV).toHaveBeenCalledWith("US", "AAPL", "max", "1d"));
    await waitFor(() => expect(screen.getByTestId("캔들").getAttribute("data-n")).toBe("900"));
  });

  it("전체화면은 창(dialog) — 열면 닫기 단추로 초점, Esc 로 닫고, 뒤 화면 스크롤을 잠근다", async () => {
    그리기();
    await screen.findByTestId("캔들");
    const 연단추 = screen.getByRole("button", { name: "차트 전체보기" });
    연단추.focus();
    await userEvent.click(연단추);
    const 창 = await screen.findByRole("dialog", { name: /애플 차트 전체화면/ });
    expect(창).toHaveAttribute("aria-modal", "true");
    expect(screen.getByRole("button", { name: "전체화면 끄기" })).toHaveFocus();
    expect(document.body.style.overflow).toBe("hidden");
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.body.style.overflow).toBe("");
    expect(연단추).toHaveFocus();
  });

  it("분봉 캔들을 보는 동안만 위에 알리고, 탭이 내려가면 '안 본다' 로 되돌린다", async () => {
    /* 되돌리지 않으면 분봉을 보다 재무 탭으로 간 뒤로 상세가 시세를 다시 묻지 않는다 */
    localStorage.setItem("내자산:차트봉", JSON.stringify("5m"));
    const on분봉 = vi.fn();
    const { unmount } = 그리기({ on분봉 });
    await waitFor(() => expect(on분봉).toHaveBeenLastCalledWith(true));
    unmount();
    expect(on분봉).toHaveBeenLastCalledWith(false);
  });

  it("일봉 캔들이면 위에 '분봉 아님' 으로 알린다", async () => {
    const on분봉 = vi.fn();
    그리기({ on분봉 });
    await screen.findByTestId("캔들");
    expect(on분봉).not.toHaveBeenCalledWith(true);
  });

  it("못 받으면 탭 안에서 알리고 다시 물을 길을 준다", async () => {
    vi.mocked(stocksApi.getOHLCV).mockRejectedValue(new Error("끊김"));
    그리기();
    /* 캔들 질의는 한 번 더 묻는다(retry: 1) — 그 뒤에 실패로 */
    expect(await screen.findByRole("button", { name: "다시 시도" }, { timeout: 4000 })).toBeInTheDocument();
  });

  it("모양·LOG 단추는 톱니가 아니다(차트 안 '지표 설정' 톱니와 헷갈렸다)", async () => {
    그리기();
    await screen.findByTestId("캔들");
    const 단추 = screen.getByRole("button", { name: "차트 모양·LOG" });
    expect(단추.querySelector("svg")?.getAttribute("class") ?? "").not.toMatch(/settings/i);
    await userEvent.click(단추);
    expect(screen.getByRole("button", { name: "LOG" })).toHaveAttribute("aria-pressed", "false");
  });

  it("모양·LOG 는 단추 밑 작은 창(팝업) — 줄을 끼워 차트를 밀지 않고, 바깥을 누르거나 Esc 로 닫힌다", async () => {
    /* 사용자: "차트설정 팝업으로 나타나도록 해줘" */
    그리기();
    await screen.findByTestId("캔들");
    const 단추 = screen.getByRole("button", { name: "차트 모양·LOG" });
    await userEvent.click(단추);
    const 창 = screen.getByRole("dialog", { name: "차트 모양" });
    expect(창).toHaveClass("absolute", "z-30");
    expect(단추).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(within(창).getByRole("button", { name: "라인" }));
    expect(screen.getByRole("dialog", { name: "차트 모양" })).toBeInTheDocument();   // 고르는 동안은 그대로
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "차트 모양" })).toBeNull();
    await userEvent.click(단추);
    expect(screen.getByRole("dialog", { name: "차트 모양" })).toBeInTheDocument();
    await userEvent.click(document.body);
    expect(screen.queryByRole("dialog", { name: "차트 모양" })).toBeNull();
  });
});

describe("봉고르기 — 일반·전체화면이 같은 부품", () => {
  it("다른 묶음을 누르면 그 묶음의 첫 봉, 고른 묶음을 다시 누르면 목록", async () => {
    const 고르기 = vi.fn();
    render(<봉고르기 봉="1d" 고르기={고르기} />);
    await userEvent.click(screen.getByRole("button", { name: "분" }));
    expect(고르기).toHaveBeenCalledWith("1m");
    await userEvent.click(screen.getByRole("button", { name: "1일봉" }));
    expect(screen.getByRole("button", { name: "3일봉" })).toBeInTheDocument();
  });

  it("바깥을 누르면 목록이 닫힌다", async () => {
    render(<div><봉고르기 봉="1d" 고르기={() => {}} /><p>바깥</p></div>);
    await userEvent.click(screen.getByRole("button", { name: "1일봉" }));
    expect(screen.getByRole("button", { name: "3일봉" })).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByText("바깥"));
    await waitFor(() => expect(screen.queryByRole("button", { name: "3일봉" })).toBeNull());
  });

  it("봉이 하나뿐인 묶음은 다시 눌러도 목록을 안 연다(열어 봐야 같은 것 하나)", async () => {
    render(<봉고르기 봉="1wk" 고르기={() => {}} />);
    const 주 = screen.getByRole("button", { name: "1주봉" });
    expect(주).not.toHaveAttribute("aria-expanded");
    await userEvent.click(주);
    expect(screen.getAllByRole("button", { name: "1주봉" })).toHaveLength(1);
  });

  it("지수는 같은 부품에 묶음만 줄여 쓴다 — 분봉이 없고 일·월도 하나씩", async () => {
    expect(지수봉묶음.map((g) => g.label)).toEqual(["일", "주", "월", "년"]);
    expect(지수봉묶음.flatMap((g) => g.options.map((o) => o.value))).toEqual(["1d", "1wk", "1mo", "1y"]);
    const 고르기 = vi.fn();
    render(<봉고르기 봉="1d" 고르기={고르기} 묶음={지수봉묶음} />);
    expect(screen.queryByRole("button", { name: "분" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "월" }));
    expect(고르기).toHaveBeenCalledWith("1mo");
  });
});

describe("차트 머리줄 — 폰에서도 한 줄(사용자 사진: 두 줄로 갈려 빈 곳이 많았다)", () => {
  it("단추는 폰 32px(위아래 누르는 자리는 tap-y 로 넓힘)·PC 36px, 머리 여백은 폰에서 줄인다", () => {
    const 머리 = 원문.slice(원문.indexOf("폰에서도 한 줄"), 원문.indexOf("{ohlcv?.length ? ("));
    expect(머리).toMatch(/px-2 sm:px-4 py-1\.5 sm:py-2/);
    expect(머리.match(/tap-y w-8 h-8 sm:w-9 sm:h-9/g)).toHaveLength(3);
    expect(머리).not.toMatch(/w-11 h-11/);
  });
});
