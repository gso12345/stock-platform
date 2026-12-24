import { useEffect, useRef, useState, useMemo } from "react";
import { createPortal } from "react-dom";
import { createChart, ColorType, CrosshairMode, LineStyle, PriceScaleMode } from "lightweight-charts";
import { Settings } from "lucide-react";
import { Modal } from "@/components/ui";
import {
  calcMA, calcEMA, calcBB, calcRSI, calcMACD, calcStochastic, calcVolume,
  calcCCI, calcATR, calcOBV, calcWilliams, calcVWAP, calcSAR, calcADX, calcROC, calcMFI,
  calcIchimoku, calcFibonacci, OHLCV,
} from "./indicators";
import { 구름시리즈 } from "./CloudSeries";
import type { ChartType } from "./candles";
import { useSettingsStore } from "@/store/settingsStore";
import { use밝은테마, use예전디자인 } from "@/hooks/useIsLightTheme";
import { usePnlColors } from "@/hooks/usePnlColors";
import { loadSettings, saveSettings, type ChartSettings } from "@/components/chart/stock/settings";
import { SettingsPanel } from "@/components/chart/stock/SettingsPanel";
import { 본값글, 눈금글, 봉읽기, type 읽은봉 } from "@/components/chart/stock/readout";
import {
  계열풀기, hexToRgba, getThemeColors, preprocessData, 같은봉들, 보던구간옮김, type 봉자료,
} from "@/components/chart/stock/seriesData";

interface Props {
  data: OHLCV[];
  height?: number;
  isKR?: boolean;
  /** 값이 돈이 아니라 지수 포인트다 — ₩·$ 없이 소수 둘째 자리까지(흐름 그래프의 'PT' 와 같은 표기) */
  포인트?: boolean;
  chartType?: ChartType;
  logScale?: boolean;
  /** 왼쪽 끝(옛날 쪽)에 닿으면 부른다 — 부모가 더 오래된 봉을 받아 data 앞에 붙여 준다.
   *  처음부터 '최대' 를 받으면 수천 봉을 받고 셈하느라 첫 그림이 늦다. 부모는 일봉 2년치로 열고, 이것이
   *  불리면 '최대' 로 바꾼다. 봉이 450개 이상일 때만, 자료가 늘 때까지 한 번만 부른다 */
  더받기?: () => void;
}

/** 범례에서 숨기고 보일 수 있는 시리즈 — 선·막대·구름이 다 이 모양을 갖는다 */
interface 숨길시리즈 { applyOptions(o: { visible: boolean }): void }

