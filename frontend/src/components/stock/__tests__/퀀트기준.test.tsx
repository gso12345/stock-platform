/**
 * 퀀트 점수 기준 — 사용자: "퀀트점수 기준 개선할 거 있는지 알아봐줘" → "다 고쳐줘".
 *
 * 서버가 이제 지표마다 **무엇과 견줘 매겼는지**(업종·시장 전 종목 백분위 / 고정 기준 / 0 이하·자본잠식 규칙),
 * 종합 점수의 **시장 안 순위**(상위 N%), **몇 개 지표로 냈는지**를 보낸다. 화면이 그걸 적는다 —
 *   · 같은 80점이라도 '기술 업종 812곳 중' 인지 '고정 기준' 인지에 따라 뜻이 다르다
 *   · 등급은 순위다(S 상위 5% …) — 예전 등급 표(90~100점 …)는 서버와 달랐다
 *   · 예전 안내('업종 구분 없는 일반적인 기준 구간')는 실제와 달랐다
 */
import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import QuantScoreView, { 순위줄 } from "@/components/stock/QuantScoreView";
import type { QuantFactor, QuantScoreResult } from "@/api/stocks";
import { GRADE_BANDS, 상위글, 기준글 } from "@/utils/quant";
import { MOMENTUM_METRIC_DEFS, GROWTH_METRIC_DEFS, VALUE_METRIC_DEFS } from "@/api/quant";

const 지표 = (key: string, value: number | null, score: number | null, basis: any = null) =>
  ({ key, label: key, value, score, unit: "%", direction: "high" as const, basis });

const 결과 = (덮: Partial<QuantScoreResult> = {}): QuantScoreResult => ({
  total_score: 71.4, grade: "A", rank_pct: 12.5,
  universe: { label: "미국 상장 주식", n: 4980 },
  coverage: { used: 14, total: 20 }, grade_note: null, flags: { capital_impaired: false },
  factors: [
    { key: "value", label: "가치", weight: 25, score: 50, used: 2, total: 5,
      metrics: [지표("per", 12, 80, { type: "sector", label: "기술", n: 812 }),
                지표("forward_per", -7, 0, { type: "rule", label: "0 이하(적자 등)라 최저점" }),
                지표("ev_ebitda", null, null, null)] } as QuantFactor,
    { key: "risk", label: "안정성", weight: 10, score: 70, used: 2, total: 2,
      metrics: [지표("debt_ratio", 60, 72, { type: "market", label: "미국 상장 주식", n: 4521 }),
                지표("volatility", 25, 77.8, { type: "fixed" })] } as QuantFactor,
    { key: "quality", label: "품질", weight: 25, score: null, used: 0, total: 4,
      metrics: [지표("roe", null, null, { type: "excluded", label: "자본잠식이라 뺐어요" })] } as QuantFactor,
  ],
  weights: {} as never, enabled_metrics: {} as never,
  ...덮,
});

const 그리기 = (r: QuantScoreResult) =>
  render(<QuantScoreView quantScore={r} 받는중={false} 모으는중={false} 설정버튼={null} 설정패널={null} />);

describe("글 만들기", () => {
  it("상위 N% — 10% 아래는 소수 한 자리, 절반 아래는 하위로", () => {
    expect(상위글(3.24)).toBe("상위 3.2%");
    expect(상위글(12.5)).toBe("상위 13%");
    expect(상위글(50)).toBe("상위 50%");
    /* 꼴찌 근처가 '상위 100%' 로 보였다(99.5 를 반올림) */
    expect(상위글(99.5)).toBe("하위 0.5%");
    expect(상위글(60)).toBe("하위 40%");
    expect(상위글(99.99)).toBe("하위 0.1%");
    expect(상위글(null)).toBeNull();
    expect(상위글(Number.NaN)).toBeNull();
  });

  it("비교 기준", () => {
    expect(기준글({ type: "sector", label: "기술", n: 812 })).toBe("기술 업종 812곳 중");
    expect(기준글({ type: "market", label: "미국 상장 주식", n: 4980 })).toBe("미국 상장 주식 4,980곳 중");
    expect(기준글({ type: "fixed" })).toBe("고정 기준");
    expect(기준글({ type: "rule", label: "자본잠식이라 최저점" })).toBe("자본잠식이라 최저점");
    expect(기준글(null)).toBeNull();
  });

  it("등급 표는 순위로 — 서버(RANK_GRADES)와 같다", () => {
    expect(GRADE_BANDS.map((b) => `${b.grade} ${b.range}`)).toEqual([
      "S 상위 5% 안", "A 상위 5~20%", "B 상위 20~50%", "C 상위 50~80%", "D 상위 80~95%", "F 하위 5%"]);
  });

  it("모멘텀은 최근 1개월을 뺀 지표 · 성장에 3년 연평균 — 서버 METRIC_DEFS 와 같다", () => {
    expect(MOMENTUM_METRIC_DEFS.map((d) => d.key)).toEqual(["mom_12_1", "mom_6_1", "high_52w", "ma200_dev"]);
    expect(GROWTH_METRIC_DEFS.map((d) => d.key)).toEqual(
      ["revenue_growth", "op_income_growth", "net_income_growth", "revenue_cagr_3y", "eps_cagr_3y"]);
  });

  /* 2차 점검 — 적자 회사의 가치 점수가 PBR 하나뿐이었다. 서버 METRIC_DEFS 와 같은 차례 */
  it("가치에 PSR — 서버 METRIC_DEFS 와 같다", () => {
    expect(VALUE_METRIC_DEFS.map((d) => d.key)).toEqual(["per", "forward_per", "pbr", "psr", "ev_ebitda", "peg"]);
  });
});

