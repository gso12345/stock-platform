/** 차트 설정 — 이동평균선·보조지표를 무엇을 켜 두었나. 브라우저에 남긴다. */

/* ── 지표 설정 타입 ─────────────────────────────────────── */
export interface ChartSettings {
  volume:  boolean;
  mas:     { period: number; color: string }[];
  emas:    { period: number; color: string }[];
  bb:      boolean; bbPeriod: number; bbMult: number;
  rsi:     boolean; rsiPeriod: number;
  macd:    boolean; macdFast: number; macdSlow: number; macdSignal: number;
  stoch:   boolean; stochK: number; stochD: number;
  cci:     boolean; cciPeriod: number;
  atr:     boolean; atrPeriod: number;
  obv:     boolean;
  williams:boolean; williamsPeriod: number;
  vwap:    boolean;
  sar:     boolean; sarStep: number; sarMax: number;
  adx:     boolean; adxPeriod: number;
  roc:     boolean; rocPeriod: number;
  mfi:     boolean; mfiPeriod: number;
  /** 일목균형표 — 다섯 선이 한꺼번에 지지·저항·추세·시점을 말한다.
   *  국내에서 제일 많이 쓰이는 추세 도구인데 없었다 */
  ichimoku: boolean;
  /** 피보나치 되돌림 — **보고 있는 구간**의 고·저로 긋는다.
   *  전체 기간으로 잡으면 3년 전 고점이 이번 달 그래프를 지배해서,
   *  그은 선이 지금 움직임과 아무 상관이 없어진다 */
  fib: boolean;
}

/* 이동평균선 색 — 모든 그래프의 계열 색 차례(index.css --chart-1..8). 캔들 차트는 캔버스라 CSS 변수를 못 읽으므로
   '계열:n' 으로 담고 그릴 때 그 테마의 값으로 푼다(계열풀기). 예전 기본값은 20일 파랑·60일 보라 — 색맹 시뮬레이션에서
   거의 같은 색이라(ΔE 1.3) 두 선을 못 갈랐다 */
export const MA_PALETTE = ["계열:0","계열:1","계열:2","계열:3","계열:4","계열:5","계열:6","계열:7"];
/** 예전에 담긴 색(손으로 고른 열 색) — 담긴 설정을 읽을 때 계열 차례로 바꾼다 */
const 옛MA색 = new Set(["#f59e0b","#3b82f6","#8b5cf6","#10b981","#ef4444","#06b6d4","#ec4899","#14b8a6","#f97316","#6366f1"]);

const DEFAULT_SETTINGS: ChartSettings = {
  volume: true,
  mas: [{ period: 20, color: MA_PALETTE[0] }, { period: 60, color: MA_PALETTE[1] }],
  emas: [],
  bb: false, bbPeriod: 20, bbMult: 2,
  rsi: false,  rsiPeriod: 14,
  macd: false, macdFast: 12, macdSlow: 26, macdSignal: 9,
  stoch: false, stochK: 14, stochD: 3,
  cci: false,  cciPeriod: 20,
  atr: false,  atrPeriod: 14,
  obv: false,
  williams: false, williamsPeriod: 14,
  vwap: false,
  sar: false, sarStep: 0.02, sarMax: 0.2,
  ichimoku: false, fib: false,
  adx: false, adxPeriod: 14,
  roc: false, rocPeriod: 12,
  mfi: false, mfiPeriod: 14,
};

const STORAGE_KEY = "stkplt_chart_v2";

export function loadSettings(): ChartSettings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const 담긴것 = { ...DEFAULT_SETTINGS, ...JSON.parse(raw) } as ChartSettings;
      /* 예전 색으로 담긴 선은 그 자리 차례의 계열 색으로 — 담긴 20일·60일이 파랑·보라 그대로 남지 않게 */
      const 바꾸기 = (줄: { period: number; color: string }[], 시작: number) =>
        Array.isArray(줄) ? 줄.map((m, i) => 옛MA색.has(String(m.color).toLowerCase())
          ? { ...m, color: MA_PALETTE[(시작 + i) % MA_PALETTE.length] } : m) : [];
      return { ...담긴것, mas: 바꾸기(담긴것.mas, 0), emas: 바꾸기(담긴것.emas, 5) };
    }
  } catch {}
  return { ...DEFAULT_SETTINGS };
}
export function saveSettings(s: ChartSettings) {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(s)); } catch {}
}
