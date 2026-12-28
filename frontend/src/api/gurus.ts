/** 투자 대가 — 버핏·애크먼·국민연금 … 이 미국 SEC 에 분기마다 낸 미국 주식 보유(13F) */
import api from "./client";

/** 앞 분기보다 주식 수가 — new 새로 삼 · add 늘림 · reduce 줄임 · same 그대로 · null 앞 분기를 모름 */
export type 보유변화 = "new" | "add" | "reduce" | "same" | null;

/** 보유 종목 한 줄(다 판 종목도 같은 꼴 — 그때는 prev_weight 가 앞 분기 비중).
 *  서버는 화면이 쓰는 칸만, 값이 있을 때만 보낸다(모르는 티커·앞 분기를 모르는 변화는 칸이 없다 — 천 종목 가까운 곳도
 *  다 보내니까) */
export interface 대가종목 {
  /** 분기 말 평가액(달러) */
  value: number;
  /** 주식 평가액 합에서 차지하는 몫(%) */
  weight?: number;
  prev_weight?: number;
  change?: 보유변화;
  /** 주식 수가 몇 % 늘고 줄었나(액면분할·병합은 비율을 맞춰 견준 값) */
  change_pct?: number | null;
  /** 액면분할 비율 — 2 면 2:1 분할, 0.1 이면 1:10 병합. 앞 분기 주식 수를 이만큼 곱해 견줬다 */
  split?: number | null;
  /** 티커 — 우리 종목 DB 에 없으면 결제 불이행 자료의 티커(누를 수 없다). 모르면 없다 */
  symbol?: string | null;
  /** 눌러서 종목 화면으로 갈 수 있으면 'US'·'ETF' */
  market?: string | null;
  /** 보일 이름(한글 이름 → 종목 DB 이름 → 펀드는 결제 불이행 자료의 이름 → 13F 이름을 다듬은 것) */
  display: string;
  /** 한글로 보이는 종목의 영문 이름(소문자) — 영어로 찾을 때 */
  en?: string;
  /** 이제 거래되지 않는 종목(인수되거나 상장 폐지됐다) */
  gone?: boolean;
  /** 증권 번호가 바뀐 종목(본사 이전·회사를 다시 세움)이 앞 분기에 적혀 있던 이름. 그 주식 수와 견줬다 */
  from_name?: string;
}

/** 공시 뒤 수익률 — 공시한 날 종가에 그 비중대로 샀다면 지금까지(주가만, 배당 빼고) */
export interface 공시뒤수익률 {
  /** 공시한 날 */
  since: string;
  /** 마지막 종가의 날 */
  asof: string;
  /** 수익률(%) — 잰 종목들의 비중으로 나눈 값 */
  ret: number;
  /** 잰 종목들의 비중 합(%) — 비중 큰 종목부터 80% 언저리까지 잰다 */
  cover: number;
  /** 같은 동안 S&P 500(SPY) 수익률(%) */
  spy: number | null;
}

/** 분기별 흐름 — 오래된 분기부터. weights 는 periods 와 같은 차례(그 분기 상위 200종목 밖이면 null) */
export interface 분기흐름 {
  periods: string[];
  totals: (number | null)[];
  counts: (number | null)[];
  rows: { symbol?: string | null; market?: string | null; display: string; weights: (number | null)[] }[];
}

/** 업종별 비중(%) — ETF 는 'ETF', 모르는 것은 '기타'(맨 뒤) */
export interface 업종비중 {
  name: string;
  weight: number;
}

/** 탭마다 몇 종목인가 — 서버가 보낸 종목으로 센다(목록 카드의 신규·추가·축소·매도와 같은 수) */
export interface 대가탭수 {
  all: number;
  new: number;
  add: number;
  reduce: number;
  same: number;
  sold: number;
}

export interface 대가요약종목 {
  symbol: string | null;
  market: string | null;
  display: string;
  weight: number;
  change: 보유변화;
}

