// 퀀트 등급(S/A/B/C/D/F) 및 점수에 따른 색상 분류 — Quant.tsx, StockDetail.tsx 공용
/* 등급은 종합 점수의 **시장 안 순위**다(서버 quant_score.RANK_GRADES). 예전엔 점수 구간(90·80·60…)이라
   백분위들의 평균이 50 근처에 몰려 S·A 가 거의 안 나왔다(36종목 중 0) */
export const GRADE_BANDS: { grade: string; range: string }[] = [
  { grade: "S", range: "상위 5% 안" },
  { grade: "A", range: "상위 5~20%" },
  { grade: "B", range: "상위 20~50%" },
  { grade: "C", range: "상위 50~80%" },
  { grade: "D", range: "상위 80~95%" },
  { grade: "F", range: "하위 5%" },
];

/** '상위 12%' · '하위 0.5%' — 절반보다 아래면 아래에서 센다('상위 99.5%' 는 어색하고, 반올림하면 '상위 100%' 가
 *  된다). 10% 아래는 소수 한 자리, 0.1 보다 작게는 안 적는다(서버도 0.1 에서 자른다) */
export function 상위글(pct: number | null | undefined): string | null {
  if (pct == null || !Number.isFinite(pct)) return null;
  const 적기 = (x: number) => (x < 10 ? x.toFixed(1) : String(Math.round(x)));
  return pct > 50 ? `하위 ${적기(Math.max(100 - pct, 0.1))}%` : `상위 ${적기(pct)}%`;
}

/** 지표를 무엇과 견줘 매겼나 — '기술 업종 812곳 중', '미국 상장 주식 4,980곳 중', '고정 기준' */
export function 기준글(b: { type: string; label?: string | null; n?: number } | null | undefined): string | null {
  if (!b) return null;
  const 수 = b.n != null ? `${b.n.toLocaleString("ko-KR")}곳 중` : "";
  if (b.type === "sector") return `${b.label ?? ""} 업종 ${수}`.trim();
  if (b.type === "market") return `${b.label ?? "시장"} ${수}`.trim();
  if (b.type === "fixed") return "고정 기준";
  return b.label ?? null;
}

/* 색 — 점수·등급은 '좋다·나쁘다' 이지 '오른다·내린다' 가 아니다. 예전엔 초록·빨강(accent-green·red)이라, 빨강=오름
   으로 보는 사람에게 낮은 점수가 '올랐다' 로 읽혔다. 그 뒤로 좋음·주의 색(초록·호박)을 썼는데 화면이 신호등처럼
   요란했다(사용자: "퀀트점수 색깔 별로야 바꿔줘"). 이제 퀀트 전용 색(index.css --score-*): 높낮이는 앱의 파랑 한 색,
   약한 것만 주황. 등급 글자는 S 보라 · A/B 파랑 · C 글자색 · D/F 주황 */
export function gradeColor(grade: string | null | undefined) {
  if (!grade) return "text-text-muted";
  if (grade.startsWith("S")) return "text-accent-purple";
  if (grade.startsWith("A") || grade.startsWith("B")) return "text-score-hi-ink";
  if (grade.startsWith("C")) return "text-text-secondary";
  return "text-score-lo-ink";
}

/** 점수 글자 색 — 60 이상 진한 글자, 40 이상 옅은 글자, 그 아래만 주황. 숫자는 파랑으로 칠하지 않는다 — 빨강/파랑
 *  설정에서 파랑 숫자는 '내렸다' 로 읽힌다. 높낮이 색은 막대·게이지(QuantScoreView 의 점수색값)가 맡고, 경계는 같다 */
export function scoreColor(s: number | null) {
  return s == null ? "text-text-muted" : s >= 60 ? "text-text-primary" : s >= 40 ? "text-text-secondary" : "text-score-lo-ink";
}
