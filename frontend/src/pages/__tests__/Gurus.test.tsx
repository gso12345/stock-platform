/**
 * 투자 대가 메뉴 — "투자 대가들의 포트폴리오를 볼 수 있는 메뉴를 만들어줘"
 *
 * 여기서 못 박는 것 —
 *   1) 대가마다 평가액(앱의 달러 꼴 $304.20B)·종목 수·상위 종목·이번 분기에 사고판 수가 보이고, 누르면 그 사람 화면으로 간다
 *   2) 공시를 멈춘 곳은 '공시 멈춤' 으로 가린다 · 아직 못 받은 사람은 자리만 잡는다 · 다 못 받으면 까닭을 말한다
 *   3) 많이 고른 종목은 카드 아래가 아니라 탭에 — 여섯 목록(많이 담은 · 순매수 · 순매도 · 새로 크게 산 · 신규·추가 ·
 *      축소·매도), 열 개부터 스무 개까지, 순매수 인원과 누가 사고팔았는지. 종목을 보고 뒤로 와도 보던 목록 그대로
 *   4) 한 사람 화면 — 앞 분기보다 바뀐 것(신규·추가·축소·유지·매도)과 걸러 보기(탭 수는 서버가 센 것), 찾기·정렬,
 *      액면분할·상장 폐지 표시, 많은 종목은 나눠 그리기. 보던 것은 주소에 남는다
 *   5) 메뉴(PC·더보기)와 주소에 있다 · 브라우저 탭 제목
 *   6) 종목 상세의 '투자 대가 보유' 카드
 *   7) 더한 것 — 새 공시 알림(팔로우) · 원화 어림 · 공시 뒤 수익률 · 분기별 흐름 · 업종 비중 · 내 자산과 겹치는 종목 ·
 *      증권 번호가 바뀐 종목 · 카드 정렬 · 다음 공시 날짜
 *   8) 3천 종목 넘게 굴리는 곳(시타델 …)은 서버가 큰 종목만 보낸다 — 전부인 것처럼 보이지 않게 말해 준다
 * '내 종목' 과 '비교' 탭은 components/gurus/__tests__ 에 있다.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import Layout원문 from "../../components/layout/Layout.tsx?raw";
import main원문 from "../../main.tsx?raw";
import { 더보기_메뉴, 더보기_경로 } from "@/constants/moreNav";
import { useSettingsStore } from "@/store/settingsStore";
import type { 대가목록, 대가상세, 대가종목, 모두의종목 } from "@/api/gurus";

const list = vi.fn();
const detail = vi.fn();
const holders = vi.fn();
const follows = vi.fn();
const follow = vi.fn();
const unfollow = vi.fn();
vi.mock("@/api/gurus", () => ({
  gurusApi: {
    list: (...a: any[]) => list(...a), detail: (...a: any[]) => detail(...a), holders: (...a: any[]) => holders(...a),
    follows: (...a: any[]) => follows(...a), follow: (...a: any[]) => follow(...a),
    unfollow: (...a: any[]) => unfollow(...a),
  },
  물을종목최대: 200,
}));
vi.mock("@/hooks/useExchangeRate", () => ({ useExchangeRate: () => 1400 }));
/** 내 자산(보유 목록) — 로그인했을 때만 */
let 내보유: { symbol: string; market: string }[] = [];
vi.mock("@/hooks/usePortfolioItems", () => ({
  use보유목록: (켜짐: boolean) => ({ data: 켜짐 ? 내보유 : undefined }),
}));

import Gurus from "../Gurus";
import GuruDetail from "../GuruDetail";
import 이종목대가 from "@/components/gurus/StockGuruHolders";
import { 분기이름, 분할글, 비중글 } from "@/components/gurus/GuruCommon";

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
    held: [{ symbol: "AMZN", market: "US", display: "아마존", count: 4, weight_sum: 71.9, holders: 4, net: -2,
             who: ["buffett", "nps", "wood", "dalio"],
             moves: { new: [], add: ["buffett"], same: ["nps"], reduce: ["wood", "dalio"], sold: ["soros"] } }],
    bought: [{ symbol: "NFLX", market: "US", display: "넷플릭스", count: 2, weight_sum: 9, holders: 5, net: 2,
               who: ["buffett", "nps"],
               moves: { new: ["buffett"], add: ["nps"], same: ["wood", "dalio", "soros"], reduce: [], sold: [] } }],
    sold: [],
    added: [{ symbol: "NVDA", market: "US", display: "엔비디아", count: 5, weight_sum: 20, holders: 9, net: 1,
              who: ["buffett", "nps", "wood", "dalio", "soros"],
              moves: { new: ["buffett"], add: ["nps", "wood", "dalio", "soros"], same: [], reduce: ["loeb", "ackman"], sold: ["tepper", "klarman"] } }],
    cut: [{ symbol: null, market: null, display: "켄뷰", count: 3, weight_sum: 0, holders: 0, net: -3, gone: true,
            who: ["buffett", "nps", "wood"],
            moves: { new: [], add: [], same: [], reduce: [], sold: ["buffett", "nps", "wood"] } }],
    fresh: [{ symbol: "META", market: "US", display: "메타", count: 2, weight_sum: 12, weight: 10.51, holders: 6, net: 1,
              who: ["loeb", "buffett"],
              moves: { new: ["loeb", "buffett"], add: [], same: ["nps"], reduce: ["wood"], sold: [] } }],
  },
  next: { period: "2026-12-31", due: "2027-02-16", filed: 0 },
};

/** 많이 담은 종목 n 개 — '더 보기' 시험용 */
function 여러종목(n: number): 모두의종목[] {
  return Array.from({ length: n }, (_, i) => ({ ...목록.consensus.held[0], symbol: `S${i}`, display: `많은${i}` }));
}

function 종목(n: number, 덧: Partial<대가종목> = {}): 대가종목 {
  return { value: 1e9 - n, weight: 50 - n * 0.1,
           change: "same", change_pct: 0, symbol: `T${n}`, market: "US", display: `회사${n}`, ...덧 };
}

const 상세: 대가상세 = {
  id: "buffett", name: "워런 버핏", en: "Warren Buffett", firm: "버크셔 해서웨이", style: "가치투자",
  loaded: true, refreshing: false, period: "2026-09-30", filed: "2026-11-14", prev_period: "2026-06-30",
  prev_total: 280e9, total: 304_196_581_325, count: 4, stale: false, basis_period: "2026-09-30",
  holdings: [
    종목(1, { display: "애플", symbol: "AAPL", weight: 24.95 }),
    종목(2, { display: "옥시덴털", symbol: "OXY", change: "new", change_pct: null }),
    종목(3, { display: "넷플릭스", symbol: "NFLX", change: "add", change_pct: 17.82 }),
    종목(4, { display: "켄뷰", symbol: "KVUE", change: "reduce", change_pct: -34.51, market: undefined, gone: true }),
  ],
  rest: { count: 0, value: 0, weight: 0 },
  sold: [종목(9, { display: "허츠", symbol: "HTZ", prev_weight: 1.2, change: undefined })],
  sold_count: 1,
  counts: { all: 4, new: 1, add: 1, reduce: 1, same: 1, sold: 1 },
  options: { count: 2, value: 10 }, bonds: { count: 0, value: 0 },
  source_url: "https://www.sec.gov/Archives/edgar/data/1067983/000095012326000001/",
};

/** 한 사람 화면의 보유 종목 목록 — 큰 탭(보유 종목·비중·분기별 흐름)의 판 안에 거르기 탭의 판이 또 있다 */
function 목록판(): HTMLElement {
  const 판 = document.getElementById("대가-거름-panel");
  if (!판) throw new Error("보유 종목 목록 판이 없다");
  return 판;
}

/** 종목 화면 자리 — 뒤로 가기가 있다 */
function 종목자리() {
  const 가기 = useNavigate();
  return <button type="button" onClick={() => 가기(-1)}>종목에서 뒤로</button>;
}

