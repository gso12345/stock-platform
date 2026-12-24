/** 본 차트에 그리는 것 — 봉과 거래량, 그 위에 얹는 지표(이동평균·볼린저·일목균형표·피보나치·VWAP·SAR)와 그 이름표. */
import { LineStyle } from "lightweight-charts";
import { calcMA, calcEMA, calcBB, calcVolume, calcVWAP, calcSAR, calcIchimoku, calcFibonacci } from "../indicators";
import { 구름시리즈 } from "../CloudSeries";
import type { ChartType } from "../candles";
import type { 차트, 판색 } from "./chartBase";
import type { ChartSettings } from "./settings";
import { 계열풀기, hexToRgba, ct, 선값, type 봉자료 } from "./seriesData";

/** 범례에서 숨기고 보일 수 있는 시리즈 — 선·막대·구름이 다 이 모양을 갖는다 */
export interface 숨길시리즈 { applyOptions(o: { visible: boolean }): void }

/** 한 번 채우는 동안 같은 지표를 두 번 셈하지 않는다 — 이름으로 담아 두고 다시 준다 */
export type 한번셈 = <T>(이름: string, 셈하기: () => T) => T;

/** 차트 하나를 만드는 동안 그리는 쪽들이 같이 쓰는 것 */
export interface 그리기판 {
  /** 본 차트 */
  main: 차트;
  C: 판색;
  /** 차트를 만들 때의 설정 */
  s: ChartSettings;
  /** 지금 설정 — 이동평균의 기간·색은 차트를 다시 만들지 않고 바뀌므로, 채울 때마다 이것을 읽는다 */
  settingsRef: { readonly current: ChartSettings };
  /** 시리즈를 만들 때 '봉들을 받아 그 시리즈에 값을 넣는 함수' 를 걸어 둔다. 자료만 바뀌면 이것들만 다시 부른다 */
  걸기: (f: (o: 봉자료) => void) => void;
  한번: 한번셈;
}

/**
 * 본 차트를 그린다. 시리즈는 얹은 차례대로 위에 그려지므로 차례를 바꾸지 않는다.
 *
 * @param 겹침담기 시리즈를 범례 열쇠에 담는다 — 범례에서 누르면 그 열쇠의 시리즈를 다 숨긴다
 * @param ohlcvRef 지금 그려 둔 봉들 — 피보나치가 보고 있는 구간의 고·저를 잡는 데 쓴다
 */
