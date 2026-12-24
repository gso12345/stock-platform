/**
 * 대시보드 점검에서 고친 것 — 화면에서 실제로 그렇게 보이는지.
 *
 *  · 금리 변동은 %p 라 bp 로 적으면 100을 곱해야 한다(예전엔 +0.05bp — 맞는 값 +5.2bp).
 *  · 변동폭이 0 이고 등락률만 음수면 '+-3.10%' 에 오름 화살표가 붙었다.
 *  · 미국 ETF 순위를 /stocks/US 로 열어 종목 상세가 ETF 를 못 알아봤다.
 *  · 국내·해외 탭, 순위 기준이 주소에 없어 '뒤로' 오면 처음으로 돌아갔다.
 *  · 사진 있는 기사가 하나도 없으면 서버가 글만 있는 기사를 보내는데, 화면이 그것까지 버렸다.
 *  · 실시간이 끊겨도 마지막 실시간 값이 새로 받은 값을 계속 덮었다.
 *  · 지수를 못 받는 동안 5초마다 두드렸다.
 *  · 막 깬 서버가 금리를 빼고(또는 지수를 0 으로) 주면 1분 동안 그대로였다.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, act, within, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";

const 소켓 = vi.hoisted(() => ({
  상태: "disconnected" as "connecting" | "connected" | "disconnected",
  보내기: null as null | ((d: any) => void),
}));

vi.mock("@/hooks/useWebSocket", () => ({
  useIndicesStream: (cb: (d: any) => void) => { 소켓.보내기 = cb; return { status: 소켓.상태 }; },
  usePricesStream: () => ({ status: "disconnected" }),
}));

const 지수 = (index: string, name: string, value: number, change = 1, change_rate = 0.1) =>
  ({ index, name, value, change, change_rate });
const 줄 = (name: string, value: number, unit: string, change = 0, change_rate = 0, 덧: object = {}) =>
  ({ name, value, change, change_rate, unit, ...덧 });

const 국내기본 = () => ({
  indices: [지수("KOSPI", "코스피", 2648), 지수("KOSDAQ", "코스닥", 852)],
  exchange: { value: 1385.5, change: 2.1, change_rate: 0.15 },
  rates: [줄("국고채 3년", 2.58, "%", 0.052, 2.1)],
  futures: [],
});
const 해외기본 = () => ({
  indices: [지수("SP500", "S&P 500", 5812), 지수("NASDAQ", "나스닥", 18420)],
  rates: [],
});

vi.mock("@/api/stocks", () => ({
  dashboardApi: {
    getKR: vi.fn(),
    getUS: vi.fn(),
    getUSRates: vi.fn(),
    getNews: vi.fn(),
    getRankings: vi.fn(),
    getIndexDetail: vi.fn(() => Promise.resolve({})),
  },
}));

import Dashboard, { 실시간_버림_ms } from "../Dashboard";
import { 방향 } from "@/components/dashboard/IndexCards";
import { 순위시장 } from "@/components/dashboard/RankingPanel";
import { dashboardApi } from "@/api/stocks";
import { SectionTitle } from "@/components/ui";

beforeEach(() => {
  소켓.상태 = "disconnected";
  소켓.보내기 = null;
  vi.mocked(dashboardApi.getKR).mockReset().mockImplementation(() => Promise.resolve(국내기본()) as any);
  vi.mocked(dashboardApi.getUS).mockReset().mockImplementation(() => Promise.resolve(해외기본()) as any);
  vi.mocked(dashboardApi.getUSRates).mockReset().mockImplementation(() => Promise.resolve([]) as any);
  vi.mocked(dashboardApi.getNews).mockReset().mockImplementation(() => Promise.resolve([]) as any);
  vi.mocked(dashboardApi.getRankings).mockReset().mockImplementation(() => Promise.resolve([]) as any);
});
afterEach(() => {
  vi.useRealTimers();
});

/** 지금 주소 — 경로와 m·rank 만 */
function 주소보기() {
  const l = useLocation();
  const p = new URLSearchParams(l.search);
  return <div data-testid="주소">{`${l.pathname}|m=${p.get("m") ?? ""}|rank=${p.get("rank") ?? ""}`}</div>;
}

