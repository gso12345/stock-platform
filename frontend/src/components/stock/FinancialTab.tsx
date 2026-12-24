import React from "react";

/**
 * 종목 상세의 재무제표 탭 — 가장 큰 덩어리였다(617줄).
 *
 * 한 파일이 3,173줄이라, 이 표의 칸 하나를 고치려 해도 여덟 탭이 든
 * 파일 전체를 건드려야 했다. 차트만 보고 나가는 사람도 이 코드를 다
 * 받았다.
 *
 * 필요한 값은 전부 인자로 받는다 — 하나라도 빠지면 빌드가 짚어 준다.
 *
 * 그래프는 한 모양(재무막대)으로 그린다 — 색은 계열표(매출은 어느 칸에서나 1번 색), 막대는 40px 이하(chartTheme 막대 — 추정·수급과 같다)·끝만
 * 둥글게·움직임 없이, 음수가 있으면 0 선. 계열이 여럿이면 아래 이름표(계열토글)를 눌러 그 계열을 빼고 넣는다 —
 * PER·PBR·PSR 을 한꺼번에 보다가 PER 을 빼면 PBR·PSR 이 제 눈금으로 커진다(사용자: "PER PBR PSR을 한꺼번에 보되
 * PER을 누르면 PER이 삭제되고 또 한번 누르면 다시 생기도록 … 다른 곳도 통일해줘"). 막대 밑의 연도도 같다 — 누르면 그
 * 해가 빠지고, 아랫줄에 남은 것을 누르면 다시 들어온다(해토글).
 *
 * 값을 적는 규칙은 종목 상세 한 자리(utils/stockFormat)를 따른다 — PER·PBR·PSR·EV/EBITDA 는 어디서나 '12.34배'
 * (예전엔 통계 '12.34배' · 여기 '12.3배' · 사용자설정 '12.30x' 가 같은 값이었다).
 *
 * 좋다·나쁘다(ROE·영업이익률·부채비율·유동비율)는 good·warn 색이다. 초록·빨강을 쓰면 빨강=오름으로 보는 사람에게
 * 높은 부채비율이 '올랐다(좋다)' 로 읽혔다. 베타·배당수익률은 좋고 나쁨이 사람마다 달라 칠하지 않는다.
 */
import { fmtKRW, fmtUSD, fmtNum } from "@/utils/formatters";
import { 격자, 축, 툴팁, 계열, 계열표, 계열색찾기, 막대, 막대묶음, 막대커서, 돈눈금 as 돈눈금글 } from "@/utils/chartTheme";
import { 배수글 } from "@/utils/stockFormat";
import { 칩바탕 } from "@/utils/chipBackground";
import { Settings2, X } from "lucide-react";
import 차트틀 from "@/components/chart/ChartFrame";
import 계열토글, { use숨긴계열, 보이는계열 } from "@/components/chart/SeriesToggle";
import 해토글, { use뺀해, 보이는해 } from "@/components/chart/YearToggle";
import { 차트자리, 차트빈자리 } from "@/components/chart/ChartState";
import { FIN_CUSTOM_OPTS } from "@/constants/finMetrics";
import { StatCell, PeriodToggle, TransTable } from "@/components/stock/DetailBits";
import MetricManagerModal from "@/components/stock/MetricManagerModal";
import 가치위치 from "@/components/stock/ValuationPosition";
import type { Market } from "@/types";

/** 컨센서스 추정 해('2026E')인가 — 표 머리·눈금이 이미 'E' 를 붙여 쓴다 */
const 추정해인가 = (v: unknown): boolean => String(v ?? "").endsWith("E");

/** 추정 해의 막대 투명도 — 실적보다 옅게. 같은 색이라 어느 계열인지는 그대로 읽힌다 */
const 추정막대투명도 = 0.4;

/** 좋다·나쁘다 색 — 높을수록 좋은 것(ROE·영업이익률·유동비율). 좋음 이상이면 good, 나쁨 아래면 warn, 사이는 글자색 */
/** 선행PER 이 어떤 셈인지 — 표 바로 밑 한 줄. 그때의 컨센서스는 무료 자료에 남아 있지 않아, 지난 해는 다음 해에
 *  실제로 나온 EPS 로 셈한다(utils/financialTable 지난선행PER). 위 칸과 gap-4 로 떨어지지 않게 -mt-2 */
function 선행PER설명({ 붙임 = true }: { 붙임?: boolean } = {}) {
  return (
    <p data-testid="선행PER설명" className={`${붙임 ? "-mt-2" : "mt-2"} text-2xs leading-relaxed text-text-dim`}>
      선행PER — 지난 해: 그해 말 주가 ÷ 다음 해 EPS · 예상 열: 지금 주가 ÷ 그해 예상 EPS
    </p>
  );
}

function 높을수록(v: number | null | undefined, 좋음: number, 나쁨: number): string | undefined {
  if (v == null || !Number.isFinite(v)) return undefined;
  return v >= 좋음 ? "text-good" : v < 나쁨 ? "text-warn" : "text-text-primary";
}

/** 그래프 한 계열 — 칸(자료의 열쇠)·이름(이름표·툴팁)·색 */
interface 계열줄 { 칸: string; 이름: string; 색: string }

