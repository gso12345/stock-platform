/**
 * 투자 대가 메뉴 — "투자 대가들의 포트폴리오를 볼 수 있는 메뉴를 만들어줘"
 *
 * 여기서 못 박는 것 —
 *   1) 대가마다 평가액(우리말 단위)·종목 수·상위 종목·이번 분기에 사고판 수가 보이고, 누르면 그 사람 화면으로 간다
 *   2) 공시를 멈춘 곳은 '공시 멈춤' 으로 가린다 · 아직 못 받은 사람은 자리만 잡는다 · 다 못 받으면 까닭을 말한다
 *   3) 여럿이 고른 종목을 탭으로 바꿔 보고, 누가 골랐는지 보인다
 *   4) 한 사람 화면 — 앞 분기보다 바뀐 것(신규·늘림·줄임·유지·다 팜)과 걸러 보기, 많은 종목은 나눠 그리기
 *   5) 메뉴(PC·더보기)와 주소에 있다
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import Layout원문 from "../../components/layout/Layout.tsx?raw";
import main원문 from "../../main.tsx?raw";
import { 더보기_메뉴, 더보기_경로 } from "@/constants/moreNav";
import { useSettingsStore } from "@/store/settingsStore";
import type { 대가목록, 대가상세, 대가종목 } from "@/api/gurus";

const list = vi.fn();
const detail = vi.fn();
vi.mock("@/api/gurus", () => ({
  gurusApi: { list: (...a: any[]) => list(...a), detail: (...a: any[]) => detail(...a) },
}));

import Gurus from "../Gurus";
import GuruDetail from "../GuruDetail";
import { 달러로, 분기이름 } from "@/components/gurus/대가공통";

const 목록: 대가목록 = {
  basis_period: "2026-09-30",
  refreshing: false,
  failed: false,
  gurus: [
    { id: "buffett", name: "워런 버핏", en: "Warren Buffett", firm: "버크셔 해서웨이", style: "가치투자", loaded: true,
      period: "2026-09-30", filed: "2026-11-14", prev_period: "2026-06-30", total: 304_196_581_325, count: 30,
      stale: false, new: 1, add: 2, reduce: 3, sold: 0,
      top: [{ symbol: "AAPL", market: "US", display: "애플", weight: 24.95, change: "same" },
            { symbol: "OXY", market: "US", display: "옥시덴털", weight: 4.82, change: "new" }] },
    { id: "burry", name: "마이클 버리", en: "Michael Burry", firm: "사이언 애셋 매니지먼트", style: "역발상", loaded: true,
      period: "2025-09-30", filed: "2025-11-03", prev_period: "2025-06-30", total: 68_138_076, count: 4, stale: true,
      new: 3, add: 1, reduce: 0, sold: 5, top: [] },
    { id: "nps", name: "국민연금", en: "National Pension Service", firm: "국민연금공단 (미국 주식)", style: "연기금",
      loaded: false },
  ],
  consensus: {
    held: [{ symbol: "AMZN", market: "US", display: "아마존", count: 10, weight_sum: 71.9,
             who: ["buffett", "nps", "wood", "dalio"] }],
    bought: [{ symbol: "NFLX", market: "US", display: "넷플릭스", count: 5, weight_sum: 9, who: ["buffett", "burry"] }],
    sold: [],
  },
};

function 종목(n: number, 덧: Partial<대가종목> = {}): 대가종목 {
  return { cusip: `C${n}`, issuer: `CO ${n} INC`, cls: "COM", value: 1e9 - n, shares: 1000, weight: 50 - n * 0.1,
           change: "same", change_pct: 0, prev_shares: 1000, symbol: `T${n}`, market: "US", display: `회사${n}`, ...덧 };
}

const 상세: 대가상세 = {
  id: "buffett", name: "워런 버핏", en: "Warren Buffett", firm: "버크셔 해서웨이", style: "가치투자",
  loaded: true, refreshing: false, period: "2026-09-30", filed: "2026-11-14", prev_period: "2026-06-30",
  prev_total: 280e9, total: 304_196_581_325, count: 4, stale: false, basis_period: "2026-09-30",
  holdings: [
    종목(1, { display: "애플", symbol: "AAPL", weight: 24.95 }),
    종목(2, { display: "옥시덴털", symbol: "OXY", change: "new", change_pct: null, prev_shares: null }),
    종목(3, { display: "넷플릭스", symbol: "NFLX", change: "add", change_pct: 17.82 }),
    종목(4, { display: "마이크로소프트", symbol: "MSFT", change: "reduce", change_pct: -34.51, market: null }),
  ],
  rest: { count: 0, value: 0, weight: 0 },
  sold: [종목(9, { display: "허츠", symbol: "HTZ", prev_weight: 1.2, change: undefined })],
  sold_count: 1,
  options: { count: 2, value: 10 }, bonds: { count: 0, value: 0 },
  source_url: "https://www.sec.gov/Archives/edgar/data/1067983/000095012326000001/",
};

function 관리자자리() {
  return <p>관리자 화면{useLocation().search}</p>;
}

function 그리기(주소: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[주소]}>
        <Routes>
          <Route path="/gurus" element={<Gurus />} />
          <Route path="/gurus/:id" element={<GuruDetail />} />
          <Route path="/stocks/:market/:symbol" element={<p>종목 화면</p>} />
          <Route path="/admin" element={<관리자자리 />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useSettingsStore.getState().setColorScheme("red-blue");
  useAuthStore.setState({ isAdmin: false });
  list.mockReset();
  detail.mockReset();
});

describe("SEC 연락 이메일이 없어 막혔을 때", () => {
  it("관리자에게는 넣는 곳으로 가는 버튼, 다른 사람에게는 기다려 달라는 말", async () => {
    list.mockResolvedValue({
      ...목록, gurus: 목록.gurus.map((g) => ({ ...g, loaded: false })), failed: true, needs_contact: true,
    });
    const { unmount } = 그리기("/gurus");
    expect(await screen.findByText("SEC 공시를 받지 못했어요")).toBeInTheDocument();
    expect(screen.getByText(/서버 설정을 마치는 대로/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "이메일 넣으러 가기" })).toBeNull();
    unmount();

    useAuthStore.setState({ isAdmin: true });
    그리기("/gurus");
    expect(await screen.findByText("SEC 연락 이메일이 필요해요")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "이메일 넣으러 가기" }));
    expect(await screen.findByText("관리자 화면?tab=system")).toBeInTheDocument();
  });

  it("한 사람 화면도 — 다른 까닭이면 예전 말 그대로", async () => {
    useAuthStore.setState({ isAdmin: true });
    const 버핏 = { id: "buffett", name: "워런 버핏", en: "Warren Buffett", firm: "버크셔 해서웨이", style: "가치투자",
                  loaded: false, refreshing: false, failed: true };
    detail.mockResolvedValue({ ...버핏, needs_contact: true });
    const { unmount } = 그리기("/gurus/buffett");
    expect(await screen.findByText("SEC 연락 이메일이 필요해요")).toBeInTheDocument();
    unmount();
    detail.mockResolvedValue({ ...버핏, needs_contact: false });
    그리기("/gurus/buffett");
    expect(await screen.findByText("SEC 공시를 받지 못했어요")).toBeInTheDocument();
    expect(screen.getByText(/잠시 응답하지 않아요/)).toBeInTheDocument();
  });
});

describe("글 꼴", () => {
  it("달러를 우리말 단위로 · 분기 이름", () => {
    expect(달러로(304_196_581_325)).toBe("3,042억 달러");
    expect(달러로(68_138_076)).toBe("6,814만 달러");
    expect(달러로(1.2e12)).toBe("1.2조 달러");
    expect(달러로(null)).toBe("—");
    expect(분기이름("2026-09-30")).toBe("2026년 3분기");
    expect(분기이름("2027-03-31")).toBe("2027년 1분기");
    expect(분기이름(undefined)).toBe("");
  });
});

describe("투자 대가 목록", () => {
  it("대가마다 평가액·상위 종목·사고판 수, 누르면 그 사람 화면", async () => {
    list.mockResolvedValue(목록);
    detail.mockResolvedValue(상세);
    그리기("/gurus");
    const 버핏 = (await screen.findByText("워런 버핏")).closest("a")!;
    expect(버핏).toHaveAttribute("href", "/gurus/buffett");
    expect(within(버핏).getByText("3,042억 달러")).toBeInTheDocument();
    expect(within(버핏).getByText(/30종목 · 2026년 3분기/)).toBeInTheDocument();
    expect(within(버핏).getByText("애플")).toBeInTheDocument();
    expect(within(버핏).getByText("24.9%")).toBeInTheDocument();
    expect(within(버핏).getByText("신규 1")).toHaveClass("text-accent-red");   // 빨강↑ 설정 — 산 쪽은 빨강
    expect(within(버핏).getByText("축소 3")).toHaveClass("text-accent-blue");
    // 공시를 멈춘 곳
    const 버리 = screen.getByText("마이클 버리").closest("a")!;
    expect(within(버리).getByText("공시 멈춤")).toBeInTheDocument();
    expect(within(버리).getByText(/2025년 3분기 뒤로 공시가 없어요/)).toBeInTheDocument();
    // 아직 못 받은 사람은 자리만
    expect(within(screen.getByText("국민연금").closest("a")!).getByLabelText("불러오는 중")).toBeInTheDocument();
    await userEvent.click(버핏);
    expect(await screen.findByRole("heading", { level: 1, name: "워런 버핏" })).toBeInTheDocument();
  });

  it("여럿이 고른 종목 — 탭으로 바꾸고 누가 골랐는지, 겹친 게 없으면 그렇게 말한다", async () => {
    list.mockResolvedValue(목록);
    그리기("/gurus");
    expect(await screen.findByText(/2026년 3분기 공시를 낸 1명 기준/)).toBeInTheDocument();
    const 판 = screen.getByRole("tabpanel");
    expect(within(판).getByRole("link", { name: "아마존" })).toHaveAttribute("href", "/stocks/US/AMZN");
    expect(within(판).getByText("10명")).toBeInTheDocument();
    expect(within(판).getByText("워런 버핏 · 국민연금 · wood 외 1명")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /이번 분기 산/ }));
    expect(within(screen.getByRole("tabpanel")).getByText("넷플릭스")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /줄이거나 판/ }));
    expect(within(screen.getByRole("tabpanel")).getByText("두 명 넘게 겹친 종목이 아직 없어요")).toBeInTheDocument();
  });

  it("받는 중이면 그렇게 말하고, 하나도 못 받았으면 까닭과 다시 단추", async () => {
    list.mockResolvedValueOnce({ ...목록, refreshing: true });
    const { unmount } = 그리기("/gurus");
    expect(await screen.findByText("SEC 에서 새 공시를 받는 중이에요")).toBeInTheDocument();
    unmount();
    list.mockResolvedValue({ ...목록, gurus: 목록.gurus.map((g) => ({ ...g, loaded: false })), failed: true });
    그리기("/gurus");
    expect(await screen.findByText("SEC 공시를 받지 못했어요")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "다시 불러오기" })).toBeInTheDocument();
  });
});

describe("투자 대가 한 사람", () => {
  it("바뀐 것을 산 쪽·판 쪽 색으로, 종목 화면으로 가는 길과 SEC 원문", async () => {
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    expect(await screen.findByRole("heading", { level: 1, name: "워런 버핏" })).toBeInTheDocument();
    expect(screen.getByText("3,042억 달러")).toBeInTheDocument();
    expect(screen.getByText("앞 분기 +8.6%")).toBeInTheDocument();
    const 줄 = (이름: string) => screen.getByText(이름).closest("li")!;
    expect(within(줄("애플")).getByText("유지")).toBeInTheDocument();
    expect(within(줄("옥시덴털")).getByText("신규")).toHaveClass("text-accent-red");
    expect(within(줄("넷플릭스")).getByText("+17.8%")).toHaveClass("text-accent-red");
    expect(within(줄("마이크로소프트")).getByText("−34.5%")).toHaveClass("text-accent-blue");
    expect(screen.getByRole("link", { name: "애플" })).toHaveAttribute("href", "/stocks/US/AAPL");
    // 우리 종목 DB 에 없는 것은 누를 수 없다
    expect(screen.queryByRole("link", { name: "마이크로소프트" })).toBeNull();
    expect(screen.getByText("옵션 2건은 비중에서 뺐어요.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /SEC 원문 보기/ })).toHaveAttribute("href", 상세.source_url);
  });

  it("걸러 보기 — 새로 산 것만 · 다 판 것은 앞 분기 비중과 '다 팜'", async () => {
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    await userEvent.click(screen.getByRole("tab", { name: /새로 산/ }));
    const 판 = screen.getByRole("tabpanel");
    expect(within(판).getAllByRole("listitem")).toHaveLength(1);
    expect(within(판).getByText("옥시덴털")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /다 판/ }));
    const 판2 = screen.getByRole("tabpanel");
    expect(within(판2).getByText("허츠")).toBeInTheDocument();
    expect(within(판2).getByText("다 팜")).toHaveClass("text-accent-blue");
    expect(within(판2).getByText("1.20%")).toBeInTheDocument();
  });

  it("종목이 많으면 50개씩 — 더 보기로 늘린다", async () => {
    const 많이 = Array.from({ length: 120 }, (_, i) => 종목(i + 1));
    detail.mockResolvedValue({ ...상세, holdings: 많이, count: 120 });
    그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    expect(within(screen.getByRole("tabpanel")).getAllByRole("listitem")).toHaveLength(50);
    await userEvent.click(screen.getByRole("button", { name: /70개 더 보기/ }));
    expect(within(screen.getByRole("tabpanel")).getAllByRole("listitem")).toHaveLength(120);
    expect(screen.queryByRole("button", { name: /더 보기/ })).toBeNull();
  });

  it("공시를 멈춘 곳은 경고 · 아직 못 받았으면 받는 중 · 모르는 사람은 404 로 말한다", async () => {
    detail.mockResolvedValueOnce({ ...상세, stale: true, period: "2025-09-30" });
    const a = 그리기("/gurus/buffett");
    expect(await screen.findByText(/2025년 3분기 공시가 마지막이에요/)).toBeInTheDocument();
    a.unmount();
    detail.mockResolvedValueOnce({ id: "nps", name: "국민연금", en: "NPS", firm: "국민연금공단", style: "연기금",
                                   loaded: false, refreshing: true });
    const b = 그리기("/gurus/nps");
    expect(await screen.findByText(/SEC 에서 공시를 받는 중이에요/)).toBeInTheDocument();
    b.unmount();
    detail.mockRejectedValueOnce(Object.assign(new Error("404"), { response: { status: 404 } }));
    그리기("/gurus/nobody");
    expect(await screen.findByText("모르는 투자자예요")).toBeInTheDocument();
  });
});

describe("메뉴와 주소", () => {
  it("PC 옆 메뉴 · 더보기 · 주소에 있다", () => {
    expect(더보기_메뉴.some((m) => m.to === "/gurus" && m.label === "투자 대가")).toBe(true);
    expect(더보기_경로).toContain("/gurus");
    expect(Layout원문).toMatch(/to: "\/gurus",\s+icon: Crown,\s+label: "투자 대가"/);
    expect(main원문).toMatch(/<Route path="gurus" element=\{<Gurus \/>\} \/>/);
    expect(main원문).toMatch(/<Route path="gurus\/:id" element=\{<GuruDetail \/>\} \/>/);
  });
});
