/**
 * 글에 붙은 포트폴리오의 종목별 비중 — 피드 목록의 색 띠와 글을 연 화면의 원 그래프가 같은 셈을 쓴다. 목록에서는 53% 인데
 * 글을 열면 48% 면 둘 중 하나는 틀린 것이 된다.
 */
import { describe, it, expect } from "vitest";
import { 종목별비중, type 공유종목 } from "../sharedPortfolioWeights";

const 종목 = (symbol: string, weight: number | null | undefined, o: Partial<공유종목> = {}): 공유종목 =>
  ({ symbol, market: "KR", name: symbol, weight, ...o });
const 비중표 = (r: ReturnType<typeof 종목별비중>) => Object.fromEntries(r.map((x) => [x.symbol, +x.비중.toFixed(4)]));

describe("종목별비중", () => {
  it("큰 것부터", () => {
    expect(종목별비중([종목("A", 0.25), 종목("B", 0.75)]).map((x) => x.symbol)).toEqual(["B", "A"]);
  });

  it("다 더하면 1 — 서버가 반올림해 준 몫이 모자라거나 남아도 띠가 끝까지 찬다", () => {
    const r = 종목별비중([종목("A", 0.333), 종목("B", 0.333), 종목("C", 0.333)]);
    expect(r.reduce((s, x) => s + x.비중, 0)).toBeCloseTo(1, 10);
    expect(비중표(종목별비중([종목("A", 0.3), 종목("B", 0.1)]))).toEqual({ A: 0.75, B: 0.25 });
  });

  it("같은 종목이 여러 줄이면 합친다", () => {
    expect(비중표(종목별비중([종목("A", 0.25), 종목("B", 0.25), 종목("A", 0.5)]))).toEqual({ A: 0.75, B: 0.25 });
  });

  it("몫이 없거나 0 이거나 숫자가 아니면 뺀다 — 하나도 안 남으면 빈 목록", () => {
    expect(종목별비중([종목("A", 0), 종목("B", null), 종목("C", undefined), 종목("D", Number.NaN), 종목("E", -1), 종목("F", 1)])
      .map((x) => x.symbol)).toEqual(["F"]);
    expect(종목별비중([종목("A", 0)])).toEqual([]);
    expect(종목별비중([])).toEqual([]);
    expect(종목별비중(null)).toEqual([]);
    expect(종목별비중(undefined)).toEqual([]);
  });

  it("이름이 없으면 심볼로, 심볼이 없는 줄은 건너뛴다", () => {
    expect(종목별비중([종목("X", 0.5, { name: "" }), 종목("", 0.5)])).toEqual([{ symbol: "X", market: "KR", name: "X", 비중: 1 }]);
  });
});