function 띄우기(처음 = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  /* 다시 그릴 때마다 새 요소로 — 같은 요소를 다시 넘기면 React 가 아래를 다시 그리지 않아, 소켓 상태를 바꿔도
     화면이 그대로다(그러면 '버리지 않는다' 같은 시험이 아무것도 안 보고 통과한다) */
  const 나무 = () => (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[처음]}>
        <Routes>
          <Route path="/" element={<><Dashboard /><주소보기 /></>} />
          <Route path="/stocks/:market/:symbol" element={<주소보기 />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
  const 결과 = render(나무());
  return { ...결과, 다시그리기: () => 결과.rerender(나무()) };
}

const 주소 = () => screen.getByTestId("주소").textContent;
const 카드 = (이름: string) => screen.getByText(이름).closest(".cursor-pointer, .min-w-\\[135px\\]") as HTMLElement;
const 받은순위 = () => vi.mocked(dashboardApi.getRankings).mock.calls.map(([m, c]) => `${m}:${c}`);

/* ── 방향 ─────────────────────────────────────────────────── */
describe("오름·내림은 변동폭, 없으면 등락률로", () => {
  it("변동폭이 0 이면 등락률을 본다", () => {
    expect(방향(0, -3.1)).toBe(-1);
    expect(방향(0, 2.4)).toBe(1);
  });

  it("변동폭이 있으면 그것을 따른다", () => {
    expect(방향(1.5, -0.2)).toBe(1);
    expect(방향(-2, 0.3)).toBe(-1);
  });

  it("둘 다 없거나 숫자가 아니면 보합", () => {
    expect(방향(0, 0)).toBe(0);
    expect(방향(null, undefined)).toBe(0);
    expect(방향(undefined, NaN)).toBe(0);
  });

  it("끝없는 수는 모르는 값으로 본다", () => {
    expect(방향(NaN, 2)).toBe(1);
    expect(방향(Infinity, -1)).toBe(-1);
    expect(방향(-Infinity, 1)).toBe(1);
  });
});

describe("지수 카드", () => {
  it("변동폭 0 · 등락률 음수 — '+-' 없이 내림으로", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({
      ...국내기본(), indices: [지수("KOSPI", "코스피", 2648.5, 0, -3.1)],
    }) as any);
    띄우기();
    await screen.findByText("2,648.50");
    const 코스피 = 카드("코스피");
    expect(within(코스피).getByText("-3.10%")).toBeInTheDocument();
    expect(코스피.textContent).not.toContain("+-");
    expect(within(코스피).queryByText("0.00")).toBeNull();                 // 변동폭 0 은 포인트로 안 적는다
    expect(코스피.querySelector(".lucide-trending-down")).not.toBeNull();
    expect(코스피.querySelector(".lucide-trending-up")).toBeNull();
  });

  it("보합이면 색 없는 0.00% 와 가로줄", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({
      ...국내기본(), indices: [지수("KOSPI", "코스피", 2648.5, 0, 0)],
    }) as any);
    띄우기();
    await screen.findByText("2,648.50");
    const 코스피 = 카드("코스피");
    const 영 = within(코스피).getByText("0.00%");
    expect(영.className).toContain("text-text-muted");
    expect(코스피.textContent).not.toContain("+0.00%");
    expect(within(코스피).queryByText("0.00")).toBeNull();
    expect(코스피.querySelector(".lucide-minus")).not.toBeNull();
  });

  it("포인트 변동도 소수 둘째 자리까지 적는다", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({
      ...국내기본(), indices: [지수("KOSDAQ", "코스닥", 745.1, -1.234, -0.16)],
    }) as any);
    띄우기();
    await screen.findByText("745.10");
    const 코스닥 = 카드("코스닥");
    expect(within(코스닥).getByText("-1.23")).toBeInTheDocument();
    expect(within(코스닥).getByText("-0.16%")).toBeInTheDocument();
  });

  it("쓸 만한 지수가 하나도 없으면 말해 주고 다시 받을 수 있다", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({ ...국내기본(), indices: [] }) as any);
    띄우기();
    expect(await screen.findByText("지수를 아직 못 받았어요")).toBeInTheDocument();
    const 전 = vi.mocked(dashboardApi.getKR).mock.calls.length;
    await userEvent.click(screen.getByRole("button", { name: "다시 받기" }));
    expect(vi.mocked(dashboardApi.getKR).mock.calls.length).toBeGreaterThan(전);
  });
});