describe("퀀트 점수 화면", () => {
  it("시장 안 순위와 무리, 몇 개 지표로 냈는지", () => {
    그리기(결과());
    const 줄 = screen.getByTestId("순위줄");
    expect(within(줄).getByText("상위 13%")).toBeInTheDocument();
    expect(within(줄).getByText("미국 상장 주식 4,980곳 중")).toBeInTheDocument();
    expect(within(줄).getByText("지표 14/20개로 냈어요")).toBeInTheDocument();
  });

  it("지표마다 무엇과 견줬나", () => {
    그리기(결과());
    expect(screen.getByText("기술 업종 812곳 중")).toBeInTheDocument();
    expect(screen.getByText("미국 상장 주식 4,521곳 중")).toBeInTheDocument();
    expect(screen.getByText("고정 기준")).toBeInTheDocument();
    expect(screen.getByText("0 이하(적자 등)라 최저점")).toBeInTheDocument();
    expect(screen.getByText("자본잠식이라 뺐어요")).toBeInTheDocument();
    expect(screen.getByText("뺐어요"), "뺀 지표를 '데이터 없음' 이라 적었다").toBeInTheDocument();
  });

  it("팩터마다 지표 몇 개로 냈나 — 다 쓴 팩터에는 안 적는다", () => {
    그리기(결과());
    expect(screen.getByText("지표 2/5개")).toBeInTheDocument();
    expect(screen.getByText("지표 0/4개")).toBeInTheDocument();
    expect(screen.queryByText("지표 2/2개")).toBeNull();
  });

  it("등급을 안 매긴 까닭 · 자본잠식", () => {
    render(<순위줄 r={{ rank_pct: null, grade_note: "쓸 수 있는 지표가 적어 등급을 매기지 않았어요",
                       flags: { capital_impaired: true }, coverage: { used: 3, total: 20 } }} />);
    expect(screen.getByText(/등급을 매기지 않았어요/)).toBeInTheDocument();
    expect(screen.getByText(/자본잠식이에요/)).toBeInTheDocument();
    expect(screen.queryByText(/^상위/)).toBeNull();
  });

  it("옛 서버(순위·기준 없음)면 아무것도 안 덧붙인다", () => {
    const { container } = render(<순위줄 r={{}} />);
    expect(container.textContent).toBe("");
    그리기(결과({ rank_pct: undefined, universe: undefined, coverage: undefined,
                 factors: [{ key: "value", label: "가치", weight: 25, score: 50,
                             metrics: [지표("per", 12, 80)] } as QuantFactor] }));
    expect(screen.queryByTestId("순위줄")).toBeNull();
    expect(screen.queryByText(/곳 중/)).toBeNull();
  });

  it("안내가 실제 셈을 말한다", () => {
    그리기(결과());
    const 안내 = screen.getByText(/지표 점수는 같은 시장 전 종목 가운데/);
    expect(안내.textContent).toMatch(/같은 업종 안에서/);
    expect(안내.textContent).toMatch(/S 상위 5%/);
    expect(안내.textContent).toMatch(/자본잠식/);
    expect(document.body.textContent).not.toMatch(/업종 구분 없는 일반적인 기준 구간/);
    /* 2차 점검 — 6개월 수익률·200일선·변동성도 이제 전 종목 백분위다(예전 안내는 '고정 기준' 이라 했다) */
    expect(안내.textContent).not.toMatch(/6개월 수익률·200일선·변동성\)는 고정 기준/);
    expect(안내.textContent).toMatch(/금융업은 부채비율을 안 봐요/);
    expect(안내.textContent).toMatch(/전 종목도 같은 지표·가중치로/);
  });

  it("금융업의 부채비율은 '뺐어요' 와 그 까닭", () => {
    const r = 결과();
    r.factors[1] = { ...r.factors[1], used: 1, score: 77.8,
      metrics: [지표("debt_ratio", 1100, null, { type: "excluded", label: "금융업은 부채비율을 안 봐요" }),
                지표("volatility", 25, 77.8, { type: "market", label: "미국 상장 주식", n: 4980 })] };
    그리기(r);
    const 칸 = screen.getByText("debt_ratio").parentElement!;
    expect(within(칸).getByText("뺐어요")).toBeInTheDocument();
    expect(within(칸).getByText("금융업은 부채비율을 안 봐요")).toBeInTheDocument();
    expect(within(칸).getByText("1100%")).toBeInTheDocument();
  });
});
