/**
 * 재무 탭 표·그래프의 값(utils/재무표) — 지표 이력(야후)·재무제표(DART/FMP)·컨센서스를 한 표로 맞춘다.
 */
import { describe, it, expect } from "vitest";
import { 재무표만들기, 다음해EPS } from "@/utils/재무표";

const 이력 = {
  annual: [{ period: "2023-12-31", revenue: 100, per: 10 }, { period: "2024-12-31", revenue: 120, per: 12 }],
  quarterly: [{ period: "2025-03-31", revenue: 30 }],
};
const 재무 = {
  annual: [{ period: "2022", revenue: 90, op_income: 9 }, { period: "2024", op_income: 15 }],
  quarterly: [{ period: "2025Q1", revenue: 31 }],
};
const 전망 = [{ period: "2025", type: "forecast", eps_est: 7, revenue_est: 140 }, { period: "2026", type: "forecast", eps_est: 9 }];

describe("재무표만들기", () => {
  it("연간 — 야후 해 ∪ DART 해, 같은 이름표로 줄인다(같은 해가 두 열로 서지 않게)", () => {
    const t = 재무표만들기(이력, 재무, 전망, "annual");
    expect(t.mhYears).toEqual(["2022", "2023", "2024"]);
  });
  it("연간엔 컨센서스 해(…E)를 실적 옆에", () => {
    expect(재무표만들기(이력, 재무, 전망, "annual").allYears).toEqual(["2022", "2023", "2024", "2025E", "2026E"]);
  });
  it("실적이 이미 있는 해의 추정치는 '…E' 열로 또 세우지 않는다", () => {
    /* 연초에는 지난해 컨센서스가 아직 남아 있다 — 2024 실적 옆에 2024E 가 또 서면 같은 해가 두 열이 된다 */
    const 늦은전망 = [{ period: "2024", type: "forecast", eps_est: 5 }, ...전망];
    expect(재무표만들기(이력, 재무, 늦은전망, "annual").allYears).toEqual(["2022", "2023", "2024", "2025E", "2026E"]);
  });
  it("분기엔 컨센서스를 안 붙인다(연간으로만 온다)", () => {
    expect(재무표만들기(이력, 재무, 전망, "quarterly").allYears.some((y) => y.endsWith("E"))).toBe(false);
  });
  it("분기는 야후가 있으면 DART 를 섞지 않는다(분기 개념이 달라 열이 어긋난다)", () => {
    expect(재무표만들기(이력, 재무, 전망, "quarterly").mhYears).toEqual(["2025-03"]);
  });
  it("분기도 야후가 비었으면 DART 로", () => {
    expect(재무표만들기({ annual: [], quarterly: [] }, 재무, null, "quarterly").mhYears).toEqual(["2025Q1"]);
  });
  it("야후가 못 준 칸은 DART 로 메운다", () => {
    const t = 재무표만들기(이력, 재무, 전망, "annual");
    expect(t.getVal("revenue", "2024")).toBe(120);    // 야후
    expect(t.getVal("op_income", "2024")).toBe(15);   // DART
    expect(t.getVal("revenue", "2022")).toBe(90);     // DART 에만 있는 해
    expect(t.getVal("revenue", "2019")).toBeNull();
  });
  it("추정 해는 _est 이름으로 읽는다", () => {
    const t = 재무표만들기(이력, 재무, 전망, "annual");
    expect(t.getVal("revenue", "2025E")).toBe(140);
    expect(t.getVal("eps", "2026E")).toBe(9);
    expect(t.getVal("per", "2025E")).toBeNull();       // 배수는 추정치가 없다
    expect(t.getVal("eps", "2030E")).toBeNull();
  });
  it("값이 하나도 없는 이력 행은 버린다", () => {
    const t = 재무표만들기({ annual: [{ period: "2024" }] }, null, null, "annual");
    expect(t.mh).toHaveLength(0);
  });
});

describe("다음해EPS", () => {
  it("가장 가까운 해의 추정 EPS", () => {
    expect(다음해EPS([{ period: "2027", type: "forecast", eps_est: 9 }, { period: "2026", type: "forecast", eps_est: 7 }])).toBe(7);
  });
  it("추정이 아니거나 없으면 null", () => {
    expect(다음해EPS([{ period: "2026", type: "actual", eps_est: 7 }])).toBeNull();
    expect(다음해EPS(null)).toBeNull();
  });
});
