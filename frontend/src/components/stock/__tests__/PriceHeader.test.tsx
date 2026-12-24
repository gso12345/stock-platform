/**
 * 가격 줄 — 보합, 미국 종목 투자의견 요약(글자·색 같은 경계), 원화 환산, 실시간 값 합치기.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, act } from "@testing-library/react";

/* 실시간 시세 — 넘긴 콜백을 잡아 두고 시험이 값을 흘려 넣는다 */
const 흐름 = vi.hoisted(() => ({ 받기: null as null | ((p: unknown[]) => void), 상태: "disconnected" }));
vi.mock("@/hooks/useWebSocket", () => ({
  usePricesStream: (_s: string[], _m: string[], cb: (p: unknown[]) => void) => { 흐름.받기 = cb; return { status: 흐름.상태 }; },
}));
import 가격머리, { 실시간합치기, 보합인가 } from "@/components/stock/PriceHeader";
import { useSettingsStore } from "@/store/settingsStore";

const 상세 = (덧: Record<string, unknown> = {}) => ({
  symbol: "AAPL", price: 200, change: 0, change_rate: 0, volume: 1, market_cap: 1, ...덧,
}) as never;

function 그리기(props: Record<string, unknown> = {}) {
  return render(
    <가격머리 market="US" sym="AAPL" isKR={false} detail={상세()} showKRW={false} setShowKRW={() => {}}
      exchangeRate={1400} nxt={undefined} 장세션="regular" dataUpdatedAt={0} {...props} />,
  );
}

beforeEach(() => { 흐름.받기 = null; 흐름.상태 = "disconnected"; });

describe("보합", () => {
  it("0.00% 는 '+' 도 오름 색도 아니다(예전엔 '+0.00%'·오름 화살표)", () => {
    useSettingsStore.setState({ colorScheme: "red-blue" } as never);
    그리기();
    const 비율 = screen.getByText(/0\.00%/);
    expect(비율.textContent).not.toContain("+");
    expect(비율.closest("div")?.className).toContain("text-text-muted");
  });
  it("보합인가 — 적는 자리(소수 둘째)에서 0", () => {
    expect(보합인가(0.004)).toBe(true);
    expect(보합인가(-0.004)).toBe(true);
    expect(보합인가(0.006)).toBe(false);
    expect(보합인가(null)).toBe(true);
  });
});

describe("미국 종목 투자의견 요약", () => {
  it("3.7점 '매수' 는 오름 색(예전엔 노랑)", () => {
    useSettingsStore.setState({ colorScheme: "red-blue" } as never);
    그리기({ 투자의견: { consensus: { strong_buy: 3, buy: 4, hold: 3, sell: 0, strong_sell: 0 }, price_targets: { current: 200, mean: 245 } } });
    expect(screen.getByText("매수").className).toContain("text-accent-red");     // 빨강=오름 설정
  });
  it("2.7점 '보유' 는 글자색(예전엔 빨강)", () => {
    그리기({ 투자의견: { consensus: { strong_buy: 0, buy: 2, hold: 3, sell: 1, strong_sell: 1 } } });
    expect(screen.getByText("보유").className).toContain("text-text-primary");
  });
  it("목표가는 소수 둘째까지, 원화로 보면 원화로", () => {
    const { unmount } = 그리기({ 투자의견: { price_targets: { current: 200, mean: 245.5 } } });
    expect(screen.getByText("$245.50")).toBeInTheDocument();
    unmount();
    그리기({ showKRW: true, 투자의견: { price_targets: { current: 200, mean: 245.5 } } });
    expect(screen.getByText("₩343,700")).toBeInTheDocument();
  });
  it("국내 종목엔 요약 줄이 없다", () => {
    그리기({ isKR: true, market: "KR", 투자의견: { price_targets: { current: 1, mean: 2 } } });
    expect(screen.queryByTestId("의견요약")).toBeNull();
  });
});

