/** 투자 대가 — 버핏·애크먼·국민연금 … 이 미국 SEC 에 분기마다 낸 미국 주식 보유(13F) */
import api from "./client";

/** 앞 분기보다 주식 수가 — new 새로 삼 · add 늘림 · reduce 줄임 · same 그대로 · null 앞 분기를 모름 */
export type 보유변화 = "new" | "add" | "reduce" | "same" | null;

/** 보유 종목 한 줄(다 판 종목도 같은 꼴 — 그때는 prev_weight 가 앞 분기 비중) */
export interface 대가종목 {
  cusip: string;
  /** 13F 에 적힌 이름(대문자 약어 — 'APPLE INC') */
  issuer: string;
  cls: string;
  /** 분기 말 평가액(달러) */
  value: number;
  shares: number;
  /** 주식 평가액 합에서 차지하는 몫(%) */
  weight?: number;
  prev_weight?: number;
  prev_shares?: number | null;
  change?: 보유변화;
  /** 주식 수가 몇 % 늘고 줄었나 */
  change_pct?: number | null;
  /** 우리 화면의 티커 — 모르면 null */
  symbol: string | null;
  /** 눌러서 종목 화면으로 갈 수 있으면 'US' */
  market: string | null;
  /** 보일 이름(한국어 별칭 → 종목 DB 이름 → 13F 이름) */
  display: string;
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
  count?: number;
  /** 다 나왔어야 할 분기보다 오래된 공시뿐(공시를 멈춘 곳) */
  stale?: boolean;
  new?: number;
  add?: number;
  reduce?: number;
  sold?: number;
  top?: 대가요약종목[];
}

/** 여럿이 함께 고른 종목 — who 는 대가 id */
export interface 모두의종목 {
  symbol: string | null;
  market: string | null;
  display: string;
  count: number;
  weight_sum: number;
  who: string[];
}

export interface 대가목록 {
  gurus: 대가요약[];
  consensus: { held: 모두의종목[]; bought: 모두의종목[]; sold: 모두의종목[] };
  /** 지금 다 나왔어야 할 가장 최근 분기 말('2026-09-30') */
  basis_period: string;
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
  count?: number;
  stale?: boolean;
  basis_period?: string;
  holdings?: 대가종목[];
  /** 보내지 않은 작은 종목들(평가액 순 300 뒤) */
  rest?: { count: number; value: number; weight: number };
  sold?: 대가종목[];
  sold_count?: number;
  options?: { count: number; value: number };
  bonds?: { count: number; value: number };
  /** SEC 원문 폴더 */
  source_url?: string;
}

export const gurusApi = {
  list: () => api.get<대가목록>("/gurus").then((r) => r.data),
  detail: (id: string) => api.get<대가상세>(`/gurus/${encodeURIComponent(id)}`).then((r) => r.data),
};
