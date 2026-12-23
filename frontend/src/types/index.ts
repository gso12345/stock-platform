export type Market = "KR" | "US" | "ETF";

export interface StockPrice {
  symbol: string;
  name?: string;
  price: number;
  change: number;
  change_rate: number;
  volume: number;
  market_cap: number;
  currency?: string;
  high?: number;
  low?: number;
  open?: number;
}

export interface StockFundamentals {
  /** 서버가 아직 뒤에서 받는 중 — 있는 것만 먼저 온 답이다(utils/refetch 받는중이면재촉) */
  pending?: boolean;
  per?: number | null;
  forward_per?: number | null;
  pbr?: number | null;
  roe?: number | null;
  eps?: number | null;
  debt_ratio?: number | null;
  week52_high?: number;
  week52_low?: number;
  dividend_yield?: number | null;
  sector?: string;
  industry?: string;
}

/** 종목 상세(/stocks/{시장}/{종목}/detail). 시세 + 지표 + 회사 정보. 서버가 종목에 따라 안 주는 칸이 많아 모두 선택이다.
 *  예전엔 빈 껍데기라 화면이 통째로 `as any` 로 읽었다 — 이름이 하나 바뀌어도 빌드가 아무 말을 안 했다 */
export interface StockDetail extends StockPrice, StockFundamentals {
  /** 국내는 KOSPI·KOSDAQ 같은 시장 이름 */
  market?: string;
  /** 해외 종목의 영문 이름 — name 은 한글 이름(별칭 → 네이버)이다. 한글 이름을 모르면 없다 */
  name_en?: string | null;
  prev_close?: number | null;
  /** 누적 거래대금(네이버) — 해외 종목에는 없다 */
  amount?: number | null;
  psr?: number | null; bps?: number | null; roa?: number | null;
  op_margin?: number | null; net_margin?: number | null; gross_margin?: number | null;
  current_ratio?: number | null; quick_ratio?: number | null;
  peg?: number | null; ev_ebitda?: number | null; ev_revenue?: number | null; enterprise_value?: number | null;
  forward_eps?: number | null; beta?: number | null; payout_ratio?: number | null;
  shares_outstanding?: number | null; float_shares?: number | null;
  ma50?: number | null; ma200?: number | null;
  description?: string | null;
  /** 미국 정규장 밖 시세 — market_state 가 PRE/POST 일 때 */
  market_state?: string | null;
  pre_market_price?: number | null; pre_market_change_rate?: number | null;
  post_market_price?: number | null; post_market_change_rate?: number | null;
}

/** 대체거래소(넥스트레이드) 시세 — 국내 종목만. 취급하지 않는 종목은 available=false */
export interface NXT시세 {
  available: boolean;
  price?: number | null;
  change?: number | null;
  change_rate?: number | null;
}

/** 투자의견(/analyst) — 목표가·의견 분포·리포트. 서버가 못 받은 칸은 비어 온다 */
export interface 투자의견응답 {
  price_targets?: { current?: number | null; mean?: number | null; high?: number | null; low?: number | null; median?: number | null } | null;
  consensus?: { strong_buy?: number; buy?: number; hold?: number; sell?: number; strong_sell?: number } | null;
  consensus_history?: { period: string; strong_buy?: number; buy?: number; hold?: number; sell?: number; strong_sell?: number }[];
  /** 서버가 아직 뒤에서 받는 중 */
  pending?: boolean;
  reports?: {
    date?: string; firm?: string; from_grade?: string; to_grade?: string;
    action?: string; price_action?: string; target?: number | null; prior_target?: number | null;
  }[];
  [k: string]: unknown;
}

export interface OHLCV {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  /** 거래대금. 원천에 따라 있기도 없기도 하다 —
   *  국내 KIS 는 실제 거래대금을 주고, 야후 경로는 안 준다.
   *  없을 때 화면은 종가×거래량으로 어림한다(일별 시세 탭). */
  amount?: number;
}

export interface MarketIndex {
  index: string;
  name?: string;
  value: number;
  change: number;
  change_rate: number;
}

/** 관심종목 한 줄. 서버 watchlist.py 의 _item_to_dict 와 같은 모양이다.
 *
 *  화면이 이걸 `as any` 로 다루고 있었다. 서버가 주는 칸을 적어 두면
 *  이름을 잘못 써도 빌드가 짚어 준다 — any 로 두면 화면이 조용히 빈칸을
 *  그리고 아무도 모른다(지난번 실적 응답에서 그렇게 겪었다). */
export interface WatchlistItem {
  id: number;
  symbol: string;
  market: Market;
  name: string;
  memo?: string;
  folder_id?: number | null;
  folder_name?: string | null;
  added_at?: string;
  position?: number;
  /* 시세는 /items/prices 로 받을 때만 붙는다. 못 받은 종목은 null 이 온다 */
  price?: number | null;
  change?: number | null;
  change_rate?: number | null;
  volume?: number | null;
  currency?: string;
}