interface 재무막대속성 {
  자료: any[];
  계열들: 계열줄[];
  높이: number;
  눈금?: (v: number) => string;
  값글: (v: number, 칸: string) => string;
  설명: string;
  x?: string;
  /** 뺀 계열을 기억할 그래프 이름(손익·배수…) */
  열쇠: string;
  /** 탭의 축·격자·툴팁·여백(chartProps) */
  틀: { margin: { left: number; right: number; top: number; bottom: number }; cartesianGridProps: object; xAxisProps: object; yAxisProps: object; tooltipProps: object };
  /** 연도 단추 — 뺀 해와 바꾸는 법(탭의 그래프들이 함께 쓴다) */
  해: { 뺀: readonly string[]; 바꾸기: (해: string) => void; 모두넣기: () => void; 글: (해: string) => string; 좁음: boolean; 이름: string };
}

/** 막대 밑 연도 줄의 높이 — 그래프에서 이만큼 덜어, 연도까지 합친 키가 빈 자리(차트자리)와 같게 */
const 해줄높이 = 28;

/** 막대 그래프 한 벌 — 축·격자·툴팁·0 선을 한 모양으로. 막대 밑 연도(해토글)와, 계열이 둘 이상이면 아래 이름표(계열토글)를
 *  눌러 빼고 넣는다. 부품으로 둔다 — 뺀 계열을 기억하는 훅을 그래프마다 부른다 */
function 재무막대({ 자료, 계열들, 높이, 눈금, 값글, 설명, x = "period", 열쇠, 틀, 해 }: 재무막대속성) {
  const [숨긴, 바꾸기] = use숨긴계열(`재무:${열쇠}`);
  const { 보이는, 숨김 } = 보이는계열(계열들, 숨긴);
  const { 남은, 뺀해 } = 보이는해(자료, x, 해.뺀);
  const 이름표: Record<string, string> = Object.fromEntries(계열들.map((g) => [g.칸, g.이름]));
  /* 음수(적자·투자 현금 유출·마이너스 PER)가 있으면 0 에 선 — 아래로 뻗은 막대가 어디서 시작하는지 */
  const 음수 = 남은.some((r) => 보이는.some((g) => typeof r[g.칸] === "number" && r[g.칸] < 0));
  const 뺀것 = [...뺀해.map(해.글), ...계열들.filter((g) => 숨김.has(g.칸)).map((g) => g.이름)];
  /* 그릴 값이 하나도 없으면(고른 지표가 이 종목엔 없거나, 남긴 계열이 다 비었을 때) 축만 선 빈 틀 대신 다른 그래프와
     같은 빈 자리 — 무엇이 없는지 한 문장. 예전엔 눈금 '0' 하나만 있는 틀이라 그래프가 고장 난 줄 알았다 */
  const 값있음 = 남은.some((r) => 보이는.some((g) => typeof r[g.칸] === "number" && Number.isFinite(r[g.칸])));
  /* 컨센서스 추정 해(2026E)는 실적과 같은 색으로 옅게 — 예전엔 실적과 똑같이 그려 추정이 실적처럼 읽혔다 */
  const 추정있음 = 남은.some((r) => 추정해인가(r[x]));
  const R틀 = 틀 as any;
  return (
    <div className="flex flex-col gap-1.5">
      <div>
        {값있음 ? (
          <차트틀 height={높이 - 해줄높이} 설명={뺀것.length ? `${설명} — ${뺀것.join("·")} 뺌` : 설명}>
            {(R) => (
              <R.BarChart data={남은} margin={R틀.margin} {...막대묶음}>
                <R.CartesianGrid {...R틀.cartesianGridProps}/>
                {/* 연도 글자는 아래 단추(해토글)가 적는다 — 그림 안의 글자는 화면 읽기·키보드로 누를 수 없다 */}
                <R.XAxis dataKey={x} {...R틀.xAxisProps} tick={false} height={1}/>
                <R.YAxis {...R틀.yAxisProps} tickFormatter={눈금}/>
                <R.Tooltip {...R틀.tooltipProps}
                  formatter={((v: unknown, n: string) => [v == null ? "—" : 값글(Number(v), n), 이름표[n] ?? n]) as any}/>
                {음수 && <R.ReferenceLine y={0} stroke="var(--text-dim)" strokeWidth={1}/>}
                {보이는.map((g) => (
                  <R.Bar key={g.칸} dataKey={g.칸} fill={g.색} {...막대}>
                    {추정있음 && 남은.map((r, i) => (
                      <R.Cell key={i} fillOpacity={추정해인가(r[x]) ? 추정막대투명도 : 1}/>
                    ))}
                  </R.Bar>
                ))}
              </R.BarChart>
            )}
          </차트틀>
        ) : (
          <차트빈자리 높이={높이 - 해줄높이} 글={`${보이는.map((g) => g.이름).join("·")} 자료가 아직 없어요`} />
        )}
        <해토글 해들={값있음 ? 남은.map((r) => String(r[x])) : []} 뺀해={뺀해} 바꾸기={해.바꾸기} 모두넣기={해.모두넣기}
          글={해.글} 좁음={해.좁음} 이름={해.이름}
          안쪽={{ 왼쪽: 틀.margin.left + R틀.yAxisProps.width, 오른쪽: 틀.margin.right }} />
      </div>
      {값있음 && 추정있음 && (
        <p className="text-2xs text-text-muted text-center">옅은 막대(E)는 애널리스트 컨센서스 추정치예요</p>
      )}
      {계열들.length > 1 && <계열토글 계열들={계열들} 숨김={숨김} 바꾸기={바꾸기} />}
    </div>
  );
}