/* ── 금리 bp ──────────────────────────────────────────────── */
describe("금리 변동은 bp — %p 에 100 을 곱한다", () => {
  it("0.052%p 오르면 +5.2bp, 0.031%p 내리면 -3.1bp", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({
      ...국내기본(),
      rates: [줄("국고채 3년", 2.58, "%", 0.052, 2.1), 줄("국고채 10년", 2.88, "%", -0.031, -1.1)],
    }) as any);
    띄우기();
    expect(await screen.findByText("+5.2bp")).toBeInTheDocument();
    expect(screen.getByText("-3.1bp")).toBeInTheDocument();
    expect(screen.queryByText("+0.05bp")).toBeNull();
  });

  it("금리는 등락률이 아니라 변동만 본다 — 변동 0 이면 아무것도 안 적는다", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({
      ...국내기본(), rates: [줄("한국 기준금리", 2.5, "%", 0, 5)],
    }) as any);
    띄우기();
    await screen.findByText("2.50%");
    const 기준금리 = screen.getByText("한국 기준금리").closest(".min-w-\\[135px\\]") as HTMLElement;
    expect(기준금리.textContent).not.toMatch(/bp|\+5/);
  });

  it("환율은 변동폭을, 변동폭이 없으면 등락률을 적는다", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({
      ...국내기본(),
      rates: [줄("원/유로", 1502.3, "원", 3.5, 0.23), 줄("원/100엔", 921.4, "원", 0, -0.42)],
    }) as any);
    띄우기();
    expect(await screen.findByText("+3.50")).toBeInTheDocument();
    expect(screen.getByText("-0.42%")).toBeInTheDocument();
  });

  it("못 받아 정해 둔 값은 '기본값' 으로 — '고정' 이 아니다", async () => {
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({
      ...국내기본(), rates: [줄("한국 기준금리", 2.5, "%", 0, 0, { _static: true })],
    }) as any);
    띄우기();
    expect(await screen.findByText("기본값")).toBeInTheDocument();
    expect(screen.queryByText("고정")).toBeNull();
  });
});

/* ── 순위 줄을 열 시장 ─────────────────────────────────────── */
describe("순위에서 종목을 열 때", () => {
  it("시장을 가른다 — 국내 · 미국 · 미국 ETF", () => {
    expect(순위시장({}, true)).toBe("KR");
    expect(순위시장({ kind: "ETF" }, true)).toBe("KR");
    expect(순위시장({}, false)).toBe("US");
    expect(순위시장({ kind: "EQUITY" }, false)).toBe("US");
    expect(순위시장({ kind: "ETF" }, false)).toBe("ETF");
  });

  it("미국 ETF 는 ETF 화면으로, 주식은 미국 화면으로", async () => {
    vi.mocked(dashboardApi.getRankings).mockImplementation(((m: string) => Promise.resolve(m === "us" ? [
      { rank: 1, symbol: "QQQ", name: "Invesco QQQ", price: 500, change_rate: 1, kind: "ETF" },
      { rank: 2, symbol: "AAPL", name: "Apple", price: 230, change_rate: 1 },
    ] : [])) as any);
    const user = userEvent.setup();
    띄우기("/?m=us");
    await user.click(await screen.findByText("Invesco QQQ"));
    expect(주소()).toBe("/stocks/ETF/QQQ|m=|rank=");
  });

  it("미국 주식은 /stocks/US 로", async () => {
    vi.mocked(dashboardApi.getRankings).mockImplementation(((m: string) => Promise.resolve(m === "us" ? [
      { rank: 1, symbol: "AAPL", name: "Apple", price: 230, change_rate: 1 },
    ] : [])) as any);
    const user = userEvent.setup();
    띄우기("/?m=us");
    await user.click(await screen.findByText("Apple"));
    expect(주소()).toBe("/stocks/US/AAPL|m=|rank=");
  });

  it("국내는 꼬리 뗀 여섯 자리로", async () => {
    vi.mocked(dashboardApi.getRankings).mockImplementation(((m: string) => Promise.resolve(m === "kr" ? [
      { rank: 1, symbol: "005930.KS", name: "삼성전자", price: 70000, change_rate: 1 },
    ] : [])) as any);
    const user = userEvent.setup();
    띄우기();
    await user.click(await screen.findByText("삼성전자"));
    expect(주소()).toBe("/stocks/KR/005930|m=|rank=");
  });
});