function 지금주소() {
  const { pathname, search } = useLocation();
  return <p data-testid="주소">{pathname + search}</p>;
}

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
          <Route path="/stocks/:market/:symbol" element={<종목자리 />} />
          <Route path="/admin" element={<관리자자리 />} />
          <Route path="/login" element={<p>로그인 화면</p>} />
        </Routes>
        <지금주소 />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useSettingsStore.getState().setColorScheme("red-blue");
  useAuthStore.setState({ isAdmin: false, isLoggedIn: false });
  list.mockReset();
  detail.mockReset();
  holders.mockReset();
  follows.mockReset();
  follow.mockReset();
  unfollow.mockReset();
  내보유 = [];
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
  it("비중 — 큰 것은 한 자리, 작은 것은 두 자리, 아주 작아도 가진 것은 0 으로 적지 않는다", () => {
    expect([24.95, 10, 9.994, 0.5, 0.005, 0.0049, 0].map(비중글))
      .toEqual(["24.9%", "10.0%", "9.99%", "0.50%", "0.01%", "<0.01%", "<0.01%"]);
    expect(비중글(null)).toBe("—");
  });

  it("분기 이름 · 액면분할 비율", () => {
    expect(분기이름("2026-09-30")).toBe("2026년 3분기");
    expect(분기이름("2027-03-31")).toBe("2027년 1분기");
    expect(분기이름(undefined)).toBe("");
    expect(분할글(2)).toBe("2:1 분할");
    expect(분할글(10)).toBe("10:1 분할");
    expect(분할글(0.1)).toBe("1:10 병합");
    expect(분할글(1)).toBe("");
    expect(분할글(null)).toBe("");
    expect(분할글(0)).toBe("");
  });
});

