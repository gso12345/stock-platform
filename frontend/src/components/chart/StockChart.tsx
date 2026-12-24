import { useEffect, useRef, useState, useMemo } from "react";
import { createPortal } from "react-dom";
import { PriceScaleMode } from "lightweight-charts";
import { Settings } from "lucide-react";
import { Modal } from "@/components/ui";
import type { OHLCV } from "./indicators";
import type { ChartType } from "./candles";
import { useSettingsStore } from "@/store/settingsStore";
import { use밝은테마, use예전디자인 } from "@/hooks/useIsLightTheme";
import { usePnlColors } from "@/hooks/usePnlColors";
import { loadSettings, saveSettings, type ChartSettings } from "./stock/settings";
import { SettingsPanel } from "./stock/SettingsPanel";
import { 칸만들기, 축너비_맞추기, type 차트 } from "./stock/chartBase";
import { 본차트그리기, 겹침항목들, type 그리기판, type 숨길시리즈, type 한번셈 } from "./stock/overlays";
import { 보조차트그리기, type 아래칸들 } from "./stock/indicatorCharts";
import { 봉읽기, 지표값표, type 읽은봉 } from "./stock/readout";
import { getThemeColors, preprocessData, 같은봉들, 보던구간옮김, ct, type 봉자료 } from "./stock/seriesData";
import { 읽는줄 } from "./stock/ReadoutLine";
import { 겹침범례 } from "./stock/OverlayLegend";
import { 지표칸들 } from "./stock/IndicatorPanels";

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
  /** 아래 칸(보조 지표)마다 그려질 자리 */
  const 아래칸: 아래칸들 = {
    rsi: useRef(null), macd: useRef(null), stoch: useRef(null), cci: useRef(null), atr: useRef(null),
    obv: useRef(null), williams: useRef(null), adx: useRef(null), roc: useRef(null), mfi: useRef(null),
  };

  /** 값 축 너비를 다시 맞추는 함수 — 만들어질 때 채워진다.
   *  크기가 바뀌면(전체보기·회전) 축 너비도 달라지므로 다시 불러야 한다 */
  const 축너비맞추기Ref = useRef<(() => void) | null>(null);
  const chartRef     = useRef<차트 | null>(null);
  const subRefs      = useRef<Map<string, 차트>>(new Map());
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

    축너비맞추기Ref.current = () => 축너비_맞추기([chartRef.current, ...subRefs.current.values()]);

    // 기존 차트 제거
    try { chartRef.current?.remove(); } catch {}
    subRefs.current.forEach(c => { try { c.remove(); } catch {} });
    subRefs.current.clear();
    overlayRef.current.clear();

    mainRef.current.innerHTML = "";
    const mkChart = 칸만들기(C, isKR, 포인트);
    const main = mkChart(mainRef.current, heightRef.current, true);   // 여기만 돈이다
    chartRef.current = main;
    main.priceScale("right").applyOptions({
      mode: logScaleRef.current ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
    });

    /** 채울 것들 — 시리즈를 만들 때 '봉들을 받아 그 시리즈에 값을 넣는 함수' 를 하나씩 걸어 둔다.
     *  자료만 바뀌면 이것들만 다시 부른다. 차트·시리즈가 그대로라 화면이 안 깜빡이고 보던 자리도 안 풀린다 */
    const 채울것: ((o: 봉자료) => void)[] = [];
    const 걸기 = (f: (o: 봉자료) => void) => { 채울것.push(f); };
    /** 한 번 채우는 동안 셈한 지표. RSI 는 아래 칸과 읽는 줄이 둘 다 쓴다 — 같은 것을 두 번 셈하지 않는다.
     *  채울 때마다 비운다(채우기) */
    let 셈 = new Map<string, unknown>();
    const 한번: 한번셈 = (이름, 셈하기) => {
      if (!셈.has(이름)) 셈.set(이름, 셈하기());
      return 셈.get(이름) as ReturnType<typeof 셈하기>;
    };
    /** 겹침을 범례 열쇠에 담는다 — 범례에서 누르면 그 열쇠의 시리즈를 다 숨긴다 */
    const 겹침담기 = (열쇠: string, ...시리즈: 숨길시리즈[]) => {
      overlayRef.current.set(열쇠, [...(overlayRef.current.get(열쇠) ?? []), ...시리즈]);
    };

    const 판: 그리기판 = { main, C, s, settingsRef, 걸기, 한번 };
    본차트그리기(판, chartType, 겹침담기, ohlcvRef);
    보조차트그리기(판, 아래칸, mkChart, subRefs.current);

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

    /* 십자선이 읽을 값을 미리 담아 둔다. 위 칸들이 이미 셈한 지표를 다시 쓰므로 맨 나중에 건다 */
    걸기(o => {
      지표값Ref.current = 지표값표(o, s, settingsRef.current, 한번);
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

  const 계열색 = getThemeColors(colorScheme, 밝음).계열;
  const 겹침항목 = 겹침항목들(s, 계열색);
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

      {읽은값 && (
        <읽는줄 읽은값={읽은값} isKR={isKR} 포인트={포인트} 오름클래스={오름클래스} 내림클래스={내림클래스} />
      )}

      {/* 메인 차트.
          지표 이름표와 설정 버튼은 차트 위에 겹쳐 얹는다. 예전에는 차트
          위에 줄을 하나 더 뒀는데, 종목상세에는 이미 기간 줄·차트설정 줄이
          있어서 정작 차트가 보이기 전에 컨트롤이 세 줄이었다.
          겹쳐 놓아도 캔들은 아래쪽에 그려지므로 가리지 않는다. */}
      <div className="relative">
        <div className="absolute top-1.5 left-2 right-2 z-10 flex items-start gap-2 pointer-events-none">
          {/* 겹침 범례 — 이름표 자리는 차트를 눌러 움직이는 것을 막지 않고, 단추만 눌린다 */}
          <겹침범례 항목들={겹침항목} 숨긴겹침={숨긴겹침} 바꾸기={겹침바꾸기} />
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
      <지표칸들 s={s} 자리={아래칸} 오름클래스={오름클래스} 내림클래스={내림클래스} />
    </div>
  );
}
