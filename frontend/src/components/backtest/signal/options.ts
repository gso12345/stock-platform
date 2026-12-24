/** 매매 신호 시험(단일 종목·유니버스)의 처음 조건과 고를 것들. */
import type { ConditionGroup } from "@/types";

export type 신호종류 = "single" | "universe";

export const DEFAULT_ENTRY: ConditionGroup = {
  logic: "AND",
  conditions: [{ indicator: "MA", operator: "crosses_above", value: "EMA", period: 20 }],
};
export const DEFAULT_EXIT: ConditionGroup = {
  logic: "OR",
  conditions: [{ indicator: "RSI", operator: ">", value: 70, period: 14 }],
};

/* 이름을 **정확히** 적는다.
   'S&P 500' 이라고 쓰면 사람은 그 지수 전부를 잰 줄 아는데, 실제로는
   오늘 시총 상위로 손으로 고른 목록이다. '오늘 기준' 을 이름에 넣어 두면 결과를 읽을 때 그 사실이 같이 보인다.
   개수는 진행 막대의 어림에만 쓴다(서버가 겹친 종목을 빼고 센 수 — 진짜 개수는 서버가 진행으로 알려 준다). */
export const UNIVERSE_OPTIONS = [
  { value: "SP500",  label: "미국 대형주 318 (오늘 기준)",          market: "US", 개수: 318 },
  /* 팩터 탭과 같은 묶음 — 국내는 KOSPI 30 · KOSDAQ 15 뿐이라 좁았다. 둘은 저장해 둔 전략이 있어 남긴다 */
  { value: "KR_TOP", label: "국내 시가총액 상위 100 (오늘 기준)",   market: "KR", 개수: 100 },
  { value: "KOSPI",  label: "KOSPI 대형주 30 (오늘 기준)",          market: "KR", 개수: 30 },
  { value: "KOSDAQ", label: "KOSDAQ 15 (오늘 기준)",                market: "KR", 개수: 15 },
  { value: "ETF",    label: "글로벌 ETF 23",                         market: "US", 개수: 23 },
];

export const RANK_OPTIONS = [
  { value: "total_return",  label: "총수익률" },
  { value: "annual_return", label: "연환산 수익률" },
  { value: "sharpe_ratio",  label: "샤프 비율" },
  { value: "win_rate",      label: "승률" },
  { value: "profit_factor", label: "수익비율" },
  { value: "mdd",           label: "MDD (낮은순)" },
];

/** 종목 목록의 시장 — 모르는 목록이면 미국 */
export const 유니버스시장 = (u: string) => UNIVERSE_OPTIONS.find((o) => o.value === u)?.market ?? "US";
