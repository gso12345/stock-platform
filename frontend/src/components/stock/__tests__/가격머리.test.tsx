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
import 가격머리, { 실시간합치기, 보합인가 } from "@/components/stock/가격머리";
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
