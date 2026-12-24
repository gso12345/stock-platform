/** 본 차트 아래 칸마다 그리는 지표 — RSI·MACD·스토캐스틱·CCI·ATR·OBV·Williams %R·ADX·ROC·MFI. */
import type { RefObject } from "react";
import { LineStyle } from "lightweight-charts";
import {
  calcRSI, calcMACD, calcStochastic, calcCCI, calcATR, calcOBV, calcWilliams, calcADX, calcROC, calcMFI,
} from "../indicators";
import { syncByTime, type 차트 } from "./chartBase";
import type { 그리기판 } from "./overlays";
import { hexToRgba, 선값, 기준값 } from "./seriesData";

/** 지표마다 그려질 자리(화면 요소) — 자리는 IndicatorPanels 가 놓는다 */
export type 아래칸들 = Record<
  "rsi" | "macd" | "stoch" | "cci" | "atr" | "obv" | "williams" | "adx" | "roc" | "mfi", RefObject<HTMLDivElement>
>;

/** 켜 둔 지표마다 차트를 하나씩 만들어 `담을곳` 에 넣고, 시간축을 본 차트에 맞춘다 */
export function 보조차트그리기(
  { main, C, s, 걸기, 한번 }: 그리기판, 자리: 아래칸들,
  mkChart: (el: HTMLDivElement, h: number) => 차트, 담을곳: Map<string, 차트>,
) {
  // ── 보조 지표 (하단 패널) — 시간 기반 동기화 ──────────
  const addSub = (key: keyof 아래칸들, h: number, build: (c: 차트) => void) => {
    const el = 자리[key].current;
    if (!el) return;
    el.innerHTML = "";
    const c = mkChart(el, h);
    담을곳.set(key, c);
    build(c);
    syncByTime(main, c);
  };

  /** 과매수·과매도·0 같은 기준선 — 칸마다 같은 모양(옅은 회색 점선). 기준은 자료가 아니라 자라서 설정의
   *  오름·내림 색을 쓰지 않는다(getThemeColors 의 기준선) */
  const 기준옵 = { color: C.기준선, lineWidth: 1 as const, lineStyle: LineStyle.Dashed, priceLineVisible: false };

  if (s.rsi) addSub("rsi", 110, c => {
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    const 과매수 = c.addLineSeries(기준옵), 과매도 = c.addLineSeries(기준옵);
    걸기(o => {
      const 값 = 한번("rsi", () => calcRSI(o, s.rsiPeriod));
      선.setData(선값(값)); 과매수.setData(기준값(값, 70)); 과매도.setData(기준값(값, 30));
    });
  });

  if (s.macd) addSub("macd", 90, c => {
    /* 막대는 설정의 오름·내림 색 — 예전엔 늘 초록·빨강이라 빨강/파랑을 쓰는 사람에게는 반대로 읽혔다 */
    const 막대 = c.addHistogramSeries({ color: hexToRgba(C.up, 0.4), priceLineVisible: false });
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    const 시그널 = c.addLineSeries({ color: C.계열[1], lineWidth: 1, priceLineVisible: false });
    걸기(o => {
      const { macdLine, signalLine, histogram } = 한번("macd", () => calcMACD(o, s.macdFast, s.macdSlow, s.macdSignal));
      막대.setData(histogram.map(d => ({ time: d.time as any, value: d.value, color: hexToRgba(d.value >= 0 ? C.up : C.down, 0.4) })));
      선.setData(선값(macdLine)); 시그널.setData(선값(signalLine));
    });
  });

  if (s.stoch) addSub("stoch", 90, c => {
    const k선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    const d선 = c.addLineSeries({ color: C.계열[1], lineWidth: 1, priceLineVisible: false });
    걸기(o => {
      const { kLine, dLine } = 한번("stoch", () => calcStochastic(o, s.stochK, s.stochD));
      k선.setData(선값(kLine)); d선.setData(선값(dLine));
    });
  });

  if (s.cci) addSub("cci", 90, c => {
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    const 위 = c.addLineSeries(기준옵), 아래 = c.addLineSeries(기준옵);
    걸기(o => {
      const 값 = 한번("cci", () => calcCCI(o, s.cciPeriod));
      선.setData(선값(값)); 위.setData(기준값(값, 100)); 아래.setData(기준값(값, -100));
    });
  });

  if (s.atr) addSub("atr", 90, c => {
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    걸기(o => 선.setData(선값(한번("atr", () => calcATR(o, s.atrPeriod)))));
  });

  if (s.obv) addSub("obv", 90, c => {
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    걸기(o => 선.setData(선값(calcOBV(o))));
  });

  if (s.williams) addSub("williams", 90, c => {
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    const 위 = c.addLineSeries(기준옵), 아래 = c.addLineSeries(기준옵);
    걸기(o => {
      const 값 = 한번("williams", () => calcWilliams(o, s.williamsPeriod));
      선.setData(선값(값)); 위.setData(기준값(값, -20)); 아래.setData(기준값(값, -80));
    });
  });

  if (s.adx) addSub("adx", 100, c => {
    /* +DI·−DI 는 오르는 힘·내리는 힘 — 설정의 오름·내림 색. ADX 는 두 색 모두와 갈리는 호박색(계열 4번) */
    const 세기 = c.addLineSeries({ color: C.계열[3], lineWidth: 2, priceLineVisible: false });
    const 오름힘 = c.addLineSeries({ color: C.up, lineWidth: 1, priceLineVisible: false });
    const 내림힘 = c.addLineSeries({ color: C.down, lineWidth: 1, priceLineVisible: false });
    const 추세선 = c.addLineSeries(기준옵);
    걸기(o => {
      const { adx, plusDI, minusDI } = 한번("adx", () => calcADX(o, s.adxPeriod));
      세기.setData(선값(adx)); 오름힘.setData(선값(plusDI)); 내림힘.setData(선값(minusDI));
      추세선.setData(기준값(adx, 25));
    });
  });

  if (s.roc) addSub("roc", 90, c => {
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    const 영 = c.addLineSeries(기준옵);
    걸기(o => {
      const 값 = 한번("roc", () => calcROC(o, s.rocPeriod));
      선.setData(선값(값)); 영.setData(기준값(값, 0));
    });
  });

  if (s.mfi) addSub("mfi", 90, c => {
    const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
    const 위 = c.addLineSeries(기준옵), 아래 = c.addLineSeries(기준옵);
    걸기(o => {
      const 값 = 한번("mfi", () => calcMFI(o, s.mfiPeriod));
      선.setData(선값(값)); 위.setData(기준값(값, 80)); 아래.setData(기준값(값, 20));
    });
  });
}
