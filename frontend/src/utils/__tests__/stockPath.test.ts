/**
 * 종목 주소(utils/stockPath) — 서버와 같은 꼴만 링크로 만든다.
 */
import { describe, it, expect } from "vitest";
import { 종목꼴, 올바른종목인가, 종목주소 } from "@/utils/stockPath";

describe("종목꼴 — 서버(_SYMBOL_PATTERN)와 같은 꼴", () => {
  it.each(["005930", "005930.KS", "247540.KQ", "0193W0", "AAPL", "BRK-B", "BRK.B", "A"])("%s 는 된다", (s) => {
    expect(종목꼴.test(s)).toBe(true);
  });
  it.each(["", ".", "..", "-", ".AAPL", "AAPL/../x", "<script>", "AB CD", "A".repeat(21), "aapl"])("%s 는 안 된다", (s) => {
    expect(종목꼴.test(s)).toBe(false);
  });
  it("소문자는 대문자로 바꿔 본다", () => {
    expect(올바른종목인가("aapl")).toBe(true);
    expect(올바른종목인가(" 005930 ")).toBe(true);
    expect(올바른종목인가(null)).toBe(false);
  });
});

describe("종목주소", () => {
  it("시장·기호를 대문자로 맞춰 주소를 만든다", () => {
    expect(종목주소("kr", "005930")).toBe("/stocks/KR/005930");
    expect(종목주소("US", "brk.b")).toBe("/stocks/US/BRK.B");
    expect(종목주소("ETF", "SPY")).toBe("/stocks/ETF/SPY");
  });
  it("모르는 시장·이상한 기호는 링크를 안 만든다(null)", () => {
    expect(종목주소("JP", "7203")).toBeNull();
    expect(종목주소("US", "../../admin")).toBeNull();
    expect(종목주소("US", "AAPL?x=1")).toBeNull();
    expect(종목주소("US", "")).toBeNull();
    expect(종목주소(undefined, "AAPL")).toBeNull();
  });
});
