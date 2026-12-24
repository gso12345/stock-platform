/** 차트 판 — 모든 칸(본 차트와 아래 지표 칸)이 같이 쓰는 모양, 칸끼리 값 축 너비와 시간축 맞추기. */
import { createChart, ColorType, CrosshairMode } from "lightweight-charts";
import { 본값글, 눈금글 } from "./readout";
import type { getThemeColors } from "./seriesData";

export type 차트 = ReturnType<typeof createChart>;
export type 판색 = ReturnType<typeof getThemeColors>;

/** 값 축에 무엇을 적을까.
 *
 * 통화 표기(₩·$)는 **본 차트에만** 붙인다. 예전에는 이 형식이 모든
 * 칸에 걸려서 RSI 가 'W42.734', MACD 가 'W250,000' 으로 나왔다.
 * RSI 는 0~100 짜리 지수지 돈이 아니다 — 단위가 틀리면 그 숫자는
 * 읽는 사람을 속인다.
 *
 * 지표 칸은 그냥 숫자로 적되 자릿수만 다듬는다. OBV 처럼 수천만이
 * 넘는 것도 있고 RSI 처럼 소수점이 필요한 것도 있어서, 크기를 보고
 * 정한다. */
const 지표숫자 = (v: number) => {
  const 크기 = Math.abs(v);
  if (크기 >= 10_000) return Math.round(v).toLocaleString();
  if (크기 >= 100) return v.toFixed(1);
  return v.toFixed(2);
};

/** 칸 하나를 만드는 함수를 준다 — 판 색과 값 표기(원·달러·포인트)는 모든 칸이 같다. 돈인가: 값 축에 통화를 붙일까(본 차트만) */
export function 칸만들기(C: 판색, isKR: boolean, 포인트: boolean) {
  const mkChart = (el: HTMLDivElement, h: number, 돈인가 = false) => createChart(el, {
    layout: { background: { type: ColorType.Solid, color: C.card }, textColor: C.text },
    grid: { vertLines: { color: C.border }, horzLines: { color: C.border } },
    crosshair: { mode: CrosshairMode.Normal },
    rightPriceScale: { borderColor: C.border, textColor: C.text, minimumWidth: 72 },
    timeScale: {
      borderColor: C.border,
      timeVisible: true,
      secondsVisible: false,
      tickMarkFormatter: (time: unknown, 종류: number) => 눈금글(time, 종류),
    },
    // 스크롤 중 의도치 않은 확대 방지
    handleScale: {
      mouseWheel: true,          // 마우스 휠로만 줌 허용
      pinch: true,               // 모바일 핀치 줌 활성화
      axisPressedMouseMove: {
        time: false,             // 시간축 드래그 줌 비활성화 (우→좌 드래그 확대 제거)
        price: true,             // 가격축 드래그 줌 활성화
      },
      axisDoubleClickReset: true,
    },
    handleScroll: {
      mouseWheel: false,         // 마우스 휠로 스크롤 대신 줌만 사용
      pressedMouseMove: true,    // 마우스 드래그 스크롤
      horzTouchDrag: true,       // 터치 수평 스크롤
      vertTouchDrag: false,      // 터치 수직 스크롤 비활성화 (페이지 스크롤 우선)
    },
    width: el.clientWidth,
    height: h,
    localization: {
      priceFormatter: (p: number) =>
        돈인가 ? 본값글(p, isKR, 포인트, false)
               : 지표숫자(p),
    },
  });
  return mkChart;
}

/** 값 축의 너비를 모든 칸에서 **같게** 맞춘다.
 *
 * 이게 '줄이 안 맞는다' 의 원인이었다. 칸마다 따로 만든 차트라
 * 값 축 너비가 그 칸의 글자 길이대로 정해진다 —
 *
 *   본 차트  "₩2,400,000"  →  넓다
 *   RSI      "70"          →  좁다
 *   MACD     "250,000"     →  중간
 *
 * 축이 넓으면 그림 그리는 자리가 좁아진다. 그래서 세 칸의 시간축이
 * 서로 어긋나고, 같은 날짜가 세로로 안 맞는다. 지표를 보는 이유가
 * '이 봉일 때 RSI 가 얼마였나' 인데 그 세로줄이 안 맞으면 볼 수가 없다.
 *
 * 제일 넓은 축에 나머지를 맞춘다. minimumWidth 는 바닥값이라,
 * 제일 넓은 것을 바닥으로 주면 전부 그 너비가 된다. */
export function 축너비_맞추기(모든칸: (차트 | null)[]) {
  const 칸들 = 모든칸.filter(Boolean);
  if (칸들.length < 2) return;
  let 제일넓은 = 0;
  for (const c of 칸들) {
    try { 제일넓은 = Math.max(제일넓은, c!.priceScale("right").width()); } catch { /* 무시 */ }
  }
  if (!(제일넓은 > 0)) return;
  for (const c of 칸들) {
    try { c!.priceScale("right").applyOptions({ minimumWidth: 제일넓은 }); } catch { /* 무시 */ }
  }
}

/* ── 시간 범위 동기화 (논리 인덱스 아닌 시간 기반) ── */
export function syncByTime(main: 차트, sub: 차트) {
  const applyRange = () => {
    const r = main.timeScale().getVisibleRange();
    if (r) {
      try { sub.timeScale().setVisibleRange(r as any); } catch {}
    }
  };
  applyRange();
  main.timeScale().subscribeVisibleTimeRangeChange(() => applyRange());
  sub.timeScale().subscribeVisibleTimeRangeChange(() => {
    const r = sub.timeScale().getVisibleRange();
    if (r) try { main.timeScale().setVisibleRange(r as any); } catch {}
  });
}
