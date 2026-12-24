/** 매매 신호 시험의 설정을 다른 꼴로 — 한 줄 요약, 펼친 목록, 저장할 값. */
import type { 돌린설정저장 } from "@/api/stocks";
import { 조건묶음글 } from "../ConditionBuilder";
import { 기간말, type 설정항목 } from "../SettingParts";
import { 읽는금액 } from "../settingValues";
import type { 단일설정, 유니버스설정 } from "../shareResult";
import { RANK_OPTIONS, UNIVERSE_OPTIONS } from "./options";

export const 유니버스이름of = (u: string) => UNIVERSE_OPTIONS.find((x) => x.value === u)?.label ?? u;
/** 이름에 붙일 때(요약 한 줄·저장 이름·공유 제목)는 '(오늘 기준)' 을 뺀다 — 'KOSPI 대형주 30 (오늘 기준) 전략' 은
 *  어색하고 폰 한 줄에서 잘린다. 고르는 칩·펼친 목록에는 그대로 둔다(생존 편향을 고를 때 알게) */
export const 짧은목록이름 = (u: string) => 유니버스이름of(u).replace(" (오늘 기준)", "");
export const 요약줄 = (s: 단일설정 | 유니버스설정, 머리: string): [string, string] => [
  머리,
  [기간말(s.start_date, s.end_date), 읽는금액(s.capital, "KRW"),
   `진입 ${s.entry.conditions.length}조건 · 청산 ${s.exit.conditions.length}조건`].join(" · "),
];

/** 펼친 요약의 목록 — **결과를 낸 설정**(돌린설정)으로. 조건은 글로 풀어 쓴다 */
export const 펼칠것 = (s: 단일설정 | 유니버스설정 | undefined, 종류: "single" | "universe"): 설정항목[] => {
  if (!s) return [];
  const 머리: 설정항목[] = 종류 === "single"
    ? [{ 이름: "종목", 값: `${(s as 단일설정).name} · ${(s as 단일설정).symbol}` }]
    : [{ 이름: "종목 목록", 값: 유니버스이름of((s as 유니버스설정).universe) },
       { 이름: "순위", 값: `${RANK_OPTIONS.find((o) => o.value === (s as 유니버스설정).rank_by)?.label ?? ""} 상위 ${(s as 유니버스설정).top_n}개` }];
  return [
    ...머리,
    { 이름: "기간", 값: `${s.start_date.replace(/-/g, ".")} ~ ${s.end_date.replace(/-/g, ".")}` },
    { 이름: "초기 자본", 값: 읽는금액(s.capital, "KRW") },
    { 이름: "진입", 값: 조건묶음글(s.entry) },
    { 이름: "청산", 값: 조건묶음글(s.exit) },
    { 이름: "손절·익절", 값: `${s.stop_loss === "" ? "없음" : `-${s.stop_loss}%`} · ${s.take_profit === "" ? "없음" : `+${s.take_profit}%`}` },
    { 이름: "투자비중", 값: `${s.position_size}%` },
    { 이름: "거래비용", 값: s.cost_rate ? `${s.cost_rate}%` : "없음" },
  ];
};

/** 국내 코드는 단일 종목 탭이 쓰는 꼴(접미사 없는 6자리)로 — 유니버스 목록은 '005930.KS' 로 온다 */
export function 단일꼴(symbol: string, market: string): string {
  return market === "KR" ? symbol.replace(/\.(KS|KQ)$/i, "") : symbol;
}

/** 저장할 '돌린 설정' — 불러오면 그 백테스트가 그대로 열린다(서버 strategies.run_settings) */
export function 돌린설정저장으로(s: 단일설정 | 유니버스설정, 종류: "single" | "universe"): 돌린설정저장 {
  const 공통 = { start_date: s.start_date, end_date: s.end_date, capital: s.capital,
                 position_size: s.position_size, cost_rate: s.cost_rate };
  if (종류 === "single") {
    const x = s as 단일설정;
    return { kind: "single", ...공통, symbol: x.symbol, market: x.market, name: x.name };
  }
  const x = s as 유니버스설정;
  return { kind: "universe", ...공통, universe: x.universe, rank_by: x.rank_by, top_n: x.top_n };
}
