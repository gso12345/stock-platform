/**
 * 재무 탭 표·그래프의 값(utils/financialTable) — 지표 이력(야후)·재무제표(DART/FMP)·컨센서스를 한 표로 맞춘다.
 */
import { describe, it, expect } from "vitest";
import { 재무표만들기, 다음해EPS, 해고르기, 전체범위 } from "@/utils/financialTable";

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
  it("값이 하나도 없는 해는 열을 세우지 않는다 — 야후가 가장 오래된 해를 빈 채로 준다(애플 2022)", () => {
    const 빈해 = { annual: [{ period: "2022-09-30", revenue: null, op_income: null, source_note: "빈 줄" }, ...재무.annual.slice(1)],
      quarterly: [{ period: "2024Q4", revenue: null }, { period: "2025Q1", revenue: 0 }] };
    const 종가만 = { annual: [{ period: "2022-09-30", period_close: 138.2 }, ...이력.annual], quarterly: [] };
    expect(재무표만들기(종가만, 빈해, 전망, "annual").allYears).toEqual(["2023", "2024", "2025E", "2026E"]);
    expect(재무표만들기(종가만, 빈해, null, "quarterly").mhYears).toEqual(["2025Q1"]);   // 0 은 값이다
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

/* 사용자: "선행 PER은 과거 자료가 없는 거야? 사용자설정에서 선행PER이 안나와서 허전해" — 그때의 컨센서스는 남아 있지
   않아 그해 말 주가 ÷ 다음 해 EPS 로 셈한다. "예상 매출액나오는 건 좋은데 다른 지표는 없어서 허전해" — 예상 열의
   PER·PBR·이익률·성장률을 추정치와 지금 주가로 채운다 */
describe("선행PER — 지난 해", () => {
  const 이력2 = {
    annual: [
      { period: "2023-12-31", revenue: 1, eps: 100, per: 20, period_close: 2000 },
      { period: "2024-12-31", revenue: 1, eps: 200, per: 15 },         // 종가 없음 — PER × EPS = 3000
      { period: "2025-12-31", revenue: 1, eps: 250, period_close: 5000 },
    ],
  };
  const 전망2 = [{ period: "2026", type: "forecast", eps_est: 400 }];

  it("그해 말 주가 ÷ 다음 해 실제 EPS", () => {
    const t = 재무표만들기(이력2, null, 전망2, "annual");
    expect(t.getVal("forward_per", "2023")).toBe(10);       // 2000 ÷ 200
    expect(t.getVal("forward_per", "2024")).toBe(12);       // (15 × 200) ÷ 250
  });
  it("다음 해 실적이 아직 없으면 그해 예상 EPS 로", () => {
    expect(재무표만들기(이력2, null, 전망2, "annual").getVal("forward_per", "2025")).toBe(12.5);   // 5000 ÷ 400
  });
  it("다음 해 EPS 가 없거나 적자면 비운다", () => {
    expect(재무표만들기(이력2, null, null, "annual").getVal("forward_per", "2025")).toBeNull();
    const 적자 = { annual: [{ period: "2023", revenue: 1, eps: 1, period_close: 100 }, { period: "2024", revenue: 1, eps: -5 }] };
    expect(재무표만들기(적자, null, null, "annual").getVal("forward_per", "2023")).toBeNull();
  });
  it("서버가 준 값이 있으면 그것을 쓴다", () => {
    const 준것 = { annual: [{ period: "2024", revenue: 1, eps: 1, forward_per: 7.7, period_close: 100 }, { period: "2025", revenue: 1, eps: 2 }] };
    expect(재무표만들기(준것, null, null, "annual").getVal("forward_per", "2024")).toBe(7.7);
  });
  it("분기는 '다음 해' 가 없어 셈하지 않는다", () => {
    const 분기 = { quarterly: [{ period: "2025-03-31", revenue: 1, eps: 1, period_close: 100 }, { period: "2025-06-30", revenue: 1, eps: 2 }] };
    expect(재무표만들기(분기, null, null, "quarterly").getVal("forward_per", "2025-03")).toBeNull();
  });
});

describe("예상(E) 열 — 매출·EPS 밖의 지표", () => {
  const 이력3 = { annual: [{ period: "2025-12-31", revenue: 1000, op_income: 100, net_income: 80, eps: 50 }] };
  const 네이버 = [{
    period: "2026", type: "forecast", source: "naver", revenue_est: 1500, op_income_est: 300, net_income_est: 210,
    eps_est: 100, per_est: 8.5, pbr_est: 1.2, roe_est: 14.1, op_margin_est: 20, growth_est: 0.9,
  }];

  it("국내(네이버) — 서버가 준 추정 그대로", () => {
    const t = 재무표만들기(이력3, null, 네이버, "annual", { 현재가: 1000 });
    expect(t.getVal("op_income", "2026E")).toBe(300);
    expect(t.getVal("net_income", "2026E")).toBe(210);
    expect(t.getVal("pbr", "2026E")).toBe(1.2);            // 예상 BPS 가 없으면 네이버 PBR
    expect(t.getVal("roe", "2026E")).toBe(14.1);
    expect(t.getVal("op_margin", "2026E")).toBe(20);
  });
  it("배수는 지금 주가 ÷ 예상 EPS·BPS 가 먼저 — 위 칸 PER(선행)과 같은 값. 주가를 모를 때만 네이버 PER", () => {
    /* 네이버 PER 은 서버가 받아 둔 때의 주가로 셈한 것 — 지금 주가로 셈한 위 칸과 어긋났다 */
    expect(재무표만들기(이력3, null, 네이버, "annual", { 현재가: 1000 }).getVal("per", "2026E")).toBe(10);
    expect(재무표만들기(이력3, null, 네이버, "annual").getVal("per", "2026E")).toBe(8.5);
    const BPS있음 = [{ ...네이버[0], bps_est: 800 }];
    expect(재무표만들기(이력3, null, BPS있음, "annual", { 현재가: 1000 }).getVal("pbr", "2026E")).toBe(1.25);
    const 적자예상 = [{ ...네이버[0], eps_est: -20 }];
    expect(재무표만들기(이력3, null, 적자예상, "annual", { 현재가: 1000 }).getVal("per", "2026E")).toBeNull();
  });
  it("이익률·성장률은 추정끼리, 앞 열과 견줘 셈한다", () => {
    const t = 재무표만들기(이력3, null, 네이버, "annual", { 현재가: 1000 });
    expect(t.getVal("net_margin", "2026E")).toBe(14);      // 210 ÷ 1500
    expect(t.getVal("revenue_growth", "2026E")).toBe(50);  // 1000 → 1500
    expect(t.getVal("op_income_growth", "2026E")).toBe(200);
    expect(t.getVal("net_income_growth", "2026E")).toBe(162.5);
  });
  it("네이버 줄의 EPS 성장률은 실적과 견준다 — 야후가 같은 줄에 채운 growth_est 가 아니라", () => {
    expect(재무표만들기(이력3, null, 네이버, "annual").getVal("eps_growth", "2026E")).toBe(100);   // 50 → 100
  });
  it("해외(야후) — PER 은 지금 주가 ÷ 예상 EPS, EPS 성장률은 야후 추정", () => {
    const 야후 = [{ period: "2026", type: "forecast", eps_est: 40, revenue_est: 1100, growth_est: 0.12 }];
    const t = 재무표만들기(이력3, null, 야후, "annual", { 현재가: 1000 });
    expect(t.getVal("per", "2026E")).toBe(25);
    expect(t.getVal("forward_per", "2026E")).toBe(25);
    expect(t.getVal("eps_growth", "2026E")).toBe(12);
    expect(t.getVal("revenue_growth", "2026E")).toBe(10);
    expect(t.getVal("op_income", "2026E")).toBeNull();     // 야후는 영업이익 추정을 안 준다
    expect(t.getVal("pbr", "2026E")).toBeNull();
  });
  it("지금 주가를 모르면 배수는 비운다", () => {
    const 야후 = [{ period: "2026", type: "forecast", eps_est: 40 }];
    expect(재무표만들기(이력3, null, 야후, "annual").getVal("per", "2026E")).toBeNull();
    expect(재무표만들기(이력3, null, 야후, "annual", { 현재가: 0 }).getVal("per", "2026E")).toBeNull();
  });
  it("앞 해 예상과 견준 성장률 — 2027E 는 2026E 와", () => {
    const 두해 = [{ period: "2026", type: "forecast", revenue_est: 1500 }, { period: "2027", type: "forecast", revenue_est: 1800 }];
    expect(재무표만들기(이력3, null, 두해, "annual").getVal("revenue_growth", "2027E")).toBe(20);
  });
});

describe("해고르기 — 재무제표 연도 설정", () => {
  const 해들 = ["2021", "2022", "2023", "2024", "2025", "2026E", "2027E"];
  it("고르지 않으면 전체", () => {
    expect(해고르기(해들, 전체범위)).toBe(해들);
    expect(해고르기([], { 시작: "2023", 끝: null })).toEqual([]);
  });
  it("처음·끝 사이만", () => {
    expect(해고르기(해들, { 시작: "2023", 끝: "2026E" })).toEqual(["2023", "2024", "2025", "2026E"]);
    expect(해고르기(해들, { 시작: "2024", 끝: null })).toEqual(["2024", "2025", "2026E", "2027E"]);
    expect(해고르기(해들, { 시작: null, 끝: "2025" })).toEqual(["2021", "2022", "2023", "2024", "2025"]);
  });
  it("거꾸로 골라도 그 사이", () => {
    expect(해고르기(해들, { 시작: "2025", 끝: "2022" })).toEqual(["2022", "2023", "2024", "2025"]);
  });
  it("이 종목에 없는 해면 가장 가까운 해로 — 다른 종목에서 고른 것", () => {
    const 짧은 = ["2023", "2024", "2025"];                 // 예상 열이 없는 종목
    expect(해고르기(짧은, { 시작: "2019", 끝: "2026E" })).toEqual(짧은);
    expect(해고르기(짧은, { 시작: "2024", 끝: "2026E" })).toEqual(["2024", "2025"]);
    expect(해고르기(짧은, { 시작: "2030", 끝: null })).toEqual(["2025"]);
    expect(해고르기(짧은, { 시작: null, 끝: "2010" })).toEqual(["2023"]);
  });
  it("같은 해의 실적과 예상 — '2026' 은 '2026E' 앞", () => {
    expect(해고르기(["2025", "2026", "2026E"], { 시작: null, 끝: "2026" })).toEqual(["2025", "2026"]);
  });
});