describe("투자 대가 목록", () => {
  it("대가마다 평가액·상위 종목·사고판 수, 누르면 그 사람 화면", async () => {
    list.mockResolvedValue(목록);
    detail.mockResolvedValue(상세);
    그리기("/gurus");
    const 버핏 = (await screen.findByText("워런 버핏")).closest("a")!;
    expect(버핏).toHaveAttribute("href", "/gurus/buffett");
    // 돈은 앱의 다른 화면과 같은 꼴 — 예전엔 이 메뉴만 '3,042억 달러' 였다
    expect(within(버핏).getByText("$304.20B")).toBeInTheDocument();
    expect(within(버핏).getByText(/30종목 · 2026년 3분기/)).toBeInTheDocument();
    expect(within(버핏).getByText("애플")).toBeInTheDocument();
    expect(within(버핏).getByText("24.9%")).toBeInTheDocument();
    // 상위 종목 + 나머지를 작은 원으로 — 다섯이 전체의 얼마인지(몰아 담았나). 내 자산 원과 같은 색 점
    expect(within(버핏).getByText("그 밖 28종목")).toBeInTheDocument();            // 30종목 − 둘
    expect(within(버핏).getByText("70.2%")).toBeInTheDocument();                  // 100 − 24.95 − 4.82
    expect(within(버핏).getAllByTestId("비중점")).toHaveLength(3);
    // 카드 전체가 링크라 목록 글이 이미 읽힌다 — 원은 화면 읽기에서 뺀다
    const 원 = 버핏.querySelector("svg path[fill]")?.closest("svg");
    expect(원?.querySelectorAll("path")).toHaveLength(3);                          // 애플 · 옥시덴털 · 그 밖
    expect(원).toHaveAttribute("aria-hidden", "true");
    expect(within(버핏).getByText("신규 1")).toHaveClass("text-accent-red");   // 빨강↑ 설정 — 산 쪽은 빨강
    expect(within(버핏).getByText("축소 3")).toHaveClass("text-accent-blue");
    // 공시를 멈춘 곳
    const 버리 = screen.getByText("마이클 버리").closest("a")!;
    expect(within(버리).getByText("공시 멈춤")).toBeInTheDocument();
    expect(within(버리).getByText(/2025년 3분기 뒤로 공시가 없어요/)).toBeInTheDocument();
    // 아직 못 받은 사람은 자리만
    expect(within(screen.getByText("국민연금").closest("a")!).getByRole("status", { name: "불러오는 중" }))
      .toBeInTheDocument();
    // 배지는 줄지도 꺾이지도 않는다(PC 세 칸에서 '거시경제·분산' 이 두 줄로 꺾였다)
    expect(within(버핏).getByText("가치투자").parentElement).toHaveClass("shrink-0", "whitespace-nowrap");
    expect(document.title).toBe("투자 대가 — StockPlatform");
    await userEvent.click(버핏);
    expect(await screen.findByRole("heading", { level: 1, name: "워런 버핏" })).toBeInTheDocument();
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

describe("많이 고른 종목", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("대가 카드 아래가 아니라 탭에 — 누르면 내리지 않고 바로 보이고, 주소로도 열린다", async () => {
    // 사용자: "모바일기준 많이 고른 종목을 볼려면 계속 내려야해서 불편해" — 카드 27장 아래라 여덟 화면을 내려야 했다
    list.mockResolvedValue(목록);
    const { unmount } = 그리기("/gurus");
    await screen.findByText("워런 버핏");
    expect(screen.getByRole("tab", { name: "대가별" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByText("아마존")).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: "많이 고른 종목" }));
    expect(screen.getByRole("link", { name: "아마존" })).toHaveAttribute("href", "/stocks/US/AMZN");
    expect(screen.queryByText("$304.20B")).toBeNull();                               // 카드는 다른 탭에
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus?tab=picks");
    unmount();
    그리기("/gurus?tab=picks&list=bought");
    expect(await screen.findByRole("link", { name: "넷플릭스" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "순매수" })).toHaveAttribute("aria-selected", "true");
  });

  it("순매수 인원 — 신규·추가한 사람에서 축소·매도한 사람을 뺀 수, 목록마다 그 수가 크게", async () => {
    // 사용자: "순매수기준으로 몇명샀는지 궁금해 / 그종목에서 신규추가-축소매도해서 몇명인지"
    list.mockResolvedValue(목록);
    그리기("/gurus?tab=picks");
    const 아마존 = (await screen.findByRole("link", { name: "아마존" })).closest("li")!;
    expect(screen.getByText(/2026년 3분기 공시를 낸 1명 기준 · 순매수 = 신규·추가 − 축소·매도/)).toBeInTheDocument();
    expect(within(아마존).getByText("4명")).toBeInTheDocument();
    expect(within(아마존).getByText("순매도 2명")).toHaveClass("text-accent-blue");   // 하나 − 셋
    expect(within(아마존).getByText("추가 1")).toHaveClass("text-accent-red");
    expect(within(아마존).getByText("축소 2")).toHaveClass("text-accent-blue");
    expect(within(아마존).getByText("신규 0")).not.toHaveClass("text-accent-red");
    await userEvent.click(screen.getByRole("tab", { name: "순매수" }));
    const 넷플 = screen.getByRole("link", { name: "넷플릭스" }).closest("li")!;
    expect(within(넷플).getByText("+2명")).toHaveClass("text-accent-red");
    expect(within(넷플).getByText("보유 5명")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "순매도" }));
    expect(screen.getByText("두 명 이상 겹친 종목이 아직 없어요")).toBeInTheDocument();
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus?tab=picks&list=sold");
  });

  it("이름 줄을 누르면 누가 신규·추가·축소·매도·유지인지 — 그 사람 화면으로 잇는다", async () => {
    // 예전엔 마우스를 올려야만 보여 휴대폰에서는 볼 길이 없었다
    list.mockResolvedValue(목록);
    그리기("/gurus?tab=picks");
    const 아마존 = (await screen.findByRole("link", { name: "아마존" })).closest("li")!;
    await userEvent.click(within(아마존).getByRole("button", { name: "워런 버핏 · 국민연금 · wood 외 1명" }));
    const 표 = 아마존.querySelector("dl")!;
    expect([...표.children].map((x) => x.textContent)).toEqual(["추가워런 버핏", "축소wood · dalio", "매도soros", "유지국민연금"]);
    expect(within(표).getByRole("link", { name: "워런 버핏" })).toHaveAttribute("href", "/gurus/buffett");
    const 접기 = within(아마존).getByRole("button", { name: "접기" });
    expect(접기).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(접기);
    expect(아마존.querySelector("dl")).toBeNull();
  });

  it("열 개를 먼저, 더 보기로 스무 개까지 — 종목을 보고 뒤로 와도 펼친 그대로", async () => {
    // 사용자: "더보기하면 20위까지 나오도록 해줘"
    list.mockResolvedValue({ ...목록, consensus: { ...목록.consensus, bought: 여러종목(20), held: 여러종목(8) } });
    그리기("/gurus?tab=picks");
    await screen.findByText("많은7");
    expect(screen.queryByRole("button", { name: /더 보기/ })).toBeNull();               // 열 개가 안 되면 단추가 없다
    await userEvent.click(screen.getByRole("tab", { name: "순매수" }));
    expect(screen.getByText("많은9")).toBeInTheDocument();
    expect(screen.queryByText("많은10")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "10개 더 보기" }));
    expect(document.querySelectorAll("ol > li")).toHaveLength(20);
    expect(screen.getByText("20")).toBeInTheDocument();                              // 20위
    await userEvent.click(screen.getByRole("link", { name: "많은19" }));
    await userEvent.click(screen.getByRole("button", { name: "종목에서 뒤로" }));
    expect(screen.getByRole("tab", { name: "순매수" })).toHaveAttribute("aria-selected", "true");
    expect(document.querySelectorAll("ol > li")).toHaveLength(20);
    await userEvent.click(screen.getByRole("button", { name: "접기" }));
    expect(document.querySelectorAll("ol > li")).toHaveLength(10);
  });

  it("신규·추가한 사람만, 축소·매도한 사람만 센 목록도 — 순매수·순매도는 그대로 두고", async () => {
    // 사용자: "신규추가 축소매도도 다시 추가해줘(순매수 순매도는 계속 놔둔채)"
    list.mockResolvedValue(목록);
    그리기("/gurus?tab=picks");
    await screen.findByRole("link", { name: "아마존" });
    const 칩들 = within(screen.getByRole("tablist", { name: "많이 고른 종목 보기" }));
    expect(칩들.getAllByRole("tab").map((t) => t.textContent))
      .toEqual(["많이 담은", "순매수", "순매도", "새로 크게 산", "신규·추가", "축소·매도"]);
    // 여섯 칩을 세 칸 두 줄에 — 옆으로 밀어야 나오면 끝의 목록이 있는지 모른다
    expect(screen.getByRole("tablist", { name: "많이 고른 종목 보기" })).toHaveClass("grid", "grid-cols-3");

    await userEvent.click(칩들.getByRole("tab", { name: "신규·추가" }));
    const 엔비디아 = screen.getByRole("link", { name: "엔비디아" }).closest("li")!;
    expect(within(엔비디아).getByText("5명")).toHaveClass("text-accent-red");         // 산 사람만(신규 1 + 추가 4)
    expect(within(엔비디아).getByText("순매수 1명")).toBeInTheDocument();              // 판 사람 넷을 빼면
    await userEvent.click(칩들.getByRole("tab", { name: "축소·매도" }));
    const 켄뷰 = screen.getByText("켄뷰").closest("li")!;
    expect(within(켄뷰).getByText("3명")).toHaveClass("text-accent-blue");
    expect(within(켄뷰).getByText("상장 폐지")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "켄뷰" })).toBeNull();
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus?tab=picks&list=cut");
  });

  it("새로 크게 산 — 비중 큰 사람부터, 오른쪽에는 가장 큰 비중", async () => {
    list.mockResolvedValue(목록);
    그리기("/gurus?tab=picks&list=fresh");
    const 메타 = (await screen.findByRole("link", { name: "메타" })).closest("li")!;
    expect(within(메타).getByText("10.5%")).toHaveClass("text-accent-red");
    expect(within(메타).getByText("가장 큰 비중 · 2명")).toBeInTheDocument();
    expect(within(메타).getByRole("button", { name: "loeb · 워런 버핏" })).toBeInTheDocument();
    expect(screen.getByText(/새로 크게 산 = 비중 1% 넘게 새로 담은 것/)).toBeInTheDocument();
    expect(screen.queryByText(/순매수 = /)).toBeNull();
  });

  it("줄의 어디를 눌러도 종목으로 — 이름 줄(누가)은 따로 눌린다", async () => {
    list.mockResolvedValue(목록);
    그리기("/gurus?tab=picks");
    const 아마존 = await screen.findByRole("link", { name: "아마존" });
    // 이름 링크를 줄 전체에 투명하게 펼친다. 펼침 단추는 그 위에
    expect(아마존).toHaveClass("after:absolute", "after:inset-0");
    expect(아마존.closest("li")).toHaveClass("relative");
    expect(within(아마존.closest("li")!).getByRole("button", { name: /외 1명/ })).toHaveClass("relative", "z-10", "w-full");
  });

  it("먼저 다음 분기 공시를 낸 사람이 섞여 있으면 몇 명인지 밝힌다", async () => {
    list.mockResolvedValue({
      ...목록,
      gurus: [...목록.gurus, { ...목록.gurus[0], id: "x", name: "먼저 낸 사람", period: "2026-12-31" }],
    });
    그리기("/gurus?tab=picks");
    expect(await screen.findByText(/2026년 3분기 공시를 낸 2명 기준\(그중 1명은 2026년 4분기 공시\)/)).toBeInTheDocument();
  });

  it("PC 는 여섯 목록을 나란히 — 칩으로 바꾸지 않는다", async () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("min-width"), addEventListener() {}, removeEventListener() {} }));
    list.mockResolvedValue(목록);
    그리기("/gurus?tab=picks");
    const 담은 = await screen.findByRole("region", { name: "많이 담은" });
    expect(within(담은).getByText("아마존")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "순매수" })).getByText("넷플릭스")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "순매도" })).getByText("두 명 이상 겹친 종목이 아직 없어요")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "새로 크게 산" })).getByText("메타")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "신규·추가" })).getByText("엔비디아")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "축소·매도" })).getByText("켄뷰")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "순매수" })).toBeNull();
  });

  it("서버가 아직 순매수 인원과 새 목록을 안 보내도(배포가 엇갈린 몇 분) 예전처럼 인원과 이름은 보인다", async () => {
    const { net: _n, moves: _m, holders: _h, ...옛 } = 목록.consensus.held[0];
    list.mockResolvedValue({ ...목록, consensus: { held: [옛], bought: [옛], sold: [] } });
    그리기("/gurus?tab=picks&list=bought");
    const 줄 = (await screen.findByRole("link", { name: "아마존" })).closest("li")!;
    expect(screen.queryByRole("tab", { name: "신규·추가" })).toBeNull();
    expect(within(줄).getByText("4명")).toBeInTheDocument();
    expect(within(줄).queryByText(/순매/)).toBeNull();
    await userEvent.click(within(줄).getByRole("button", { name: /외 1명/ }));
    expect(within(줄).getByRole("button", { name: "워런 버핏 · 국민연금 · wood · dalio 접기" })).toBeInTheDocument();
  });

  it("아직 아무 공시도 못 받았으면 빈 목록 대신 그렇게 말한다", async () => {
    list.mockResolvedValue({ ...목록, refreshing: true, gurus: 목록.gurus.map((g) => ({ ...g, loaded: false })),
                             consensus: { held: [], bought: [], sold: [] } });
    그리기("/gurus?tab=picks");
    expect(await screen.findByText("아직 받은 공시가 없어요")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("SEC 에서 새 공시를 받는 중이에요");
  });
});