export default function 재무제표탭({
  customMetricKeys, d, exchangeRate, finPeriod, finSubTab, finTabData, financials, isKR, isMobile, loadingFin, loadingMetrics = false, market, selectedMetric, setFinPeriod, setSelectedMetric, setShowCustomSelector, showCustomSelector, showKRW, symbol, updateCustomMetricKeys,
}: {
  customMetricKeys: string[];
  /* detail 을 any 로 본 것. 본문이 이미 만들어 둔 것을 그대로 받는다 */
  d: any;
  exchangeRate: number;
  finPeriod: "annual" | "quarterly";
  finSubTab: string;
  finTabData: any;
  financials: any;
  isKR: boolean;
  isMobile: boolean;
  loadingFin: boolean;
  /** 지표 이력(야후)을 처음 받는 중 — 표가 '아직 없다' 와 '받는 중' 을 가른다 */
  loadingMetrics?: boolean;
  /** 밸류에이션의 가치 위치가 묻는 종목 */
  market: Market;
  selectedMetric: string;
  setFinPeriod: React.Dispatch<React.SetStateAction<"annual" | "quarterly">>;
  setSelectedMetric: React.Dispatch<React.SetStateAction<string>>;
  setShowCustomSelector: React.Dispatch<React.SetStateAction<boolean>>;
  showCustomSelector: boolean;
  showKRW: boolean;
  symbol: string;
  updateCustomMetricKeys: (keys: string[]) => void;
}) {
    const { dEnhanced, mhYears, allYears, getVal } = finTabData;
    /* 그래프에서 뺀 해 — 이 탭의 그래프들이 함께 쓴다(표는 그대로) */
    const [뺀, 해바꾸기, 모두넣기] = use뺀해(`${market}:${symbol}:${finPeriod}`);
    /* 표·그래프가 기다리는 자료(재무제표·지표 이력)를 아직 받는 중인가 */
    const 받는중 = loadingFin || loadingMetrics;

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
      돈눈금글(!isKR && showKRW ? v * exchangeRate : v, isKR || showKRW);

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

    return (
      <div className="flex flex-col gap-4">

      {/* 종목별 원천(야후·FMP)이 비어 서버가 스크리닝과 같은 공시 일괄 자료로 채운 표 — 어디 것인지 밝힌다 */}
      {financials?.source && (
        <p className="text-2xs text-text-muted">
          {financials.source === "네이버"
            ? "스크리닝과 같은 네이버 증권 연간 실적 · 연간만"
            : `스크리닝과 같은 ${financials.source === "SEC" ? "미국 SEC" : "DART"} 공시 일괄 자료 · 연간만`}
        </p>
      )}

      {/* ── 손익계산서 ──
          묶음 이름은 제목(h2) — 화면 읽기가 제목으로 건너뛸 수 있게. 예전엔 그냥 글자(span)라 탭 안에 제목이 없었다 */}
      {finSubTab==="income" && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="flex items-center justify-between px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">손익계산서</h2>
            <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod} />
          </div>
          {/* 받는 동안엔 그래프·표와 같은 자리를 옅게 — 예전엔 가운데 도는 원 하나라, 다 오면 아래가 한꺼번에 밀렸다 */}
          {loadingFin ? (
            <div className="p-4 flex flex-col gap-4">
              <차트자리 높이={chartH} />
              <TransTable rows={[]} allYears={[]} getVal={getVal} finPeriod={finPeriod} 받는중 />
            </div>
          ) : (
            <div className="p-4 flex flex-col gap-4">
              {/* 차트 */}
              {/* 표와 같은 값으로(차트줄) — 예전엔 재무제표 응답만 봐서, 거기 매출이 빠지면(야후 줄 이름이 바뀌었을 때)
                  아래 표에는 있는 매출이 그래프에서만 사라졌다 */}
              {(() => {
                const finData = 차트줄("revenue", "op_income", "net_income");
                if (!finData.length) return null;
                return 막대그래프({
                  열쇠: "손익",
                  자료: finData, 높이: chartH, 눈금: 돈눈금, 값글: (v) => fmtFin(v),
                  계열들: [
                    { 칸: "revenue",    이름: "매출",       색: 계열표.손익.revenue },
                    { 칸: "op_income",  이름: "영업이익",   색: 계열표.손익.op_income },
                    { 칸: "net_income", 이름: "당기순이익", 색: 계열표.손익.net_income },
                  ],
                  설명: `매출·영업이익·당기순이익 막대 그래프, ${finData.length}개 ${기간이름}`,
                });
              })()}
              {/* 전치 테이블 */}
              <TransTable rows={[
                { key:"revenue",          label:"매출",         fmt:(v)=>fmtFin(v), 색: 계열표.손익.revenue },
                { key:"revenue_growth",   label:"매출성장률",   fmt:(v)=>`${v.toFixed(1)}%` },
                { key:"op_income",        label:"영업이익",     fmt:(v)=>fmtFin(v), 색: 계열표.손익.op_income },
                { key:"op_income_growth", label:"영업이익성장률",fmt:(v)=>`${v.toFixed(1)}%` },
                { key:"net_income",       label:"당기순이익",   fmt:(v)=>fmtFin(v), 색: 계열표.손익.net_income },
                { key:"net_income_growth",label:"순이익성장률", fmt:(v)=>`${v.toFixed(1)}%` },
                { key:"op_margin",        label:"영업이익률",   fmt:(v)=>`${v.toFixed(1)}%` },
                { key:"net_margin",       label:"순이익률",     fmt:(v)=>`${v.toFixed(1)}%` },
                { key:"eps",              label:"EPS",          fmt:(v)=>fmtEpsBps(v)! },
                /* 백엔드가 매출·영업이익·순이익과 함께 eps_growth 도
                   만들어 보내는데(_add_growth) 표에는 없었다. 주당 이익이
                   얼마나 늘었는지가 정작 주주에게 가장 가까운 숫자다 */
                { key:"eps_growth",       label:"EPS성장률",    fmt:(v)=>`${v.toFixed(1)}%` },
              ]} allYears={allYears} getVal={getVal} finPeriod={finPeriod} 받는중={받는중} />
            </div>
          )}
        </div>
      )}

      {/* ── 밸류에이션 ── */}
      {finSubTab==="valuation" && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="flex items-center justify-between px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">밸류에이션</h2>
            <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod} />
          </div>
          <div className="p-4 flex flex-col gap-4">
            {/* 현재 지표 — detail 없으면 metricsHistory 최신값 사용 */}
            {d && (
              <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                <StatCell label="PER(현재)"    value={배수글(dEnhanced.per)} />
                <StatCell label="PER(선행)"    value={배수글(dEnhanced.forward_per)} />
                <StatCell label="EPS(선행)"    value={fmtEpsBps(dEnhanced.forward_eps)} />
                <StatCell label="PEG"          value={dEnhanced.peg          != null ? fmtNum(dEnhanced.peg, 2) : null} />
                <StatCell label="PBR"          value={배수글(dEnhanced.pbr)} />
                <StatCell label="PSR"          value={배수글(dEnhanced.psr)} />
                <StatCell label="EV/EBITDA"    value={배수글(dEnhanced.ev_ebitda)} />
                <StatCell label="시가총액"     value={fmtFinVal(dEnhanced.market_cap)} />
                <StatCell label="기업가치(EV)" value={fmtFinVal(dEnhanced.enterprise_value)} />
              </div>
            )}
            {/* PER·PBR·PSR 을 한꺼번에 — 아래 이름표를 누르면 그 지표가 빠지고 다시 누르면 생긴다. PER(15배) 를 빼면
                PBR·PSR(1~2배) 이 제 눈금으로 커진다. 지난 배수가 없으면 EPS, 그것도 없으면 지금 값 하나라도 */}
            {(() => {
              const 배수계열: 계열줄[] = [
                { 칸: "per", 이름: "PER", 색: 계열표.배수.per },
                { 칸: "pbr", 이름: "PBR", 색: 계열표.배수.pbr },
                { 칸: "psr", 이름: "PSR", 색: 계열표.배수.psr },
              ];
              const 배수눈금 = (v: number) => `${Number(v.toFixed(2))}배`;
              /* 툴팁도 위 칸·아래 표와 같은 '12.34배'(예전엔 PER 만 '12.3배') */
              const 배수값 = (v: number) => 배수글(v) ?? "—";
              const eps계열: 계열줄[] = [{ 칸: "eps", 이름: "EPS", 색: 계열표.주당.eps }];
              const 배수자료 = 차트줄("per", "pbr", "psr");
              if (배수자료.length) {
                const 있는 = 배수계열.filter((g) => 배수자료.some((r: any) => r[g.칸] != null));
                return 막대그래프({
                  열쇠: "배수", 자료: 배수자료, 높이: chartHSm, 눈금: 배수눈금, 값글: 배수값, 계열들: 있는,
                  설명: `${있는.map((g) => g.이름).join("·")} 막대 그래프, ${배수자료.length}개 ${기간이름}`,
                });
              }
              const eps자료 = 차트줄("eps");
              if (eps자료.length) {
                return 막대그래프({
                  열쇠: "EPS", 자료: eps자료, 높이: chartHSm, 눈금: (v) => fmtEpsBps(v)!, 값글: (v) => fmtEpsBps(v)!,
                  계열들: eps계열, 설명: `EPS 막대 그래프, ${eps자료.length}개 ${기간이름}`,
                });
              }
              // 지난 자료가 없으면 지금 값 하나라도(위 칸과 같은 값)
              const 지금: Record<string, any> = { period: "현재", per: dEnhanced.per, pbr: dEnhanced.pbr, psr: dEnhanced.psr, eps: dEnhanced.eps };
              const 지금배수 = 배수계열.filter((g) => 지금[g.칸] != null);
              if (지금배수.length) {
                return 막대그래프({
                  열쇠: "배수", 자료: [지금], 높이: chartHSm, 눈금: 배수눈금, 값글: 배수값, 계열들: 지금배수,
                  설명: `지금 ${지금배수.map((g) => g.이름).join("·")} 막대 그래프`,
                });
              }
              if (지금.eps != null) {
                return 막대그래프({
                  열쇠: "EPS", 자료: [지금], 높이: chartHSm, 눈금: (v) => fmtEpsBps(v)!, 값글: (v) => fmtEpsBps(v)!,
                  계열들: eps계열, 설명: "지금 EPS 막대 그래프",
                });
              }
              return null;
            })()}
            {/* 전치 테이블 */}
            <TransTable rows={[
              { key:"per",  label:"PER",  fmt:(v)=>배수글(v) ?? "—", 색: 계열표.배수.per },
              /* 선행PER — 사용자: "선행 PER은 과거 자료가 없는 거야?" 그때의 예상치는 남아 있지 않아 다음 해 EPS 로 셈한다(재무표) */
              ...(finPeriod === "annual" ? [{ key:"forward_per", label:"선행PER", fmt:(v: number)=>배수글(v) ?? "—" }] : []),
              { key:"pbr",  label:"PBR",  fmt:(v)=>배수글(v) ?? "—", 색: 계열표.배수.pbr },
              { key:"psr",  label:"PSR",  fmt:(v)=>배수글(v) ?? "—", 색: 계열표.배수.psr },
              { key:"eps",  label:"EPS",  fmt:(v)=>fmtEpsBps(v)! },
              { key:"bps",  label:"BPS",  fmt:(v)=>fmtEpsBps(v)! },
            ]} allYears={allYears} getVal={getVal} finPeriod={finPeriod} 받는중={받는중} />
            {finPeriod === "annual" && <선행PER설명 />}
            {/* 가치 위치 — 위 PER·PBR 이 이 종목의 지난날(최대 5년) 가운데 어디쯤인지. 연도별 표 밑에 둔다(사용자: "가치위치를
                표 밑에 해줘"). 주가예측 메뉴를 지우며 이것만 옮겼다. 이 칸을 열 때만 묻는다 */}
            <가치위치 market={market} symbol={symbol} />
          </div>
        </div>
      )}

      {/* ── 기본 (수익성 + 종합 지표) ── */}
      {finSubTab==="basic" && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="flex items-center justify-between px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">기본 지표</h2>
            <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod} />
          </div>
          <div className="p-4 flex flex-col gap-4">{(() => {
            /* 종류 — fin(돈) · pct(이미 %) · ratio_pct(1.5 → 150%). 예전엔 유동비율이 그래프에서만 돈 눈금(1.5)으로,
               표에서는 150% 로 나와 같은 값이 둘로 읽혔다 */
            const BASIC_METRICS = [
              { key:"revenue",       label:"매출",         종류:"fin" },
              { key:"op_income",     label:"영업이익",     종류:"fin" },
              { key:"net_income",    label:"당기순이익",   종류:"fin" },
              { key:"gross_margin",  label:"매출총이익률", 종류:"pct" },
              { key:"op_margin",     label:"영업이익률",   종류:"pct" },
              { key:"net_margin",    label:"순이익률",     종류:"pct" },
              { key:"roe",           label:"ROE",          종류:"pct" },
              { key:"debt_ratio",    label:"부채비율",     종류:"pct" },
              { key:"current_ratio", label:"유동비율",     종류:"ratio_pct" },
            ] as const;
            const curr = BASIC_METRICS.find(m => m.key === selectedMetric) ?? BASIC_METRICS[0];
            const 배 = curr.종류 === "ratio_pct" ? 100 : 1;
            const chartData = 차트줄(curr.key).map((r: any) => ({ ...r, [curr.key]: r[curr.key] != null ? r[curr.key] * 배 : null }));
            const 표글 = (종류: string, v: number) =>
              종류 === "fin" ? fmtFin(v) : 종류 === "ratio_pct" ? `${(v * 100).toFixed(0)}%` : `${v.toFixed(1)}%`;
            return (<>
              {/* 지표 선택 버튼 — 고른 것은 그래프 막대와 같은 색을 어둡게 섞은 바탕(칩바탕)에 흰 글자. 색을 80% 로
                  옅게 깔던 때는 밝은 계열 색(노랑·하늘) 위 흰 글자가 2:1 남짓이라 안 읽혔다 */}
              <div className="flex flex-wrap gap-1">
                {BASIC_METRICS.map(m=>{
                  const 색 = 계열색찾기(m.key);
                  const 고름 = curr.key === m.key;
                  return (
                    <button key={m.key} onClick={()=>setSelectedMetric(m.key)} aria-pressed={고름}
                      className={`px-2.5 py-1 text-sm rounded-lg font-semibold border transition-all ${고름?"text-white border-transparent":"border-border text-text-muted hover:text-text-primary"}`}
                      style={고름?{background:칩바탕(색),borderColor:색}:{}}
                    >{m.label}</button>
                  );
                })}
              </div>
              {/* 선택 지표 차트 */}
              {chartData.length > 0
                ? 막대그래프({
                    열쇠: "기본", 자료: chartData, 높이: chartH,
                    눈금: curr.종류 === "fin" ? 돈눈금 : (v) => `${Number(v.toFixed(1))}%`,
                    값글: (v) => curr.종류 === "fin" ? fmtFin(v) : `${v.toFixed(curr.종류 === "ratio_pct" ? 0 : 1)}%`,
                    계열들: [{ 칸: curr.key, 이름: curr.label, 색: 계열색찾기(curr.key) }],
                    설명: `${curr.label} 막대 그래프, ${chartData.length}개 ${기간이름}`,
                  })
                : 비었을때(chartH, `${curr.label} 자료가 아직 없어요`)}
              {/* 전치 테이블 — 그래프에 그린 줄에만 색 네모 */}
              <TransTable rows={BASIC_METRICS.map(m=>({
                key: m.key,
                label: m.label,
                fmt: (v:number) => 표글(m.종류, v),
                색: m.key === curr.key ? 계열색찾기(m.key) : undefined,
              }))} allYears={allYears} getVal={getVal} finPeriod={finPeriod} 받는중={받는중} />
            </>);
          })()}
          </div>
        </div>
      )}

      {/* ── 수익성 ── */}
      {finSubTab==="profitability" && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="flex items-center justify-between px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">수익성</h2>
            <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod} />
          </div>
          <div className="p-4 flex flex-col gap-4">
            {d && (
              <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
                {/* 15% 이상 good, 적자(0 아래) warn */}
                <StatCell label="ROE" value={dEnhanced.roe!=null?`${dEnhanced.roe.toFixed(1)}%`:null}
                  color={높을수록(dEnhanced.roe, 15, 0)}/>
                <StatCell label="매출총이익률" value={dEnhanced.gross_margin!=null?`${dEnhanced.gross_margin.toFixed(1)}%`:null}/>
                <StatCell label="영업이익률" value={dEnhanced.op_margin!=null?`${dEnhanced.op_margin.toFixed(1)}%`:null}
                  color={높을수록(dEnhanced.op_margin, 15, 0)}/>
                <StatCell label="순이익률" value={dEnhanced.net_margin!=null?`${dEnhanced.net_margin.toFixed(1)}%`:null}/>
                <StatCell label="EPS" value={fmtEpsBps(dEnhanced.eps)}/>
                <StatCell label="선행EPS" value={fmtEpsBps(dEnhanced.forward_eps)}/>
              </div>
            )}
            {(() => {
              const 자료 = 차트줄("gross_margin", "op_margin", "net_margin");
              if (!자료.length) return null;
              return 막대그래프({
                열쇠: "이익률", 자료, 높이: chartHSm, 눈금: (v) => `${Number(v.toFixed(1))}%`, 값글: (v) => `${v.toFixed(1)}%`,
                계열들: [
                  { 칸: "gross_margin", 이름: "매출총이익률", 색: 계열표.이익률.gross_margin },
                  { 칸: "op_margin",    이름: "영업이익률",   색: 계열표.이익률.op_margin },
                  { 칸: "net_margin",   이름: "순이익률",     색: 계열표.이익률.net_margin },
                ],
                설명: `매출총이익률·영업이익률·순이익률 막대 그래프, ${자료.length}개 ${기간이름}`,
              });
            })()}
            <TransTable rows={[
              { key:"gross_margin", label:"매출총이익률", fmt:(v)=>`${v.toFixed(1)}%`, 색: 계열표.이익률.gross_margin },
              { key:"op_margin",    label:"영업이익률",   fmt:(v)=>`${v.toFixed(1)}%`, 색: 계열표.이익률.op_margin },
              { key:"net_margin",   label:"순이익률",     fmt:(v)=>`${v.toFixed(1)}%`, 색: 계열표.이익률.net_margin },
              { key:"roe",          label:"ROE",          fmt:(v)=>`${v.toFixed(1)}%` },
              { key:"roa",          label:"ROA",          fmt:(v)=>`${v.toFixed(1)}%` },
              { key:"eps",          label:"EPS",          fmt:(v)=>fmtEpsBps(v)! },
            ]} allYears={allYears} getVal={getVal} finPeriod={finPeriod} 받는중={받는중} />
          </div>
        </div>
      )}

      {/* ── 재무건전성 ── */}
      {finSubTab==="health" && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="flex items-center justify-between px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">재무건전성</h2>
            <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod} />
          </div>
          <div className="p-4 flex flex-col gap-4">
            {/* 현재 지표 */}
            {d && (
              <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
                {/* 부채비율은 낮을수록 좋다 — 200% 넘으면 warn, 100% 아래면 good. 유동비율은 2배 이상 good, 1배 아래 warn */}
                <StatCell label="부채비율"  value={dEnhanced.debt_ratio!=null?`${dEnhanced.debt_ratio.toFixed(0)}%`:null}
                  color={dEnhanced.debt_ratio!=null?(dEnhanced.debt_ratio>200?"text-warn":dEnhanced.debt_ratio<100?"text-good":"text-text-primary"):undefined}/>
                <StatCell label="유동비율"  value={dEnhanced.current_ratio!=null?`${(dEnhanced.current_ratio*100).toFixed(0)}%`:null}
                  color={높을수록(dEnhanced.current_ratio, 2, 1)}/>
                <StatCell label="당좌비율"  value={dEnhanced.quick_ratio!=null?`${(dEnhanced.quick_ratio*100).toFixed(0)}%`:null}/>
                {/* 배당수익률·베타는 칠하지 않는다 — 배당은 늘 초록이라 '좋다' 로 읽혔고(높은 배당이 늘 좋은 것은 아니다),
                    베타는 높고 낮음이 좋고 나쁨이 아니다(성향의 문제다) */}
                <StatCell label="배당수익률" value={dEnhanced.dividend_yield!=null?`${dEnhanced.dividend_yield.toFixed(2)}%`:null}/>
                <StatCell label="배당성향"  value={dEnhanced.payout_ratio!=null?`${dEnhanced.payout_ratio.toFixed(1)}%`:null}/>
                <StatCell label="베타"      value={dEnhanced.beta!=null?dEnhanced.beta.toFixed(2):null}/>
              </div>
            )}
            {/* 차트 — 셋 다 % 로(유동·당좌비율 1.5 → 150%) 한 눈금에. 예전엔 유동·당좌는 왼쪽 눈금, 부채비율은 오른쪽
                눈금인 두 축 그래프라 막대 높이끼리 견줄 수 없었다(같은 높이가 서로 다른 값) */}
            {(() => {
              const 자료 = 차트줄("current_ratio", "quick_ratio", "debt_ratio").map((r: any) => ({
                ...r,
                current_ratio: r.current_ratio != null ? r.current_ratio * 100 : null,
                quick_ratio: r.quick_ratio != null ? r.quick_ratio * 100 : null,
              }));
              if (!자료.length) return null;
              return 막대그래프({
                열쇠: "건전성",
                자료, 높이: chartHSm, 눈금: (v) => `${Number(v.toFixed(0))}%`, 값글: (v) => `${v.toFixed(0)}%`,
                계열들: [
                  { 칸: "current_ratio", 이름: "유동비율", 색: 계열표.안정성.current_ratio },
                  { 칸: "quick_ratio",   이름: "당좌비율", 색: 계열표.안정성.quick_ratio },
                  { 칸: "debt_ratio",    이름: "부채비율", 색: 계열표.안정성.debt_ratio },
                ],
                설명: `유동비율·당좌비율·부채비율 막대 그래프, ${자료.length}개 ${기간이름}`,
              });
            })()}
            {/* 전치 테이블 */}
            <TransTable rows={[
              { key:"debt_ratio",    label:"부채비율",   fmt:(v)=>`${v.toFixed(0)}%`,        색: 계열표.안정성.debt_ratio },
              { key:"current_ratio", label:"유동비율",   fmt:(v)=>`${(v*100).toFixed(0)}%`,  색: 계열표.안정성.current_ratio },
              { key:"quick_ratio",   label:"당좌비율",   fmt:(v)=>`${(v*100).toFixed(0)}%`,  색: 계열표.안정성.quick_ratio },
            ]} allYears={allYears} getVal={getVal} finPeriod={finPeriod} 받는중={받는중} />
          </div>
        </div>
      )}

      {/* ── 현금흐름 ── */}
      {finSubTab==="cashflow" && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="flex items-center justify-between px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">현금흐름</h2>
            <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod} />
          </div>
          <div className="p-4 flex flex-col gap-4">
            {/* 현금흐름 바 차트 */}
            {(() => {
              const 자료 = 차트줄("operating_cf", "investing_cf", "financing_cf").filter((r: any) => r.operating_cf != null);
              if (!자료.length) return null;
              return (
                <div>
                  <h3 className="text-sm text-text-muted font-semibold mb-2">영업 / 투자 / 재무 현금흐름</h3>
                  {막대그래프({
                    열쇠: "현금흐름",
                    자료, 높이: chartH, 눈금: 돈눈금, 값글: (v) => fmtFin(v),
                    계열들: [
                      { 칸: "operating_cf", 이름: "영업현금흐름", 색: 계열표.현금흐름.operating_cf },
                      { 칸: "investing_cf", 이름: "투자현금흐름", 색: 계열표.현금흐름.investing_cf },
                      { 칸: "financing_cf", 이름: "재무현금흐름", 색: 계열표.현금흐름.financing_cf },
                    ],
                    설명: `영업·투자·재무 현금흐름 막대 그래프, ${자료.length}개 ${기간이름}`,
                  })}
                </div>
              );
            })()}
            {/* FCF 차트 */}
            {(() => {
              const 자료 = 차트줄("free_cf");
              if (!자료.length) return null;
              return (
                <div>
                  <h3 className="text-sm text-text-muted font-semibold mb-2">잉여현금흐름 (FCF)</h3>
                  {막대그래프({
                    열쇠: "FCF",
                    자료, 높이: chartHSm, 눈금: 돈눈금, 값글: (v) => fmtFin(v),
                    계열들: [{ 칸: "free_cf", 이름: "FCF", 색: 계열표.현금흐름.free_cf }],
                    설명: `잉여현금흐름 막대 그래프, ${자료.length}개 ${기간이름}`,
                  })}
                </div>
              );
            })()}
            {/* 전치 테이블 */}
            <TransTable rows={[
              { key:"operating_cf", label:"영업현금흐름", fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.operating_cf },
              { key:"investing_cf", label:"투자현금흐름", fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.investing_cf },
              { key:"financing_cf", label:"재무현금흐름", fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.financing_cf },
              { key:"free_cf",      label:"FCF",         fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.free_cf },
              { key:"capex",        label:"CAPEX",        fmt:(v)=>fmtFin(v) },
              { key:"da",           label:"감가상각비",   fmt:(v)=>fmtFin(v) },
            ]} allYears={allYears} getVal={getVal} finPeriod={finPeriod} 받는중={받는중} />
          </div>
        </div>
      )}

      {/* ── 사용자설정 ── */}
      {finSubTab==="custom" && (() => {
        const selectedOpts = customMetricKeys.map(k => FIN_CUSTOM_OPTS.find(o => o.key === k)).filter((o): o is typeof FIN_CUSTOM_OPTS[number] => !!o);
        /* 배수(fmt "x")는 밸류에이션 칸과 같은 '12.34배' — 예전엔 여기만 '12.30x' 라 같은 PER 이 둘로 읽혔다 */
        const fmtVal = (opt: typeof FIN_CUSTOM_OPTS[number], v: number) => {
          if (opt.fmt === "fin") return fmtFin(v);
          if (opt.fmt === "pct") return `${v.toFixed(1)}%`;
          if (opt.fmt === "ratio_pct") return `${(v * 100).toFixed(0)}%`;
          if (opt.fmt === "epsbps") return fmtEpsBps(v)!;
          return 배수글(v) ?? "—";
        };
        const UNIT_GROUPS = [
          { fmts: ["fin"], label: isKR || showKRW ? "금액 (조원 / 억원)" : "금액 (B / M)", yFmt: 돈눈금 },
          {
            fmts: ["epsbps"],
            label: isKR || showKRW ? "주당 (원)" : "주당 ($)",
            yFmt: (v: number) => fmtEpsBps(v)!,
          },
          { fmts: ["pct", "ratio_pct"], label: "비율 (%)", yFmt: (v: number) => `${Number(v.toFixed(1))}%` },
          { fmts: ["x"], label: "배수 (배)", yFmt: (v: number) => `${Number(v.toFixed(2))}배` },
        ];
        /* 색 — 같은 그래프(단위 묶음) 안에서 차례대로. 예전엔 고른 차례 전체로 열 가지 색을 돌려 써서, 한 그래프에
           비슷한 색이 둘 서거나 열한째부터 첫 색이 되풀이됐다. 아홉째부터는 회색(기타) */
        const 색표: Record<string, string> = {};
        for (const g of UNIT_GROUPS) {
          selectedOpts.filter((o) => g.fmts.includes(o.fmt)).forEach((o, i) => { 색표[o.key] = 계열(i); });
        }
        return (
          <div className="flex flex-col gap-4">
            {/* 기간 토글 */}
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold text-text-muted">지표 선택 후 차트·표로 확인</span>
              <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod}/>
            </div>

            {/* 지표 관리 —
                관심종목 탭 관리·내 자산 계좌 관리와 같은 모양이다.
                예전에는 "지표 선택"(접이식 칩)과 "순서 조정"(◀▶ 버튼)이
                화면에 늘 펼쳐져 있어, 정작 보려던 차트가 저 아래로
                밀렸다. 순서 바꾸는 방식도 여기만 화살표였다. */}
            <div className="flex items-center gap-2 flex-wrap">
              <button
                onClick={() => setShowCustomSelector(true)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border text-xs font-semibold text-text-muted hover:text-accent-blue hover:border-accent-blue/40 transition-all"
              >
                <Settings2 size={13} />
                지표 관리
                <span className="text-text-dim font-normal">{customMetricKeys.length}/20</span>
              </button>
              {/* 고른 것을 여기서도 보여준다 — 창을 열지 않고도 무엇을
                  보고 있는지 알 수 있게. 누르면 바로 뺀다. 칩 색은 그래프의 그 막대 색을 어둡게 섞은 바탕(칩바탕) —
                  흰 글자가 밝은 계열 색 위에서도 읽힌다 */}
              {selectedOpts.map((opt) => (
                <button
                  key={opt.key}
                  onClick={() => updateCustomMetricKeys(customMetricKeys.filter((k) => k !== opt.key))}
                  aria-label={`${opt.label} 빼기`}
                  title="눌러서 빼기"
                  className="flex items-center gap-1 px-2 py-1 rounded-lg text-xs font-semibold text-white border border-transparent hover:opacity-80 transition-opacity"
                  style={{ background: 칩바탕(색표[opt.key]), borderColor: 색표[opt.key] }}
                >
                  {opt.label}
                  <X size={11} className="opacity-70" />
                </button>
              ))}
            </div>

            {showCustomSelector && (
              <MetricManagerModal
                전체={FIN_CUSTOM_OPTS}
                선택된={customMetricKeys}
                onChange={updateCustomMetricKeys}
                onClose={() => setShowCustomSelector(false)}
                색들={색표}
              />
            )}

            {/* 선택된 지표 없을 때 */}
            {selectedOpts.length === 0 && (
              <div className="rounded-xl border border-border bg-bg-card flex items-center justify-center py-12">
                <p className="text-text-secondary text-sm">위 '지표 관리' 에서 볼 지표를 고르세요</p>
              </div>
            )}

            {/* 차트 — 단위별 분리 */}
            {selectedOpts.length > 0 && allYears.length > 0 && (() => {
              const chartData = allYears.map((year: string) => {
                const row: any = { year };
                selectedOpts.forEach(opt => { row[opt.key] = getVal(opt.key, year); });
                return row;
              });
              return (
                <>
                  {UNIT_GROUPS.map(group => {
                    const groupOpts = selectedOpts.filter(opt => group.fmts.includes(opt.fmt));
                    if (!groupOpts.length) return null;
                    return (
                      <div key={group.label} className="rounded-xl overflow-hidden border border-border bg-bg-card">
                        <div className="px-4 py-3 border-b border-border">
                          <h2 className="text-base font-semibold text-text-primary">추이 차트 — {group.label}</h2>
                        </div>
                        <div className="p-4">
                          {막대그래프({
                            열쇠: `사용자:${group.fmts.join(",")}`,
                            자료: chartData, 높이: chartH, x: "year", 눈금: group.yFmt,
                            값글: (v, 칸) => { const opt = FIN_CUSTOM_OPTS.find((o) => o.key === 칸); return opt ? fmtVal(opt, v) : String(v); },
                            계열들: groupOpts.map((opt) => ({ 칸: opt.key, 이름: opt.label, 색: 색표[opt.key] })),
                            설명: `${groupOpts.map((o) => o.label).join("·")} 막대 그래프`,
                          })}
                        </div>
                      </div>
                    );
                  })}
                </>
              );
            })()}

            {/* 테이블 */}
            {selectedOpts.length > 0 && (
              <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
                <div className="px-4 py-3 border-b border-border">
                  <h2 className="text-base font-semibold text-text-primary">데이터 표</h2>
                </div>
                <div className="p-4">
                  <TransTable
                    rows={selectedOpts.map(opt => ({
                      key: opt.key,
                      label: opt.label,
                      fmt: (v: number) => fmtVal(opt, v),
                      색: 색표[opt.key],
                    }))}
                    allYears={allYears}
                    getVal={getVal}
                    finPeriod={finPeriod}
                    받는중={받는중}
                  />
                  {finPeriod === "annual" && customMetricKeys.includes("forward_per") && <선행PER설명 붙임={false} />}
                </div>
              </div>
            )}
          </div>
        );
      })()}

      </div>
    );
}