/* ── 메인 컴포넌트 ──────────────────────────────────────── */
export default function StockChart({ data, height = 400, isKR = false, 포인트 = false, chartType = "candle", logScale = false, 더받기 }: Props) {
  const { colorScheme } = useSettingsStore();
  /* 오름·내림 글자 색은 손익 색과 한 자리에서 — 설정(초록/빨강 · 빨강/파랑)을 따른다. 이 줄만 못 박아 두면
     같은 화면 안에서 빨강이 두 뜻을 갖는다 */
  const { gain: 오름클래스, loss: 내림클래스 } = usePnlColors(colorScheme);
  /* 테마가 바뀌면 차트를 새 색으로 다시 그린다 — 예전엔 만들 때 한 번만 읽어, 떠 있는 동안 바뀌면 옛 색이 남았다 */
  const 밝음 = use밝은테마();
  const 예전디자인 = use예전디자인();
  const mainRef = useRef<HTMLDivElement>(null);
  const rsiRef  = useRef<HTMLDivElement>(null);
  const macdRef = useRef<HTMLDivElement>(null);
  const stRef   = useRef<HTMLDivElement>(null);
  const cciRef  = useRef<HTMLDivElement>(null);
  const atrRef  = useRef<HTMLDivElement>(null);
  const obvRef  = useRef<HTMLDivElement>(null);
  const wrRef   = useRef<HTMLDivElement>(null);
  const adxRef  = useRef<HTMLDivElement>(null);
  const rocRef  = useRef<HTMLDivElement>(null);
  const mfiRef  = useRef<HTMLDivElement>(null);

  /** 값 축 너비를 다시 맞추는 함수 — 만들어질 때 채워진다.
   *  크기가 바뀌면(전체보기·회전) 축 너비도 달라지므로 다시 불러야 한다 */
  const 축너비맞추기Ref = useRef<(() => void) | null>(null);
  const chartRef     = useRef<ReturnType<typeof createChart> | null>(null);
  const subRefs      = useRef<Map<string, ReturnType<typeof createChart>>>(new Map());
  /** 겹침(본 차트에 얹은 것) 열쇠 → 그 시리즈들. 범례에서 누르면 여기서 찾아 숨긴다 —
   *  볼린저·일목처럼 선이 여럿인 것도 열쇠 하나다 */
  const overlayRef   = useRef<Map<string, 숨길시리즈[]>>(new Map());
  /** 지금 그려 둔 봉들 — 채울 때마다 바뀐다. 십자선·더 받기·피보나치가 이것을 읽는다 */
  const ohlcvRef     = useRef<봉자료>([]);
  const logScaleRef  = useRef(logScale);
  logScaleRef.current = logScale;
  /* 높이는 ref 로 읽는다.
     예전에는 height 가 아래 useEffect 의 의존성에 들어 있어서, 1px 만
     바뀌어도 chart.remove() → innerHTML="" → 재생성 이 돌았다. 캔버스가
     비었다 다시 그려지고 fitContent()·보이는 구간까지 초기화돼, 전체화면을
     열 때 화면이 크게 흔들렸다. 높이만 바뀔 때는 아래에서 크기만 바꾼다. */
  const heightRef    = useRef(height);
  heightRef.current  = height;

  /** 자료만 바뀌었을 때 부르는 채우기 — 차트를 만들 때 그 차트의 시리즈들로 채워 둔다. 차트가 없으면 null */
  const 채우기Ref = useRef<((o: 봉자료) => void) | null>(null);
  /** 처음 보기(마지막 100봉) — 자료가 통째로 바뀌어 이어 볼 봉이 없을 때도 쓴다. 만들 때 채워 둔다 */
  const 처음보기Ref = useRef<(() => void) | null>(null);
  /** 보고 있던 논리 구간. 자료를 갈아 끼운 뒤 같은 봉을 같은 자리에 되돌려 놓는 데 쓴다 */
  const 보던구간Ref = useRef<{ from: number; to: number } | null>(null);
  /** 더 받기 — 부모가 함수를 새로 줘도 차트를 다시 만들 일은 아니라 ref 로 읽는다 */
  const 더받기Ref = useRef(더받기);
  더받기Ref.current = 더받기;
  /** 이미 불렀나. 왼쪽 끝에서 손을 움직일 때마다 부르면 같은 요청이 수십 번 간다. 자료가 늘면 풀린다 */
  const 더받기부름Ref = useRef(false);
  /** 시각 → 봉 칸. 채울 때 같이 만든다 — 십자선은 찾기만 한다 */
  const 시각칸Ref = useRef<Map<unknown, number>>(new Map());

  const [settings, setSettingsState] = useState<ChartSettings>(() => loadSettings());
  const settingsRef = useRef(settings);
  settingsRef.current = settings;

  const [showSettings, setShowSettings] = useState(false);

  /** 범례에서 끈 겹침의 열쇠들. 끄면 시리즈를 숨기기만 한다 — 차트를 다시 만들면 보던 자리가 풀린다 */
  const [숨긴겹침, set숨긴겹침] = useState<Set<string>>(() => new Set());
  const 숨긴겹침Ref = useRef(숨긴겹침);
  숨긴겹침Ref.current = 숨긴겹침;

  /** 십자선이 가리키는 봉의 값들.
   *
   *  ── 왜 필요한가 ──
   *
   *  지금까지는 값을 **눈으로 어림**해야 했다. 축 눈금 사이에 있는 봉의
   *  종가가 얼마인지, 그날 RSI 가 정확히 몇이었는지 알 방법이 없었다.
   *  전문적인 분석은 거기서 시작한다 — '이 봉에서 RSI 가 30을 깼나' 는
   *  어림으로 답할 수 있는 물음이 아니다.
   *
   *  null 이면 십자선이 차트 밖에 있다는 뜻이다. 그때는 마지막 봉을
   *  보여 준다 — 빈 줄을 두면 그 줄만큼 화면이 들썩인다. */
  const [읽은값, set읽은값] = useState<읽은봉 | null>(null);
  /** 지금 읽고 있는 봉의 시각. 같은 봉이면 다시 그리지 않는다 —
   *  마우스가 1px 움직일 때마다 React 를 다시 돌릴 이유가 없다 */
  const 읽은때Ref = useRef<unknown>(null);
  /** 시각 → 지표값. 채울 때 같이 담는다 */
  const 지표값Ref = useRef<Map<unknown, Record<string, number>>>(new Map());

  const updateSettings = (s: ChartSettings) => {
    setSettingsState(s);
    saveSettings(s);
  };

  /* ── 시간 범위 동기화 (논리 인덱스 아닌 시간 기반) ── */
  function syncByTime(main: ReturnType<typeof createChart>, sub: ReturnType<typeof createChart>) {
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

  /** 범례에서 끈 겹침을 숨기고, 켠 것은 보인다 — 지우고 다시 만들지 않으니 보던 확대·스크롤이 그대로다 */
  const 겹침보이기 = () => {
    overlayRef.current.forEach((시리즈들, 열쇠) => {
      const visible = !숨긴겹침Ref.current.has(열쇠);
      for (const 시리즈 of 시리즈들) {
        try { 시리즈.applyOptions({ visible }); } catch { /* 이미 정리됨 */ }
      }
    });
  };

  // 구조 변경(지표 토글, 서브차트 파라미터, MA/EMA 개수)만 추적 — 전체 재생성 트리거
  const indicatorToggles = useMemo(() => JSON.stringify({
    volume: settings.volume,
    bb: settings.bb, bbPeriod: settings.bbPeriod, bbMult: settings.bbMult,
    /* SAR 의 가속계수·최대값도 넣는다 — 빠져 있어 설정을 바꿔도 선이 그대로였다 */
    vwap: settings.vwap, sar: settings.sar, sarStep: settings.sarStep, sarMax: settings.sarMax,
    rsi: settings.rsi, rsiPeriod: settings.rsiPeriod,
    macd: settings.macd, macdFast: settings.macdFast, macdSlow: settings.macdSlow, macdSignal: settings.macdSignal,
    stoch: settings.stoch, stochK: settings.stochK, stochD: settings.stochD,
    cci: settings.cci, cciPeriod: settings.cciPeriod,
    atr: settings.atr, atrPeriod: settings.atrPeriod,
    obv: settings.obv,
    williams: settings.williams, williamsPeriod: settings.williamsPeriod,
    adx: settings.adx, adxPeriod: settings.adxPeriod,
    roc: settings.roc, rocPeriod: settings.rocPeriod,
    mfi: settings.mfi, mfiPeriod: settings.mfiPeriod,
    ichimoku: settings.ichimoku, fib: settings.fib,
    masLen: settings.mas.length,
    emasLen: settings.emas.length,
  }), [settings]);

  // MA/EMA 기간·색상만 추적 — 기존 시리즈 데이터만 갱신 (전체 재생성 없음)
  const overlayPeriods = useMemo(() => JSON.stringify({
    mas: settings.mas,
    emas: settings.emas,
  }), [settings.mas, settings.emas]);

  /* ── 차트 만들기 ─────────────────────────────────────────
     모양이 바뀔 때만 새로 만든다 — 자료가 생기거나 없어질 때, 캔들·라인·영역, 통화, 등락 색, 지표를 켜고
     끌 때, 테마.

     예전엔 data 도 여기 걸려 있었다. 분봉이 15초마다 새로 올 때도, 옛 봉을 더 받을 때도 차트를 부수고 다시
     만들어서 캔버스가 비었다 다시 그려지며 깜빡였고, 보던 확대·스크롤이 처음(마지막 100봉)으로 돌아갔다.
     이제 시리즈마다 '봉들을 받아 값을 넣는 함수' 를 걸어 두고(걸기), 자료만 바뀌면 그것들만 다시 부른다
     (아래 [data] effect). */
  const 자료있음 = data.length > 0;
  useEffect(() => {
    if (!mainRef.current || !자료있음) return;
    const C = getThemeColors(colorScheme, 밝음, 예전디자인);
    const s = settingsRef.current;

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
    const 축너비_맞추기 = () => {
      const 칸들 = [chartRef.current, ...subRefs.current.values()].filter(Boolean);
      if (칸들.length < 2) return;
      let 제일넓은 = 0;
      for (const c of 칸들) {
        try { 제일넓은 = Math.max(제일넓은, c!.priceScale("right").width()); } catch { /* 무시 */ }
      }
      if (!(제일넓은 > 0)) return;
      for (const c of 칸들) {
        try { c!.priceScale("right").applyOptions({ minimumWidth: 제일넓은 }); } catch { /* 무시 */ }
      }
    };
    축너비맞추기Ref.current = 축너비_맞추기;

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

    // 기존 차트 제거
    try { chartRef.current?.remove(); } catch {}
    subRefs.current.forEach(c => { try { c.remove(); } catch {} });
    subRefs.current.clear();
    overlayRef.current.clear();

    mainRef.current.innerHTML = "";
    const main = mkChart(mainRef.current, heightRef.current, true);   // 여기만 돈이다
    chartRef.current = main;
    main.priceScale("right").applyOptions({
      mode: logScaleRef.current ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
    });

    const ct = (d: any) => (d.time !== undefined ? d.time : d.date) as any;

    /** 채울 것들 — 시리즈를 만들 때 '봉들을 받아 그 시리즈에 값을 넣는 함수' 를 하나씩 걸어 둔다.
     *  자료만 바뀌면 이것들만 다시 부른다. 차트·시리즈가 그대로라 화면이 안 깜빡이고 보던 자리도 안 풀린다 */
    const 채울것: ((o: 봉자료) => void)[] = [];
    const 걸기 = (f: (o: 봉자료) => void) => { 채울것.push(f); };
    /** 한 번 채우는 동안 셈한 지표. RSI 는 아래 칸과 읽는 줄이 둘 다 쓴다 — 같은 것을 두 번 셈하지 않는다.
     *  채울 때마다 비운다(채우기) */
    let 셈 = new Map<string, unknown>();
    const 한번 = <T,>(이름: string, 셈하기: () => T): T => {
      if (!셈.has(이름)) 셈.set(이름, 셈하기());
      return 셈.get(이름) as T;
    };
    /** 겹침을 범례 열쇠에 담는다 — 범례에서 누르면 그 열쇠의 시리즈를 다 숨긴다 */
    const 겹침담기 = (열쇠: string, ...시리즈: 숨길시리즈[]) => {
      overlayRef.current.set(열쇠, [...(overlayRef.current.get(열쇠) ?? []), ...시리즈]);
    };
    /** 지표 값 → 선 자료 */
    const 선값 = (값들: readonly { time: unknown; value: number }[]) =>
      값들.map(d => ({ time: d.time as any, value: d.value }));
    /** 지표가 있는 날마다 같은 높이 — 과매수·과매도·0 같은 기준선 */
    const 기준값 = (값들: readonly { time: unknown }[], 높이: number) =>
      값들.map(d => ({ time: d.time as any, value: 높이 }));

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

    /* 처음 보기 — 기본 100봉 (마우스 휠/드래그로 확대·축소 가능). 처음 채운 뒤, 그리고 자료가 통째로
       바뀌어 이어 볼 봉이 없을 때 부른다 */
    const 처음보기 = () => {
      const 길이 = ohlcvRef.current.length;
      main.timeScale().fitContent();
      if (길이 > 100) {
        main.timeScale().setVisibleLogicalRange({
          from: 길이 - 100,
          to: 길이 - 1,
        });
      }
      보던구간Ref.current = 길이 ? { from: Math.max(0, 길이 - 100), to: 길이 - 1 } : null;
    };

    // ── 보조 지표 (하단 패널) — 시간 기반 동기화 ──────────
    const addSub = (ref: React.RefObject<HTMLDivElement>, key: string, h: number, build: (c: ReturnType<typeof createChart>) => void) => {
      if (!ref.current) return;
      ref.current.innerHTML = "";
      const c = mkChart(ref.current, h);
      subRefs.current.set(key, c);
      build(c);
      syncByTime(main, c);
    };

    /** 과매수·과매도·0 같은 기준선 — 칸마다 같은 모양(옅은 회색 점선). 기준은 자료가 아니라 자라서 설정의
     *  오름·내림 색을 쓰지 않는다(getThemeColors 의 기준선) */
    const 기준옵 = { color: C.기준선, lineWidth: 1 as const, lineStyle: LineStyle.Dashed, priceLineVisible: false };

    if (s.rsi) addSub(rsiRef, "rsi", 110, c => {
      const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      const 과매수 = c.addLineSeries(기준옵), 과매도 = c.addLineSeries(기준옵);
      걸기(o => {
        const 값 = 한번("rsi", () => calcRSI(o, s.rsiPeriod));
        선.setData(선값(값)); 과매수.setData(기준값(값, 70)); 과매도.setData(기준값(값, 30));
      });
    });

    if (s.macd) addSub(macdRef, "macd", 90, c => {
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

    if (s.stoch) addSub(stRef, "stoch", 90, c => {
      const k선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      const d선 = c.addLineSeries({ color: C.계열[1], lineWidth: 1, priceLineVisible: false });
      걸기(o => {
        const { kLine, dLine } = 한번("stoch", () => calcStochastic(o, s.stochK, s.stochD));
        k선.setData(선값(kLine)); d선.setData(선값(dLine));
      });
    });

    if (s.cci) addSub(cciRef, "cci", 90, c => {
      const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      const 위 = c.addLineSeries(기준옵), 아래 = c.addLineSeries(기준옵);
      걸기(o => {
        const 값 = 한번("cci", () => calcCCI(o, s.cciPeriod));
        선.setData(선값(값)); 위.setData(기준값(값, 100)); 아래.setData(기준값(값, -100));
      });
    });

    if (s.atr) addSub(atrRef, "atr", 90, c => {
      const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      걸기(o => 선.setData(선값(한번("atr", () => calcATR(o, s.atrPeriod)))));
    });

    if (s.obv) addSub(obvRef, "obv", 90, c => {
      const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      걸기(o => 선.setData(선값(calcOBV(o))));
    });

    if (s.williams) addSub(wrRef, "williams", 90, c => {
      const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      const 위 = c.addLineSeries(기준옵), 아래 = c.addLineSeries(기준옵);
      걸기(o => {
        const 값 = 한번("williams", () => calcWilliams(o, s.williamsPeriod));
        선.setData(선값(값)); 위.setData(기준값(값, -20)); 아래.setData(기준값(값, -80));
      });
    });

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

    if (s.adx) addSub(adxRef, "adx", 100, c => {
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

    if (s.roc) addSub(rocRef, "roc", 90, c => {
      const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      const 영 = c.addLineSeries(기준옵);
      걸기(o => {
        const 값 = 한번("roc", () => calcROC(o, s.rocPeriod));
        선.setData(선값(값)); 영.setData(기준값(값, 0));
      });
    });

    if (s.mfi) addSub(mfiRef, "mfi", 90, c => {
      const 선 = c.addLineSeries({ color: C.계열[0], lineWidth: 1, priceLineVisible: false });
      const 위 = c.addLineSeries(기준옵), 아래 = c.addLineSeries(기준옵);
      걸기(o => {
        const 값 = 한번("mfi", () => calcMFI(o, s.mfiPeriod));
        선.setData(선값(값)); 위.setData(기준값(값, 80)); 아래.setData(기준값(값, 20));
      });
    });

    /** 십자선이 읽을 값을 미리 담아 둔다.
     *
     *  마우스가 움직일 때 지표를 다시 계산하면 봉 수천 개짜리 차트에서
     *  손이 미끄러진다. 채울 때 한 번 셈한 것을 시각으로 찾을 수 있게
     *  넣어 두고, 읽을 때는 찾기만 한다. 위 칸들이 이미 셈한 것은 한번() 이
     *  그대로 돌려준다 — 맨 나중에 거는 이유다. */
    걸기(o => {
      const 표 = new Map<unknown, Record<string, number>>();
      const 담기 = (이름: string, 값들: readonly { time: unknown; value: number }[]) => {
        for (const d of 값들) {
          const 칸 = 표.get(d.time);
          if (칸) 칸[이름] = d.value;
          else 표.set(d.time, { [이름]: d.value });
        }
      };
      const 지금 = settingsRef.current;
      지금.mas.forEach((m) => 담기(`MA${m.period}`, 한번(`ma${m.period}`, () => calcMA(o, m.period))));
      지금.emas.forEach((e) => 담기(`EMA${e.period}`, 한번(`ema${e.period}`, () => calcEMA(o, e.period))));
      if (s.bb) {
        const { upper, middle, lower } = 한번("bb", () => calcBB(o, s.bbPeriod, s.bbMult));
        담기("BB상", upper); 담기("BB중", middle); 담기("BB하", lower);
      }
      if (s.vwap) 담기("VWAP", 한번("vwap", () => calcVWAP(o)));
      if (s.rsi)  담기(`RSI(${s.rsiPeriod})`, 한번("rsi", () => calcRSI(o, s.rsiPeriod)));
      if (s.macd) {
        const { macdLine, signalLine } = 한번("macd", () => calcMACD(o, s.macdFast, s.macdSlow, s.macdSignal));
        담기("MACD", macdLine); 담기("시그널", signalLine);
      }
      if (s.stoch) {
        const { kLine, dLine } = 한번("stoch", () => calcStochastic(o, s.stochK, s.stochD));
        담기("%K", kLine); 담기("%D", dLine);
      }
      if (s.cci)      담기(`CCI(${s.cciPeriod})`, 한번("cci", () => calcCCI(o, s.cciPeriod)));
      if (s.atr)      담기(`ATR(${s.atrPeriod})`, 한번("atr", () => calcATR(o, s.atrPeriod)));
      if (s.williams) 담기(`W%R(${s.williamsPeriod})`, 한번("williams", () => calcWilliams(o, s.williamsPeriod)));
      if (s.mfi)      담기(`MFI(${s.mfiPeriod})`, 한번("mfi", () => calcMFI(o, s.mfiPeriod)));
      if (s.roc)      담기(`ROC(${s.rocPeriod})`, 한번("roc", () => calcROC(o, s.rocPeriod)));
      지표값Ref.current = 표;
      const 시각칸 = new Map<unknown, number>();
      o.forEach((d, i) => 시각칸.set(ct(d), i));
      시각칸Ref.current = 시각칸;
    });

    /** 읽는 줄을 마지막 봉으로 — 처음 그릴 때, 십자선이 차트를 떠날 때.
     *  줄을 비우면 그 줄만큼 화면이 들썩이고, 휴대폰에는 가리킬 마우스가 아예 없다 */
    const 끝봉읽기 = () => {
      const o = ohlcvRef.current;
      읽은때Ref.current = "끝";
      set읽은값(o.length ? 봉읽기(o, o.length - 1, 지표값Ref.current.get(ct(o[o.length - 1])) ?? {}) : null);
    };

    /** 십자선을 따라 읽는다.
     *
     *  찾기만 한다 — 값은 채울 때 표에 다 담아 뒀다. 같은 봉 위에서 마우스가
     *  움직이는 동안에는 아무것도 안 한다 — 1px 마다 React 를 다시 돌리면
     *  손이 미끄러진다. 봉이 바뀔 때만 한 번 갱신한다. */
    main.subscribeCrosshairMove((param) => {
      const 칸 = param.time === undefined ? -1 : (시각칸Ref.current.get(param.time) ?? -1);
      if (칸 < 0) {
        /* 차트 밖으로 나갔다. 마지막 봉으로 되돌린다 */
        if (읽은때Ref.current !== "끝") 끝봉읽기();
        return;
      }
      if (읽은때Ref.current === param.time) return;
      읽은때Ref.current = param.time;
      set읽은값(봉읽기(ohlcvRef.current, 칸, 지표값Ref.current.get(param.time) ?? {}));
    });

    /** 자료만 바뀌었을 때 — 지표를 새로 셈하고 값만 갈아 끼운다 */
    채우기Ref.current = (o) => {
      ohlcvRef.current = o;
      셈 = new Map();
      for (const f of 채울것) {
        try { f(o); } catch (e) { console.error("차트 값 채우기:", e); }
      }
      /* 읽는 줄도 새 값으로. 가리키던 봉이 남아 있으면 그 봉을 다시 읽는다 — 15초마다 오는 새 값에
         읽던 자리가 마지막 봉으로 튀지 않게 */
      const 때 = 읽은때Ref.current;
      const 칸 = 때 === "끝" ? undefined : 시각칸Ref.current.get(때);
      if (칸 === undefined) 끝봉읽기();
      else set읽은값(봉읽기(o, 칸, 지표값Ref.current.get(때) ?? {}));
    };
    처음보기Ref.current = 처음보기;

    /* 처음 채우고 마지막 100봉을 연다. 자료는 ref 가 아니라 지금 값을 읽는다 — data 가 의존성에 없어도
       이 effect 가 도는 때의 최신 렌더다 */
    채우기Ref.current(preprocessData(data));
    /* 지표를 켜고 끄거나 모양·통화·테마를 바꿔 다시 만들 때는 보던 구간을 되살린다 — 예전엔 마지막 100봉으로
       튀어 옛 구간을 보다가 지표 하나 켜면 처음부터 다시 찾아가야 했다. 종목·봉이 바뀌면 이 부품을 새로
       만들므로(ChartTab 의 key) 적어 둔 구간이 없어 처음처럼 연다 */
    const 보던것 = 보던구간Ref.current;
    if (보던것 && 보던것.to > 보던것.from) main.timeScale().setVisibleLogicalRange({ from: 보던것.from, to: 보던것.to });
    else 처음보기();
    if (숨긴겹침Ref.current.size) 겹침보이기();

    /* ── 보던 자리 · 더 받기 ──
       보던 구간을 적어 둔다 — 자료를 갈아 끼운 뒤 같은 봉을 같은 자리에 되돌려 놓는다.

       왼쪽 끝(옛날 쪽)에 닿으면 부모에게 더 오래된 봉을 달라고 한다. 딱 0 에 닿을 때까지 기다리면 빈 칸을
       보고서야 받기 시작하므로 3칸 앞에서 부른다. 봉이 450개가 안 되면 부르지 않는다 — 2년치 일봉(500개
       남짓)을 못 채웠다는 것은 더 받을 옛 봉이 없다는 뜻이다.

       처음 채운 **뒤에** 구독한다. 채우는 동안(setData) 차트가 임시 구간을 알려 오는데, 그 구간의 왼쪽
       끝이 0 근처라 열자마자 더 받기를 부를 수 있다. */
    main.timeScale().subscribeVisibleLogicalRangeChange((범위) => {
      if (!범위) return;
      보던구간Ref.current = { from: 범위.from, to: 범위.to };
      if (범위.from <= 3 && ohlcvRef.current.length >= 450 && !더받기부름Ref.current && 더받기Ref.current) {
        더받기부름Ref.current = true;
        더받기Ref.current();
      }
    });

    /* 칸을 다 만든 뒤에 한 번 맞춘다. 축 너비는 글자가 그려져 봐야
       정해지므로, 만드는 도중에 재면 아직 0 이거나 기본값이다.
       다음 프레임에 재는 이유가 그것이다. */
    const 맞추기예약 = requestAnimationFrame(() => 축너비맞추기Ref.current?.());

    const resize = () => {
      main.applyOptions({ width: mainRef.current?.clientWidth ?? 800 });
      subRefs.current.forEach(c => {
        try { c.applyOptions({ width: mainRef.current?.clientWidth ?? 800 }); } catch { /* 무시 */ }
      });
      /* 폭이 바뀌면 축 글자 수도 바뀐다(자릿수가 준다). 다시 맞춘다 —
         안 그러면 전체보기로 열었다 닫을 때마다 줄이 어긋난다 */
      requestAnimationFrame(() => 축너비맞추기Ref.current?.());
    };
    window.addEventListener("resize", resize);
    return () => {
      cancelAnimationFrame(맞추기예약);
      window.removeEventListener("resize", resize);
      채우기Ref.current = null;
      처음보기Ref.current = null;
      try { main.remove(); } catch {}
      if (chartRef.current === main) chartRef.current = null;
      subRefs.current.forEach(c => { try { c.remove(); } catch {} });
      subRefs.current.clear(); // eslint-disable-line react-hooks/exhaustive-deps -- 화면 요소가 아니라 시리즈 묶음이라 치우는 때의 값이 맞다
      overlayRef.current.clear(); // eslint-disable-line react-hooks/exhaustive-deps -- 화면 요소가 아니라 시리즈 묶음이라 치우는 때의 값이 맞다
    };
  }, [자료있음, chartType, isKR, 포인트, colorScheme, indicatorToggles, 밝음, 예전디자인]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ── 자료만 바뀌었을 때 ──
     차트를 부수지 않고 값만 갈아 끼운다(채우기). 분봉은 15초마다 새로 오고, 왼쪽 끝에 닿으면 옛 봉이 앞에
     붙는다(더 받기) — 그때마다 다시 만들면 화면이 깜빡이고 보던 확대·스크롤이 처음으로 돌아갔다.

     보던 자리를 지킨다. 오른쪽 끝을 보고 있었으면 새 봉을 따라 끝에 머물고, 앞에 옛 봉이 붙었으면 붙은
     만큼 밀어서 보던 봉들이 눈앞에 그대로 있게 한다(보던구간옮김). */
  useEffect(() => {
    const main = chartRef.current, 채우기 = 채우기Ref.current;
    if (!main || !채우기) return;              // 아직 안 만들었다 — 만들 때 채운다
    const 옛것 = ohlcvRef.current;
    const 새것 = preprocessData(data);
    /* 폴링이 같은 봉을 또 실어 왔다 — 다시 셈할 것이 없다. 막 만든 차트도 여기서 멈춘다(방금 채웠다) */
    if (같은봉들(옛것, 새것)) return;
    const 보던 = 보던구간Ref.current;
    채우기(새것);
    const 옮김 = 보던 ? 보던구간옮김(옛것, 새것, 보던) : null;
    if (보던 && 옮김 != null) {
      const 범위 = { from: 보던.from + 옮김, to: 보던.to + 옮김 };
      main.timeScale().setVisibleLogicalRange(범위);
      보던구간Ref.current = 범위;
    } else {
      처음보기Ref.current?.();                  // 이어 볼 봉이 없다 — 자료가 통째로 바뀌었다
    }
    /* 자료가 늘었으면 다시 더 받을 수 있다 — 받은 것보다 더 옛날로 가면 또 부른다 */
    if (새것.length > 옛것.length) 더받기부름Ref.current = false;
    /* 값의 자릿수가 바뀌면 축 너비도 바뀐다(₩99,900 → ₩100,000). 칸끼리 다시 맞춘다 */
    const 예약 = requestAnimationFrame(() => 축너비맞추기Ref.current?.());
    return () => cancelAnimationFrame(예약);
  }, [data]);

  /* 높이만 바뀌면 기존 차트를 그대로 두고 크기만 바꾼다.
     부수고 다시 만들면 보고 있던 확대·스크롤 위치까지 초기화된다. */
  useEffect(() => {
    try { chartRef.current?.applyOptions({ height }); } catch { /* 이미 정리됨 */ }
  }, [height]);

  /* ── MA/EMA 기간·색이 바뀌면 다시 채우기만 한다 (전체 재생성 없음) ──
     채우기가 지금 설정을 읽어 선마다 새 기간으로 셈하고 새 색을 입힌다. 읽는 줄의 이름(MA20 → MA25)도
     같이 바뀐다. 처음에는 만들 때 이미 채웠으니 건너뛴다 */
  const 앞겹침Ref = useRef(overlayPeriods);
  useEffect(() => {
    if (앞겹침Ref.current === overlayPeriods) return;
    앞겹침Ref.current = overlayPeriods;
    채우기Ref.current?.(ohlcvRef.current);
  }, [overlayPeriods]);

  /* ── 로그스케일 즉시 적용 ─────────────────────────────── */
  useEffect(() => {
    chartRef.current?.priceScale("right").applyOptions({
      mode: logScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
    });
  }, [logScale]);

  /* 범례에서 누른 겹침을 숨기고 보인다 */
  useEffect(() => { 겹침보이기(); }, [숨긴겹침]);

  const s = settings;

  /** 읽는 줄에 쓸 값 표기 — 축과 같은 규칙이어야 한다.
   *  축은 ₩1,234,000 인데 읽는 줄만 1234000 이면 같은 값이 두 모양이 된다 */
  const 값글 = (v: number) => 본값글(v, isKR, 포인트);
  /* 시·고·저는 전날 종가와 견줘 색을 고른다 — 높으면 오름 색, 낮으면 내림 색, 같으면 그냥 글자 색.
     예전엔 고가는 늘 오름 색·저가는 늘 내림 색이라, 전날보다 낮게 열고 낮게 끝난 날의 고가도 '올랐다' 로
     읽혔다 */
  const 견줘색 = (v: number) => {
    const 앞 = 읽은값?.전일종가;
    return 앞 == null || v === 앞 ? "text-text-secondary" : v > 앞 ? 오름클래스 : 내림클래스;
  };

  /* ── 겹침 범례 ──
     본 차트에 얹은 것마다 이름표 하나 — 그 선의 색 견본을 붙이고, 누르면 그것만 숨겼다 다시 보인다(다른
     그래프의 계열토글과 같은 쓰임). 예전엔 파란 글자만 늘어놔서 MA20 과 MA60 중 어느 선이 어느 것인지
     알 수 없었다. 아래 칸 지표(RSI 등)는 제 칸 왼쪽 위에 이름이 있어 여기 다시 적지 않는다 */
  const 계열색 = getThemeColors(colorScheme, 밝음).계열;
  const 겹침항목 = [
    s.volume && { 열쇠: "volume", 이름: "거래량", 색: "#94a3b8" },
    ...s.mas.map((m, i) => ({ 열쇠: `ma_${i}`, 이름: `MA${m.period}`, 색: 계열풀기(m.color, 계열색) })),
    ...s.emas.map((e, i) => ({ 열쇠: `ema_${i}`, 이름: `EMA${e.period}`, 색: 계열풀기(e.color, 계열색), 점선: true })),
    s.bb && { 열쇠: "bb", 이름: `BB(${s.bbPeriod})`, 색: "#94a3b8" },
    s.vwap && { 열쇠: "vwap", 이름: "VWAP", 색: 계열색[6], 점선: true },
    s.sar && { 열쇠: "sar", 이름: "SAR", 색: 계열색[4] },
    s.ichimoku && { 열쇠: "ichimoku", 이름: "일목균형표", 색: "#8b5cf6" },
    s.fib && { 열쇠: "fib", 이름: "피보나치", 색: "#f59e0b" },
  ].filter(Boolean) as { 열쇠: string; 이름: string; 색: string; 점선?: boolean }[];
  const 겹침바꾸기 = (열쇠: string) => set숨긴겹침((앞) => {
    const 뒤 = new Set(앞);
    if (뒤.has(열쇠)) 뒤.delete(열쇠); else 뒤.add(열쇠);
    return 뒤;
  });

  return (
    <div className="flex flex-col">
      {/* 설정 창 — 차트 위 줄로 펼치던 것을 창(팝업)으로 띄운다(사용자: "차트설정 팝업으로 나타나도록 해줘").
          줄로 펼치면 최대 화면 7할을 먹어 차트가 아래로 밀려 사라졌다. 바뀐 값은 곧바로 차트에 들고, 휴대폰은 아래에서
          올라오는 시트다. 몸(body)에 바로 붙인다 — 조상에 transform 이 있으면 fixed 창이 그 안에 갇힌다 */}
      {showSettings && typeof document !== "undefined" && createPortal(
        <Modal 시트 maxWidth="max-w-md" onClose={() => setShowSettings(false)}
          className="max-h-[80vh] flex flex-col">
          <SettingsPanel settings={settings} onChange={updateSettings} onClose={() => setShowSettings(false)}
            계열={계열색}/>
        </Modal>,
        document.body,
      )}

      {/* 메인 차트.
          지표 이름표와 설정 버튼은 차트 위에 겹쳐 얹는다. 예전에는 차트
          위에 줄을 하나 더 뒀는데, 종목상세에는 이미 기간 줄·차트설정 줄이
          있어서 정작 차트가 보이기 전에 컨트롤이 세 줄이었다.
          겹쳐 놓아도 캔들은 아래쪽에 그려지므로 가리지 않는다. */}
      {/* ── 읽는 줄 ──
          십자선이 가리키는 봉의 값을 그대로 적는다.

          지금까지는 값을 **눈으로 어림**해야 했다. 축 눈금 사이에 있는
          봉의 종가가 얼마인지, 그날 RSI 가 정확히 몇이었는지 알 방법이
          없었다. 전문적인 분석은 거기서 시작한다 — '이 봉에서 RSI 가
          30을 깼나' 는 어림으로 답할 수 있는 물음이 아니다.

          차트 위에 겹치지 않고 한 줄을 따로 둔다. 겹쳐 놓으면 왼쪽 위
          봉들을 가리는데, 그 자리가 보통 제일 오래된 구간이라 추세의
          시작점이 안 보인다. */}
      {읽은값 && (
        <div className="flex items-center gap-x-3 gap-y-0.5 flex-wrap px-2 py-1.5 text-2xs
                        border-b border-border bg-bg-elevated/40 font-mono tabular-nums"
             data-testid="읽는줄">
          <span className="text-text-muted font-sans">{읽은값.날짜}</span>
          <span className="text-text-dim">시 <b className={`font-semibold ${견줘색(읽은값.시가)}`}>{값글(읽은값.시가)}</b></span>
          <span className="text-text-dim">고 <b className={`font-semibold ${견줘색(읽은값.고가)}`}>{값글(읽은값.고가)}</b></span>
          <span className="text-text-dim">저 <b className={`font-semibold ${견줘색(읽은값.저가)}`}>{값글(읽은값.저가)}</b></span>
          <span className="text-text-dim">종 <b className="text-text-primary font-bold">{값글(읽은값.종가)}</b></span>
          {읽은값.등락률 != null && (
            <span className={`font-semibold ${읽은값.등락률 >= 0 ? 오름클래스 : 내림클래스}`}>
              {읽은값.등락률 >= 0 ? "+" : ""}{읽은값.등락률.toFixed(2)}%
            </span>
          )}
          {읽은값.거래량 > 0 && (
            <span className="text-text-dim">량 <b className="text-text-secondary font-semibold">
              {읽은값.거래량.toLocaleString()}</b></span>
          )}
          {/* 켜 둔 지표의 그날 값. 지표를 켜는 이유가 이 숫자다 */}
          {Object.entries(읽은값.지표).map(([이름, v]) => (
            <span key={이름} className="text-text-dim">
              {이름} <b className="text-text-secondary font-semibold">
                {Math.abs(v) >= 10_000 ? Math.round(v).toLocaleString() : v.toFixed(2)}</b>
            </span>
          ))}
        </div>
      )}

      <div className="relative">
        <div className="absolute top-1.5 left-2 right-2 z-10 flex items-start gap-2 pointer-events-none">
          {/* 겹침 범례 — 이름표 자리는 차트를 눌러 움직이는 것을 막지 않고, 단추만 눌린다 */}
          <div role="group" aria-label="차트에 얹은 선" className="flex flex-wrap gap-1 flex-1 overflow-hidden">
            {겹침항목.map(({ 열쇠, 이름, 색, 점선 }) => {
              const 켬 = !숨긴겹침.has(열쇠);
              return (
                <button key={열쇠} type="button" aria-pressed={켬} onClick={() => 겹침바꾸기(열쇠)}
                  title={켬 ? `눌러서 ${이름} 숨기기` : `눌러서 ${이름} 보이기`}
                  className={`pointer-events-auto flex items-center gap-1 px-1.5 py-0.5 rounded text-2xs font-semibold
                              bg-bg-card/70 backdrop-blur-sm transition-colors hover:text-text-primary ${
                                켬 ? "text-text-secondary" : "text-text-dim line-through"}`}
                >
                  {/* 색 견본 — 차트의 그 선과 같은 색·같은 결(EMA·VWAP 는 점선). 숨기면 흐리게 */}
                  <svg aria-hidden="true" width="12" height="4" className={`flex-shrink-0 ${켬 ? "" : "opacity-40"}`}>
                    <line x1="0" y1="2" x2="12" y2="2" stroke={색} strokeWidth="2" strokeDasharray={점선 ? "3 2" : undefined}/>
                  </svg>
                  {이름}
                </button>
              );
            })}
          </div>
          <button onClick={() => setShowSettings(v => !v)}
            className={`pointer-events-auto p-1.5 rounded-lg backdrop-blur-sm transition-all flex-shrink-0 ${
              showSettings ? "bg-accent-blue/20 text-accent-blue"
                           : "bg-bg-card/70 text-text-muted hover:text-text-primary"}`}
            aria-label="지표 설정" title="지표 설정"
          >
            <Settings size={13}/>
          </button>
        </div>
        <div ref={mainRef} className="w-full"/>
      </div>

      {/* 보조 지표 패널 */}
      {s.rsi && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">RSI({s.rsiPeriod})</span>
          <div ref={rsiRef} className="w-full"/>
        </div>
      )}
      {s.macd && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">MACD({s.macdFast},{s.macdSlow},{s.macdSignal})</span>
          <div ref={macdRef} className="w-full"/>
        </div>
      )}
      {s.stoch && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">Stoch(%K{s.stochK},%D{s.stochD})</span>
          <div ref={stRef} className="w-full"/>
        </div>
      )}
      {s.cci && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">CCI({s.cciPeriod})</span>
          <div ref={cciRef} className="w-full"/>
        </div>
      )}
      {s.atr && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">ATR({s.atrPeriod})</span>
          <div ref={atrRef} className="w-full"/>
        </div>
      )}
      {s.obv && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">OBV</span>
          <div ref={obvRef} className="w-full"/>
        </div>
      )}
      {s.williams && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">Williams%R({s.williamsPeriod})</span>
          <div ref={wrRef} className="w-full"/>
        </div>
      )}
      {s.adx && (
        <div className="relative border-t border-border">
          {/* +DI·−DI 이름표도 선과 같은 설정의 오름·내림 색 — 예전엔 초록·빨강으로 박혀 선 색과 어긋났다 */}
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">ADX({s.adxPeriod}) <span className={오름클래스}>+DI</span> <span className={내림클래스}>−DI</span></span>
          <div ref={adxRef} className="w-full"/>
        </div>
      )}
      {s.roc && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">ROC({s.rocPeriod})</span>
          <div ref={rocRef} className="w-full"/>
        </div>
      )}
      {s.mfi && (
        <div className="relative border-t border-border">
          <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">MFI({s.mfiPeriod})</span>
          <div ref={mfiRef} className="w-full"/>
        </div>
      )}
    </div>
  );
}
