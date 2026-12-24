/**
 * 미국 종목 백테스트 — 환율 반영 원화(사용자: "미국종목백테스트 금액은 환율을 반영해 원화로 적어줘").
 *
 * 서버가 자산 곡선을 그날 환율로 원화로 바꿔 준다(fx). 화면은 금액을 원으로 적고, 수익률·낙폭에 환율이 들어 있다는 것과
 * 원/달러가 얼마나 움직였는지를 숫자 곁에 적는다. 거래 가격은 종목 값이라 '$'. 환율을 못 받았으면(currency USD) 금액을
 * '$' 로 적고 그렇다고 말한다.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import 단일결과화면, { 금액돈, 금액글, 환율글, 환율안내 } from "../SingleResult";
import 유니버스결과화면 from "../UniverseResult";
import type { 단일결과, 유니버스결과 } from "@/api/stocks";

const 결과 = (덧: Partial<단일결과> = {}): 단일결과 => ({
  start_date: "2024-01-02", end_date: "2025-01-02", years: 1, total_return: 12.3, annual_return: 12.2, mdd: 8.1,
  sharpe_ratio: 0.9, win_rate: 100, total_trades: 1, cost_rate: null, risk_free_rate: 0,
  equity_curve: [{ date: "2024-01-02", value: 10_000_000 }, { date: "2025-01-02", value: 11_230_000 }],
  trades: [{ type: "만기청산", entry_date: "2024-01-02", exit_date: "2025-01-02", entry_price: 185.64,
             exit_price: 243.85, pnl_rate: 31.4, net_pnl_rate: 31.4, shares: 38 } as never],
  buy_and_hold: null,
  ...덧,
});

const 그리기 = (r: 단일결과) => render(
  <단일결과화면 r={r} 돌린자본={10_000_000} 요청시작="2024-01-02" 공유하기={vi.fn()} 저장하기={vi.fn()} 내보내기={vi.fn()} />,
);

describe("글귀", () => {
  it("금액의 돈 — 환율을 못 받은 미국 종목만 달러", () => {
    expect(금액돈({ currency: "USD" })).toBe("USD");
    expect(금액돈({ currency: "KRW" })).toBe("KRW");
    expect(금액돈({})).toBe("KRW");
    expect(금액글(1_234_567, "KRW")).toBe("123.5만원");
    expect(금액글(1_234_567.4, "USD")).toBe("$1,234,567");
  });

  it("원/달러가 얼마나 움직였나", () => {
    expect(환율글({ start: 1380.5, end: 1452.1 })).toBe("1,380.5원 → 1,452.1원(+5.2%)");
    expect(환율글({ start: 1400, end: 1330 })).toBe("1,400원 → 1,330원(-5.0%)");
  });

  it("안내 — 원화로 바꿨으면 그렇다고, 못 받았으면 달러라고, 국내는 없음", () => {
    const { container, rerender } = render(<환율안내 r={{ fx: { pair: "USD/KRW", start: 1300, end: 1450 } }} />);
    expect(container.textContent).toContain("미국 종목이라 그날 환율로 원화로 바꿔 적었어요 · 원/달러 1,300원 → 1,450원(+11.5%)");
    expect(container.textContent).toContain("수익률·낙폭에 환율 변화가 들어 있어요");
    rerender(<환율안내 r={{ currency: "USD" }} />);
    expect(container.textContent).toBe("환율을 못 받아 금액을 달러로 적었어요");
    rerender(<환율안내 r={{}} />);
    expect(container.textContent).toBe("");
  });
});

describe("단일 종목 결과", () => {
  it("미국 종목 — 성과 곁에 환율 안내, 금액은 원, 거래 가격은 달러", async () => {
    그리기(결과({ currency: "KRW", fx: { pair: "USD/KRW", start: 1300, end: 1450 } }));
    expect(screen.getAllByText(/미국 종목이라 그날 환율로 원화로 바꿔 적었어요/).length).toBeGreaterThan(0);
    expect(screen.getByText(`초기자본 ${금액글(10_000_000, "KRW")}`)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "거래" }));
    const 거래 = screen.getByRole("tabpanel");
    expect(within(거래).getByText(/\$185\.64 → \$243\.85/)).toBeInTheDocument();
  });

  it("환율을 못 받았으면 금액을 달러로 적고 그렇다고", () => {
    그리기(결과({ currency: "USD" }));
    expect(screen.getAllByText("환율을 못 받아 금액을 달러로 적었어요").length).toBeGreaterThan(0);
    expect(screen.getByText("초기자본 $10,000,000")).toBeInTheDocument();
  });

  it("국내 종목 — 안내 없이 원, 가격에 '$' 없음", async () => {
    그리기(결과({ trades: [{ type: "만기청산", entry_date: "2024-01-02", exit_date: "2025-01-02", entry_price: 71200,
                              exit_price: 80000, pnl_rate: 12.4, net_pnl_rate: 12.4, shares: 133 } as never] }));
    expect(screen.queryByText(/환율/)).toBeNull();
    expect(screen.getByText(`초기자본 ${금액글(10_000_000, "KRW")}`)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "거래" }));
    expect(within(screen.getByRole("tabpanel")).getByText(/71,200 → 80,000/)).toBeInTheDocument();
    expect(within(screen.getByRole("tabpanel")).queryByText(/\$/)).toBeNull();
  });
});

describe("유니버스 결과", () => {
  const 유니 = (덧: Partial<유니버스결과> = {}): 유니버스결과 => ({
    universe: "SP500", total_symbols: 2, tested: 2, all_returns: [12.3, -3.1],
    results: [{ symbol: "AAPL", name: "애플", market: "US", total_return: 12.3, annual_return: 12.2, mdd: 8.1,
                sharpe_ratio: 0.9, win_rate: 100, total_trades: 1, profit_factor: null } as never],
    ...덧,
  });
  const 그리기유니 = (r: 유니버스결과) => render(
    <유니버스결과화면 r={r} 처음기준="total_return" 공유하기={vi.fn()} 저장하기={vi.fn()} 자세히={vi.fn()} />);

  it("미국 목록이면 원화로 잰 것이라고", () => {
    그리기유니(유니({ currency: "KRW", fx: { pair: "USD/KRW", start: 1300, end: 1450 } }));
    expect(screen.getByText(/미국 종목이라 그날 환율로 원화로 바꿔 적었어요 · 원\/달러 1,300원 → 1,450원/)).toBeInTheDocument();
  });

  it("국내 목록이면 없다", () => {
    그리기유니(유니({ universe: "KR_TOP" }));
    expect(screen.queryByText(/환율/)).toBeNull();
  });
});
