/**
 * 투자 대가 › 비교 — 두 사람이 함께 가진 종목과 겹치는 비중(종목마다 작은 쪽 비중의 합).
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import type { 대가상세, 대가종목 } from "@/api/gurus";

const 가짜 = vi.hoisted(() => ({ list: vi.fn(), detail: vi.fn() }));
vi.mock("@/api/gurus", async (원본) => ({ ...(await 원본<object>()), gurusApi: 가짜 }));

import 대가견주기, { 견주기 } from "../GuruCompare";

const 줄 = (display: string, weight: number, symbol?: string): 대가종목 =>
  ({ display, weight, value: weight * 1e9, ...(symbol ? { symbol, market: "US" } : {}) });

const 버핏: 대가종목[] = [줄("애플", 40, "AAPL"), 줄("코카콜라", 20, "KO"), 줄("구글", 6, "GOOGL"), 줄("구글", 4, "GOOG"), 줄("이름만", 1)];
const 애크먼: 대가종목[] = [줄("구글", 15, "GOOG"), 줄("우버", 12, "UBER"), 줄("애플", 5, "AAPL"), 줄("이름만", 2)];

const 상세 = (id: string, name: string, holdings: 대가종목[], 덧: Partial<대가상세> = {}): 대가상세 => ({
  id, name, en: id, firm: "", style: "", loaded: true, refreshing: false, period: "2026-09-30", holdings, ...덧,
});

describe("견주기", () => {
  it("종목마다 작은 쪽을 더한다 — 종류가 여럿인 회사(구글 A·C)는 합쳐 한 줄", () => {
    const 답 = 견주기(버핏, 애크먼);
    expect(답.함께.map((r) => [r.이름, r.이쪽, r.저쪽])).toEqual([["구글", 10, 15], ["애플", 40, 5], ["이름만", 1, 2]]);
    expect(답.함께[0].symbol).toBe("GOOGL");                  // 이쪽에서 큰 종류로 잇는다
    // 합친 줄은 티커를 모두 적는다 — 보유 종목 표의 GOOGL 한 줄과 숫자가 다른 까닭이 보인다. 하나뿐이면 하나만
    expect(답.함께.map((r) => r.기호들)).toEqual([["GOOGL", "GOOG"], ["AAPL"], []]);
    expect(답.겹침).toBe(16);                                  // 10 + 5 + 1
    expect(답.이쪽만.map((x) => x.이름)).toEqual(["코카콜라"]);
    expect(답.저쪽만.map((x) => x.이름)).toEqual(["우버"]);
  });

  it("똑같으면 100, 겹치는 것이 없으면 0 — 받은 자료는 건드리지 않는다", () => {
    const 하나 = [줄("가", 60), 줄("나", 40)];
    expect(견주기(하나, 하나).겹침).toBe(100);
    expect(견주기(하나, [줄("다", 100)])).toMatchObject({ 겹침: 0, 함께: [] });
    expect(견주기([], [])).toEqual({ 겹침: 0, 함께: [], 이쪽만: [], 저쪽만: [] });
    expect(하나).toEqual([줄("가", 60), 줄("나", 40)]);
  });
});

describe("비교 탭", () => {
  function 그리기(상대: string | null, data = 상세("buffett", "워런 버핏", 버핏)) {
    const 고르기 = vi.fn();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter><대가견주기 data={data} 상대={상대} 고르기={고르기} /></MemoryRouter>
      </QueryClientProvider>,
    );
    return 고르기;
  }
  beforeEach(() => {
    가짜.list.mockReset().mockResolvedValue({ gurus: [
      { id: "buffett", name: "워런 버핏", loaded: true }, { id: "ackman", name: "빌 애크먼", loaded: true },
      { id: "nps", name: "국민연금", loaded: false }, { id: "burry", name: "마이클 버리", loaded: true },
    ] });
    가짜.detail.mockReset().mockImplementation((id: string) => Promise.resolve(
      id === "burry" ? 상세("burry", "마이클 버리", [줄("엔비디아", 100, "NVDA")], { period: "2025-09-30", stale: true })
                     : 상세("ackman", "빌 애크먼", 애크먼)));
  });

  it("고른 사람이 없으면 목록의 첫 사람과 — 겹치는 비중, 함께 가진 종목, 한쪽만 가진 종목", async () => {
    const 고르기 = 그리기(null);
    const 고를곳 = await screen.findByRole("combobox", { name: "견줄 대가" });
    expect(고를곳).toHaveValue("ackman");
    // 자기 자신과 아직 못 받은 사람은 고를 수 없다
    expect(within(고를곳).getAllByRole("option").map((o) => o.textContent)).toEqual(["빌 애크먼", "마이클 버리"]);
    expect(await screen.findByText("16.0%")).toBeInTheDocument();
    expect(screen.getByText("3개")).toBeInTheDocument();
    const 구글 = screen.getByRole("link", { name: "구글" }).closest("li")!;
    expect(구글).toHaveTextContent("GOOGL·GOOG");
    expect(구글).toHaveTextContent("10.0%");
    expect(구글).toHaveTextContent("15.0%");
    expect(screen.queryByRole("link", { name: "이름만" })).toBeNull();                 // 갈 종목 화면이 없다
    expect(screen.getByRole("heading", { name: "워런 버핏만 가진 종목" }).closest("div")!.parentElement)
      .toHaveTextContent("코카콜라");
    expect(screen.getByRole("heading", { name: "빌 애크먼만 가진 종목" }).closest("div")!.parentElement)
      .toHaveTextContent("우버");
    expect(screen.queryByText(/공시 분기가 달라요/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "겹치는 비중 설명" }));
    expect(screen.getByRole("tooltip")).toHaveTextContent("작은 쪽을 모두 더한 값");
    await userEvent.selectOptions(고를곳, "burry");
    expect(고르기).toHaveBeenCalledWith("burry");
  });

  it("공시 분기가 다르면 밝힌다 · 겹치는 종목이 없으면 그렇게", async () => {
    그리기("burry");
    expect(await screen.findByText("공시 분기가 달라요 — 워런 버핏 2026년 3분기 · 마이클 버리 2025년 3분기")).toBeInTheDocument();
    expect(screen.getByText("함께 가진 종목이 없어요")).toBeInTheDocument();
    expect(screen.getByText("0%")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "보러 가기" })).toHaveAttribute("href", "/gurus/burry");
  });

  it("큰 종목만 보내는 사람이 끼면 밝힌다 — '애크먼만 가진 종목' 도 저쪽이 작게는 가졌을 수 있다", async () => {
    그리기("ackman", 상세("griffin", "켄 그리핀", 버핏, { count: 5600, keep: 500 }));
    expect(await screen.findByText("켄 그리핀의 평가액 상위 500종목만 견줬어요")).toBeInTheDocument();
    cleanup();
    가짜.detail.mockResolvedValue(상세("ackman", "짐 사이먼스", 애크먼, { count: 3151, keep: 500 }));
    그리기("ackman", 상세("griffin", "켄 그리핀", 버핏, { count: 5600, keep: 500 }));
    expect(await screen.findByText("켄 그리핀 · 짐 사이먼스의 평가액 상위 500종목만 견줬어요")).toBeInTheDocument();
    cleanup();
    가짜.detail.mockResolvedValue(상세("ackman", "빌 애크먼", 애크먼));
    그리기("ackman");
    expect(await screen.findByText("16.0%")).toBeInTheDocument();
    expect(screen.queryByText(/종목만 견줬어요/)).toBeNull();
  });

  it("모르는 사람을 적은 주소면 첫 사람과 · 그 사람을 못 받으면 다시", async () => {
    가짜.detail.mockRejectedValueOnce(new Error("x"));
    그리기("nobody");
    expect(await screen.findByRole("combobox", { name: "견줄 대가" })).toHaveValue("ackman");
    await userEvent.click(await screen.findByRole("button", { name: /다시/ }));
    expect(await screen.findByText("16.0%")).toBeInTheDocument();
  });

  it("함께 가진 종목이 많으면 열 개를 먼저", async () => {
    const 많이 = Array.from({ length: 25 }, (_, i) => 줄(`회사${i}`, 4, `C${i}`));
    가짜.detail.mockResolvedValue(상세("ackman", "빌 애크먼", 많이));
    그리기("ackman", 상세("buffett", "워런 버핏", 많이));
    await userEvent.click(await screen.findByRole("button", { name: "15개 더 보기" }));
    expect(document.querySelectorAll("ol > li")).toHaveLength(25);
    await userEvent.click(screen.getByRole("button", { name: "접기" }));
    expect(document.querySelectorAll("ol > li")).toHaveLength(10);
  });
});