describe("투자 대가 한 사람", () => {
  it("바뀐 것을 산 쪽·판 쪽 색으로, 종목 화면으로 가는 길과 SEC 원문", async () => {
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    expect(await screen.findByRole("heading", { level: 1, name: "워런 버핏" })).toBeInTheDocument();
    expect(screen.getByText("$304.20B")).toBeInTheDocument();
    expect(screen.getByText("앞 분기 +8.6%")).toBeInTheDocument();
    expect(document.title).toBe("워런 버핏 포트폴리오 — StockPlatform");
    const 줄 = (이름: string) => screen.getByText(이름).closest("li")!;
    expect(within(줄("애플")).getByText("유지")).toBeInTheDocument();
    expect(within(줄("옥시덴털")).getByText("신규")).toHaveClass("text-accent-red");
    expect(within(줄("넷플릭스")).getByText("+17.8%")).toHaveClass("text-accent-red");
    expect(within(줄("켄뷰")).getByText("−34.5%")).toHaveClass("text-accent-blue");
    expect(screen.getByRole("link", { name: "애플" })).toHaveAttribute("href", "/stocks/US/AAPL");
    // 우리 종목 DB 에 없는 것은 누를 수 없지만 티커는 글로 보인다 — 인수돼 없어진 것이면 그렇게 적는다
    expect(screen.queryByRole("link", { name: "켄뷰" })).toBeNull();
    expect(within(줄("켄뷰")).getByText("KVUE")).toBeInTheDocument();
    expect(within(줄("켄뷰")).getByText("상장 폐지")).toBeInTheDocument();
    expect(within(줄("애플")).queryByText("상장 폐지")).toBeNull();
    expect(screen.getByText("옵션 2건은 비중에서 뺐어요.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /SEC 원문 보기/ })).toHaveAttribute("href", 상세.source_url);
  });

  it("대가 포트폴리오를 관심종목·내 포트폴리오에 담는 단추 — 로그인 안 했으면 로그인 화면으로", async () => {
    /* 사용자: "투자 대가의 포트폴리오를 관심종목이나 내 포트폴리오에 추가하는 기능 만들어줘" */
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    const 묶음 = await screen.findByRole("group", { name: "워런 버핏 포트폴리오 담기" });
    expect(within(묶음).getByRole("button", { name: /내 포트폴리오에 담기/ })).toBeInTheDocument();
    await userEvent.click(within(묶음).getByRole("button", { name: /관심종목에 담기/ }));
    expect(screen.getByText("로그인 화면")).toBeInTheDocument();
  });

  it("걸러 보기 — 신규만 · 매도는 앞 분기 비중과 '매도'", async () => {
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    await userEvent.click(screen.getByRole("tab", { name: /신규/ }));
    const 판 = 목록판();
    expect(within(판).getAllByRole("listitem")).toHaveLength(1);
    expect(within(판).getByText("옥시덴털")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /매도/ }));
    const 판2 = 목록판();
    expect(within(판2).getByText("허츠")).toBeInTheDocument();
    expect(within(판2).getByText("매도")).toHaveClass("text-accent-blue");
    expect(within(판2).getByText("1.20%")).toBeInTheDocument();
  });

  it("탭 수는 서버가 보유 전부로 센 것 — 목록 카드와 같은 수", async () => {
    // 예전엔 서버가 300종목만 보내고 화면이 그걸로 세서, 카드는 '신규 14' 인데 탭은 4 였다
    detail.mockResolvedValue({ ...상세, counts: { all: 900, new: 14, add: 282, reduce: 127, same: 477, sold: 30 } });
    const a = 그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    const 탭 = (이름: string) => screen.getByRole("tab", { name: new RegExp(`^${이름}`) });
    expect(탭("전체")).toHaveTextContent("900");
    expect(탭("신규")).toHaveTextContent("14");
    expect(탭("추가")).toHaveTextContent("282");
    expect(탭("축소")).toHaveTextContent("127");
    expect(탭("매도")).toHaveTextContent("30");
    a.unmount();
    // 예전 서버(counts 없음)면 받은 줄로 센다
    detail.mockResolvedValue({ ...상세, counts: undefined });
    그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    expect(탭("신규")).toHaveTextContent("1");
    expect(탭("전체")).toHaveTextContent("4");
  });

  it("이름·티커로 찾고, 많이 늘린 순·이름 순으로 바꿔 본다", async () => {
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    const 이름들 = () => within(목록판()).getAllByRole("listitem")
      .map((li) => li.querySelector("a, span.font-semibold")?.textContent);
    expect(이름들()).toEqual(["애플", "옥시덴털", "넷플릭스", "켄뷰"]);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "보유 종목 정렬" }), "change");
    expect(이름들()).toEqual(["옥시덴털", "넷플릭스", "애플", "켄뷰"]);      // 신규 → +17.8% → 유지 → −34.5%
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "보유 종목 정렬" }), "name");
    expect(이름들()).toEqual(["넷플릭스", "애플", "옥시덴털", "켄뷰"]);
    await userEvent.type(screen.getByRole("searchbox", { name: "보유 종목에서 찾기" }), "nflx");
    expect(await screen.findByText("넷플릭스")).toBeInTheDocument();
    expect(이름들()).toEqual(["넷플릭스"]);
    await userEvent.clear(screen.getByRole("searchbox", { name: "보유 종목에서 찾기" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "보유 종목에서 찾기" }), "없는회사");
    expect(await screen.findByText("‘없는회사’에 맞는 종목이 없어요")).toBeInTheDocument();
  });

  it("액면분할한 종목은 비율을 보이고 맞춰 견준 변화를 — 13F 종류(COM)는 보이지 않는다", async () => {
    detail.mockResolvedValue({ ...상세, holdings: [종목(1, { display: "엔비디아", symbol: "NVDA", split: 10,
                                                          change: "add", change_pct: 2 })] });
    그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    const 줄 = screen.getByText("엔비디아").closest("li")!;
    expect(within(줄).getByText("10:1 분할")).toHaveAttribute("title", expect.stringContaining("액면분할"));
    expect(within(줄).getByText("+2.0%")).toBeInTheDocument();
    expect(within(줄).queryByText("COM")).toBeNull();
    expect(screen.getByText(/액면분할·병합한 종목은 앞 분기 주식 수를 비율에 맞춰 견줘요/)).toBeInTheDocument();
  });

  it("종목이 많으면 50개씩 — 더 보기로 늘린다", async () => {
    const 많이 = Array.from({ length: 120 }, (_, i) => 종목(i + 1));
    detail.mockResolvedValue({ ...상세, holdings: 많이, count: 120, counts: undefined });
    그리기("/gurus/buffett");
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    expect(within(목록판()).getAllByRole("listitem")).toHaveLength(50);
    await userEvent.click(screen.getByRole("button", { name: /70개 더 보기/ }));
    expect(within(목록판()).getAllByRole("listitem")).toHaveLength(120);
    expect(screen.queryByRole("button", { name: /더 보기/ })).toBeNull();
    // 예전엔 늘린 것을 되돌릴 길이 없었다 — 접으면 목록의 첫 줄부터 보이게 한다
    const 굴림 = vi.fn();
    목록판().scrollIntoView = 굴림;
    목록판().getBoundingClientRect = () => ({ top: -900 }) as DOMRect;
    await userEvent.click(screen.getByRole("button", { name: "접기" }));
    expect(within(목록판()).getAllByRole("listitem")).toHaveLength(50);
    expect(굴림).toHaveBeenCalledWith({ block: "start" });
    expect(screen.queryByRole("button", { name: "접기" })).toBeNull();
  });

  it("열 배 넘게 늘린 것은 배로 — 정확한 %는 줄의 풍선말에", async () => {
    detail.mockResolvedValue({ ...상세, holdings: [
      종목(1, { display: "사만배", change: "add", change_pct: 12_192 }), 종목(2, { display: "아홉배", change: "add", change_pct: 800 }),
    ] });
    그리기("/gurus/buffett");
    const 큰줄 = (await screen.findByText("사만배")).closest("li")!;
    expect(within(큰줄).getByText("123배")).toHaveClass("text-accent-red");          // 앞 분기의 1 + 121.92배
    expect(within(큰줄).getByRole("link", { name: "사만배" })).toHaveAttribute("title", "앞 분기보다 주식 수 +12,192%");
    const 작은줄 = screen.getByText("아홉배").closest("li")!;
    expect(within(작은줄).getByText("+800%")).toBeInTheDocument();
    expect(within(작은줄).getByRole("link", { name: "아홉배" })).not.toHaveAttribute("title");
  });

  it("보던 것(탭·거르기·정렬·찾는 말·펼친 줄)은 종목을 보고 뒤로 와도 그대로 — 기록은 쌓이지 않는다", async () => {
    const 많이 = Array.from({ length: 120 }, (_, i) => 종목(i + 1, { change: "add", change_pct: i }));
    detail.mockResolvedValue({ ...상세, holdings: 많이, count: 120, counts: undefined });
    list.mockResolvedValue(목록);
    그리기("/gurus");
    await userEvent.click((await screen.findByText("워런 버핏")).closest("a")!);
    await screen.findByRole("heading", { level: 1, name: "워런 버핏" });
    await userEvent.click(screen.getByRole("tab", { name: /^추가/ }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "보유 종목 정렬" }), "change");
    await userEvent.click(screen.getByRole("button", { name: /70개 더 보기/ }));
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus/buffett?show=add&sort=change");
    await userEvent.click(screen.getByRole("link", { name: "회사120" }));
    await userEvent.click(screen.getByRole("button", { name: "종목에서 뒤로" }));
    expect(screen.getByRole("tab", { name: /^추가/ })).toHaveAttribute("aria-selected", "true");
    expect(within(목록판()).getAllByRole("listitem")).toHaveLength(120);

    // 찾는 말은 줄을 누르기 전에(초점이 옮겨 갈 때) 적힌다 — 다시 와도 찾던 그대로, 다른 고른 것도 그대로
    await userEvent.type(screen.getByRole("searchbox", { name: "보유 종목에서 찾기" }), "회사 12");
    await userEvent.click(await screen.findByRole("link", { name: "회사12" }));
    await userEvent.click(screen.getByRole("button", { name: "종목에서 뒤로" }));
    expect(screen.getByRole("searchbox", { name: "보유 종목에서 찾기" })).toHaveValue("회사 12");
    expect(within(목록판()).getAllByRole("listitem")).toHaveLength(2);               // 회사12 · 회사120
    expect(new URLSearchParams(screen.getByTestId("주소").textContent!.split("?")[1]).get("show")).toBe("add");
    // 기록이 쌓이지 않았으니 뒤로 한 번이면 목록이다
    await userEvent.click(screen.getByRole("button", { name: "뒤로 가기" }));
    expect(await screen.findByRole("heading", { level: 1, name: "투자 대가" })).toBeInTheDocument();
  });

  it("한글로 보이는 종목도 영문 이름으로 찾는다", async () => {
    detail.mockResolvedValue({ ...상세, holdings: [종목(1, { display: "애플", en: "apple inc" }), 종목(2)] });
    그리기("/gurus/buffett?q=Apple");
    expect(await screen.findByText("애플")).toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "보유 종목에서 찾기" })).toHaveValue("Apple");
    expect(within(목록판()).getAllByRole("listitem")).toHaveLength(1);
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
    // 뒤로 단추는 종목 상세와 같은 것 — 주소로 바로 열었으면 대가 목록으로
    list.mockResolvedValue(목록);
    await userEvent.click(screen.getByRole("button", { name: "뒤로 가기" }));
    expect(await screen.findByRole("heading", { level: 1, name: "투자 대가" })).toBeInTheDocument();
  });
});

