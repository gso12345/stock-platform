/**
 * 종목 상세가 값을 적는 규칙(utils/stockFormat) — 같은 값이 화면마다 다르게 적히지 않게.
 */
import { describe, it, expect } from "vitest";
import {
  원화인가, 환산값, 가격글, 배수글, 지표글, 돈이름, 전일대비색,
  등급한글, 등급쪽, 의견변화, 합의이름, 합의쪽, 합의점수,
} from "@/utils/stockFormat";

const 국내 = { isKR: true };
const 미국 = { isKR: false };
const 미국원화 = { isKR: false, 원화로: true, 환율: 1400 };

describe("돈이름 — 해외 회사가 장부에 쓰는 돈", () => {
  it("우리말로, 모르는 코드는 그대로", () => {
    expect(돈이름("TWD")).toBe("대만 달러");
    expect(돈이름("EUR")).toBe("유로");
    expect(돈이름("JPY")).toMatch(/엔/);
    expect(돈이름("XYZ")).toBe("XYZ");
    expect(돈이름("이상한 값")).toBe("이상한 값");
  });
});

describe("가격글 — 어디서나 같은 모양", () => {
  it("국내는 '₩' + 반올림한 정수", () => {
    expect(가격글(71500, 국내)).toBe("₩71,500");
    expect(가격글(71500.6, 국내)).toBe("₩71,501");
  });
  it("해외는 '$' + 소수 둘째(목표가도 자르지 않는다)", () => {
    expect(가격글(245.5, 미국)).toBe("$245.50");
    expect(가격글(1234.567, 미국)).toBe("$1,234.57");
  });
  it("원화로 보면 환율을 곱한 원", () => {
    expect(가격글(245.5, 미국원화)).toBe("₩343,700");
    expect(원화인가(미국원화)).toBe(true);
    expect(환산값(10, 미국원화)).toBe(14000);
  });
  it("환율이 0 이거나 없으면 곱하지 않는다(₩0 이 되지 않게)", () => {
    expect(환산값(10, { isKR: false, 원화로: true, 환율: 0 })).toBe(10);
    expect(환산값(10, { isKR: false, 원화로: true })).toBe(10);
  });
  it("값이 없으면 null", () => {
    expect(가격글(null, 국내)).toBeNull();
    expect(가격글(undefined, 미국)).toBeNull();
    expect(가격글(NaN, 미국)).toBeNull();
  });
});

describe("지표글 — 퀀트 세부 지표", () => {
  it("서버가 준 긴 소수를 그대로 적지 않는다", () => {
    expect(지표글(2.211828, "배")).toBe("2.21배");
    expect(지표글(3.0842168, "배")).toBe("3.08배");
    expect(지표글(18.97, "배")).toBe("18.97배");
    expect(지표글(92.543, "%")).toBe("92.54%");
    expect(지표글(41.3, "%")).toBe("41.3%");
    expect(지표글(1100, "%")).toBe("1100%");
  });
});

describe("배수글 — 소수 둘째 + '배'", () => {
  it("PER·PBR 모두 같은 모양", () => {
    expect(배수글(12.345)).toBe("12.35배");
    expect(배수글(1.2)).toBe("1.20배");
    expect(배수글(null)).toBeNull();
    expect(배수글(Infinity)).toBeNull();
  });
});

describe("전일대비색 — 고가·저가를 전일 종가와 견준다", () => {
  const 색 = { 오름: "오름", 내림: "내림" };
  it("높으면 오름, 낮으면 내림, 같으면 글자색(undefined)", () => {
    expect(전일대비색(110, 100, 색)).toBe("오름");
    expect(전일대비색(90, 100, 색)).toBe("내림");
    expect(전일대비색(100, 100, 색)).toBeUndefined();
  });
  it("전일 종가를 모르면 칠하지 않는다", () => {
    expect(전일대비색(110, null, 색)).toBeUndefined();
    expect(전일대비색(110, 0, 색)).toBeUndefined();
    expect(전일대비색(null, 100, 색)).toBeUndefined();
  });
});

