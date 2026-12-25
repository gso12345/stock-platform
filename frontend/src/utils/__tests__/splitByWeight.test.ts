/**
 * 넣을 돈을 비중대로 나누기 — 투자 대가의 포트폴리오와 피드에 공유된 포트폴리오(비중만)를 내 포트폴리오에 담을 때.
 */
import { describe, it, expect } from "vitest";
import { 금액나누기, 담을줄, 원글, 주식수글, type 비중종목 } from "../splitByWeight";

const 종목 = (symbol: string, weight: number, market = "US"): 비중종목 => ({ symbol, market, name: symbol, weight });

describe("금액나누기 — 넣을 돈을 비중대로, 오늘 시세로", () => {
  const 고른것 = [종목("AAPL", 40), 종목("AXP", 20), 종목("BAC", 10), 종목("SPY", 3, "ETF")];
  const 시세 = new Map([["AAPL", 200], ["AXP", 300], ["BAC", 40]]);

  it("시세가 있는 것끼리 비중을 다시 나눈다 — 넷째 자리에서 버려 넣을 돈을 넘지 않는다", () => {
    const { 줄, 뺀것 } = 금액나누기(고른것, 시세, 7000);
    // AAPL 40 · AXP 20 · BAC 10 (SPY 는 시세 없음) → 4/7 · 2/7 · 1/7
    expect(줄.map((x) => [x.symbol, x.shares])).toEqual([["AAPL", 20], ["AXP", 6.6666], ["BAC", 25]]);
    expect(뺀것).toEqual(["SPY"]);
    expect(줄.reduce((s, x) => s + x.달러, 0)).toBeLessThanOrEqual(7000);
  });

  it("너무 적어 0주가 되는 것은 뺀다 · 돈이 0 이면 다 뺀다", () => {
    const 비싼 = new Map([["AAPL", 200], ["AXP", 1e9], ["BAC", 40]]);
    expect(금액나누기(고른것, 비싼, 70).뺀것).toEqual(["SPY", "AXP"]);
    expect(금액나누기(고른것, 시세, 0)).toEqual({ 줄: [], 뺀것: ["AAPL", "AXP", "BAC", "SPY"] });
  });

  it("국내 종목은 원화 시세를 오늘 환율로 — 해외와 섞여 있어도 비중대로 나뉜다", () => {
    const 섞인 = [종목("005930", 0.5, "KR"), 종목("AAPL", 0.5)];
    const 둘 = new Map([["005930", 70_000], ["AAPL", 200]]);
    const { 줄, 뺀것 } = 금액나누기(섞인, 둘, 10_000, 1400);       // 한쪽에 $5,000 = 700만 원
    expect(뺀것).toEqual([]);
    expect(줄.map((x) => [x.symbol, x.shares, x.price, Math.round(x.달러)])).toEqual([
      ["005930", 100, 70_000, 5000], ["AAPL", 25, 200, 5000],
    ]);
  });

  it("환율을 모르면 국내 종목은 뺀다 — 원을 달러로 읽어 한 주도 못 사게 되지 않는다", () => {
    const { 줄, 뺀것 } = 금액나누기([종목("005930", 0.5, "KR"), 종목("AAPL", 0.5)],
      new Map([["005930", 70_000], ["AAPL", 200]]), 1000, 0);
    expect(뺀것).toEqual(["005930"]);
    expect(줄.map((x) => [x.symbol, x.shares])).toEqual([["AAPL", 5]]);
  });

  it("비중을 모르면(모두 0) 고른 것끼리 똑같이", () => {
    const { 줄 } = 금액나누기([종목("A", 0), 종목("B", 0)], new Map([["A", 10], ["B", 20]]), 200);
    expect(줄.map((x) => x.shares)).toEqual([10, 5]);
  });
});

describe("담을줄 — 고른 통화로 서버에 보낼 한 줄", () => {
  const 해외 = { symbol: "AAPL", market: "US", name: "애플", shares: 1.5, price: 201.37, 달러: 302.055 };

  it("원화 — 평단을 원(시세 × 환율, 원 단위 반올림)으로, 매수 환율 없이", () => {
    expect(담을줄(해외, "KRW", 1387.6)).toEqual({
      symbol: "AAPL", market: "US", name: "애플", shares: 1.5, avg_price: 279421, currency: "KRW", input_exchange_rate: null,
    });
  });

  it("달러 — 평단은 달러 그대로, 매수 환율은 오늘 환율(모르면 비움)", () => {
    expect(담을줄(해외, "USD", 1387.6)).toMatchObject({ avg_price: 201.37, currency: "USD", input_exchange_rate: 1387.6 });
    expect(담을줄(해외, "USD", 0)).toMatchObject({ currency: "USD", input_exchange_rate: null });
  });

  it("국내 종목은 달러를 골라도 원화 — 국내 주식에 달러 평단은 없다", () => {
    const 국내 = { symbol: "005930", market: "KR", name: "삼성전자", shares: 10, price: 70_000, 달러: 500 };
    for (const 통화 of ["KRW", "USD"] as const) {
      expect(담을줄(국내, 통화, 1400)).toEqual({
        symbol: "005930", market: "KR", name: "삼성전자", shares: 10, avg_price: 70_000, currency: "KRW", input_exchange_rate: null,
      });
    }
  });
});

it("글 — 주식 수는 소수 넷째 자리까지, 원은 천 단위 쉼표", () => {
  expect(주식수글(1234.56789)).toBe("1,234.5679");
  expect(주식수글(10)).toBe("10");
  expect(원글(1234567.8)).toBe("1,234,568원");
});
