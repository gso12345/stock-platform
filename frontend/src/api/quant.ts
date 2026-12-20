/** 퀀트 점수 — 가중치·사용 지표 정의와 비교. 화면은 '@/api/stocks' 에서 가져간다(거기서 다시 내보낸다). */
import api from "./client";

export type QuantFactorKey = "value" | "quality" | "momentum" | "growth" | "risk";
export type QuantWeights = Record<QuantFactorKey, number>;
export type QuantEnabledMetrics = Partial<Record<QuantFactorKey, string[]>>;

// METRIC_DEFS(backend quant_score.py)와 동일 — 사용자가 팩터별로 사용할 지표를 고를 때 표시
export const VALUE_METRIC_DEFS: { key: string; label: string }[] = [
  { key: "per", label: "PER" },
  { key: "forward_per", label: "선행PER" },
  { key: "pbr", label: "PBR" },
  { key: "psr", label: "PSR" },
  { key: "ev_ebitda", label: "EV/EBITDA" },
  { key: "peg", label: "PEG" },
];
export const QUALITY_METRIC_DEFS: { key: string; label: string }[] = [
  { key: "roe", label: "ROE" },
  { key: "roa", label: "ROA" },
  { key: "op_margin", label: "영업이익률" },
  { key: "net_margin", label: "순이익률" },
];
/* 최근 1개월은 뺀다 — 1개월 수익률은 오히려 되돌림을 보여(단기 반전) 보통 '최근 1개월을 뺀 12개월' 로 잰다 */
export const MOMENTUM_METRIC_DEFS: { key: string; label: string }[] = [
  { key: "mom_12_1", label: "12개월 수익률(최근 1개월 제외)" },
  { key: "mom_6_1", label: "6개월 수익률(최근 1개월 제외)" },
  { key: "high_52w", label: "52주 최고가 대비" },
  { key: "ma200_dev", label: "200일 이평 이격도" },
];
export const GROWTH_METRIC_DEFS: { key: string; label: string }[] = [
  { key: "revenue_growth", label: "매출성장률(YoY)" },
  { key: "op_income_growth", label: "영업이익성장률(YoY)" },
  { key: "net_income_growth", label: "순이익성장률(YoY)" },
  { key: "revenue_cagr_3y", label: "매출 3년 연평균 성장률" },
  { key: "eps_cagr_3y", label: "EPS 3년 연평균 성장률" },
];
export const RISK_METRIC_DEFS: { key: string; label: string }[] = [
  { key: "debt_ratio", label: "부채비율" },
  { key: "volatility", label: "연환산 변동성" },
];

/** 그 지표를 무엇과 견줘 매겼나 — 업종·시장 전 종목 가운데 백분위, 고정 기준, 규칙(0 이하·자본잠식) */
export interface QuantBasis {
  type: "sector" | "market" | "fixed" | "rule" | "excluded";
  label?: string | null;
  n?: number;
}

export interface QuantMetric {
  key: string;
  label: string;
  value: number | null;
  score: number | null;
  unit: string;
  direction: "low" | "high";
  /** 옛 서버는 안 준다 */
  basis?: QuantBasis | null;
}

export interface QuantFactor {
  key: QuantFactorKey;
  label: string;
  weight: number;
  score: number | null;
  /** 지표 몇 개 중 몇 개로 냈나(옛 서버는 안 준다) */
  used?: number;
  total?: number;
  metrics: QuantMetric[];
}

/** 순위·등급을 매긴 무리와 데이터 충분도 — 옛 서버는 안 준다 */
export interface QuantRankInfo {
  /** 시장 전 종목 가운데 상위 몇 %인가(작을수록 위) */
  rank_pct?: number | null;
  universe?: { label: string | null; n: number | null } | null;
  coverage?: { used: number; total: number } | null;
  /** 등급을 안 매겼으면 그 까닭 */
  grade_note?: string | null;
  flags?: { capital_impaired?: boolean } | null;
}

export interface QuantScoreResult extends QuantRankInfo {
  total_score: number | null;
  grade: string | null;
  factors: QuantFactor[];
  weights: QuantWeights;
  enabled_metrics: QuantEnabledMetrics;
  /** 서버가 빈 지표를 배경에서 채우는 중인가. 참이면 잠시 뒤 다시 물으면 점수가 바뀔 수 있다.
   *  예전 서버는 이 칸이 없다 — 그때는 화면이 '빈 지표가 있나' 로 어림한다(QuantTab 모으는중인가) */
  pending?: boolean;
}

export interface QuantCompareItem extends QuantRankInfo {
  symbol: string;
  market: string;
  total_score: number | null;
  grade: string | null;
  factors: QuantFactor[];
  /** 서버가 아직 지표를 모으는 중 — 점수는 비어 있고 곧 채워진다 */
  pending?: boolean;
}

export interface QuantCompareResult {
  weights: QuantWeights;
  enabled_metrics: QuantEnabledMetrics;
  items: QuantCompareItem[];
  /** 아직 계산 중인 종목 수. 0 보다 크면 화면이 잠시 뒤 다시 묻는다 */
  pending?: number;
}

export const quantScoreApi = {
  getWeights: () =>
    api.get<{ weights: QuantWeights; enabled_metrics: QuantEnabledMetrics; is_default: boolean }>("/stocks/quant-score/weights").then((r) => r.data),

  saveWeights: (weights: QuantWeights, enabledMetrics?: QuantEnabledMetrics) =>
    api.put<{ weights: QuantWeights; enabled_metrics: QuantEnabledMetrics }>("/stocks/quant-score/weights", { weights, enabled_metrics: enabledMetrics ?? {} }).then((r) => r.data),

  compare: (
    items: { symbol: string; market: string }[],
    weightOverride?: Partial<QuantWeights>,
    enabledMetricsOverride?: QuantEnabledMetrics,
  ) =>
    api.get<QuantCompareResult>("/stocks/quant-score/compare", {
      params: {
        symbols: items.map((i) => i.symbol).join(","),
        markets: items.map((i) => i.market).join(","),
        ...(weightOverride
          ? {
              w_value: weightOverride.value,
              w_quality: weightOverride.quality,
              w_momentum: weightOverride.momentum,
              w_growth: weightOverride.growth,
              w_risk: weightOverride.risk,
            }
          : {}),
        ...(enabledMetricsOverride
          ? {
              metrics_value: enabledMetricsOverride.value?.join(","),
              metrics_quality: enabledMetricsOverride.quality?.join(","),
              metrics_momentum: enabledMetricsOverride.momentum?.join(","),
              metrics_growth: enabledMetricsOverride.growth?.join(","),
              metrics_risk: enabledMetricsOverride.risk?.join(","),
            }
          : {}),
      },
    }).then((r) => r.data),
};