describe("원화환산 단추 자리", () => {
  /* 사용자: "원화환산 누르면 버튼이 종목 밑으로 내려가는 거 별로야" — 예전엔 가격·등락·단추가 한 줄에서 넘치면
     꺾였다. 원화로 바꾸면 가격이 길어지고 단추 안에 환율 글까지 붙어 휴대폰에서 단추가 아래 줄로 떨어졌다 */
  const 첫줄 = () => screen.getByRole("button", { name: /원화환산/ }).closest("div.justify-between");
  it("등락은 현재가 바로 밑, 단추는 같은 덩어리의 오른쪽 끝", () => {
    /* 사용자: "+1200(+0.67%) 다시 주가 밑에 위치하도록 해줘" — 한동안 가격 옆에 있었다 */
    그리기({ detail: 상세({ change: 2.5, change_rate: 1.25 }) });
    const 줄 = 첫줄();
    expect(줄).not.toBeNull();
    const 가격줄 = screen.getByTestId("가격줄");
    expect(줄!.contains(가격줄)).toBe(true);
    expect(가격줄.textContent).toBe("$200.00+2.50(+1.25%)");
    /* 세로로 쌓는다 — 위가 가격, 아래가 등락. 등락은 금액과 등락률이 한 줄이다 */
    expect(가격줄.className).toMatch(/\bflex-col\b/);
    expect(가격줄.children[0].textContent).toBe("$200.00");
    expect(가격줄.children[1]).toBe(screen.getByTestId("등락"));
    expect(screen.getByTestId("등락").className).toContain("whitespace-nowrap");
    /* 첫 덩어리는 꺾이지 않는다 — 꺾이면 단추가 또 내려간다 */
    expect(줄!.className).not.toContain("flex-wrap");
    expect(screen.getByTestId("등락").className).not.toContain("flex-wrap");
  });
  it("국내 종목은 시각이 등락과 같은 덩어리 오른쪽 끝 — NXT 시세가 있으면 그 옆으로", () => {
    const 국내 = { market: "KR", sym: "005930", isKR: true, 장세션: "closed", detail: 상세({ symbol: "005930", price: 55000, change: 1200, change_rate: 0.67 }) };
    const { unmount } = 그리기(국내);
    const 가격줄 = screen.getByTestId("가격줄");
    expect(가격줄.textContent).toBe("₩55,000+1,200(+0.67%)");
    expect(가격줄.parentElement!.contains(screen.getByTestId("시각"))).toBe(true);
    unmount();
    그리기({ ...국내, nxt: { available: true, price: 55100, change_rate: 0.8 } });
    expect(screen.getByText("NXT").parentElement!.parentElement!.contains(screen.getByTestId("시각"))).toBe(true);
    expect(screen.getByTestId("가격줄").parentElement!.contains(screen.getByTestId("시각"))).toBe(false);
  });
  it("시각은 24시간 꼴이고, 시간외 상자가 있으면 장 이름을 다시 적지 않는다", () => {
    /* '오후 11:47:12 · 애프터마켓' 이 길어 시간외 상자 옆에 못 들어가고 혼자 셋째 줄로 떨어졌다 */
    그리기({ detail: 상세({ market_state: "POST", post_market_price: 201, post_market_change_rate: 0.5 }), 장세션: "post", dataUpdatedAt: new Date(2026, 11, 20, 23, 47, 12).getTime() });
    const 시각 = screen.getByTestId("시각");
    expect(시각.textContent).toBe("23:47:12");
    expect(시각.className).toContain("ml-auto");
  });
  it("원화로 봐도 단추 글은 그대로고 환율은 단추 밑에 늘 적는다", () => {
    const { unmount } = 그리기();
    const 달러글 = screen.getByRole("button", { name: /원화환산/ }).textContent;
    expect(screen.getByTestId("환율").textContent).toBe("1달러 ≈ 1,400원");
    unmount();
    그리기({ showKRW: true });
    const 단추 = screen.getByRole("button", { name: /원화환산/ });
    expect(단추.textContent).toBe(달러글);
    expect(단추.getAttribute("aria-pressed")).toBe("true");
    expect(첫줄()!.textContent).toContain("₩280,000");
    expect(screen.getByTestId("환율").textContent).toBe("1달러 ≈ 1,400원");
  });
  it("아주 긴 가격(BRK-A 를 원화로)은 글씨를 줄여 단추를 밀어내지 않는다", () => {
    const { unmount } = 그리기();
    expect(screen.getByText("$200.00").style.fontSize).toBe("");
    unmount();
    그리기({ showKRW: true, detail: 상세({ price: 731000.5 }) });
    const 가격 = screen.getByText("₩1,023,400,700");
    expect(가격.style.fontSize).toBe("1.5rem");
  });
  it("국내 종목엔 단추도 환율도 없다", () => {
    그리기({ market: "KR", sym: "005930", isKR: true, detail: 상세({ symbol: "005930", price: 55000 }) });
    expect(screen.queryByRole("button", { name: /원화환산/ })).toBeNull();
    expect(screen.queryByTestId("환율")).toBeNull();
  });
});