describe("순위 줄의 보합", () => {
  it("등락 0 은 '+0.00%' 가 아니라 회색 0.00% — 지수 카드와 같다", async () => {
    vi.mocked(dashboardApi.getRankings).mockImplementation(((m: string) => Promise.resolve(m === "kr" ? [
      { rank: 1, symbol: "000270.KS", name: "기아", price: 98400, change_rate: 0 },
    ] : [])) as any);
    띄우기();
    const 줄 = (await screen.findByText("기아")).closest("button") as HTMLElement;
    expect(within(줄).getByText("0.00%").className).toContain("text-text-muted");
    expect(줄.textContent).not.toContain("+0.00%");
  });
});

describe("해외 탭 원/달러", () => {
  it("실시간 값으로 바꿔 끼워도 '원' 을 붙인다 — 원/유로·국내 탭과 같게", async () => {
    소켓.상태 = "connected";
    vi.mocked(dashboardApi.getUSRates).mockImplementation(() => Promise.resolve([
      줄("원/달러", 1385.5, "원", 2.1, 0.15), 줄("원/유로", 1502.3, "원", 3.5, 0.23),
    ]) as any);
    띄우기("/?m=us");
    expect(await screen.findByText("1,385.50 원")).toBeInTheDocument();
    act(() => 소켓.보내기!({ kr: [], us: [], forex: { usdkrw: { value: 1384.9, change: 1.5, change_rate: 0.11 } } }));
    expect(screen.getByText("1,384.90 원")).toBeInTheDocument();
    expect(screen.queryByText("1,384.90")).toBeNull();
  });
});

/* ── 주소에 두는 상태 ─────────────────────────────────────── */
describe("국내·해외와 순위 기준은 주소에 남는다", () => {
  it("주소대로 연다 — 해외 · 거래량", async () => {
    띄우기("/?m=us&rank=거래량");
    expect(await screen.findByText("해외 지수")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /해외/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "거래량" })).toHaveAttribute("aria-selected", "true");
    expect(받은순위()).toContain("us:거래량");
  });

  it("모르는 기준은 시가총액으로", async () => {
    띄우기("/?rank=아무거나");
    await screen.findByText("국내 지수");
    expect(screen.getByRole("tab", { name: "시가총액" })).toHaveAttribute("aria-selected", "true");
    expect(받은순위()).toContain("kr:시가총액");
    expect(받은순위()).not.toContain("kr:아무거나");
  });

  it("기준을 고르면 주소에 적고, 시가총액이면 지운다", async () => {
    const user = userEvent.setup();
    띄우기();
    await screen.findByText("국내 지수");
    await user.click(screen.getByRole("tab", { name: "하락률" }));
    expect(주소()).toBe("/|m=|rank=하락률");
    expect(받은순위()).toContain("kr:하락률");
    await user.click(screen.getByRole("tab", { name: "시가총액" }));
    expect(주소()).toBe("/|m=|rank=");
  });

  it("시장을 바꾸면 m 을 적고 순위 기준은 처음부터", async () => {
    const user = userEvent.setup();
    띄우기("/?rank=거래대금");
    await screen.findByText("국내 지수");
    await user.click(screen.getByRole("tab", { name: /해외/ }));
    expect(주소()).toBe("/|m=us|rank=");
    expect(await screen.findByText("해외 지수")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /국내/ }));
    expect(주소()).toBe("/|m=|rank=");
  });

  it("탭과 내용이 이어져 있다(role=tabpanel)", async () => {
    띄우기("/?m=us");
    await screen.findByText("해외 지수");
    const 판 = screen.getByRole("tabpanel");
    expect(판).toHaveAttribute("aria-labelledby", "dash-tab-us");
    expect(document.getElementById("dash-tab-us")).toBe(screen.getByRole("tab", { name: /해외/ }));
    expect(screen.getByRole("tab", { name: /해외/ })).toHaveAttribute("aria-controls", "dash-panel");
  });
});