/** 여러 종목의 시세를 한 번에 받을 때 오는 한 줄.
 *  못 받은 종목도 자리는 오고 값만 null 이다 — 목록에서 그 줄이
 *  통째로 빠지면 '내가 넣은 종목이 사라졌다' 로 보인다. */
export interface 시세행 {
  symbol: string;
  market?: Market;
  name?: string;
  price: number | null;
  change?: number | null;
  change_rate?: number | null;
  volume?: number | null;
  currency?: string;
}

/** 관심종목 폴더. 서버 watchlist.py 의 GET /folders 응답 */
export interface 관심폴더 {
  id: number;
  name: string;
  position: number;
  /** 그 폴더에 든 종목 수 — 서버가 세어서 준다 */
  count: number;
}

export interface Watchlist {
  id: number;
  name: string;
  items: WatchlistItem[];
}

/* 숫자 조건은 {min,max}, 섹터는 {eq}. 쓸 수 있는 키는 서버의
   스크리닝_숫자키 가 정한다 — 모르는 키는 서버가 422 로 돌려보낸다 */
export type ScreeningFilter = Record<string, { min?: number; max?: number } | { eq: string }>;

export interface ScreeningPreset {
  id: number;
  name: string;
  market: Market;
  filters: ScreeningFilter;
  sort_by: string;
  sort_order: string;
  /** 저장할 때 보이던 칸 — 예전 보기에는 없다 */
  columns?: string[] | null;
}

export type IndicatorType = "MA" | "RSI" | "MACD" | "BB" | "PRICE" | "VOLUME";
export type OperatorType = ">" | "<" | ">=" | "<=" | "==" | "crosses_above" | "crosses_below";

export interface Condition {
  indicator: IndicatorType;
  operator: OperatorType;
  value: number | string;
  period?: number;
  /** 오른쪽이 이동평균(MA·EMA)일 때 그 기간 — 'MA_60' 처럼 값에 붙여 써도 된다. 없으면 왼쪽 기간 */
  value_period?: number;
}

export interface ConditionGroup {
  logic: "AND" | "OR";
  conditions: Condition[];
}

/* ── 화면이 실제로 읽는 응답들 ────────────────────────────
 *
 * api/stocks.ts 가 이 자리들을 any 로 두고 있었다. 그 결과 이걸 쓰는
 * 화면에서도 any 가 퍼져 나갔다(전체 318곳). 응답 모양을 한 번 적어 두면
 * 화면 쪽 any 가 연쇄로 줄고, 서버가 필드 이름을 바꿨을 때 화면이
 * 조용히 빈칸을 그리는 대신 빌드에서 걸린다.
 *
 * 서버가 주는 것을 그대로 적는다 — 없을 수 있는 값은 ? 로 둔다.
 * 여기서 낙관하면(필수로 적으면) 실제로 안 올 때 화면이 터진다. */

/** 뉴스 한 건. 종목 뉴스와 대시보드 뉴스가 같은 모양이다 */
export interface 뉴스항목 {
  title: string;
  link: string;
  source: string;
  /** "08/21 14:30" 처럼 이미 사람이 읽는 모양으로 온다 */
  published?: string;
  published_ts?: number;
  summary?: string;
  /** 썸네일. RSS 에 없는 곳이 많아 자주 비어 있다 — 종목 뉴스는 화면이 따로 묻는다(stocksApi.getNewsImage) */
  image?: string | null;
  /** "ko" 한국 기사 / "en" 해외 기사 — 종목 뉴스가 적어 준다(제목에 한글이 있나). 해외 종목 뉴스 탭의 칩이 본다 */
  lang?: "ko" | "en";
}

/** 환율·금리·변동성 카드 한 장 */
export interface 지표카드 {
  name: string;
  value: number;
  change?: number;
  change_rate?: number;
  /** "원", "%", "pt" */
  unit?: string;
  is_rate?: boolean;
  /** 지어낸 값이라는 표시. 화면에 DEMO 배지가 붙는다 */
  _demo?: boolean;
  _static?: boolean;
}

/** 선물. 값 이름이 price 인 것에 주의 — 지표카드와 다르다 */
export interface 선물항목 {
  name: string;
  symbol?: string;
  price: number;
  change?: number;
  change_rate?: number;
  unit?: string;
}

/** 순위표 한 줄 */
export interface 순위행 extends StockPrice {
  rank?: number;
  amount?: number;
  per?: number | null;
  roe?: number | null;
  /** 언제의 값인가(유닉스 초). 국내는 받은 시각, 해외는 정규장 마지막 체결 시각 */
  as_of?: number;
  /** 해외 종목의 한글 이름 — 스크리닝·관심종목과 같은 이름(엔비디아·TSMC). 모르면 없다(name 은 영문) */
  name_ko?: string;
  /** 'ETF' 면 미국 ETF — 종목 상세를 ETF 화면으로 연다 */
  kind?: string;
}

