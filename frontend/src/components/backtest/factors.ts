/**
 * 팩터 전략 백테스트의 설정표·글귀 — 사용자: "팩터전략백테스트 만들어줘". 셈은 서버(services/backtest/factor_backtest)가
 * 하고 여기는 고를 것과 읽을 말만 만든다(수익률을 화면에서 다시 셈하지 않는다 — 두 군데서 셈하면 어긋난다).
 */
import type { 팩터결과, 팩터묶음, 팩터요청, 팩터키 } from "@/api/stocks";
import { 기간에서날짜 } from "./settingValues";

/* 이름에 '오늘 기준' 을 넣는다 — 종목 묶음이 오늘 살아남은 것들이라 실제보다 좋게 나온다(유니버스 탭과 같은 까닭).
   개수는 진행 막대의 어림에만 쓴다(국내는 오늘 시가총액 상위 100 보통주) */
export const 팩터묶음표: { value: 팩터묶음; label: string; market: "KR" | "US"; 개수: number }[] = [
  { value: "KR_TOP", label: "국내 시가총액 상위 100 (오늘 기준)", market: "KR", 개수: 100 },
  { value: "SP500", label: "미국 대형주 318 (오늘 기준)", market: "US", 개수: 318 },
];

/** 팩터 — 서버의 팩터들과 같은 차례·이름. 설명은 '무엇을 사나' 를 한 줄로 */
export const 팩터표: { value: 팩터키; label: string; 설명: string }[] = [
  { value: "mom_12_1", label: "모멘텀(12-1)", 설명: "지난 12개월 많이 오른 종목을 사요(최근 1개월은 빼고 셈해요)" },
  { value: "mom_6_1", label: "모멘텀(6-1)", 설명: "지난 6개월 많이 오른 종목을 사요(최근 1개월은 빼고 셈해요)" },
  { value: "high_52w", label: "52주 고점 근처", 설명: "종가가 52주 최고가에 가까운 종목을 사요" },
  { value: "low_vol", label: "낮은 변동성", 설명: "지난 1년 하루하루 덜 출렁인 종목을 사요" },
  { value: "reversal_1m", label: "단기 반전", 설명: "지난 1개월 많이 내린 종목을 사요" },
];

export const 몫표 = [10, 20, 30] as const;
export const 갈아타기표 = [
  { value: "monthly", label: "매달" },
  { value: "quarterly", label: "석 달마다" },
] as const;

/** 거래 비용 기본값(%, 한쪽) — 국내는 팔 때 세금이 있어 높게, 미국은 수수료만 */
export function 기본비용(묶음: 팩터묶음): number {
  return 묶음 === "KR_TOP" ? 0.15 : 0.05;
}

export interface 팩터설정 extends Omit<팩터요청, "progress_key"> {
  /** 고른 기간 칩(년) — 날짜를 손으로 고치면 null */
  years: number | null;
}

export function 첫팩터설정(오늘 = new Date()): 팩터설정 {
  const 기간 = 기간에서날짜(10, 오늘);
  return { universe: "KR_TOP", factor: "mom_12_1", pick_pct: 20, rebalance: "monthly",
           start_date: 기간.start_date, end_date: 기간.end_date, cost_rate: 기본비용("KR_TOP"), years: 10 };
}

export function 보낼팩터(s: 팩터설정): Omit<팩터요청, "progress_key"> {
  return { universe: s.universe, factor: s.factor, pick_pct: s.pick_pct, rebalance: s.rebalance,
           start_date: s.start_date, end_date: s.end_date, cost_rate: Number(s.cost_rate) || 0 };
}

/** 못 돌리는 까닭 — 서버가 '1년이 안 돼요' 로 막기 전에. 팩터는 앞의 1년을 데워야 해서 기간이 1년은 넘어야 한다 */
export function 팩터못돌리는이유(s: 팩터설정): string | null {
  if (!s.start_date || !s.end_date) return "기간을 골라 주세요";
  const 날수 = (Date.parse(s.end_date) - Date.parse(s.start_date)) / 86_400_000;
  if (!(날수 > 0)) return "끝나는 날이 시작하는 날보다 뒤여야 해요";
  if (날수 < 400) return "기간이 너무 짧아요 — 1년 넘게 잡아 주세요";
  const 비용 = Number(s.cost_rate);
  if (!Number.isFinite(비용) || 비용 < 0 || 비용 > 5) return "거래 비용은 0~5% 사이로 넣어 주세요";
  return null;
}

/** 0.0661 → "+6.6%", −0.051 → "−5.1%" — 수익 */
export function 퍼센트(v: number | null | undefined, 자리 = 1): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const 수 = Math.abs(v * 100).toFixed(자리);
  if (Number(수) === 0) return `${(0).toFixed(자리)}%`;
  return `${v > 0 ? "+" : "−"}${수}%`;
}

/** 0.066 → "+6.6%p" — 수익의 차이 */
export function 포인트(v: number | null | undefined, 자리 = 1): string {
  const 글 = 퍼센트(v, 자리);
  return 글 === "—" ? 글 : `${글}p`;
}

/** 지금 고른 종목 옆의 신호 값 — 무엇으로 골랐는지 그 단위로 */
export function 신호값글(팩터: 팩터키, v: number): string {
  if (!Number.isFinite(v)) return "—";
  switch (팩터) {
    case "high_52w": return `52주 고점의 ${Math.round(v * 100)}%`;
    case "low_vol": return `연 변동성 ${Math.round(v * 100)}%`;
    case "reversal_1m": return `지난 1개월 ${퍼센트(v)}`;
    case "mom_6_1": return `6개월 ${퍼센트(v)}`;
    default: return `12개월 ${퍼센트(v)}`;
  }
}

/** 결과를 한 줄로 — 위쪽 묶음이 기준보다 나았나, 그래도 진 해가 몇 해인가, 꾸준했나 */
export function 결과한줄(r: 팩터결과): string {
  const v = r.versus;
  const 차이 = Math.round(v.excess * 1000) / 10;
  const 위 = `위쪽 ${r.pick_pct}%`;
  const 진해 = v.years - v.years_won;
  let 글: string;
  if (Math.abs(차이) < 0.5) 글 = `${위}는 기준과 거의 같았어요(연 ${포인트(v.excess)})`;
  else if (차이 > 0) 글 = `${위}가 기준보다 연 ${포인트(v.excess).slice(1)} 앞섰어요`
    + (진해 > 0 ? ` — 그래도 ${v.years}해 가운데 ${진해}해는 졌어요` : "");
  else 글 = `${위}가 기준보다 연 ${포인트(v.excess).slice(1)} 뒤졌어요`;
  if (v.first_half * v.second_half < 0 && Math.abs(v.first_half - v.second_half) >= 0.02) {
    글 += ". 앞 절반과 뒤 절반의 결과가 반대라 꾸준하지 않았어요";
  }
  return 글;
}

/** 접힌 설정의 두 줄 — 무엇을 / 기간·몫·갈아타기 */
export function 팩터요약(s: 팩터설정): [string, string] {
  const 묶음 = 팩터묶음표.find((x) => x.value === s.universe)?.label ?? s.universe;
  const 팩터 = 팩터표.find((x) => x.value === s.factor)?.label ?? s.factor;
  const 주기 = 갈아타기표.find((x) => x.value === s.rebalance)?.label ?? s.rebalance;
  return [`${팩터} 위쪽 ${s.pick_pct}%`,
          `${묶음.replace(" (오늘 기준)", "")} · ${s.start_date.slice(0, 4)}~${s.end_date.slice(0, 4)} · ${주기} 갈아타기`];
}