/* ── 뉴스 ─────────────────────────────────────────────────── */
const 기사 = (title: string, image?: string) =>
  ({ title, link: `https://news.example.com/${encodeURIComponent(title)}`, source: "예시", image });

describe("뉴스", () => {
  it("사진 있는 기사가 하나도 없으면 글만 있는 기사를 보여 준다", async () => {
    vi.mocked(dashboardApi.getNews).mockImplementation(() =>
      Promise.resolve([기사("금리 동결"), 기사("환율 하락")]) as any);
    띄우기();
    expect(await screen.findByText("금리 동결")).toBeInTheDocument();
    expect(screen.getByText("환율 하락")).toBeInTheDocument();
    expect(screen.getByText("2건")).toBeInTheDocument();
    expect(screen.queryByText("표시할 뉴스가 없어요")).toBeNull();
  });

  it("사진 있는 기사가 있으면 그것만", async () => {
    vi.mocked(dashboardApi.getNews).mockImplementation(() =>
      Promise.resolve([기사("사진 기사", "https://img.example.com/a.jpg"), 기사("글만 기사")]) as any);
    띄우기();
    expect(await screen.findByText("사진 기사")).toBeInTheDocument();
    expect(screen.queryByText("글만 기사")).toBeNull();
    expect(screen.getByText("1건")).toBeInTheDocument();
  });

  it("사진이 깨진 기사는 뺀다", async () => {
    vi.mocked(dashboardApi.getNews).mockImplementation(() => Promise.resolve([
      기사("깨질 기사", "https://img.example.com/broken.jpg"),
      기사("멀쩡한 기사", "https://img.example.com/ok.jpg"),
    ]) as any);
    띄우기();
    const 깨질 = await screen.findByText("깨질 기사");
    const 그림 = 깨질.closest("a")!.querySelector("img")!;
    fireEvent.error(그림);
    expect(screen.queryByText("깨질 기사")).toBeNull();
    expect(screen.getByText("멀쩡한 기사")).toBeInTheDocument();
  });

  it("받는 동안에는 '없어요' 가 아니라 뼈대를 보인다", async () => {
    let 풀기: (v: unknown) => void = () => {};
    vi.mocked(dashboardApi.getNews).mockImplementation(() => new Promise((r) => { 풀기 = r; }) as any);
    띄우기();
    await screen.findByText("국내 금융뉴스");
    expect(screen.queryByText("표시할 뉴스가 없어요")).toBeNull();
    const 뉴스칸 = screen.getByText("국내 금융뉴스").closest(".overflow-hidden") as HTMLElement;
    expect(뉴스칸.querySelector(".animate-pulse")).not.toBeNull();
    await act(async () => { 풀기([]); });
    expect(await screen.findByText("표시할 뉴스가 없어요")).toBeInTheDocument();
  });

  it("목록이 비어도 정렬 단추가 남는다 — 인기순에서 최신순으로 돌아갈 수 있다", async () => {
    const user = userEvent.setup();
    띄우기();
    await screen.findByText("표시할 뉴스가 없어요");
    const 인기 = screen.getByRole("button", { name: "인기순" });
    await user.click(인기);
    expect(인기).toHaveAttribute("aria-pressed", "true");
    expect(vi.mocked(dashboardApi.getNews).mock.calls).toContainEqual(["kr", "popular"]);
    await user.click(screen.getByRole("button", { name: "최신순" }));
    expect(screen.getByRole("button", { name: "최신순" })).toHaveAttribute("aria-pressed", "true");
  });
});

