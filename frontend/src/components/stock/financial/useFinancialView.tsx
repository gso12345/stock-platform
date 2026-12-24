/**
 * 재무제표 탭의 구획들이 함께 쓰는 것 — 돈·주당 값 적기, 기간 이름, 표와 같은 값의 차트 줄, 막대 그래프 틀.
 *
 * 탭이 한 번 부르고 그 결과(보기)를 구획마다 넘긴다. 그래프에서 뺀 해를 구획들이 함께 쓰기 때문이다(구획마다 부르면
 * 항목을 옮길 때마다 뺀 해가 돌아온다).
 */
import type { Dispatch, SetStateAction } from "react";
import { 차트자리, 차트빈자리 } from "@/components/chart/ChartState";
import { use뺀해 } from "@/components/chart/YearToggle";
import type { Market } from "@/types";
import { 격자, 축, 툴팁, 막대커서, 돈눈금 as 돈눈금글 } from "@/utils/chartTheme";
import { fmtKRW, fmtUSD } from "@/utils/formatters";
import { 재무막대, type 재무막대속성 } from "./FinancialBars";

export interface 재무보기재료 {
  /** 종목 상세(detail) — 지금 값 칸을 보일지 */
  d: any;
  exchangeRate: number;
  finPeriod: "annual" | "quarterly";
  setFinPeriod: Dispatch<SetStateAction<"annual" | "quarterly">>;
  /** 표 한 벌 — utils/financialTable 의 재무표만들기 */
  finTabData: any;
  isKR: boolean;
  isMobile: boolean;
  loadingFin: boolean;
  /** 지표 이력(야후)을 처음 받는 중 — 표가 '아직 없다' 와 '받는 중' 을 가른다 */
  loadingMetrics?: boolean;
  market: Market;
  symbol: string;
  showKRW: boolean;
}

export type 재무보기 = ReturnType<typeof use재무보기>;