describe("증권사 등급 — 한국어로", () => {
  it("영어 등급을 바꾼다(대소문자·띄어쓰기 무관)", () => {
    expect(등급한글("Overweight")).toBe("비중확대");
    expect(등급한글("Market Perform")).toBe("시장수익률");
    expect(등급한글("market  perform")).toBe("시장수익률");
    expect(등급한글("Strong Buy")).toBe("강력매수");
    expect(등급한글("Underweight")).toBe("비중축소");
  });
  it("모르는 등급(국내 증권사 한글 등)은 그대로, 빈 것은 빈 글", () => {
    expect(등급한글("Trading Buy")).toBe("Trading Buy");
    expect(등급한글("매수")).toBe("매수");
    expect(등급한글("")).toBe("");
    expect(등급한글(null)).toBe("");
  });
  it("쪽 — 매수 1, 가운데 0, 매도 -1", () => {
    expect(등급쪽("Buy")).toBe(1);
    expect(등급쪽("Outperform")).toBe(1);
    expect(등급쪽("Overweight")).toBe(1);
    expect(등급쪽("Hold")).toBe(0);
    expect(등급쪽("Equal-Weight")).toBe(0);
    expect(등급쪽("Market Perform")).toBe(0);
    // 'under' 가 먼저 — 'perform'·'weight' 에 속으면 가운데가 된다
    expect(등급쪽("Underweight")).toBe(-1);
    expect(등급쪽("Underperform")).toBe(-1);
    expect(등급쪽("Sell")).toBe(-1);
    expect(등급쪽("")).toBeNull();
    expect(등급쪽("???")).toBeNull();
  });
});

describe("리포트 액션 — 등급 변화와 목표가 변화를 함께", () => {
  it("등급을 올렸으면 목표가가 그대로여도 '등급↑'(예전엔 '유지')", () => {
    expect(의견변화("up", "Maintains")).toEqual({ 글: "등급↑", 쪽: 1 });
  });
  it("등급·목표가 둘 다", () => {
    expect(의견변화("down", "Lowers")).toEqual({ 글: "등급↓ · 목표가↓", 쪽: -1 });
    expect(의견변화("up", "Raises")).toEqual({ 글: "등급↑ · 목표가↑", 쪽: 1 });
  });
  it("등급은 그대로인데 목표가만 내렸으면 내림 쪽이다", () => {
    /* 쪽이 색을 고른다 — 목표가를 내린 리포트가 오름 색으로 칠해지면 반대로 읽힌다 */
    expect(의견변화("main", "Lowers")).toEqual({ 글: "목표가↓", 쪽: -1 });
    expect(의견변화("reit", "Lowers")).toEqual({ 글: "목표가↓", 쪽: -1 });
  });
  it("원문 코드(reit·main)를 그대로 내보내지 않는다", () => {
    expect(의견변화("reit", "")).toEqual({ 글: "재확인", 쪽: 0 });
    expect(의견변화("main", "Maintains")).toEqual({ 글: "유지", 쪽: 0 });
    expect(의견변화("main", "Raises")).toEqual({ 글: "목표가↑", 쪽: 1 });
    expect(의견변화("init", "")).toEqual({ 글: "신규", 쪽: 0 });
    expect(의견변화("", "Announces")).toEqual({ 글: "목표가 제시", 쪽: 0 });
    expect(의견변화("weird", "")).toEqual({ 글: "—", 쪽: 0 });
  });
});

describe("투자의견 합의 — 글자와 색이 같은 경계", () => {
  it("3.5~4점은 '매수' 이고 매수 쪽이다(예전 머리 줄은 노랑)", () => {
    expect(합의이름(3.7)).toBe("매수");
    expect(합의쪽(3.7)).toBe(1);
  });
  it("2.5~3점은 '보유' 이고 가운데다(예전 머리 줄은 빨강)", () => {
    expect(합의이름(2.7)).toBe("보유");
    expect(합의쪽(2.7)).toBe(0);
  });
  it("경계값", () => {
    expect([4.5, 3.5, 2.5, 1.5, 1.49].map(합의이름)).toEqual(["강력매수", "매수", "보유", "매도", "강력매도"]);
    expect([3.5, 3.49, 2.5, 2.49].map(합의쪽)).toEqual([1, 0, 0, -1]);
    expect(합의이름(null)).toBeNull();
    expect(합의쪽(undefined)).toBeNull();
  });
  it("분포 → 평균", () => {
    expect(합의점수({ strong_buy: 1, buy: 1, hold: 0, sell: 0, strong_sell: 0 })).toEqual({ 점수: 4.5, 표수: 2 });
    // 강력매도는 1점 — 0점으로 셈하면 매도 쪽 평균이 1 아래로 내려간다
    expect(합의점수({ strong_buy: 0, buy: 0, hold: 0, sell: 0, strong_sell: 3 })).toEqual({ 점수: 1, 표수: 3 });
    expect(합의점수({ strong_buy: 0, buy: 0, hold: 1, sell: 1, strong_sell: 1 })).toEqual({ 점수: 2, 표수: 3 });
    expect(합의점수(null)).toEqual({ 점수: null, 표수: 0 });
    expect(합의점수({ strong_buy: 0, buy: 0, hold: 0, sell: 0, strong_sell: 0 })).toEqual({ 점수: null, 표수: 0 });
  });
});