describe("종목 상세의 '투자 대가 보유'", () => {
  function 카드(symbol = "AAPL") {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <MemoryRouter><이종목대가 symbol={symbol} /></MemoryRouter>
      </QueryClientProvider>,
    );
  }
  const 사람 = (id: string, name: string, 덧: object = {}) => ({
    id, name, en: id, firm: `${name}의 회사`, style: "가치투자", period: "2026-09-30", stale: false, ...덧,
  });

  it("분기마다 몇 명이 가졌었나 — 두 분기가 안 되거나 예전 서버면 그리지 않는다", async () => {
    const 답 = { symbol: "AAPL", basis_period: "2026-09-30", loaded: true, sold: [],
                holders: [사람("buffett", "워런 버핏", { weight: 24.95, change: "same" })] };
    holders.mockResolvedValue({ ...답, trend: { periods: ["2026-03-31", "2026-06-30", "2026-09-30"], counts: [3, 0, 12] } });
    const { unmount } = 카드();
    const 막대 = await screen.findByRole("list", { name: "분기마다 보유한 대가 수" });
    expect(within(막대).getAllByRole("listitem").map((li) => li.getAttribute("title")))
      .toEqual(["2026년 1분기 · 3명 보유", "2026년 2분기 · 0명 보유", "2026년 3분기 · 12명 보유"]);
    expect(within(막대).getByText("26.3Q")).toBeInTheDocument();
    unmount();
    holders.mockResolvedValue({ ...답, trend: { periods: ["2026-09-30"], counts: [1] } });
    const 두번째 = 카드();
    await screen.findByText("워런 버핏");
    expect(screen.queryByText("분기마다 보유한 대가 수")).toBeNull();
    두번째.unmount();
    holders.mockResolvedValue(답);
    카드();
    await screen.findByText("워런 버핏");
    expect(screen.queryByText("분기마다 보유한 대가 수")).toBeNull();
  });

  it("먼저 다음 분기 공시를 낸 사람은 그 분기를 적는다 · 줄 전체가 그 사람 화면으로 · 머리는 이웃 카드와 같은 모양", async () => {
    holders.mockResolvedValue({
      symbol: "AAPL", basis_period: "2026-09-30", loaded: true, sold: [],
      holders: [사람("a", "먼저 낸 사람", { period: "2026-12-31", weight: 5, change: "new" }), 사람("b", "나머지", { weight: 3, change: "same" })],
    });
    카드();
    expect(within((await screen.findByText("먼저 낸 사람")).closest("li")!).getByText("2026년 4분기 공시")).toBeInTheDocument();
    expect(within(screen.getByText("나머지").closest("li")!).queryByText(/분기 공시/)).toBeNull();
    expect(screen.getByRole("link", { name: "나머지" })).toHaveClass("after:absolute", "after:inset-0");
    const 머리 = screen.getByRole("heading", { name: "투자 대가 보유" });
    expect(머리).toHaveClass("text-base", "font-semibold");
    expect(머리.querySelector("svg")).toBeNull();                                    // 혼자만 왕관이 달려 있었다
  });

  it("비중 큰 순으로 그 사람 화면에 이어 주고, 이번 분기에 다 판 사람도", async () => {
    holders.mockResolvedValue({
      symbol: "AAPL", basis_period: "2026-09-30", loaded: true, net: -1,
      moves: { new: 1, add: 0, same: 0, reduce: 1, sold: 1 },
      holders: [사람("buffett", "워런 버핏", { weight: 24.95, change: "reduce", change_pct: -14.9 }),
                사람("ackman", "빌 애크먼", { weight: 3.1, change: "new" }),
                사람("burry", "마이클 버리", { weight: 1.2, change: "add", change_pct: 50, stale: true, period: "2025-09-30" })],
      sold: [사람("dalio", "레이 달리오", { prev_weight: 0.5 }), 사람("old", "옛 사람", { stale: true })],
    });
    카드();
    expect(await screen.findByRole("heading", { name: "투자 대가 보유" })).toBeInTheDocument();
    expect(holders).toHaveBeenCalledWith("AAPL");
    // 공시를 멈춘 사람은 빼고 센다 — 많이 고른 종목의 인원·순매수와 같은 수
    expect(screen.getByText(/^2명 보유/)).toHaveTextContent("2명 보유 · 순매도 1명");
    expect(screen.getByText("신규 1")).toHaveClass("text-accent-red");
    expect(screen.getByText("매도 1")).toHaveClass("text-accent-blue");
    expect(screen.queryByText(/합산/)).toBeNull();
    expect(screen.getByRole("link", { name: "워런 버핏" })).toHaveAttribute("href", "/gurus/buffett");
    expect(within(screen.getByText("워런 버핏").closest("li")!).getByText("−14.9%")).toHaveClass("text-accent-blue");
    expect(within(screen.getByText("빌 애크먼").closest("li")!).getByText("신규")).toHaveClass("text-accent-red");
    // 공시를 멈춘 사람은 그 사람의 분기를 적고 사고판 표시는 하지 않는다
    const 버리 = screen.getByText("마이클 버리").closest("li")!;
    expect(within(버리).getByText("2025년 3분기 공시")).toBeInTheDocument();
    expect(within(버리).queryByText("+50.0%")).toBeNull();
    expect(screen.getByRole("link", { name: "레이 달리오" })).toHaveAttribute("href", "/gurus/dalio");
    expect(screen.queryByText("옛 사람")).toBeNull();
  });

  it("다섯 명 넘으면 더 보기 · 아무도 없거나 아직 못 받았으면 그리지 않는다", async () => {
    holders.mockResolvedValue({
      symbol: "SPY", basis_period: "2026-09-30", loaded: true, sold: [],
      holders: Array.from({ length: 7 }, (_, i) => 사람(`g${i}`, `대가${i}`, { weight: 10 - i, change: "same" })),
    });
    const a = 카드("SPY");
    expect(await screen.findByText("대가4")).toBeInTheDocument();
    expect(screen.queryByText("대가5")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "2명 더 보기" }));
    expect(screen.getByText("대가6")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "접기" }));
    expect(screen.queryByText("대가6")).toBeNull();
    a.unmount();
    holders.mockResolvedValue({ symbol: "ZZZZ", basis_period: "2026-09-30", loaded: false, holders: [], sold: [] });
    const { container } = 카드("ZZZZ");
    await new Promise((r) => setTimeout(r, 20));
    expect(holders).toHaveBeenLastCalledWith("ZZZZ");
    expect(container).toBeEmptyDOMElement();
  });
});

