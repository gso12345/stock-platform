/** 자산배분 설정 — 고를 수 있는 값(주기·벤치마크·비용)과 처음 값, 돌릴 수 있는지 살피기. */
import type { 배분자산, 주기, 벤치마크키 } from "@/api/stocks";
import { 기간에서날짜 } from "@/components/backtest/settingValues";

/* 기간 슬라이더를 없애면서 최소년·최대년도 같이 지웠다.
   날짜를 직접 치므로 햇수 상한이라는 것이 아예 없다 — 1980년이든
   1927년이든 그냥 적으면 된다. 상수만 남겨 두면 '무언가를 막고 있는
   것처럼' 보이는데 실제로는 아무것도 안 막는다. */

export const 주기표: { value: 주기; label: string }[] = [
  { value: "none", label: "없음" },
  { value: "monthly", label: "매월" },
  { value: "quarterly", label: "매분기" },
  { value: "yearly", label: "매년" },
];

/** 벤치마크 목록 — **자주 쓰는 순서**로 둔다.
 *
 *  드롭다운은 위에서부터 읽힌다. 제일 흔히 견주는 S&P500 이 아래에
 *  있으면 매번 내려서 찾아야 한다. 넓은 것(미국 대형주)에서 좁은 것
 *  (국내), 한 자산에서 섞인 것(6040·올웨더) 순으로 간다.
 *
 *  '코스피' 와 '코스피200' 은 다른 것이다 — 앞은 지수 자체(^KS11)라
 *  배당이 없고, 뒤는 그 지수를 따르는 ETF(069500)라 배당이 있다. */
export const 벤치마크표: { value: 벤치마크키; label: string }[] = [
  { value: "none", label: "없음" },
  { value: "spy", label: "S&P500" },
  { value: "qqq", label: "나스닥100" },
  { value: "kospi_index", label: "코스피" },
  { value: "kospi", label: "코스피200" },
  { value: "6040", label: "주식 60 · 채권 40" },
  { value: "allweather", label: "올웨더" },
];

/** 흔히 쓰는 수수료. 이 값들은 **빠른 선택**일 뿐이고, 옆 칸에 직접
 *  친다. 증권사마다 수수료가 제각각이라 목록으로는 절대 다 못 담는다 —
 *  목록에만 두면 자기 수수료가 없는 사람은 비슷한 값을 고르게 되고,
 *  그건 틀린 값으로 계산하는 것이다. */
export const 비용표 = [0, 0.015, 0.05, 0.1, 0.25];

/** 리밸런싱 날짜. 29~31 은 없는 달이 있어 28 까지만 준다 —
 *  '31일' 을 고르면 2월이 통째로 빠지는데 그게 화면에는 안 보인다. */
export const 날짜들 = Array.from({ length: 28 }, (_, i) => i + 1);

export interface 설정 {
  years: number;
  start_date: string;
  end_date: string;
  currency: "KRW" | "USD";
  initial_amount: number | "";
  assets: 배분자산[];
  contribution_period: 주기;
  contribution_amount: number | "";
  rebalance_period: 주기;
  total_return: boolean;
  rebalance_day: number;
  cost_rate: number;
  benchmark: 벤치마크키;
  equal_weight: boolean;
  extended: boolean;
  /** 현금에 붙는 연 이율(%) */
  cash_rate: number;
  /** 샤프를 잴 때 뺄 무위험수익률(연 %) */
  risk_free_rate: number;
}

export function 첫설정(오늘 = new Date()): 설정 {
  const { start_date, end_date } = 기간에서날짜(10, 오늘);
  return {
    years: 10, start_date, end_date,
    currency: "KRW", initial_amount: "",
    assets: [],
    /* 적립은 **꺼 놓고** 시작한다.

       예전에는 '매월' 이 기본인데 금액이 비어 있어서, 자산과 금액을
       다 넣어도 '결과 확인' 이 잠긴 채였다. 잠긴 이유는 작은 글씨로만
       적혀 있었고, 풀려면 쓰지도 않을 적립 주기를 '없음' 으로 바꿔야
       했다 — 기능이 통째로 안 되는 것처럼 보였다.

       기본값은 **아무것도 안 고쳐도 돌아가는 값**이어야 한다. */
    contribution_period: "none", contribution_amount: "",
    rebalance_period: "none", total_return: true,
    rebalance_day: 1,
    /* 기본을 0 으로 둔다. 수수료는 증권사마다 다르고, 지어낸 값으로
       계산해 두면 사용자는 그게 자기 수수료인 줄 안다. 고르게 해 두고
       안 고르면 안 넣은 것으로 적는다. */
    cost_rate: 0,
    /* 기본은 **S&P500**이다. '없음' 으로 두면 처음 돌려 본 사람은
       '연 9%' 같은 수만 보고 그게 잘한 것인지 알 수 없다 — 8년에
       연 9%가 좋은 성적인지는 같은 기간 S&P500 이 몇 %였나를 봐야
       정해진다. 견줄 상대가 있는 쪽이 기본값으로 맞다. */
    benchmark: "spy",
    equal_weight: false,
    extended: false,
    /* 둘 다 0 으로 시작한다. 지어낸 값을 넣어 두면 사용자는 그게
       자기 기준인 줄 안다. 대신 결과에 '무엇을 가정하고 잰 수인가' 를
       적어 보여 준다 — 가정을 감추는 것이 0 자체보다 나쁘다. */
    cash_rate: 0,
    risk_free_rate: 0,
  };
}

/** 돌릴 수 있는 설정인가 — 못 돌릴 이유를 **말로** 돌려준다.
 *
 *  버튼만 회색으로 만들고 이유를 안 적으면, 사용자는 무엇이 모자란지
 *  모른 채 화면을 뒤진다. 이 앱에서 제일 흔한 첫 사용이 '자산을 아직
 *  안 골랐다' 라서 특히 그렇다. */
export function 못돌리는이유(s: 설정): string | null {
  if (!s.assets.length) return "테스트할 자산을 하나 이상 골라 주세요";
  /* 비중은 퍼센트(0~100). 음수는 서버가 422 로 막는데 자던 서버면 30초를 기다린 뒤에야 알았고, 100 을 넘으면
     그 결과의 공유 주소를 받은 쪽이 못 열었다 */
  if (s.assets.some((a) => !(Number(a.weight) >= 0) || Number(a.weight) > 100)) {
    return "비중은 0~100% 사이로 적어 주세요";
  }
  /* 다 0% 면 서버는 똑같이 나눠 돌린다 — 그런데 화면은 '0% 는 결과에 안 들어가요' 라고 적는다. 어느 쪽이든
     하나는 틀린 말이 되므로 돌리기 전에 고르게 한다 */
  if (!s.equal_weight && !s.assets.some((a) => Number(a.weight) > 0)) {
    return "비중을 적거나 ‘동일비중’을 눌러 주세요";
  }
  if (!s.initial_amount || Number(s.initial_amount) <= 0) return "테스트 금액을 넣어 주세요";
  /* 0 보다 커야 한다 — 음수(-50000)는 '넣었다' 로 통과해 서버에서 422 가 났다 */
  if (s.contribution_period !== "none" && !(Number(s.contribution_amount) > 0)) {
    return "추가 납입 금액을 넣거나 주기를 '없음' 으로 바꿔 주세요";
  }
  /* 빈 날짜는 '' >= '2024-…' 가 거짓이라 그대로 보내졌다 */
  if (!s.start_date || !s.end_date) return "시작일과 종료일을 넣어 주세요";
  if (s.start_date >= s.end_date) return "종료일이 시작일보다 뒤여야 해요";
  return null;
}