export function 본차트그리기(
  { main, C, s, settingsRef, 걸기, 한번 }: 그리기판, chartType: ChartType,
  겹침담기: (열쇠: string, ...시리즈: 숨길시리즈[]) => void, ohlcvRef: { readonly current: 봉자료 },
) {
  // 메인 시리즈
  if (chartType === "line") {
    const 선 = main.addLineSeries({ color: C.blue, lineWidth: 2 });
    걸기(o => 선.setData(o.map(d => ({ time: ct(d), value: d.close }))));
  } else if (chartType === "area") {
    const 면 = main.addAreaSeries({ lineColor: C.blue, topColor: C.blue+"40", bottomColor: C.blue+"00", lineWidth: 2 });
    걸기(o => 면.setData(o.map(d => ({ time: ct(d), value: d.close }))));
  } else {
    const 봉 = main.addCandlestickSeries({ upColor: C.up, downColor: C.down, borderUpColor: C.up, borderDownColor: C.down, wickUpColor: C.up, wickDownColor: C.down });
    걸기(o => 봉.setData(o.map(d => ({ time: ct(d), open: d.open, high: d.high, low: d.low, close: d.close }))));
  }

  // 거래량
  if (s.volume) {
    /** 거래량은 **주식 수**지 돈이 아니다.
     *
     *  차트의 값 형식(localization.priceFormatter)은 그 차트의 모든
     *  시리즈에 걸린다. 본 차트에 얹은 거래량도 그래서 '₩402,164' 로
     *  나왔다 — 402,164주를 40만원으로 읽게 만든다. 지표 칸의 RSI 가
     *  '₩42.734' 로 나오던 것과 같은 뿌리다.
     *
     *  시리즈마다 따로 줄 수 있는 priceFormat 으로 덮는다. 소수점은
     *  없앤다 — 주식은 쪼개서 못 산다(그렇게 세는 시장도 있지만,
     *  화면에 '402,164.00주' 라고 적을 이유는 없다). */
    const vol = main.addHistogramSeries({
      priceScaleId: "volume",
      color: "#3b82f620",
      priceFormat: {
        type: "custom",
        minMove: 1,
        formatter: (v: number) => `${Math.round(v).toLocaleString()}주`,
      },
      /* 값 축에 거래량 뱃지를 안 띄운다.
       *
       * priceFormat 을 줬는데도 '₩402,164' 가 남아 있었다. 거래량은
       * 제 축(overlay)을 쓰는데 그 축이 안 보이는 상태라, 마지막 값
       * 뱃지가 **본 차트의 값 축**에 그 축의 형식(통화)으로 그려진다.
       * 시리즈에 형식을 줘도 그 자리는 안 바뀐다.
       *
       * 애초에 거래량 뱃지를 가격 축에 띄울 이유가 없다 — 증권사
       * 차트도 안 그런다. 거래량은 읽는 줄에 '량 402,164' 로 이미
       * 나온다. 뱃지를 끄면 단위가 틀릴 자리 자체가 없어진다. */
      lastValueVisible: false,
      priceLineVisible: false,
    });
    main.priceScale("volume").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 }, visible: false });
    걸기(o => vol.setData(calcVolume(o, hexToRgba(C.up, 0.5), hexToRgba(C.down, 0.5)).map(d => ({ time: d.time as any, value: d.value, color: d.color }))));
    겹침담기("volume", vol);
  }

  /* MA·EMA 라인들 — 기간·색은 차트를 다시 만들지 않고 바뀐다(아래 겹침 effect 가 채우기만 다시 부른다).
     그래서 채울 때마다 **지금** 설정을 읽는다. 선의 개수가 바뀌면 다시 만든다(indicatorToggles 의 masLen) */
  s.mas.forEach((m, i) => {
    const line = main.addLineSeries({ color: 계열풀기(m.color, C.계열), lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    걸기(o => {
      const 지금 = settingsRef.current.mas[i];
      if (!지금) return;
      line.applyOptions({ color: 계열풀기(지금.color, C.계열) });
      line.setData(선값(한번(`ma${지금.period}`, () => calcMA(o, 지금.period))));
    });
    겹침담기(`ma_${i}`, line);
  });

  s.emas.forEach((e, i) => {
    const line = main.addLineSeries({ color: 계열풀기(e.color, C.계열), lineWidth: 1, lineStyle: LineStyle.Dotted, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    걸기(o => {
      const 지금 = settingsRef.current.emas[i];
      if (!지금) return;
      line.applyOptions({ color: 계열풀기(지금.color, C.계열) });
      line.setData(선값(한번(`ema${지금.period}`, () => calcEMA(o, 지금.period))));
    });
    겹침담기(`ema_${i}`, line);
  });

  // 볼린저밴드
  if (s.bb) {
    const bopt = { color: "#94a3b8", lineWidth: 1 as const, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false };
    const 위 = main.addLineSeries(bopt);
    const 가운데 = main.addLineSeries({ ...bopt, lineStyle: LineStyle.Dashed });
    const 아래 = main.addLineSeries(bopt);
    걸기(o => {
      const { upper, middle, lower } = 한번("bb", () => calcBB(o, s.bbPeriod, s.bbMult));
      위.setData(선값(upper)); 가운데.setData(선값(middle)); 아래.setData(선값(lower));
    });
    겹침담기("bb", 위, 가운데, 아래);
  }

  /* ── 일목균형표 ──
     선행스팬은 26봉 **앞으로**, 후행스팬은 26봉 **뒤로** 민다. 그
     옮김이 이 지표의 핵심이라, 그냥 그날 자리에 두면 구름이 미래를
     안 가리키게 되어 뜻이 없어진다(indicators.ts 주석 참조).

     구름(선행A와 B 사이)은 커스텀 시리즈로 칠한다(CloudSeries.ts).
     lightweight-charts 에는 두 선 사이를 메우는 기능이 없고, 캔버스를
     하나 더 얹어 좌표를 손으로 맞추면 확대·이동 때마다 어긋난다. */
  if (s.ichimoku) {
    /* ── 구름을 **먼저** 얹는다 ──
       시리즈는 얹은 순서대로 그려진다. 구름을 나중에 얹으면 반투명
       이라도 선 위에 덮여 색이 탁해진다. 바탕부터 깔고 선을 위에
       올리는 것이 순서다. */
    const 구름 = main.addCustomSeries(new 구름시리즈(), {
      위색: hexToRgba(C.up, 0.14),
      아래색: hexToRgba(C.down, 0.14),
      priceLineVisible: false, lastValueVisible: false,
    } as never);
    const 옵 = { lineWidth: 1 as const, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false };
    /* 전환선(단기 균형) · 기준선(중기 균형) · 선행A(구름 위쪽) · 선행B(구름 아래쪽) · 후행스팬 */
    const 선들 = ([["#3b82f6", false], ["#ef4444", false], ["#10b981", true], ["#f97316", true], ["#94a3b8", false]] as const)
      .map(([색, 점선]) => main.addLineSeries({ ...옵, color: 색, ...(점선 ? { lineStyle: LineStyle.Dashed } : {}) }));
    걸기(o => {
      const { 전환선, 기준선, 선행A, 선행B, 후행 } = calcIchimoku(o);
      const 구름칸 = new Map<unknown, { a?: number; b?: number }>();
      for (const d of 선행A) 구름칸.set(d.time, { ...(구름칸.get(d.time) ?? {}), a: d.value });
      for (const d of 선행B) 구름칸.set(d.time, { ...(구름칸.get(d.time) ?? {}), b: d.value });
      /* 값이 없는 날은 빈칸으로 — 0 으로 채우면 바닥까지 늘어진다 */
      구름.setData(o.map((d: any) => { const 칸 = 구름칸.get(ct(d)); return 칸?.a != null && 칸?.b != null ? { time: ct(d), a: 칸.a, b: 칸.b } : { time: ct(d) }; }) as never);
      [전환선, 기준선, 선행A, 선행B, 후행].forEach((값, i) => 선들[i].setData(선값(값)));
    });
    겹침담기("ichimoku", 구름, ...선들);
  }

  /* ── 피보나치 되돌림 ──
     구간을 **보고 있는 화면**에서 잡는다. 전체 기간의 고·저로 잡으면
     3년 전 고점이 이번 달 그래프를 지배해서, 그은 선이 지금 움직임과
     아무 상관이 없어진다. 그래서 화면을 옮기면 다시 긋는다.

     가로줄은 시리즈가 아니라 createPriceLine 으로 긋는다. 시리즈로
     그으면 세로 범위 계산에 끼어들어 캔들이 눌린다 — 자산 흐름에서
     손익 선이 그래프를 찌그러뜨렸던 것과 같은 일이다. */
  if (s.fib) {
    const 기준시리즈 = main.addLineSeries({
      color: "transparent", lastValueVisible: false, priceLineVisible: false,
      crosshairMarkerVisible: false,
    });
    let 그은것: ReturnType<typeof 기준시리즈.createPriceLine>[] = [];
    const 피보긋기 = () => {
      for (const l of 그은것) { try { 기준시리즈.removePriceLine(l); } catch { /* 이미 지워짐 */ } }
      그은것 = [];
      const o = ohlcvRef.current;
      const r = main.timeScale().getVisibleLogicalRange();
      const 처음 = Math.max(0, Math.floor(r?.from ?? 0));
      const 끝 = Math.min(o.length, Math.ceil(r?.to ?? o.length) + 1);
      for (const { 비율, value } of calcFibonacci(o.slice(처음, 끝))) {
        그은것.push(기준시리즈.createPriceLine({
          price: value,
          /* 0%·100% 는 구간의 끝이라 진하게, 사이는 흐리게 —
             다 같은 굵기로 그으면 어디가 기준인지 안 보인다 */
          color: 비율 === 0 || 비율 === 1 ? "#f59e0b" : "#f59e0b70",
          lineWidth: 1,
          lineStyle: 비율 === 0 || 비율 === 1 ? LineStyle.Solid : LineStyle.Dashed,
          axisLabelVisible: true,
          title: `${(비율 * 100).toFixed(1)}%`,
        }));
      }
    };
    /* 자료가 바뀌면 보던 구간의 고·저도 바뀐다 — 채울 때마다 다시 긋는다 */
    걸기(o => { 기준시리즈.setData(o.map((d: any) => ({ time: ct(d), value: d.close }))); 피보긋기(); });
    main.timeScale().subscribeVisibleLogicalRangeChange(() => 피보긋기());
    겹침담기("fib", 기준시리즈);
  }

  // VWAP — 메인 차트 오버레이
  if (s.vwap) {
    const line = main.addLineSeries({ color: C.계열[6], lineWidth: 1, lineStyle: LineStyle.Dashed, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    걸기(o => line.setData(선값(한번("vwap", () => calcVWAP(o)))));
    겹침담기("vwap", line);
  }

  // Parabolic SAR — 메인 차트 오버레이 (점선 시리즈)
  if (s.sar) {
    const sarSeries = main.addLineSeries({ color: C.계열[4], lineWidth: 0, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: true, pointMarkersVisible: true } as any);
    걸기(o => sarSeries.setData(선값(calcSAR(o, s.sarStep, s.sarMax))));
    겹침담기("sar", sarSeries);
  }
}

/** 겹침 범례의 이름표 하나 */
export interface 겹침항목 { 열쇠: string; 이름: string; 색: string; 점선?: boolean }

/* ── 겹침 범례 ──
   본 차트에 얹은 것마다 이름표 하나 — 그 선의 색 견본을 붙이고, 누르면 그것만 숨겼다 다시 보인다(다른
   그래프의 계열토글과 같은 쓰임). 예전엔 파란 글자만 늘어놔서 MA20 과 MA60 중 어느 선이 어느 것인지
   알 수 없었다. 아래 칸 지표(RSI 등)는 제 칸 왼쪽 위에 이름이 있어 여기 다시 적지 않는다 */
export const 겹침항목들 = (s: ChartSettings, 계열색: readonly string[]) => [
  s.volume && { 열쇠: "volume", 이름: "거래량", 색: "#94a3b8" },
  ...s.mas.map((m, i) => ({ 열쇠: `ma_${i}`, 이름: `MA${m.period}`, 색: 계열풀기(m.color, 계열색) })),
  ...s.emas.map((e, i) => ({ 열쇠: `ema_${i}`, 이름: `EMA${e.period}`, 색: 계열풀기(e.color, 계열색), 점선: true })),
  s.bb && { 열쇠: "bb", 이름: `BB(${s.bbPeriod})`, 색: "#94a3b8" },
  s.vwap && { 열쇠: "vwap", 이름: "VWAP", 색: 계열색[6], 점선: true },
  s.sar && { 열쇠: "sar", 이름: "SAR", 색: 계열색[4] },
  s.ichimoku && { 열쇠: "ichimoku", 이름: "일목균형표", 색: "#8b5cf6" },
  s.fib && { 열쇠: "fib", 이름: "피보나치", 색: "#f59e0b" },
].filter(Boolean) as 겹침항목[];
