/** 좋다·나쁘다 색 — 높을수록 좋은 것(ROE·영업이익률·유동비율). 좋음 이상이면 good, 나쁨 아래면 warn, 사이는 글자색 */
export function 높을수록(v: number | null | undefined, 좋음: number, 나쁨: number): string | undefined {
  if (v == null || !Number.isFinite(v)) return undefined;
  return v >= 좋음 ? "text-good" : v < 나쁨 ? "text-warn" : "text-text-primary";
}
