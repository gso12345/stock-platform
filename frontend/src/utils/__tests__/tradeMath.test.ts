/**
 * 사고팔기 미리 셈 — 서버(backend/app/services/portfolio/trades.py)와 같은 숫자가 나와야 한다.
 * 같은 예를 서버 시험(test_trades.py)에서도 쓴다.
 */
import { describe, it, expect } from "vitest";
import { 팔면, 사면, 남은공제 } from "../tradeMath";

const 원화 = { shares: 10, avgPrice: 70_000, currency: "KRW" as const };
const 달러 = { shares: 10, avgPrice: 100, inputExchangeRate: 1_300, currency: "USD" as const };

describe("팔면", () => {
  it("원화 — 판 돈에서 평단과 수수료를 뺀다", () => {
    expect(팔면(원화, 4, 80_000, null, 1_000)).toEqual({ 실현: 39_000, 남은수: 6 });
  });
  it("달러 — 판 날 환율로 받고 산 때 환율로 낸 것을 뺀다", () => {
    expect(팔면(달러, 5, 120, 1_400, 1).실현).toBe(840_000 - 650_000 - 1_400);
  });
  it("산 때 환율을 모르면 판 날 환율로(환차익 0)", () => {
    expect(팔면({ ...달러, inputExchangeRate: null }, 5, 120, 1_400).실현).toBe(5 * 20 * 1_400);
  });
  it("원화 종목에 환율을 줘도 안 쓴다", () => {
    expect(팔면(원화, 1, 80_000, 1_400).실현).toBe(10_000);
  });
  it("다 팔면 0 — 부동소수 찌꺼기도", () => {
    expect(팔면({ ...원화, shares: 0.3 }, 0.1 + 0.2, 1).남은수).toBe(0);
    // 0.1 + 0.2 주를 갖고 0.3 주를 팔면 5.6e-17 주가 남는다 — 그건 0 주다
    expect(팔면({ ...원화, shares: 0.1 + 0.2 }, 0.3, 1).남은수).toBe(0);
  });
});

describe("사면", () => {
  it("원화 평단은 수수료까지 섞는다", () => {
    expect(사면(원화, 10, 90_000, null, 2_000)).toEqual({ 새수: 20, 새평단: (700_000 + 900_000 + 2_000) / 20, 새환율: null });
  });
  it("달러 매수 환율은 들인 돈으로 가중", () => {
    const r = 사면(달러, 10, 120, 1_400);
    expect(r.새평단).toBe(110);
    expect(r.새환율).toBe(Math.round(((1_000 * 1_300 + 1_200 * 1_400) / 2_200) * 10_000) / 10_000);
  });
  it("예전 매수 환율이 없으면 이번 환율", () => {
    expect(사면({ ...달러, inputExchangeRate: null }, 10, 100, 1_400).새환율).toBe(1_400);
  });
});

describe("남은 공제", () => {
  it("공제에서 해외 이익을 뺀 것 — 손실이면 공제가 다 남는다", () => {
    expect(남은공제(1_000_000, 2_500_000)).toBe(1_500_000);
    expect(남은공제(3_000_000, 2_500_000)).toBe(0);
    expect(남은공제(-500_000, 2_500_000)).toBe(2_500_000);
  });
});
