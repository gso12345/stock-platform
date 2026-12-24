/**
 * 가치 위치(지금 PER·PBR 이 이 종목의 지난날 가운데 어디쯤인지 — components/stock/ValuationPosition)의 글귀.
 *
 * 주가예측 화면의 글귀 파일(utils/주가예측)에 있던 것을 메뉴를 지우며 옮겼다. 비율을 '0%'·'100%' 로 적지 않는다 —
 * 셈으로 나온 1% 미만은 '그런 날이 없다' 가 아니다(그건 '지금이 가장 싸요' 처럼 따로 말한다).
 */
import type { 가치까닭, 가치날 } from "@/api/valuation";

/** 0.534 → "53%". 1% 미만·99% 넘는 것은 그렇게 적는다 — 0%·100% 는 '절대' 로 읽힌다 */
export function 비율글(p: number | null | undefined): string {
  if (p == null || !Number.isFinite(p)) return "—";
  if (p < 0.01) return "1% 미만";
  if (p > 0.99) return "99% 넘게";
  return `${Math.round(p * 100)}%`;
}

/** "2023-08-24" → "2023년 8월" */
export function 년월글(iso: string): string {
  const [y, m] = iso.split("-");
  return y && m ? `${y}년 ${Number(m)}월` : iso;
}

/** "2024-03-14" → "2024년 3월 14일" */
export function 년월일글(iso: string): string {
  const [y, m, d] = iso.split("-");
  return y && m && d ? `${y}년 ${Number(m)}월 ${Number(d)}일` : iso;
}

/** 본 기간의 길이 — "2023-03-31" ~ "2026-11-11" → "3년 7개월" */
export function 기간길이글(시작: string, 끝: string): string {
  const [y1, m1, d1] = 시작.split("-").map(Number);
  const [y2, m2, d2] = 끝.split("-").map(Number);
  if (![y1, m1, d1, y2, m2, d2].every(Number.isFinite)) return "";
  const 달 = Math.max(0, (y2 - y1) * 12 + (m2 - m1) - (d2 < d1 ? 1 : 0));
  const 해 = Math.floor(달 / 12);
  const 남 = 달 % 12;
  if (해 && 남) return `${해}년 ${남}개월`;
  return 해 ? `${해}년` : `${Math.max(남, 1)}개월`;
}

/** 공식 PER·PBR — 재무 탭의 다른 칸처럼 PER 은 소수 한 자리, PBR 은 두 자리 */
export function 배수글(칸: "per" | "pbr", v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${v.toFixed(칸 === "per" ? 1 : 2)}배`;
}

/** 막대 양 끝·가운데 금의 배수 — 가장 쌀 때 · 가운데 · 가장 비쌀 때 (사용자: "가장 쌀때 가운데 가장 비쌀때가 몇이었는지도
 *  표시해줘").
 *
 *  서버는 날마다 '주가 ÷ 그날 알던 순이익(순자산)' 으로 차례만 센다(주식 수를 안 써서 그 수 자체는 PER 이 아니다). 그래서
 *  공식 값(지금) 에 그 차례의 비율을 곱해 배수로 바꾼다 — 그날 ÷ 지금(vs_now), 지금 ÷ 가운데(vs_median). 바로 아래
 *  '지금보다 28% 낮았어요' 와 같은 셈이라 서로 맞는다. 공식 값이 없으면(0 이하·모름) 적지 않는다 */
export function 끝값들(
  now: number | null | undefined,
  자리: { vs_median: number; cheapest: 가치날; priciest: 가치날 },
): { 낮은: number; 가운데: number; 높은: number } | null {
  if (now == null || !Number.isFinite(now) || now <= 0) return null;
  const 낮은 = now * 자리.cheapest.vs_now;
  const 가운데 = 자리.vs_median > 0 ? now / 자리.vs_median : NaN;
  const 높은 = now * 자리.priciest.vs_now;
  return [낮은, 가운데, 높은].every((v) => Number.isFinite(v) && v > 0) ? { 낮은, 가운데, 높은 } : null;
}

/** 지금이 지난날 가운데 어디쯤인지 — 지금보다 쌌던 날의 비율. 끝이면 그렇게 말한다 */
export function 쌌던날글(below: number): string {
  if (below <= 0) return "지금이 가장 싸요";
  if (below >= 1) return "지금이 가장 비싸요";
  return `지금보다 쌌던 날 ${비율글(below)}`;
}

/** 지금 ÷ 지난날의 가운데 값 — "가운데 값보다 15% 낮아요". 두 배가 넘으면 배로 */
export function 가운데견줌글(vs: number): string {
  if (!Number.isFinite(vs)) return "";
  if (vs >= 2) return `지난날의 가운데 값의 ${vs.toFixed(1)}배예요`;
  const 퍼 = Math.round((vs - 1) * 100);
  if (퍼 === 0) return "지난날의 가운데 값과 거의 같아요";
  return `지난날의 가운데 값보다 ${Math.abs(퍼)}% ${퍼 > 0 ? "높아요" : "낮아요"}`;
}

/** 가장 쌌던·비쌌던 날과 그때의 비율 — "2024년 11월 14일 · 지금보다 30% 낮았어요" */
export function 끝날견줌글(x: 가치날): string {
  const 퍼 = Math.round((x.vs_now - 1) * 100);
  const 견줌 = x.vs_now >= 2 ? `지금의 ${x.vs_now.toFixed(1)}배였어요`
    : 퍼 === 0 ? "지금과 거의 같았어요"
    : `지금보다 ${Math.abs(퍼)}% ${퍼 > 0 ? "높았어요" : "낮았어요"}`;
  return `${년월일글(x.date)} · ${견줌}`;
}

/** 지금 쓴 실적 — "2026년 6월까지 4분기 순이익" · "2025년 12월 결산 연간 순이익" · "2026년 6월 말 순자산" */
export function 가치기준글(칸: "per" | "pbr", 기준: { kind: "ttm" | "annual" | "quarter"; end: string }): string {
  const 때 = 년월글(기준.end);
  if (칸 === "pbr") return `${때} 말 순자산`;
  return 기준.kind === "ttm" ? `${때}까지 4분기 순이익` : `${때} 결산 연간 순이익`;
}

/** 위치를 셀 수 없는 까닭 */
export function 가치까닭글(why: 가치까닭): string {
  switch (why) {
    case "loss": return "최근 1년 순이익이 적자라 위치를 셀 수 없어요";
    case "deficit": return "순자산이 0 이하(자본잠식)라 위치를 셀 수 없어요";
    case "short": return "실적을 안 날이 1년이 안 돼 위치를 셀 수 없어요";
    default: return "실적 자료를 받지 못해 위치를 셀 수 없어요";
  }
}

/** 적자·자본잠식이라 뺀 동안 — "적자였던 2024년 4월 ~ 2025년 3월은 뺐어요". 없으면 null */
export function 뺀동안글(칸: "per" | "pbr", 동안들: { from: string; to: string }[]): string | null {
  if (!동안들.length) return null;
  const 글 = 동안들
    .map((x) => (년월글(x.from) === 년월글(x.to) ? 년월글(x.from) : `${년월글(x.from)} ~ ${년월글(x.to)}`))
    .join(", ");
  return `${칸 === "per" ? "적자였던" : "자본잠식이었던"} ${글}은 뺐어요`;
}
