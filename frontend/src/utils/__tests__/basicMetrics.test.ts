/**
 * 기본 지표(utils/basicMetrics) — detail → fundamentals → 지표 이력 순으로 메우기, 더 찾을지 말지.
 */
import { describe, it, expect } from "vitest";
import { 유효, 최근행, 기본지표채우기, 더찾을까 } from "@/utils/basicMetrics";

describe("유효 — 0 도 없음", () => {
  it("0·NaN·글자는 없음, 음수는 있음", () => {
    expect(유효(0)).toBeNull();
    expect(유효(NaN)).toBeNull();
    expect(유효("12")).toBeNull();
    expect(유효(-3.2)).toBe(-3.2);
    expect(유효(12)).toBe(12);
  });
});

describe("최근행", () => {
  it("값이 있는 가장 최근 기간", () => {
    expect(최근행([
      { period: "2023-12-31", per: 10 },
      { period: "2025-12-31" },                 // 값이 하나도 없다 — 건너뛴다
      { period: "2024-12-31", per: 12 },
    ])).toEqual({ period: "2024-12-31", per: 12 });
    expect(최근행(undefined)).toEqual({});
  });
});

describe("기본지표채우기 — 세 출처를 차례로", () => {
  it("detail 이 0 을 주면 뒤의 출처가 이긴다(예전엔 'EPS 0원')", () => {
    const 값 = 기본지표채우기({ eps: 0, per: 0 }, { eps: 5240 }, { annual: [{ period: "2024", per: 11.2 }] });
    expect(값.eps).toBe(5240);
    expect(값.per).toBe(11.2);
  });
  it("detail 값이 있으면 그것", () => {
    expect(기본지표채우기({ per: 9.9 }, { per: 20 }, null).per).toBe(9.9);
  });
  it("지표 이력은 연간 최근값 — 분기를 골라도 통계의 PER 이 바뀌지 않는다", () => {
    const 이력 = { annual: [{ period: "2024-12-31", per: 12 }], quarterly: [{ period: "2025-06-30", per: 30 }] };
    expect(기본지표채우기({}, {}, 이력).per).toBe(12);
    // 연간이 없으면 분기
    expect(기본지표채우기({}, {}, { quarterly: [{ period: "2025-06-30", per: 30 }] }).per).toBe(30);
  });
  it("마진·부채비율은 0 이 실제 값일 수 있다 — 그대로 둔다", () => {
    const 값 = 기본지표채우기({ op_margin: 0, debt_ratio: 0 }, { op_margin: 12 }, null);
    expect(값.op_margin).toBe(0);
    expect(값.debt_ratio).toBe(0);
  });
  it("시가총액·52주·배당수익률 — 시세 답이 비워 보낸 해외 회사(TSMC)는 지표 답의 것", () => {
    const 지표 = { market_cap: 1.77e12, week52_high: 380, week52_low: 190, dividend_yield: 1.13 };
    expect(기본지표채우기({ price: 341.76, market_cap: null, week52_high: null }, 지표, null)).toMatchObject(지표);
    expect(기본지표채우기({ market_cap: 0 }, null, null).market_cap).toBeNull();      // 0 은 '모른다'
    expect(기본지표채우기({ market_cap: 2e12, week52_high: 400, week52_low: 200, dividend_yield: 0 }, 지표, null))
      .toMatchObject({ market_cap: 2e12, week52_high: 400, week52_low: 200, dividend_yield: 0 });   // 배당 0 은 '배당 없음'
  });
  it("선행 PER 이 없으면 현재가 ÷ 다음 해 EPS 추정치로 어림한다(흑자일 때만)", () => {
    expect(기본지표채우기({ price: 100 }, {}, null, 8).forward_per).toBe(12.5);
    expect(기본지표채우기({ price: 100 }, {}, null, -5).forward_per).toBeNull();
    expect(기본지표채우기({ price: 100, forward_per: 9 }, {}, null, 8).forward_per).toBe(9);
  });
});

describe("더찾을까 — 헛걸음 막기", () => {
  it("ETF 는 PER·EPS 가 원래 없다 — 찾지 않는다", () => {
    expect(더찾을까({ eps: null, per: null }, true)).toBe(false);
  });
  it("EPS 를 모르면 찾는다", () => {
    expect(더찾을까({ eps: null, per: 10 }, false)).toBe(true);
    expect(더찾을까({ eps: 0, per: 10 }, false)).toBe(true);
  });
  it("흑자인데 PER 이 없으면 찾는다", () => {
    expect(더찾을까({ eps: 500, per: null }, false)).toBe(true);
  });
  it("적자 기업은 PER 이 원래 없다 — 찾지 않는다", () => {
    expect(더찾을까({ eps: -300, per: null }, false)).toBe(false);
  });
  it("다 있으면 찾지 않는다", () => {
    expect(더찾을까({ eps: 500, per: 12 }, false)).toBe(false);
    expect(더찾을까(null, false)).toBe(false);
  });
});
