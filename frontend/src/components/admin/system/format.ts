/** 시스템 탭의 이름표와 글 — 뒤에서 도는 일·캐시 이름, 지난 시간, 빠르기 등급. */

export const TASK_LABEL: Record<string, string> = {
  "periodic-refresh": "주기 갱신 (지수·뉴스)",
  "watched-prices":   "실시간 시세",
  "startup-prefetch": "시작 시 초기 수집",
};
/** 캐시 키 접두사가 무엇인지 사람 말로 */
export const PREFIX_LABEL: Record<string, string> = {
  price: "종목 시세", ohlcv: "차트 데이터", idx_ohlcv: "지수 차트",
  news: "뉴스", idx: "지수", fund: "재무 지표", rank: "순위",
  extra: "환율·금리", search: "검색 결과", quant: "퀀트 점수",
};

export function 초를사람말로(s: number | null): string {
  if (s == null) return "없음";
  if (s < 60) return `${s}초 전`;
  if (s < 3600) return `${Math.floor(s / 60)}분 전`;
  if (s < 86400) return `${Math.floor(s / 3600)}시간 전`;
  return `${Math.floor(s / 86400)}일 전`;
}
export function 기간(s: number): string {
  if (s < 60) return `${s}초`;
  if (s < 3600) return `${Math.floor(s / 60)}분`;
  if (s < 86400) return `${Math.floor(s / 3600)}시간 ${Math.floor((s % 3600) / 60)}분`;
  return `${Math.floor(s / 86400)}일 ${Math.floor((s % 86400) / 3600)}시간`;
}
/** 메모리 추이 스파크라인의 막대 높이(%).
 *
 * 눈금을 min~max 에 딱 맞추면 240→246MB 같은 잔물결도 바닥에서 천장까지
 * 치솟은 것처럼 보인다. 512MB 짜리 프로세스에서 6MB 흔들림은 작게 보여야
 * 한다 — 그래서 눈금 폭에 하한(10MB 또는 최대값의 5% 중 큰 쪽)을 둔다. */
export function 추이막대높이(v: number, min: number, max: number): number {
  const 폭 = Math.max(max - min, 10, max * 0.05);
  const 바닥 = max - 폭;
  return Math.min(100, Math.max(8, ((v - 바닥) / 폭) * 100));
}

/** 기울기를 '누수'라고 말해도 되는 시점.
 *
 * 서버가 막 뜬 직후에는 RSS 가 원래 오른다 — 캐시가 차고 스레드가 생기는
 * 과정이다. 그걸 보고 경고를 띄우면 재시작할 때마다 거짓 경보가 된다. */
export const 추이_판단_최소_분 = 30;

export function level(pct: number) {
  return pct >= 85 ? { bar: "bg-accent-red", text: "text-accent-red" }
       : pct >= 70 ? { bar: "bg-accent-amber", text: "text-accent-amber" }
       :             { bar: "bg-accent-green", text: "text-accent-green" };
}
