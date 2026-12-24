/** 차트에 넣는 자료 — 봉 다듬기, 계열 값, 색, 새 자료가 와도 보던 구간 지키기. */
import { OHLCV } from "@/components/chart/indicators";
import { type ColorScheme } from "@/store/settingsStore";
import { 오름색, 내림색 } from "@/hooks/usePnlColors";

/** 테마별 계열 색 실제 값 — index.css 의 --chart-1..8 과 같다(DesignTokens 시험이 둘을 맞춰 본다) */
export const 계열값 = {
  dark:  ["#338ced","#e76624","#00a888","#d28e05","#e24d8b","#0aac23","#9887ef","#eb6263"],
  light: ["#257de0","#f47230","#00b894","#f2a600","#ee7fac","#008a17","#6a4ce2","#ec4647"],
} as const;

/** '계열:n' 을 그 테마의 색으로. 예전에 담긴 hex 는 그대로 */
export function 계열풀기(색: string, 계열: readonly string[]): string {
  const m = /^계열:(\d)$/.exec(색);
  return m ? (계열[Number(m[1])] ?? 계열[0]) : 색;
}

/* ── 차트 색상 ──────────────────────────────────────────── */
export function hexToRgba(hex: string, alpha: number) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

/** 캔버스 차트의 판 색 — 캔버스는 CSS 변수를 못 써서 index.css 의 카드·테두리·버금 글자 값을 여기 옮겨 적는다
 *  (같은지는 StockChart.theme 시험이 index.css 와 맞대 본다). 다크는 두 디자인이 다르다 — 새 디자인 먹색 · 예전 남색 */
export const 차트판 = {
  light:   { card: "#ffffff", border: "#cbd5e1", text: "#475569" },
  dark:    { card: "#1b1d22", border: "#2a2c32", text: "#aab0ba" },
  예전dark: { card: "#1a1f2e", border: "#232840", text: "#94a3b8" },
} as const;

/** 밝음 — 지금 화면이 라이트인가(use밝은테마). 예전엔 여기서 클래스를 한 번 읽어, 차트가 떠 있는 동안 테마가 바뀌면
 *  옛 색이 남았다. 예전디자인 — 설정에서 예전 디자인을 골랐는가(use예전디자인) */
export function getThemeColors(colorScheme: ColorScheme, isLight: boolean, 예전디자인 = false) {
  /* 상승/하락 색 — 설정의 색상 테마(빨강/파랑 vs 초록/빨강)를 손익 색과 같은 자리(오름색·내림색)에서 가져온다.
     여기에 값을 따로 적어 두면 한쪽만 고쳐져, 같은 화면 안에서 빨강이 한 번은 오름이고 한 번은 내림이 된다 */
  const up   = 오름색(colorScheme);
  const down = 내림색(colorScheme);
  const 판 = isLight ? 차트판.light : 예전디자인 ? 차트판.예전dark : 차트판.dark;
  const text = 판.text;
  return {
    card:   판.card,
    border: 판.border,
    up, down,
    text,
    blue:   "#3b82f6",
    /** 계열 색(이 테마의 값) — 보조지표 선·이동평균선 */
    계열:   isLight ? 계열값.light : 계열값.dark,
    /** 과매수·과매도 같은 기준선 — 옅은 회색 점선. 예전엔 위는 빨강·아래는 초록으로 박혀 있어 빨강/파랑을 쓰는
     *  사람에게는 '오름' 색이 과매수에 그어졌다. 기준은 자료가 아니라 자다 */
    기준선: hexToRgba(text, 0.45),
  };
}

export function preprocessData(data: OHLCV[]) {
  return data.filter(d => d.close > 0).map(d => {
    const raw = d.date.replace(/^(\d{4})(\d{2})(\d{2})/, "$1-$2-$3");
    const isIntraday = raw.length > 10;
    const time = isIntraday
      ? Math.floor(new Date(raw.replace(" ", "T")).getTime() / 1000)
      : raw.slice(0, 10);
    return { ...d, date: raw.slice(0, 10), time };
  });
}
/** 봉의 차트 시각 */
export const ct = (d: any) => (d.time !== undefined ? d.time : d.date) as any;
/** 지표 값 → 선 자료 */
export const 선값 = (값들: readonly { time: unknown; value: number }[]) =>
  값들.map(d => ({ time: d.time as any, value: d.value }));
/** 지표가 있는 날마다 같은 높이 — 과매수·과매도·0 같은 기준선 */
export const 기준값 = (값들: readonly { time: unknown }[], 높이: number) =>
  값들.map(d => ({ time: d.time as any, value: 높이 }));

/** 차트에 넣는 봉들 — 날짜를 차트의 시각(일봉 'YYYY-MM-DD', 분봉 유닉스 초)으로 바꾼 것 */
export type 봉자료 = ReturnType<typeof preprocessData>;

/** 두 봉 묶음이 같은가 — 폴링이 같은 값을 또 실어 와도 다시 채우지 않는다.
 *
 *  다 견주지 않는다. 새 봉은 끝에 붙고(분봉 폴링), 옛 봉은 앞에 붙고(더 받기), 지금 봉은 마지막 칸에서 값이
 *  바뀐다. 길이·첫 봉의 때·마지막 봉의 때와 값이 다 같으면 가운데 봉이 바뀌었을 리 없다 — 수천 봉을 15초마다
 *  하나하나 견주는 것보다 싸다 */
export function 같은봉들(
  a: { time?: unknown; close: number; high: number; low: number; volume?: number }[],
  b: { time?: unknown; close: number; high: number; low: number; volume?: number }[],
): boolean {
  if (a.length !== b.length) return false;
  if (!a.length) return true;
  const x = a[a.length - 1], y = b[b.length - 1];
  return a[0].time === b[0].time && x.time === y.time && x.close === y.close
    && x.high === y.high && x.low === y.low && (x.volume ?? 0) === (y.volume ?? 0);
}

/** 자료를 갈아 끼운 뒤 보던 논리 구간을 몇 칸 옮길까 — 같은 봉이 같은 자리에 남게.
 *
 *  논리 칸은 첫 봉이 0 이다. 그래서 봉이 앞에 붙으면 같은 칸 번호가 다른 봉을 가리킨다.
 *
 *    · 오른쪽 끝(마지막 봉)을 보고 있었으면 새 마지막 봉을 따라간다 — 분봉이 15초마다 붙어도 끝에 머문다.
 *    · 앞에 옛 봉이 붙었으면(더 받기) 붙은 만큼 민다 — 안 밀면 보던 봉들이 오른쪽으로 밀려나고 처음 보는
 *      옛 봉이 화면에 들어찬다.
 *    · 앞쪽 봉이 빠졌으면(분봉 창이 밀림) 빠진 만큼 당긴다.
 *
 *  이어 볼 봉이 없으면(자료가 통째로 바뀜) null — 그때는 처음 보기로 연다 */
export function 보던구간옮김(
  옛것: readonly { time?: unknown }[],
  새것: readonly { time?: unknown }[],
  보던: { from: number; to: number },
): number | null {
  if (!옛것.length || !새것.length) return null;
  const 붙은수 = 새것.findIndex((d) => d.time === 옛것[0].time);
  const 빠진수 = 붙은수 >= 0 ? 0 : 옛것.findIndex((d) => d.time === 새것[0].time);
  if (붙은수 < 0 && 빠진수 < 0) return null;
  if (Math.ceil(보던.to) >= 옛것.length - 1) return 새것.length - 옛것.length;
  return 붙은수 >= 0 ? 붙은수 : -빠진수;
}