describe("종목 상세의 순매수 인원", () => {
  function 카드(답: object) {
    holders.mockResolvedValue({ symbol: "GOOG", basis_period: "2026-09-30", loaded: true, holders: [], sold: [], ...답 });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(<QueryClientProvider client={qc}><MemoryRouter><이종목대가 symbol="GOOG" /></MemoryRouter></QueryClientProvider>);
  }
  const 버핏 = { id: "buffett", name: "워런 버핏", en: "b", firm: "버크셔", style: "", period: "2026-09-30", stale: false, weight: 9, change: "add", change_pct: 5 };

  it("종류가 여럿인 회사는 합쳐 센 것을 밝힌다", async () => {
    카드({ holders: [버핏], net: 1, moves: { new: 0, add: 1, same: 0, reduce: 0, sold: 0 }, symbols: ["GOOGL", "GOOG"] });
    expect(await screen.findByText(/^1명 보유/)).toHaveTextContent("1명 보유 · 순매수 1명 · GOOGL·GOOG 합산");
  });

  it("앞 분기와 견줄 수 없거나 예전 서버면 순매수를 적지 않는다", async () => {
    const { unmount } = 카드({ holders: [{ ...버핏, change: null }], net: 0, moves: { new: 0, add: 0, same: 0, reduce: 0, sold: 0 } });
    expect(await screen.findByText(/^1명 보유/)).toHaveTextContent(/^1명 보유$/);
    expect(screen.queryByText("신규 0")).toBeNull();
    unmount();
    카드({ holders: [버핏] });
    expect(await screen.findByText(/^1명 보유/)).toHaveTextContent(/^1명 보유$/);
  });

  it("가진 사람이 공시를 멈춘 사람뿐이면 '0명 보유' 라고 하지 않는다", async () => {
    카드({ holders: [{ ...버핏, stale: true, period: "2025-09-30" }], net: 0, moves: { new: 0, add: 0, same: 0, reduce: 0, sold: 0 } });
    expect(await screen.findByText("2025년 3분기 공시")).toBeInTheDocument();
    expect(screen.queryByText(/명 보유/)).toBeNull();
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

describe("더한 것", () => {
  const 흐름상세: 대가상세 = {
    ...상세,
    holdings: [
      ...상세.holdings!,
      종목(5, { display: "퍼거슨", symbol: "FERG", change: "reduce", change_pct: -21.3, from_name: "Ferguson Plc" }),
    ],
    returns: { since: "2026-11-14", asof: "2026-12-18", ret: 3.33, cover: 85, spy: 5 },
    sectors: [{ name: "기술", weight: 60 }, { name: "금융", weight: 25 }, { name: "ETF", weight: 10 }, { name: "기타", weight: 5 }],
    flow: {
      periods: ["2026-03-31", "2026-06-30", "2026-09-30"], totals: [250e9, 280e9, 304e9], counts: [40, 35, 30],
      rows: [
        { symbol: "AAPL", market: "US", display: "애플", weights: [null, 20.5, 24.95] },
        { symbol: "GOOGL", market: "US", display: "구글", weights: [null, null, 8.9] },
        { symbol: "GOOG", market: "US", display: "구글", weights: [null, 3.2, 3.0] },
      ],
    },
  };

  it("원화 어림 · 공시 뒤 수익률(S&P 500 과 견줌) — 목록 카드와 한 사람 화면", async () => {
    list.mockResolvedValue({
      ...목록, gurus: 목록.gurus.map((g) => (g.id === "buffett" ? { ...g, returns: 흐름상세.returns } : g)),
    });
    const { unmount } = 그리기("/gurus");
    expect(await screen.findByText("약 426조 원")).toBeInTheDocument();
    expect(screen.getByText("+3.3%")).toBeInTheDocument();
    expect(screen.getByText(/S&P 500/)).toBeInTheDocument();
    unmount();

    /* 휴대폰 — 한 줄로 줄이고, 무엇인지는 물음표로. 보유 종목이 첫 화면에서 시작하게 */
    detail.mockResolvedValue(흐름상세);
    const 휴대폰 = 그리기("/gurus/buffett");
    expect(await screen.findByText("+3.3%")).toBeInTheDocument();
    expect(screen.getByText("약 426조 원")).toBeInTheDocument();
    expect(screen.getByText(/30종목|4종목 · 2026년 3분기 · 11월 14일 공시/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "공시 뒤 수익률" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "공시 뒤 수익률 설명" }));
    expect(screen.getByRole("tooltip")).toHaveTextContent("공시가 나온 날 종가에 이 비중대로 샀다면");
    휴대폰.unmount();

    /* PC — 오른쪽 칸에 카드로 */
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("min-width"), addEventListener() {}, removeEventListener() {} }));
    그리기("/gurus/buffett");
    const 오른칸 = within(await screen.findByRole("complementary"));
    expect(오른칸.getByRole("heading", { name: "공시 뒤 수익률" })).toBeInTheDocument();
    expect(오른칸.getByText("1.7%p 뒤짐")).toBeInTheDocument();
    expect(오른칸.getByText(/비중 큰 종목 85% 기준/)).toBeInTheDocument();
    expect(오른칸.getByRole("group", { name: "워런 버핏 포트폴리오 담기" })).toBeInTheDocument();
    expect(screen.getAllByText("약 426조 원")).toHaveLength(1);
    vi.unstubAllGlobals();
  });

  it("분기별 흐름 · 비중(원그래프)은 탭으로 — 없는 탭은 안 보인다", async () => {
    detail.mockResolvedValue(흐름상세);
    const { unmount } = 그리기("/gurus/buffett");
    await userEvent.click(await screen.findByRole("tab", { name: "분기별 흐름" }));
    expect(screen.getByText("분기별 주식 평가액")).toBeInTheDocument();
    expect(screen.getByText("$304B")).toBeInTheDocument();
    const 줄 = screen.getByRole("row", { name: /애플/ });
    expect(within(줄).getByText("–")).toBeInTheDocument();
    expect(within(줄).getByText("24.9%")).toBeInTheDocument();
    expect(within(줄).getByRole("link", { name: "애플" })).toHaveAttribute("href", "/stocks/US/AAPL");
    // 이름이 같은 다른 종류(구글 GOOGL·GOOG)만 티커를 곁들인다
    expect(screen.getByRole("link", { name: "구글 GOOGL" })).toHaveAttribute("href", "/stocks/US/GOOGL");
    expect(screen.getByRole("link", { name: "구글 GOOG" })).toHaveAttribute("href", "/stocks/US/GOOG");
    // 비중 — 내 자산과 같은 원그래프. 종목별이 먼저, 업종별로 바꿔 본다
    await userEvent.click(screen.getByRole("tab", { name: "비중" }));
    const 종목목록 = screen.getByRole("list", { name: "종목별 비중 목록" });
    expect(within(종목목록).getByRole("link", { name: /애플/ })).toHaveAttribute("href", "/stocks/US/AAPL");
    expect(within(종목목록).getAllByText("20.0%")).toHaveLength(5);            // 평가액이 거의 같은 다섯 종목
    await userEvent.click(screen.getByRole("button", { name: "업종별" }));
    const 업종목록 = screen.getByRole("list", { name: "업종별 비중 목록" });
    expect(within(업종목록).getByText("기술")).toBeInTheDocument();
    expect(within(업종목록).getByText("60.0%")).toBeInTheDocument();
    // 서버의 '기타'(분류 없음)는 회색 기타 조각 — 계열 색을 받은 '기타' 가 따로 있지 않게 끝줄로
    expect(within(업종목록).getByText("기타(분류 없음)")).toBeInTheDocument();
    const 업종줄 = within(업종목록).getAllByRole("listitem");
    expect(업종줄[업종줄.length - 1]).toHaveTextContent("기타(분류 없음)");
    expect(screen.getByText(/업종은 나스닥 분류예요/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "보유 종목" }));
    expect(screen.getByText("앞 분기 ‘Ferguson Plc’에서 이어짐")).toBeInTheDocument();
    unmount();

    detail.mockResolvedValue({ ...상세, flow: null, sectors: [] });
    그리기("/gurus/buffett");
    expect(await screen.findByText("애플")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "분기별 흐름" })).toBeNull();
    expect(screen.queryByText(/^공시 뒤/)).toBeNull();
    // 업종을 못 받았어도 종목별 원은 있다 — 기준 고르기 단추 없이
    await userEvent.click(screen.getByRole("tab", { name: "비중" }));
    expect(screen.getByRole("list", { name: "종목별 비중 목록" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "업종별" })).toBeNull();
  });

  it("새 공시 알림 — 로그인 안 했으면 로그인 화면, 했으면 켜고 끈다 · 목록 카드에 종", async () => {
    detail.mockResolvedValue(상세);
    const { unmount } = 그리기("/gurus/buffett");
    await userEvent.click(await screen.findByRole("button", { name: "새 공시 알림" }));
    expect(await screen.findByText("로그인 화면")).toBeInTheDocument();
    expect(follows).not.toHaveBeenCalled();
    unmount();

    useAuthStore.setState({ isLoggedIn: true });
    follows.mockResolvedValue([]);
    follow.mockResolvedValue(["buffett"]);
    unfollow.mockResolvedValue([]);
    const 두번째 = 그리기("/gurus/buffett");
    await userEvent.click(await screen.findByRole("button", { name: "새 공시 알림" }));
    expect(follow).toHaveBeenCalledWith("buffett");
    const 켜진 = await screen.findByRole("button", { name: "알림 받는 중" });
    expect(켜진).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(켜진);
    expect(unfollow).toHaveBeenCalledWith("buffett");
    expect(await screen.findByRole("button", { name: "새 공시 알림" })).toHaveAttribute("aria-pressed", "false");
    두번째.unmount();

    follows.mockResolvedValue(["buffett"]);
    list.mockResolvedValue(목록);
    그리기("/gurus");
    expect(await screen.findByLabelText("새 공시 알림 받는 중")).toBeInTheDocument();
  });

  it("못 바꾸면 되돌리고 다시 눌러 달라고", async () => {
    useAuthStore.setState({ isLoggedIn: true });
    follows.mockResolvedValue([]);
    follow.mockRejectedValue(new Error("x"));
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    await userEvent.click(await screen.findByRole("button", { name: "새 공시 알림" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("잠시 뒤 다시 눌러 주세요");
    expect(screen.getByRole("button", { name: "새 공시 알림" })).toHaveAttribute("aria-pressed", "false");
  });

  it("내 자산과 겹치는 종목 — 로그인하고 해외 종목이 있을 때만. 휴대폰은 거르기 칩 하나로, PC 는 카드로도", async () => {
    detail.mockResolvedValue(상세);
    const { unmount } = 그리기("/gurus/buffett");
    expect(await screen.findByText("애플")).toBeInTheDocument();
    expect(screen.queryByText("내 자산과 겹치는 종목")).toBeNull();
    expect(screen.queryByRole("tab", { name: /내 보유/ })).toBeNull();
    unmount();

    useAuthStore.setState({ isLoggedIn: true });
    follows.mockResolvedValue([]);
    내보유 = [{ symbol: "AAPL", market: "US" }, { symbol: "nflx", market: "US" }, { symbol: "005930", market: "KR" }];
    const 휴대폰 = 그리기("/gurus/buffett");
    const 칩 = await screen.findByRole("tab", { name: "내 보유2" });
    expect(screen.queryByText("내 자산과 겹치는 종목")).toBeNull();
    expect(within(목록판()).getAllByText("내 보유")).toHaveLength(2);
    // 여섯 칩을 세 칸 두 줄에 모두 보인다
    expect(screen.getByRole("tablist", { name: "보유 종목 거르기" })).toHaveClass("grid", "grid-cols-3");
    await userEvent.click(칩);
    expect(within(목록판()).getAllByRole("listitem")).toHaveLength(2);
    expect(within(목록판()).queryByText("내 보유")).toBeNull();                         // 다 내 것인데 줄마다 또 적지 않는다
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus/buffett?show=mine");
    휴대폰.unmount();

    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("min-width"), addEventListener() {}, removeEventListener() {} }));
    그리기("/gurus/buffett");
    const 칸 = (await screen.findByText("내 자산과 겹치는 종목")).closest("div")!.parentElement!;
    expect(within(칸).getByText("2종목")).toBeInTheDocument();
    expect(within(칸).getByRole("link", { name: /애플/ })).toHaveAttribute("href", "/stocks/US/AAPL");
    vi.unstubAllGlobals();
  });

  it("13F 안내는 접어 두고 누르면 편다 — 투자 권유가 아니라는 말은 늘 보인다", async () => {
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    const 머리 = await screen.findByText("13F 공시를 볼 때 알아 둘 것");
    const 접이 = 머리.closest("details")!;
    expect(접이).not.toHaveAttribute("open");
    expect(접이).not.toContainElement(screen.getByText(/투자 권유가 아니에요/));
    expect(within(접이).getByText(/인수되거나 상장 폐지돼 지금은 거래되지 않는 종목/)).toBeInTheDocument();
  });

  it("분기별 흐름의 표는 가장 새 분기부터 보인다 — 휴대폰은 표가 화면보다 넓다", async () => {
    const 폭 = vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(900);
    detail.mockResolvedValue(흐름상세);
    그리기("/gurus/buffett?view=flow");
    const 표 = await screen.findByRole("table");
    expect(표.parentElement!.scrollLeft).toBe(900);
    expect(screen.getByRole("tab", { name: "분기별 흐름" })).toHaveAttribute("aria-selected", "true");
    폭.mockRestore();
  });

  it("다음 공시 날짜 — 벌써 낸 사람이 있으면 몇 명인지도 · 예전 서버면 비운다", async () => {
    list.mockResolvedValueOnce(목록);
    const a = 그리기("/gurus");
    expect(await screen.findByText("다음 공시(4분기)는 2월 16일까지")).toBeInTheDocument();
    a.unmount();
    list.mockResolvedValueOnce({ ...목록, next: { ...목록.next!, filed: 3 } });
    const b = 그리기("/gurus");
    expect(await screen.findByText("다음 공시(4분기)는 2월 16일까지 · 3명 제출")).toBeInTheDocument();
    b.unmount();
    list.mockResolvedValueOnce({ ...목록, next: undefined });
    그리기("/gurus");
    await screen.findByText("워런 버핏");
    expect(screen.queryByText(/다음 공시/)).toBeNull();
  });

  it("카드 정렬 — 고른 순서는 주소에 · 알림 받는 대가는 로그인해야 · 못 받은 사람과 멈춘 사람은 뒤로", async () => {
    const 수익 = (ret: number) => ({ since: "2026-11-14", asof: "2026-12-18", ret, cover: 85, spy: 5 });
    list.mockResolvedValue({ ...목록, gurus: [
      { ...목록.gurus[0], returns: 수익(1) },
      { ...목록.gurus[1], returns: 수익(80) },
      목록.gurus[2],
      { ...목록.gurus[0], id: "ackman", name: "빌 애크먼", total: 14e9, filed: "2026-11-16", returns: 수익(9) },
    ] });
    const { unmount } = 그리기("/gurus");
    await screen.findByText("빌 애크먼");
    const 차례 = () => [...document.querySelectorAll('a[href^="/gurus/"]')].map((a) => a.getAttribute("href")!.slice(7));
    const 고르기 = screen.getByRole("combobox", { name: "대가 정렬" });
    expect(차례()).toEqual(["buffett", "burry", "nps", "ackman"]);
    expect(within(고르기).queryByRole("option", { name: "알림 받는 대가 먼저" })).toBeNull();
    await userEvent.selectOptions(고르기, "total");
    expect(차례()).toEqual(["buffett", "ackman", "burry", "nps"]);
    // 공시를 멈춘 사람의 수익률은 한 해 전부터 잰 것이라 견주지 않는다
    await userEvent.selectOptions(고르기, "returns");
    expect(차례().slice(0, 2)).toEqual(["ackman", "buffett"]);
    await userEvent.selectOptions(고르기, "filed");
    expect(차례()).toEqual(["ackman", "buffett", "burry", "nps"]);
    expect(screen.getByTestId("주소")).toHaveTextContent("/gurus?sort=filed");
    // 다른 탭에 다녀와도 그대로
    await userEvent.click(screen.getByRole("tab", { name: "많이 고른 종목" }));
    await userEvent.click(screen.getByRole("tab", { name: "대가별" }));
    expect(차례()[0]).toBe("ackman");
    unmount();

    useAuthStore.setState({ isLoggedIn: true });
    follows.mockResolvedValue(["nps"]);
    그리기("/gurus?sort=follow");
    await screen.findByLabelText("새 공시 알림 받는 중");
    expect(차례()[0]).toBe("nps");
  });

  it("상세를 미리 받는 것은 마우스를 올려 둘 때만 — 손가락이 스치거나 마우스가 지나가면 받지 않는다", async () => {
    list.mockResolvedValue(목록);
    detail.mockResolvedValue(상세);
    그리기("/gurus");
    const 카드 = (await screen.findByText("워런 버핏")).closest("a")!;
    vi.useFakeTimers();
    try {
      fireEvent.touchStart(카드);
      fireEvent.focus(카드);
      fireEvent.mouseEnter(카드);
      act(() => { vi.advanceTimersByTime(100); });
      fireEvent.mouseLeave(카드);
      act(() => { vi.advanceTimersByTime(1000); });
      expect(detail).not.toHaveBeenCalled();
      fireEvent.mouseEnter(카드);
      act(() => { vi.advanceTimersByTime(200); });
      expect(detail).toHaveBeenCalledWith("buffett");
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("큰 종목만 보내는 곳(시타델 …)", () => {
  const 그리핀: 대가상세 = {
    ...상세, id: "griffin", name: "켄 그리핀", en: "Ken Griffin", firm: "시타델", style: "멀티 전략",
    total: 100e9, count: 5600, keep: 500, counts: { all: 2, new: 1, add: 1, reduce: 0, same: 0, sold: 1 },
    holdings: [종목(1, { display: "엔비디아", symbol: "NVDA", value: 40e9, weight: 40, change: "add", change_pct: 3 }),
               종목(2, { display: "애플", symbol: "AAPL", value: 30e9, weight: 30, change: "new", change_pct: null })],
    rest: { count: 5598, value: 30e9, weight: 30 },
    sectors: [{ name: "기술", weight: 65 }, { name: "기타", weight: 5 }],
  };

  it("목록 카드 — 종목 수는 공시 전부, 사고판 수 앞에는 '이번 분기' 대신 몇 등까지 센 것인지", async () => {
    list.mockResolvedValue({ ...목록, gurus: [목록.gurus[0], {
      ...목록.gurus[0], id: "griffin", name: "켄 그리핀", total: 100e9, count: 5600, keep: 500, new: 41, add: 287, reduce: 310, sold: 27,
    }] });
    그리기("/gurus");
    const 카드 = (await screen.findByText("켄 그리핀")).closest("a")!;
    expect(within(카드).getByText(/5,600종목 · 2026년 3분기/)).toBeInTheDocument();
    expect(within(카드).getByText("그 밖 5,598종목")).toBeInTheDocument();
    expect(within(카드).getByText("상위 500종목").parentElement).toHaveTextContent("상위 500종목신규 41추가 287축소 310매도 27");
    expect(within(카드).queryByText("이번 분기")).toBeNull();
    expect(within(screen.getByText("워런 버핏").closest("a")!).getByText("이번 분기")).toBeInTheDocument();
  });

  it("한 사람 화면 — 첫 칩은 '전체' 가 아니라 '큰 종목', 몇 종목 가운데인지, 찾아서 없어도 안 가졌다고는 하지 않는다", async () => {
    detail.mockResolvedValue(그리핀);
    그리기("/gurus/griffin");
    expect(await screen.findByRole("tab", { name: "큰 종목2" })).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: /^전체/ })).toBeNull();
    expect(screen.getByText("모두 5,600종목 가운데 이번이나 앞 분기에 평가액 상위 500위에 든 종목만 보여요.")).toBeInTheDocument();
    expect(screen.getByText(/5,600종목 · 2026년 3분기/)).toBeInTheDocument();
    await userEvent.type(screen.getByRole("searchbox", { name: "보유 종목에서 찾기" }), "작은회사");
    expect(await screen.findByText("큰 종목 가운데 ‘작은회사’에 맞는 종목이 없어요")).toBeInTheDocument();
  });

  it("비중 — 원의 기타에 보내지 않은 작은 종목들까지 넣어 100% 가 되게", async () => {
    detail.mockResolvedValue(그리핀);
    그리기("/gurus/griffin?view=weights");
    const 종목목록 = await screen.findByRole("list", { name: "종목별 비중 목록" });
    expect(within(종목목록).getByText("그 밖 5,598종목").closest("li")).toHaveTextContent("30.0%");
    await userEvent.click(screen.getByRole("button", { name: "업종별" }));
    const 업종목록 = screen.getByRole("list", { name: "업종별 비중 목록" });
    expect(within(업종목록).getByText("65.0%")).toBeInTheDocument();
    expect(within(업종목록).getByText("기타(작은 종목·분류 없음)").closest("li")).toHaveTextContent("35.0%");
    expect(screen.getByText(/작은 종목과 분류가 없는 종목은 기타예요/)).toBeInTheDocument();
  });

  it("내 자산과 겹치는 종목이 안 보여도 '가진 종목이 없다' 고는 하지 않는다", async () => {
    vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("min-width"), addEventListener() {}, removeEventListener() {} }));
    useAuthStore.setState({ isLoggedIn: true });
    follows.mockResolvedValue([]);
    내보유 = [{ symbol: "KO", market: "US" }];
    detail.mockResolvedValue(그리핀);
    const { unmount } = 그리기("/gurus/griffin");
    expect(await screen.findByText("내 자산의 해외 종목 중 이 대가가 크게 가진 종목이 없어요.")).toBeInTheDocument();
    unmount();
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    expect(await screen.findByText("내 자산의 해외 종목 중 이 대가도 가진 종목이 없어요.")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("다 보내는 곳에는 아무 말도 붙이지 않는다", async () => {
    detail.mockResolvedValue(상세);
    그리기("/gurus/buffett");
    expect(await screen.findByRole("tab", { name: "전체4" })).toBeInTheDocument();
    expect(screen.queryByText(/가운데 이번이나 앞 분기에/)).toBeNull();
  });
});

describe("알림 — 투자 대가 새 공시", () => {
  it("누르면 그 대가 화면으로 · 설정 목록에는 없다(대가 화면에서 켜고 끈다)", async () => {
    const { notificationHref, KIND_META, NOTIFICATION_KINDS } = await import("@/constants/notifications");
    expect(notificationHref({ kind: "guru_filing", post_id: null, actor_id: null, symbol: "buffett", market: "GURU" }))
      .toBe("/gurus/buffett");
    expect(KIND_META.guru_filing.label).toBe("투자 대가 새 공시");
    expect(NOTIFICATION_KINDS).not.toContain("guru_filing");
  });
});
