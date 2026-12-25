/** 넣을 돈을 비중대로 나눠 종목마다 몇 주인지 낸다 — 투자 대가와 공유 포트폴리오를 내 포트폴리오에 담을 때. */

/** 담을 통화 — 내 자산 종목 추가 창의 '입력 통화'와 같다 */
export type 담을통화 = "KRW" | "USD";

export interface 비중종목 { symbol: string; market: string; name: string; weight: number }

/** price — 그 종목의 통화로 적은 오늘 시세(국내 원, 해외 달러). 달러 — 산 값 */
export interface 나눈줄 { symbol: string; market: string; name: string; shares: number; price: number; 달러: number }

const 국내 = (x: { market: string }) => x.market === "KR";

/** 넣을 돈(달러)을 고른 종목의 비중대로 나눠 오늘 시세로 주식 수를 낸다(넷째 자리에서 버림 — 넣을 돈을 넘지 않게).
 *  시세를 못 받은 종목은 빼고 남은 종목끼리 비중을 다시 나눈다. 너무 적어 0주가 되는 것도 뺀다.
 *  국내 종목은 원화 시세라 환율이 있어야 한다 */
export function 금액나누기(
  고른것: 비중종목[], 시세: Map<string, number>, 달러: number, 환율 = 0,
): { 줄: 나눈줄[]; 뺀것: string[] } {
  if (!(달러 > 0)) return { 줄: [], 뺀것: 고른것.map((x) => x.symbol) };
  const 달러값 = (x: 비중종목) => (시세.get(x.symbol) ?? 0) / (국내(x) ? 환율 : 1);
  const 값있음 = 고른것.filter((x) => { const p = 달러값(x); return Number.isFinite(p) && p > 0; });
  const 합 = 값있음.reduce((s, x) => s + Math.max(0, x.weight), 0);
  const 줄: 나눈줄[] = [];
  const 뺀것 = 고른것.filter((x) => !값있음.includes(x)).map((x) => x.symbol);
  for (const x of 값있음) {
    const 한주 = 달러값(x);
    /* 비중을 모르면(0) 고른 것끼리 똑같이. 곱하고 나서 나눈다 — 7000 × (10/70) 은 999.999… 라 25주가 24.9999주가 된다 */
    const 몫돈 = 합 > 0 ? (달러 * Math.max(0, x.weight)) / 합 : 달러 / 값있음.length;
    const shares = Math.floor((몫돈 / 한주) * 10_000 + 1e-6) / 10_000;
    if (shares <= 0) { 뺀것.push(x.symbol); continue; }
    줄.push({ symbol: x.symbol, market: x.market, name: x.name, shares, price: 시세.get(x.symbol)!, 달러: shares * 한주 });
  }
  return { 줄, 뺀것 };
}

/** 서버에 보낼 한 줄 — 국내 종목은 늘 원. 해외 종목은 원화면 평단을 원(오늘 시세 × 오늘 환율, 원 단위 반올림)으로,
 *  달러면 달러 평단에 오늘 환율을 매수 환율로 붙인다. 내 자산이 원화로 담은 해외 종목은 평단을 원으로 읽고(매수 환율
 *  없음), 달러로 담은 것은 매수 환율로 원화 매입금액을 낸다 — 둘 다 담는 날의 원화 매입금액은 같다 */
export function 담을줄(x: 나눈줄, 통화: 담을통화, 환율: number) {
  const 기본 = { symbol: x.symbol, market: x.market, name: x.name, shares: x.shares };
  if (국내(x)) return { ...기본, avg_price: x.price, currency: "KRW" as const, input_exchange_rate: null };
  return 통화 === "KRW"
    ? { ...기본, avg_price: Math.round(x.price * 환율), currency: "KRW" as const, input_exchange_rate: null }
    : { ...기본, avg_price: x.price, currency: "USD" as const, input_exchange_rate: 환율 > 0 ? 환율 : null };
}

/** 주식 수 — 소수는 넷째 자리까지 */
export function 주식수글(n: number): string {
  return n.toLocaleString("ko-KR", { maximumFractionDigits: 4 });
}

/** 원 — 만 원 아래는 버리지 않고 그대로(천 단위 쉼표) */
export function 원글(v: number): string {
  return `${Math.round(v).toLocaleString("ko-KR")}원`;
}