export function use재무보기({
  d, exchangeRate, finPeriod, setFinPeriod, finTabData, isKR, isMobile, loadingFin, loadingMetrics = false, market, symbol, showKRW,
}: 재무보기재료) {
  const { dEnhanced, mhYears, allYears, getVal } = finTabData;
  /* 그래프에서 뺀 해 — 이 탭의 그래프들이 함께 쓴다(표는 그대로) */
  const [뺀, 해바꾸기, 모두넣기] = use뺀해(`${market}:${symbol}:${finPeriod}`);
  /* 표·그래프가 기다리는 자료(재무제표·지표 이력)를 아직 받는 중인가 */
  const 받는중 = loadingFin || loadingMetrics;

  /* 원화로 적는가 — 국내 종목이거나 '원화로 보기' 를 켰을 때 */
  const 원화표시 = isKR || showKRW;

  // 재무제표 통화 포맷 (showKRW 토글 반영)
  const fmtFin = (v: number | null | undefined): string => {
    if (v == null) return "—";
    if (isKR) return fmtKRW(v);
    if (showKRW) return fmtKRW(v * exchangeRate);
    return fmtUSD(v);
  };

  // stat cell용 금액 포맷 (showKRW 토글 반영, null 반환)
  const fmtFinVal = (v: number | null | undefined): string | null => {
    if (v == null) return null;
    if (isKR) return fmtKRW(v);
    if (showKRW) return fmtKRW(v * exchangeRate);
    return fmtUSD(v);
  };

  // EPS/BPS 등 주당 지표 포맷 — fmtKRW("3만"처럼 만 단위로 축약)를 쓰지 않고
  // 원 단위까지 정확하게 표기 (예: 34,292원)
  const fmtEpsBps = (v: number | null | undefined): string | null => {
    if (v == null) return null;
    if (isKR) return `₩${Math.round(v).toLocaleString("ko-KR")}`;
    if (showKRW) return `₩${Math.round(v * exchangeRate).toLocaleString("ko-KR")}`;
    return fmtUSD(v);
  };

  /* 금액 눈금 — 툴팁·표와 같은 돈으로(원화로 보기를 켜면 원화). 예전엔 툴팁만 원화로 바뀌고 눈금은 달러(B·M)로
     남았다 */
  const 돈눈금 = (v: number): string =>
    돈눈금글(!isKR && showKRW ? v * exchangeRate : v, 원화표시);

  /* 기간 이름 — 눈금·툴팁이 표 머리와 같은 글을 쓴다(분기는 '2024 Q1', 추정 해는 '2026E' 그대로).
     예전엔 눈금이 '2024Q1', 툴팁은 '2025-06-30' 처럼 받은 그대로였다 */
  const 기간글 = (v: string): string => {
    const s = String(v);
    if (s.endsWith("E")) return s;
    return finPeriod === "quarterly" ? s.slice(0, 7).replace(/(\d{4})-?Q(\d)/, "$1 Q$2") : s.slice(0, 4);
  };
  const 기간이름 = finPeriod === "quarterly" ? "분기" : "연도";

  /* 차트도 아래 표와 같은 값을 그린다. 표는 지표 이력(야후)에 없는 해를 재무제표 응답(국내 DART·해외 FMP, 둘 다
     없으면 스크리닝과 같은 공시 일괄 자료)으로 채우는데(getVal), 차트는 지표 이력만 봐서 야후가 막히면 표는 찼는데
     차트는 '연결 중...' 이거나 빈 그래프였다 */
  const 차트줄 = (...칸들: string[]): any[] => mhYears
    .map((y: string) => Object.fromEntries([["period", y], ...칸들.map((k) => [k, getVal(k, y)])]))
    .filter((r: any) => 칸들.some((k) => r[k] != null));

  // 반응형 차트 높이 (모바일 compact, PC 표준)
  const chartH   = isMobile ? 220 : 300;
  const chartHSm = isMobile ? 185 : 240;

  // 공통 차트 옵션
  const chartProps = {
    /* margin 은 반드시 margin={...} 로 넘긴다.
       예전에는 {...chartProps.margin} 으로 펼쳐서 넘겼다. 그러면 recharts 가
       모르는 top/right/left/bottom 이 각각 prop 으로 들어가고 정작 margin 은
       안 들어간다 — 차트 11개의 여백이 한 번도 적용된 적이 없었다.
       `as any` 가 붙어 있어서 타입 검사도 이걸 못 잡았으므로 떼어 둔다. */
    margin: {top:8,right:12,left:4,bottom:4},
    /* 축·격자·툴팁 색은 테마 토큰에서 읽는다. 예전에는 다크 값을 손으로
       적어 두어 라이트 모드에서 차트만 어둡게 남았다 (utils/chartTheme) */
    cartesianGridProps: 격자,
    xAxisProps: { ...축, tickFormatter: 기간글 } as any,
    yAxisProps: { ...축, width: isMobile ? 46 : 58 } as any,
    /* 막대 위에 마우스를 올리면 그 칸만 옅게 — recharts 기본(#ccc 상자)은 어두운 화면에서 칸 하나가 번쩍였다 */
    tooltipProps: { ...툴팁, cursor: 막대커서, labelFormatter: 기간글 } as any,
  };

  /** 막대 그래프 하나 — 모양은 재무막대 한 곳에. 탭의 축·격자·툴팁(chartProps)을 넘긴다 */
  const 막대그래프 = (속성: Omit<재무막대속성, "틀" | "해">) => (
    <재무막대 {...속성} 틀={chartProps}
      해={{ 뺀, 바꾸기: 해바꾸기, 모두넣기, 글: 기간글, 좁음: isMobile, 이름: `그래프에 넣을 ${기간이름}` }} />
  );

  /* 그래프·표 자리 — 받는 중이면 같은 높이의 빈 자리, 다 받았는데 없으면 그렇다고 */
  const 비었을때 = (높이: number, 글: string) =>
    받는중 ? <차트자리 높이={높이} /> : <차트빈자리 높이={높이} 글={글} />;

  return {
    finPeriod, setFinPeriod, 기간이름, loadingFin, 받는중,
    지금값있음: !!d, dEnhanced, allYears, getVal,
    /** 구획들의 표(TransTable)가 똑같이 받는 것 */
    표: { allYears, getVal, finPeriod, 받는중 },
    원화표시, fmtFin, fmtFinVal, fmtEpsBps, 돈눈금,
    차트줄, chartH, chartHSm, 막대그래프, 비었을때,
  };
}