/* ── 새로고침 ─────────────────────────────────────────────── */
describe("새로고침 단추", () => {
  it("그 탭 전부(지수·순위·뉴스)를 다시 받는다", async () => {
    const user = userEvent.setup();
    띄우기();
    await screen.findByText("2,648.00");
    const 전 = {
      kr: vi.mocked(dashboardApi.getKR).mock.calls.length,
      순위: vi.mocked(dashboardApi.getRankings).mock.calls.length,
      뉴스: vi.mocked(dashboardApi.getNews).mock.calls.length,
    };
    await user.click(screen.getByRole("button", { name: "국내 새로고침" }));
    expect(vi.mocked(dashboardApi.getKR).mock.calls.length).toBeGreaterThan(전.kr);
    expect(vi.mocked(dashboardApi.getRankings).mock.calls.length).toBeGreaterThan(전.순위);
    expect(vi.mocked(dashboardApi.getNews).mock.calls.length).toBeGreaterThan(전.뉴스);
  });

  it("받는 동안에는 눌리지 않고 돈다", async () => {
    /* 국내 자료를 두 번 물을 때가 있다(때에 따라) — 마지막 것만 풀면 앞의 것이 남아 단추가 계속 잠겨 있어, 전체로
       돌릴 때 가끔 깨졌다. 걸려 있는 것을 모두 풀고 풀릴 때까지 기다린다 */
    const 풀기들: ((v: unknown) => void)[] = [];
    vi.mocked(dashboardApi.getKR).mockImplementation(() => new Promise((r) => { 풀기들.push(r); }) as any);
    띄우기();
    const 단추 = await screen.findByRole("button", { name: "국내 새로고침" });
    expect(단추).toBeDisabled();
    expect(단추.querySelector(".animate-spin")).not.toBeNull();
    await act(async () => { 풀기들.splice(0).forEach((풀기) => 풀기(국내기본())); });
    await waitFor(() => {
      풀기들.splice(0).forEach((풀기) => 풀기(국내기본()));
      expect(단추).not.toBeDisabled();
    });
    expect(단추.querySelector(".animate-spin")).toBeNull();
  });
});

/* ── 실시간 ───────────────────────────────────────────────── */
describe("실시간이 끊기면", () => {
  const 실시간값 = { kr: [지수("KOSPI", "코스피", 2700.5, 5, 0.19)], us: [] };

  it(`${실시간_버림_ms / 1000}초 뒤 받아 둔 실시간 값을 버리고 새로 받은 값을 보인다`, async () => {
    소켓.상태 = "connected";
    const { 다시그리기 } = 띄우기();
    await screen.findByText("2,648.00");
    act(() => 소켓.보내기!(실시간값));
    expect(screen.getByText("2,700.50")).toBeInTheDocument();

    vi.useFakeTimers();
    소켓.상태 = "disconnected";
    다시그리기();
    act(() => { vi.advanceTimersByTime(실시간_버림_ms - 1); });
    expect(screen.getByText("2,700.50")).toBeInTheDocument();
    act(() => { vi.advanceTimersByTime(1); });
    expect(screen.queryByText("2,700.50")).toBeNull();
    expect(screen.getByText("2,648.00")).toBeInTheDocument();
  });

  it("그 전에 다시 붙으면 버리지 않는다", async () => {
    소켓.상태 = "connected";
    const { 다시그리기 } = 띄우기();
    await screen.findByText("2,648.00");
    act(() => 소켓.보내기!(실시간값));

    vi.useFakeTimers();
    소켓.상태 = "disconnected";
    다시그리기();
    act(() => { vi.advanceTimersByTime(실시간_버림_ms / 2); });
    소켓.상태 = "connected";
    다시그리기();
    act(() => { vi.advanceTimersByTime(실시간_버림_ms * 2); });
    expect(screen.getByText("2,700.50")).toBeInTheDocument();
  });
});

describe("실시간 표시", () => {
  it("장중 연결 중이면 '연결 중', 끊기면 '연결 끊김'", async () => {
    vi.setSystemTime(new Date("2026-12-08T01:00:00Z"));          // 화요일 10:00 KST
    소켓.상태 = "connecting";
    const { 다시그리기 } = 띄우기();
    await screen.findByText("2,648.00");
    expect(screen.getByText("연결 중")).toBeInTheDocument();
    소켓.상태 = "disconnected";
    다시그리기();
    expect(screen.getByText("연결 끊김")).toBeInTheDocument();
    소켓.상태 = "connected";
    다시그리기();
    expect(screen.getByText("실시간")).toBeInTheDocument();
  });

  it("휴장이면 끊겼어도 '휴장'", async () => {
    vi.setSystemTime(new Date("2026-12-12T01:00:00Z"));          // 토요일
    띄우기();
    await screen.findByText("2,648.00");
    expect(screen.getByText("휴장")).toBeInTheDocument();
    expect(screen.queryByText("연결 끊김")).toBeNull();
  });
});

