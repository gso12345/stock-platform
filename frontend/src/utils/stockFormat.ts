/**
 * 종목 상세가 값을 적는 규칙 — 한 자리에 둔다.
 *
 * 점검에서 같은 값이 화면마다 다르게 적혀 있었다.
 *   · 현재가  머리 '₩71,500' · 흐름 '71,500원' · 통계 '71,500'
 *   · PER     통계 '12.34배' · 밸류에이션 '12.3배' · 사용자설정 '12.30x'
 *   · 거래량  통계 '1.2만주'·'1.2M' · 일별 '1.2만'(미국 종목도 '만')
 *   · 고가·저가는 설정(빨강=오름 / 초록=오름)과 상관없이 늘 빨강·파랑
 * 같은 숫자가 두 모양이면 읽는 사람은 둘이 다른 값인 줄 안다.
 */

/** 값을 어떤 돈으로 적을까 — 국내는 원, 해외는 달러, '원화로 보기' 를 켜면 환율을 곱한 원 */
export interface 돈표기 {
  isKR: boolean;
  /** 해외 종목을 원화로 볼지 */
  원화로?: boolean;
  /** 원/달러 — 원화로 볼 때만 쓴다 */
  환율?: number;
}

/** 원화로 적는가 */
export const 원화인가 = (t: 돈표기): boolean => t.isKR || !!t.원화로;

/** 적을 값 — 해외 종목을 원화로 보면 환율을 곱한다 */
export function 환산값(v: number, t: 돈표기): number {
  return !t.isKR && t.원화로 && t.환율 && t.환율 > 0 ? v * t.환율 : v;
}