export interface 대가요약 {
  id: string;
  name: string;
  en: string;
  firm: string;
  style: string;
  /** 서버가 아직 이 사람의 공시를 못 받았으면 false — 아래 칸이 없다 */
  loaded: boolean;
  period?: string;
  filed?: string;
  prev_period?: string | null;
  total?: number;
  /** 공시에 적힌 종목 수 */
  count?: number;
  /** 3천 종목 넘게 굴리는 곳(시타델 …)만 있다 — 이번이나 앞 분기에 평가액이 이 등수 안에 든 종목만 보내고 센다. 평가액(total)·
   *  종목 수(count)·비중은 공시 전부로 센 것이다 */
  keep?: number;
  /** 다 나왔어야 할 분기보다 오래된 공시뿐(공시를 멈춘 곳) */
  stale?: boolean;
  new?: number;
  add?: number;
  reduce?: number;
  sold?: number;
  top?: 대가요약종목[];
  returns?: 공시뒤수익률 | null;
}

/** 이번 분기에 한 회사를 신규·추가·유지·축소·매도한 대가 id — 한 사람은 한 곳에만 든다 */
export interface 사고판사람 {
  new: string[];
  add: string[];
  same: string[];
  reduce: string[];
  sold: string[];
}

/** 여럿이 함께 고른 종목 — who(대가 id)와 count 는 그 목록의 사람(담은 · 신규·추가한 · 축소·매도한 · 새로 크게 산).
 *  종류가 여럿인 회사(구글 GOOGL·GOOG)는 합쳐 한 줄이다. ? 는 예전 서버가 보내지 않는 칸(배포가 엇갈린 몇 분) */
export interface 모두의종목 {
  symbol: string | null;
  market: string | null;
  display: string;
  count: number;
  weight_sum: number;
  who: string[];
  /** 순매수 인원 — 신규·추가한 사람 − 축소·매도한 사람 */
  net?: number;
  moves?: 사고판사람;
  /** 지금 들고 있는 사람 수 */
  holders?: number;
  /** '새로 크게 산' 목록에서 — 가장 크게 실은 사람의 비중(%). who 도 비중 큰 순이다 */
  weight?: number;
  /** 이제 거래되지 않는 종목 */
  gone?: boolean;
}

/** 여럿이 고른 종목의 목록들 — 스무 개까지. 많이 담은 · 순매수 · 순매도 · 신규·추가 · 축소·매도 · 새로 크게 산.
 *  뒤의 셋은 예전 서버가 보내지 않는다 */
export interface 고른목록들 {
  held: 모두의종목[];
  bought: 모두의종목[];
  sold: 모두의종목[];
  added?: 모두의종목[];
  cut?: 모두의종목[];
  fresh?: 모두의종목[];
}

/** 다음 분기 공시 */
export interface 다음공시 {
  /** 다음 분기 말('2026-12-31') */
  period: string;
  /** 내야 하는 마지막 날('2027-02-16') */
  due: string;
  /** 벌써 낸 사람 수 */
  filed: number;
}

export interface 대가목록 {
  gurus: 대가요약[];
  consensus: 고른목록들;
  /** 지금 다 나왔어야 할 가장 최근 분기 말('2026-09-30') */
  basis_period: string;
  next?: 다음공시;
  /** 서버가 뒤에서 SEC 공시를 받는 중 */
  refreshing: boolean;
  /** 받은 것이 하나도 없는데 받기도 실패했다 */
  failed: boolean;
  /** 실패한 까닭이 SEC 연락 이메일이 없어서다(관리자 화면 › 시스템에서 넣는다) */
  needs_contact?: boolean;
}

export interface 대가상세 {
  id: string;
  name: string;
  en: string;
  firm: string;
  style: string;
  loaded: boolean;
  refreshing: boolean;
  failed?: boolean;
  needs_contact?: boolean;
  filer?: string;
  period?: string;
  filed?: string;
  /** 뒤에 낸 고친 공시(13F-HR/A)를 얹었다 */
  amended?: boolean;
  prev_period?: string | null;
  prev_total?: number | null;
  total?: number;
  /** 공시에 적힌 종목 수 */
  count?: number;
  /** 큰 것만 보내는 곳 — 대가요약의 keep 과 같다 */
  keep?: number;
  stale?: boolean;
  basis_period?: string;
  /** 보유 종목(평가액 큰 것부터) — keep 이 없으면 전부 */
  holdings?: 대가종목[];
  /** 공시에는 있지만 보내지 않은 작은 종목들 — keep 이 없으면 0 */
  rest?: { count: number; value: number; weight: number };
  sold?: 대가종목[];
  sold_count?: number;
  counts?: 대가탭수;
  options?: { count: number; value: number };
  bonds?: { count: number; value: number };
  /** SEC 원문 폴더 */
  source_url?: string;
  /** 지난 분기들(최대 8)의 평가액·종목 수와 지금 상위 10종목의 분기별 비중 — 두 분기가 안 되면 null */
  flow?: 분기흐름 | null;
  sectors?: 업종비중[];
  returns?: 공시뒤수익률 | null;
}