/* ── 다시 묻는 간격 ───────────────────────────────────────── */
describe("지수를 다시 묻는 간격", () => {
  const 셈 = () => vi.mocked(dashboardApi.getKR).mock.calls.length;
  const 지나기 = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };

  it("빈 채로 오면 5초마다 다섯 번만 재촉하고 1분으로 물러난다", async () => {
    vi.useFakeTimers();
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({ ...국내기본(), indices: [] }) as any);
    띄우기();
    await 지나기(10);
    expect(셈()).toBe(1);
    await 지나기(25_000);                                         // 5·10·15·20·25초
    expect(셈()).toBe(6);
    await 지나기(50_000);                                         // 75초 — 아직
    expect(셈()).toBe(6);
    await 지나기(11_000);                                         // 86초 — 25초 + 60초
    expect(셈()).toBe(7);
  });

  it("실패하는 동안에는 1분마다 — 5초로 두드리지 않는다", async () => {
    vi.useFakeTimers();
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.reject(new Error("503")) as any);
    띄우기();
    await 지나기(10);
    expect(셈()).toBe(1);
    await 지나기(59_000);
    expect(셈()).toBe(1);
    await 지나기(2_000);
    expect(셈()).toBe(2);
  });
});

describe("막 깬 서버가 덜 준 대시보드", () => {
  const 지나기 = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };
  const 뼈대 = () => document.querySelectorAll(".min-w-\\[135px\\] .animate-pulse, .min-w-\\[135px\\].animate-pulse").length;

  it("금리가 빠졌으면 5초 뒤 다시 묻고, 그동안 그 자리를 비워 둔다", async () => {
    vi.useFakeTimers();
    vi.mocked(dashboardApi.getKR)
      .mockImplementationOnce(() => Promise.resolve({ ...국내기본(), rates: [] }) as any);
    띄우기();
    await 지나기(10);
    expect(screen.getByText("원/달러")).toBeInTheDocument();
    expect(screen.queryByText("국고채 3년")).toBeNull();
    expect(뼈대()).toBeGreaterThan(0);
    await 지나기(5_000);
    expect(screen.getByText("국고채 3년")).toBeInTheDocument();
    expect(뼈대()).toBe(0);
    // 다 왔으면 평소 주기로
    const 부른수 = vi.mocked(dashboardApi.getKR).mock.calls.length;
    expect(부른수).toBe(2);
    await 지나기(50_000);
    expect(vi.mocked(dashboardApi.getKR).mock.calls.length).toBe(부른수);
  });

  it("끝내 안 오면 뼈대를 걷고 1분으로 물러난다", async () => {
    vi.useFakeTimers();
    vi.mocked(dashboardApi.getKR).mockImplementation(() => Promise.resolve({ ...국내기본(), rates: [] }) as any);
    띄우기();
    await 지나기(10);
    expect(뼈대()).toBeGreaterThan(0);
    await 지나기(26_000);
    expect(vi.mocked(dashboardApi.getKR).mock.calls.length).toBe(6);
    expect(뼈대()).toBe(0);
    await 지나기(50_000);
    expect(vi.mocked(dashboardApi.getKR).mock.calls.length).toBe(6);
  });

  it("지수가 0 으로만 왔으면 없는 것과 같다 — 5초 뒤 다시", async () => {
    vi.useFakeTimers();
    vi.mocked(dashboardApi.getKR)
      .mockImplementationOnce(() => Promise.resolve({ ...국내기본(), indices: [지수("KOSPI", "코스피", 0, 0, 0)] }) as any);
    띄우기();
    await 지나기(10);
    expect(screen.getByText("지수를 아직 못 받았어요")).toBeInTheDocument();
    await 지나기(5_000);
    expect(screen.getByText("2,648.00")).toBeInTheDocument();
  });

  it("해외 탭 — 원/달러만 온 동안 나머지 자리를 비워 두고, 금리가 오면 채운다", async () => {
    vi.useFakeTimers();
    vi.mocked(dashboardApi.getUS).mockImplementation(() =>
      Promise.resolve({ ...해외기본(), exchange: { value: 1385.5, change: 1, change_rate: 0.1 } }) as any);
    vi.mocked(dashboardApi.getUSRates)
      .mockImplementationOnce(() => Promise.resolve([]) as any)
      .mockImplementation(() => Promise.resolve([줄("원/달러", 1385.5, "원"), 줄("미국 10년물", 4.21, "%")]) as any);
    띄우기("/?m=us");
    await 지나기(10);
    expect(screen.queryByText("미국 10년물")).toBeNull();
    expect(뼈대()).toBeGreaterThan(0);
    await 지나기(4_100);                                          // 예전엔 5분 뒤에야 다시 물었다
    expect(screen.getByText("미국 10년물")).toBeInTheDocument();
    expect(뼈대()).toBe(0);
  });
});