describe("실시간합치기 — 같은 값이면 새 객체를 안 만든다", () => {
  it("값이 같으면 앞의 것 그대로(받는 쪽이 다시 안 그린다)", () => {
    const 앞 = { sym: "A", price: 1, change: 0, change_rate: 0 };
    expect(실시간합치기(앞, { sym: "A", price: 1, change: 0, change_rate: 0 })).toBe(앞);
  });
  it("값이 바뀌거나 종목이 바뀌면 새 것", () => {
    const 앞 = { sym: "A", price: 1 };
    expect(실시간합치기(앞, { sym: "A", price: 2 })).not.toBe(앞);
    expect(실시간합치기(앞, { sym: "B", price: 1 })).not.toBe(앞);
    expect(실시간합치기(null, { sym: "A", price: 1 })).toEqual({ sym: "A", price: 1 });
  });
});

describe("실시간 값", () => {
  const 흘리기 = (값: Record<string, unknown>) => act(() => { 흐름.받기?.([{ symbol: "AAPL", ...값 }]); });

  it("오면 가격·등락을 덮는다", () => {
    그리기();
    expect(screen.getByText("$200.00")).toBeInTheDocument();
    흘리기({ price: 210, change: 10, change_rate: 5 });
    expect(screen.getByText("$210.00")).toBeInTheDocument();
    expect(screen.getByText(/\+5\.00%/)).toBeInTheDocument();
  });

  it("멈춘 값(stale)이나 0 은 안 쓴다", () => {
    그리기();
    흘리기({ price: 999, change: 1, change_rate: 1, stale: true });
    흘리기({ price: 0, change: 1, change_rate: 1 });
    expect(screen.getByText("$200.00")).toBeInTheDocument();
    expect(screen.queryByText("$999.00")).toBeNull();
  });

  it("다른 종목으로 옮기면 앞 종목의 실시간 값을 안 쓴다", () => {
    const { rerender } = 그리기();
    흘리기({ price: 210, change: 10, change_rate: 5 });
    rerender(
      <가격머리 market="US" sym="MSFT" isKR={false} detail={상세({ symbol: "MSFT", price: 300 })} showKRW={false}
        setShowKRW={() => {}} exchangeRate={1400} nxt={undefined} 장세션="regular" dataUpdatedAt={0} />,
    );
    expect(screen.getByText("$300.00")).toBeInTheDocument();
    expect(screen.queryByText("$210.00")).toBeNull();
  });

  it("연결되면 본체에 알린다 — 본체가 상세를 덜 자주 묻는다", () => {
    흐름.상태 = "connected";
    const on실시간 = vi.fn();
    그리기({ on실시간 });
    expect(on실시간).toHaveBeenLastCalledWith(true);
  });
});