/** 이 종목을 가진 대가 한 사람 — weight 는 그 사람 포트폴리오에서 이 종목의 몫(%) */
export interface 가진대가 {
  id: string;
  name: string;
  en: string;
  firm: string;
  style: string;
  /** 그 사람의 마지막 13F 분기 말 */
  period: string;
  /** 다 나왔어야 할 분기보다 오래된 공시뿐(공시를 멈춘 곳) */
  stale: boolean;
  weight?: number | null;
  value?: number | null;
  change?: 보유변화;
  change_pct?: number | null;
  split?: number | null;
}

/** 이번 분기에 이 종목을 다 판 대가 — prev_weight 는 앞 분기 비중 */
export interface 판대가 {
  id: string;
  name: string;
  en: string;
  firm: string;
  style: string;
  period: string;
  stale: boolean;
  prev_weight?: number | null;
  value?: number | null;
}

/** 종목 상세의 '이 종목을 가진 투자 대가' — 종류가 여럿인 회사(구글)는 합친 값이다 */
export interface 이종목대가 {
  symbol: string;
  /** 비중 큰 순 — 공시를 멈춘 사람은 뒤로 */
  holders: 가진대가[];
  sold: 판대가[];
  /** 순매수 인원과 신규·추가·유지·축소·매도한 사람 수(공시를 멈춘 사람은 뺀다) — 목록의 '많이 고른 종목' 과 같은 셈 */
  net?: number;
  moves?: Record<keyof 사고판사람, number>;
  /** 합친 종류들(['GOOGL', 'GOOG']) — 하나뿐이면 없다 */
  symbols?: string[];
  /** 분기마다 이 종목을 가졌던 대가 수(오래된 분기부터, 많아야 여덟) */
  trend?: { periods: string[]; counts: number[] };
  basis_period: string;
  /** 서버가 받은 공시가 하나라도 있나 — 없으면(SEC 연락 이메일을 아직 안 넣었다) 아무도 없는 것과 같다 */
  loaded: boolean;
}

/** 내 종목 가운데 대가가 가졌거나 이번 분기에 판 것 — '많이 담은' 과 같은 줄에 물은 기호(asked)가 달렸다 */
export interface 내종목대가 {
  rows: (모두의종목 & { asked: string[] })[];
  basis_period: string;
  loaded: boolean;
}

/** 한 번에 물을 수 있는 종목 수(backend consensus 의 종목최대) */
export const 물을종목최대 = 200;

export const gurusApi = {
  list: () => api.get<대가목록>("/gurus").then((r) => r.data),
  detail: (id: string) => api.get<대가상세>(`/gurus/${encodeURIComponent(id)}`).then((r) => r.data),
  holders: (symbol: string) =>
    api.get<이종목대가>(`/gurus/holders/${encodeURIComponent(symbol)}`).then((r) => r.data),
  /** 이 종목들을 가진 대가 — 종목 기호만 보낸다(누구의 종목인지는 보내지 않는다 — client 의 토큰붙일까) */
  stocks: (symbols: string[]) => api.post<내종목대가>("/gurus/stocks", { symbols }).then((r) => r.data),
  /** 내가 팔로우한 대가 id — 새 13F 공시가 나오면 알림을 받는다(로그인해야) */
  follows: () => api.get<{ follows: string[] }>("/gurus/follows").then((r) => r.data.follows),
  follow: (id: string) =>
    api.put<{ follows: string[] }>(`/gurus/${encodeURIComponent(id)}/follow`).then((r) => r.data.follows),
  unfollow: (id: string) =>
    api.delete<{ follows: string[] }>(`/gurus/${encodeURIComponent(id)}/follow`).then((r) => r.data.follows),
};