/** 한 주 값(가격·EPS·목표가) — '₩71,500' · '$123.45'. 없으면 null */
export function 가격글(v: number | null | undefined, t: 돈표기): string | null {
  if (v == null || !Number.isFinite(v)) return null;
  const 값 = 환산값(v, t);
  return 원화인가(t)
    ? `₩${Math.round(값).toLocaleString("ko-KR")}`
    : `$${값.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** 배수(PER·PBR·PSR) — 어디서나 소수 둘째 자리 + '배' */
export function 배수글(v: number | null | undefined): string | null {
  return v == null || !Number.isFinite(v) ? null : `${v.toFixed(2)}배`;
}

/** 퀀트 세부 지표 — 배수는 위와 같이, 나머지(% 등)는 소수 둘째 자리까지. 서버가 준 수를 그대로 적으면
 *  '선행PER 2.211828배' 처럼 자리가 길게 늘어졌다 */
export function 지표글(v: number, 단위: string): string {
  return 단위 === "배" ? 배수글(v) ?? "—" : `${Number(v.toFixed(2))}${단위}`;
}

/** 나라 돈의 우리말 이름 — 'TWD' → '대만 달러'. 이름은 브라우저가 안다(모르는 돈·옛 브라우저면 코드 그대로) */
export function 돈이름(코드: string): string {
  if (코드 === "TWD") return "대만 달러";              // 브라우저는 '신 타이완 달러' 라고 한다
  try { return new Intl.DisplayNames("ko", { type: "currency" }).of(코드) ?? 코드; } catch { return 코드; }
}

/** 전일 종가와 견준 색 — 네이버처럼 고가·저가·시가를 전일 종가보다 높으면 오름 색, 낮으면 내림 색, 같으면 글자색.
 *  예전엔 고가는 늘 빨강, 저가는 늘 파랑이라 초록=오름 설정에서는 고가가 '내림' 색이었고, 전일 종가보다 낮은 고가도
 *  빨강이었다 */
export function 전일대비색(v: number | null | undefined, 전일: number | null | undefined,
                         색: { 오름: string; 내림: string }): string | undefined {
  if (v == null || 전일 == null || !Number.isFinite(v) || !Number.isFinite(전일) || 전일 <= 0) return undefined;
  if (v > 전일) return 색.오름;
  if (v < 전일) return 색.내림;
  return undefined;
}

/* ── 애널리스트 등급 ────────────────────────────────────────── */

/** 증권사 등급 한국어 — 야후가 주는 영어 등급을 그대로 적고 있었다('Overweight' · 'Market Perform') */
const 등급사전: Record<string, string> = {
  "strong buy": "강력매수", "buy": "매수", "outperform": "시장수익률 상회", "market outperform": "시장수익률 상회",
  "sector outperform": "업종수익률 상회", "overweight": "비중확대", "positive": "긍정적", "accumulate": "매수(추가)",
  "add": "매수(추가)", "top pick": "최선호", "long-term buy": "장기매수", "long term buy": "장기매수",
  "speculative buy": "투기적매수", "conviction buy": "확신매수",
  "hold": "보유", "neutral": "중립", "equal-weight": "비중중립", "equal weight": "비중중립",
  "market perform": "시장수익률", "sector perform": "업종수익률", "peer perform": "업종수익률",
  "in-line": "시장수익률", "in line": "시장수익률", "perform": "시장수익률", "sector weight": "업종비중",
  "market weight": "시장비중", "mixed": "중립",
  "underweight": "비중축소", "underperform": "시장수익률 하회", "market underperform": "시장수익률 하회",
  "sector underperform": "업종수익률 하회", "reduce": "비중축소", "negative": "부정적",
  "sell": "매도", "strong sell": "강력매도",
};

/** 'Overweight' → '비중확대'. 사전에 없으면(국내 증권사의 한글 등급 등) 그대로 */
export function 등급한글(g: string | null | undefined): string {
  const 원문 = (g ?? "").trim();
  if (!원문) return "";
  return 등급사전[원문.toLowerCase().replace(/\s+/g, " ")] ?? 원문;
}

/** 등급이 매수 쪽(1)·가운데(0)·매도 쪽(-1)·모름(null) 인가 — 색을 고르는 데 쓴다 */
export function 등급쪽(g: string | null | undefined): 1 | 0 | -1 | null {
  const l = (g ?? "").toLowerCase();
  if (!l) return null;
  if (/(under|sell|reduce|negative|매도|축소|하회)/.test(l)) return -1;
  if (/(buy|outperform|overweight|positive|accumulate|\badd\b|top pick|매수|확대|상회|최선호)/.test(l)) return 1;
  if (/(hold|neutral|equal|perform|in-line|in line|weight|mixed|보유|중립|시장수익률|업종)/.test(l)) return 0;
  return null;
}

/** 리포트의 '액션' 칸 — 등급 변화(야후 Action)와 목표가 변화(priceTargetAction)를 함께 읽는다.
 *
 *  예전엔 목표가 변화만 봐서, 등급을 올렸는데 목표가가 그대로면 '유지' 였고, 그 밖에는 'reit'·'main' 같은 원문
 *  코드가 그대로 보였다 */
export function 의견변화(action: string | null | undefined, priceAction: string | null | undefined): {
  글: string; 쪽: 1 | 0 | -1;
} {
  const a = (action ?? "").toLowerCase().trim();
  const p = (priceAction ?? "").toLowerCase().trim();
  const 목표 = p === "raises" ? "목표가↑" : p === "lowers" ? "목표가↓" : "";
  if (a === "up") return { 글: 목표 ? `등급↑ · ${목표}` : "등급↑", 쪽: 1 };
  if (a === "down") return { 글: 목표 ? `등급↓ · ${목표}` : "등급↓", 쪽: -1 };
  if (a === "init") return { 글: "신규", 쪽: 0 };
  /* main(유지)·reit(재확인) — 등급은 그대로. 목표가가 움직였으면 그것을 적는다 */
  if (목표) return { 글: 목표, 쪽: p === "raises" ? 1 : -1 };
  if (a === "reit") return { 글: "재확인", 쪽: 0 };
  if (a === "main" || p === "maintains") return { 글: "유지", 쪽: 0 };
  if (p === "announces") return { 글: "목표가 제시", 쪽: 0 };
  return { 글: "—", 쪽: 0 };
}

/* ── 투자의견 합의(1~5점) ───────────────────────────────────── */

/** 합의 점수 → 이름. 글자와 색이 **같은 경계**를 쓴다 — 예전 머리 줄은 글자는 3.5·2.5, 색은 4·3 에서 갈려
 *  3.5~4점 '매수' 가 노랑, 2.5~3점 '보유' 가 빨강이었다 */
export function 합의이름(점수: number | null | undefined): string | null {
  if (점수 == null || !Number.isFinite(점수)) return null;
  return 점수 >= 4.5 ? "강력매수" : 점수 >= 3.5 ? "매수" : 점수 >= 2.5 ? "보유" : 점수 >= 1.5 ? "매도" : "강력매도";
}

/** 합의 점수의 쪽 — 매수 쪽 1, 보유 0, 매도 쪽 -1 (합의이름과 같은 경계) */
export function 합의쪽(점수: number | null | undefined): 1 | 0 | -1 | null {
  if (점수 == null || !Number.isFinite(점수)) return null;
  return 점수 >= 3.5 ? 1 : 점수 >= 2.5 ? 0 : -1;
}

/** 의견 분포 → 1~5점 평균. 표가 없으면 null */
export function 합의점수(cs: {
  strong_buy?: number; buy?: number; hold?: number; sell?: number; strong_sell?: number;
} | null | undefined): { 점수: number | null; 표수: number } {
  if (!cs) return { 점수: null, 표수: 0 };
  const n = (x: number | undefined) => (Number.isFinite(x) ? Number(x) : 0);
  const 표수 = n(cs.strong_buy) + n(cs.buy) + n(cs.hold) + n(cs.sell) + n(cs.strong_sell);
  if (표수 <= 0) return { 점수: null, 표수: 0 };
  const 합 = n(cs.strong_buy) * 5 + n(cs.buy) * 4 + n(cs.hold) * 3 + n(cs.sell) * 2 + n(cs.strong_sell);
  return { 점수: 합 / 표수, 표수 };
}