/** 대시보드 한 탭 전체 */
export interface 대시보드응답 {
  indices: MarketIndex[];
  rankings: 순위행[];
  rates: 지표카드[];
  futures?: 선물항목[];
  exchange?: 지표카드 & { usdkrw?: number };
  news: 뉴스항목[];
  category: string;
}

/** 실적 발표. 지난 것과 다가올 것이 함께 온다.
 *
 *  처음엔 필드 이름을 짐작해서 적었는데(next_date, eps_actual) 서버가
 *  주는 것과 달랐다. 타입을 붙이자마자 빌드가 그 자리를 전부 짚어 줬다 —
 *  any 로 두면 화면이 조용히 빈칸을 그리고 아무도 모른다.
 *  아래는 backend/app/api/routes/stocks.py 의 earnings 응답 그대로다. */
export interface 실적응답 {
  /** 지난 실적. 연 단위이고 매출·순이익이 함께 온다 */
  history: { period: string; revenue: number; earnings: number }[];
  /** 다가올 발표일. "2026-08-21" 모양의 문자열 */
  upcoming: string[];
  eps_estimate?: number | null;
  revenue_estimate?: number | null;
  /** 서버가 아직 뒤에서 받는 중 */
  pending?: boolean;
}

/** 재무제표(/financials) — 해(분기)마다 한 줄. 줄의 칸은 화면이 이름으로 꺼낸다(utils/재무표) */
export interface 재무제표응답 {
  annual: any[];
  quarterly: any[];
  /** 종목별 원천이 비어 공시 일괄 자료로 채운 표면 그 이름(SEC·DART·네이버) */
  source?: string;
  /** 서버가 아직 뒤에서 받는 중 — 있는 것만 먼저 온 답이다(utils/refetch 받는중이면재촉) */
  pending?: boolean;
  /** 장부의 돈(TSMC 'TWD') — 금액은 지금 환율로 시세의 돈(달러)으로 바꾼 값이다. 시세와 같은 돈이면 없다 */
  fin_fx?: string | null;
}

/** 애널리스트 전망 한 줄.
 *
 *  여기 적힌 이름이 서버와 달랐다 — revenue·eps 로 적어 뒀는데 서버는
 *  revenue_est·eps_est 를 준다. 화면은 `as any` 로 우회하고 있어서
 *  아무도 몰랐다. 실제로 선행PER 을 보완하는 자리가 이 이름으로 값을
 *  꺼내는데, 타입만 보면 늘 빈 값처럼 보인다.
 *
 *  backend stocks.py 의 get_forecasts 안 _upsert 가 넣는 이름 그대로
 *  적는다. period 와 type 은 _upsert 가 늘 넣으므로 필수다. */
export interface 전망행 {
  period: string;
  /** 서버는 항상 "forecast" 를 넣는다 */
  type: string;
  /* EPS 추정 */
  eps_est?: number | null;
  eps_low?: number | null;
  eps_high?: number | null;
  eps_analysts?: number | null;
  /* 추정치가 어떻게 움직였는지 */
  eps_current?: number | null;
  eps_7d_ago?: number | null;
  eps_30d_ago?: number | null;
  eps_90d_ago?: number | null;
  /* 매출 추정 */
  revenue_est?: number | null;
  revenue_low?: number | null;
  revenue_high?: number | null;
  /* 성장률 추정 */
  growth_est?: number | null;
  /* 국내만 — 네이버 컨센서스(증권사 추정 평균). 해외(야후)에는 없다. 금액은 원 */
  source?: "naver";
  op_income_est?: number | null;
  net_income_est?: number | null;
  per_est?: number | null;
  bps_est?: number | null;
  pbr_est?: number | null;
  roe_est?: number | null;
  op_margin_est?: number | null;
  net_margin_est?: number | null;
  debt_ratio_est?: number | null;
  dps_est?: number | null;
}

/** 컨센서스 응답. 서버는 연간·분기를 함께 준다.
 *
 *  api 쪽 타입이 전망행[] 로 적혀 있었다 — 서버는
 *  {annual, quarterly} 를 주는데 배열이라고 선언해 놓은 것이라,
 *  화면이 `as any` 로 우회하고 있었다. 그러면 여기 이름이 하나
 *  바뀌어도 빌드가 아무 말을 안 한다(투자의견 탭이 조용히 빈다).
 *  backend stocks.py 의 get_forecasts 응답 그대로 적는다. */
export interface 전망응답 {
  annual: 전망행[];
  quarterly: 전망행[];
}

/** 분기·연간 지표 흐름 */
export interface 지표흐름 {
  annual: Record<string, unknown>[];
  quarterly: Record<string, unknown>[];
  /** 장부의 돈(재무제표응답의 fin_fx 와 같다) */
  fin_fx?: string | null;
}