describe("순위를 다시 묻는 간격", () => {
  const 시총셈 = () => 받은순위().filter((x) => x === "kr:시가총액").length;
  const 지나기 = async (ms: number) => { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); };
  const 순위 = [{ rank: 1, symbol: "005930.KS", name: "삼성전자", price: 70000, change_rate: 1 }];

  it("장이 열려 있으면 2분마다 새로 받는다", async () => {
    vi.useFakeTimers({ now: new Date("2026-12-08T01:00:00Z") });  // 화요일 10:00 KST
    vi.mocked(dashboardApi.getRankings).mockImplementation(() => Promise.resolve(순위) as any);
    띄우기();
    await 지나기(10);
    const 처음 = 시총셈();
    expect(처음).toBeGreaterThanOrEqual(1);
    await 지나기(115_000);
    expect(시총셈()).toBe(처음);
    await 지나기(10_000);
    expect(시총셈()).toBe(처음 + 1);
  });

  it("장이 닫혀 있으면 다시 묻지 않는다(종가라 안 바뀐다)", async () => {
    vi.useFakeTimers({ now: new Date("2026-12-12T01:00:00Z") });  // 토요일
    vi.mocked(dashboardApi.getRankings).mockImplementation(() => Promise.resolve(순위) as any);
    띄우기();
    await 지나기(10);
    const 처음 = 시총셈();
    await 지나기(250_000);
    expect(시총셈()).toBe(처음);
  });
});

/* ── 제목 ─────────────────────────────────────────────────── */
describe("구역 제목", () => {
  it("기본은 h3, 고르면 h2 — 모양은 같다", () => {
    const { rerender } = render(<SectionTitle>보유</SectionTitle>);
    const 셋 = screen.getByRole("heading", { level: 3, name: "보유" });
    rerender(<SectionTitle as="h2" className="mb-0">보유</SectionTitle>);
    const 둘 = screen.getByRole("heading", { level: 2, name: "보유" });
    expect(둘.className).toContain("text-text-primary");
    expect(둘.className).toContain("mb-0");
    expect(둘.className).not.toContain("mb-2");
    expect(셋.tagName).toBe("H3");
  });

  it("대시보드는 h1 아래 구역마다 h2", async () => {
    띄우기();
    await screen.findByText("2,648.00");
    expect(screen.getByRole("heading", { level: 1, name: "대시보드" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "국내 지수" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "환율 · 금리 · 변동성" })).toBeInTheDocument();
    /* 순위·뉴스 카드 머리도 같은 높이 — 예전엔 h3 라 '환율·금리' 아래 소제목으로 들렸다 */
    expect(screen.getByRole("heading", { level: 2, name: "국내 순위" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "국내 금융뉴스" })).toBeInTheDocument();
    expect(screen.queryAllByRole("heading", { level: 3 })).toHaveLength(0);
  });

  it("해외 탭도 같은 차례", async () => {
    띄우기("/?m=us");
    await screen.findByText("5,812.00");
    for (const 이름 of ["해외 지수", "환율 · 금리 · 국채 · 변동성", "해외 순위", "해외 금융뉴스"]) {
      expect(screen.getByRole("heading", { level: 2, name: 이름 })).toBeInTheDocument();
    }
  });
});
