/**
 * 재무제표 탭 묶음 — 받기·고른 것(연간/분기·항목·사용자 지표)·서브탭 줄을 여기 둔다. 그리기는 FinancialTab.
 *
 * 예전엔 이 상태와 질의가 모두 StockDetail.tsx(1,800줄) 본체에 있었다. 그러면 재무 탭에서 무엇을 하든(항목을 바꾸든,
 * 연간을 분기로 바꾸든) 종목 상세 전체가 다시 그려졌고, 재무 탭을 안 여는 사람도 그 코드를 같이 받았다. 이 묶음은
 * 필요할 때 받는다(StockDetail 의 lazy).
 */
import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { stocksApi, financialsApi } from "@/api/stocks";
import { use저장된값 } from "@/hooks/useSaved";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { 못불러옴 } from "@/components/ui";
import { FIN_CUSTOM_KEY } from "@/constants/finMetrics";
import { 재무표만들기, 다음해EPS, 해고르기, 전체범위, type 연도범위 } from "@/utils/financialTable";
import { 기본지표채우기 } from "@/utils/basicMetrics";
import { 돈이름 } from "@/utils/stockFormat";
import { 받는중이면재촉, 더올까 } from "@/utils/refetch";
import FinancialTab from "@/components/stock/FinancialTab";
import { 원화단추 } from "@/components/stock/DetailBits";
import type { Market } from "@/types";

export type 재무항목 = "basic" | "income" | "valuation" | "profitability" | "health" | "cashflow" | "custom";

const 재무항목들: readonly { value: 재무항목; label: string }[] = [
  { value: "basic",         label: "기본 지표" },
  { value: "income",        label: "손익계산서" },
  { value: "valuation",     label: "밸류에이션" },
  { value: "profitability", label: "수익성" },
  { value: "health",        label: "재무건전성" },
  { value: "cashflow",      label: "현금흐름" },
  { value: "custom",        label: "사용자설정" },
];

/** 사용자설정 지표 — 이 기기에 남긴 것. JSON.parse 는 무엇이든 돌려준다(숫자·객체·null) — 배열이 아니면 .map 이
 *  그리다 터져 앱 전체가 흰 화면이 된다. 모양을 확인하고 받는다 */
export function 사용자지표읽기(): string[] {
  try {
    const r = localStorage.getItem(FIN_CUSTOM_KEY);
    if (r) {
      const 읽은것 = JSON.parse(r);
      if (Array.isArray(읽은것)) return 읽은것.filter((k): k is string => typeof k === "string");
    }
  } catch { /* 시크릿 창·저장 차단 — 기본값 */ }
  return ["revenue", "op_income", "net_income"];
}

/** 한 줄에 들어가는 고르기 칸 — 보이는 것은 작은 글이고, 그 위에 투명한 진짜 <select> 를 덮는다. 휴대폰의 select 는 글자가
 *  16px 이어야 해서(더 작으면 아이폰이 누를 때 화면을 확대한다 — index.css) 그대로 그리면 '2024-12' 두 칸과 단추가 한 줄에
 *  못 들어갔다. 누르는 자리는 위아래로 넓힌다 */
function 해고르기칸({ 이름, 값, 해들, 글, 고르기 }: {
  이름: string; 값: string; 해들: string[]; 글: (y: string) => string; 고르기: (y: string) => void;
}) {
  return (
    <span className="relative inline-flex items-center gap-1 pl-2 pr-1.5 py-1 rounded-lg border border-border bg-bg-card font-semibold text-text-primary num whitespace-nowrap focus-within:border-accent-blue">
      <span aria-hidden="true">{글(값)}</span>
      <ChevronDown size={13} className="text-text-muted" aria-hidden="true" />
      <select aria-label={이름} value={값} onChange={(e) => 고르기(e.target.value)}
        className="absolute -inset-y-2 inset-x-0 w-full opacity-0">
        {해들.map((y) => <option key={y} value={y}>{글(y)}</option>)}
      </select>
    </span>
  );
}

export default function 재무탭묶음({ market, symbol, isKR, isMobile, d, showKRW, setShowKRW, exchangeRate }: {
  market: Market;
  symbol: string;
  isKR: boolean;
  isMobile: boolean;
  /** 종목 상세(detail) — 현재가·지표의 첫 출처 */
  d: any;
  showKRW: boolean;
  setShowKRW: React.Dispatch<React.SetStateAction<boolean>>;
  exchangeRate: number;
}) {
  /* 연간/분기·항목은 기억한다 — 분기로 보는 사람은 종목을 옮길 때마다 다시 눌렀다 */
  const [finPeriod, setFinPeriod] = use저장된값<"annual" | "quarterly">("재무기간", "annual",
    (v) => v === "annual" || v === "quarterly" ? v : undefined);
  const [finSubTab, setFinSubTab] = use저장된값<재무항목>("재무항목", "basic",
    (v) => 재무항목들.some((t) => t.value === v) ? (v as 재무항목) : undefined);
  const [showCustomSelector, setShowCustomSelector] = useState(false);
  const [customMetricKeys, setCustomMetricKeys] = useState<string[]>(사용자지표읽기);
  const updateCustomMetricKeys = (keys: string[]) => {
    setCustomMetricKeys(keys);
    try { localStorage.setItem(FIN_CUSTOM_KEY, JSON.stringify(keys)); } catch { /* 저장 차단 */ }
  };
  const [selectedMetric, setSelectedMetric] = useState("revenue");
  const [재무탭줄, 재무탭줄흐림] = use끝흐림<HTMLDivElement>();

  const qc = useQueryClient();
  const 재무질의 = useQuery({
    queryKey: ["stock-financials", market, symbol],
    queryFn: () => financialsApi.get(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000, refetchInterval: 받는중이면재촉,
  });
  /* 처음 여는 종목이라 서버가 빈 표를 먼저 줬다 — 곧 다시 묻는다. 그동안은 '자료 없음' 이 아니라 받는 중이다 */
  const 재무오는중 = 재무질의.dataUpdatedAt > 0 && !재무질의.data?.annual?.length && !재무질의.data?.quarterly?.length
    && 더올까(qc.getQueryState(["stock-financials", market, symbol]));
  const 지표질의 = useQuery({
    queryKey: ["stock-fundamentals", market, symbol],
    queryFn: () => stocksApi.getFundamentals(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000, refetchInterval: 받는중이면재촉,
  });
  const 이력질의 = useQuery({
    queryKey: ["metrics-history", market, symbol],
    queryFn: () => stocksApi.getMetricsHistory(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000,
  });
  /* 컨센서스 — 표의 예상(…E) 열을 채운다. 예전엔 밸류에이션에서만 물어, 다른 항목은 거기를 한 번 들러야 예상 열이
     섰다(사용자: "예상 매출액나오는 건 좋은데 다른 지표는 없어서 허전해"). 서버가 하루 담아 두는 값이고, 투자의견
     탭과 같은 열쇠라 받아 둔 것을 같이 쓴다(종목 상세가 재무 탭을 누를 때 미리 받는다) */
  const 전망질의 = useQuery({
    queryKey: ["forecasts", market, symbol],
    queryFn: () => stocksApi.getForecasts(market, symbol),
    enabled: !!symbol,
    retry: 1, staleTime: 900_000,
  });

  /* 표·그래프 값. 기본 지표(dEnhanced)는 통계(차트 아래)와 **같은 함수**로 셈한다 — 한 화면에서 PER 이 두 값이 되지 않게 */
  const forecasts = 전망질의.data;
  const finTabData = useMemo(() => {
    const 표 = 재무표만들기(이력질의.data as any, 재무질의.data as any, forecasts?.annual, finPeriod,
      { 현재가: typeof d?.price === "number" ? d.price : null });
    const dEnhanced = 기본지표채우기(d, 지표질의.data as any, 이력질의.data as any, 다음해EPS(forecasts?.annual));
    return { ...표, dEnhanced };
  }, [이력질의.data, 재무질의.data, forecasts, 지표질의.data, finPeriod, d]);

  /* 연도 고르기 — 표·그래프에 보일 해(분기)의 처음과 끝(사용자: "재무제표 연도설정 가능하도록 만들어줘").
     이 기기에 남겨 종목을 옮겨도 그대로 둔다(연간·분기 따로). 고른 해가 이 종목에 없으면 가장 가까운 해로(해고르기) */
  const 범위살리기 = (v: unknown): 연도범위 | undefined => {
    if (!v || typeof v !== "object") return undefined;
    const { 시작, 끝 } = v as Record<string, unknown>;
    const 글 = (x: unknown) => (typeof x === "string" && x.length <= 12 ? x : null);
    return { 시작: 글(시작), 끝: 글(끝) };
  };
  const [연간범위, set연간범위] = use저장된값<연도범위>("재무연도:annual", 전체범위, 범위살리기);
  const [분기범위, set분기범위] = use저장된값<연도범위>("재무연도:quarterly", 전체범위, 범위살리기);
  const 범위 = finPeriod === "quarterly" ? 분기범위 : 연간범위;
  const set범위 = finPeriod === "quarterly" ? set분기범위 : set연간범위;
  const 모든해 = finTabData.allYears;
  const 보일표 = useMemo(() => {
    const 고른해 = 해고르기(모든해, 범위);
    if (고른해.length === 모든해.length) return finTabData;
    const 남길 = new Set(고른해);
    return { ...finTabData, allYears: 고른해, mhYears: finTabData.mhYears.filter((y) => 남길.has(y)) };
  }, [finTabData, 모든해, 범위]);
  const 범위좁힘 = 보일표.allYears.length !== 모든해.length;
  /* 표 머리·그래프와 같은 글 — 예상 해는 '2027E' */
  const 해이름 = (y: string) => (finPeriod === "quarterly" ? y.replace(/(\d{4})-?Q(\d)/, "$1 Q$2") : y);

  /* 달러로 장부를 쓰지 않는 회사(TSMC·소니) — 서버가 지금 환율로 바꿔 보낸다. 회사가 발표한 숫자와 견줄 사람에게 한 줄.
     금액이 없는 항목(수익성·재무건전성)에는 안 적는다 */
  const 장부돈 = 재무질의.data?.fin_fx || 이력질의.data?.fin_fx;
  const 금액항목 = finSubTab !== "profitability" && finSubTab !== "health";

  /* 실패를 말한다 — 예전엔 isError 를 안 봐서 실패해도 '연결 중…' 이 끝없이 돌거나 빈 표였다(점검).
     재무제표·지표 이력 둘 다 못 받았으면 탭 자리에서, 하나만이면 위에 띠로(나머지로 그릴 수 있는 것은 그린다) */
  const 재무실패 = 재무질의.isError && !재무질의.data;
  const 이력실패 = 이력질의.isError && !이력질의.data;
  const 다시받기 = () => { if (재무실패) 재무질의.refetch(); if (이력실패) 이력질의.refetch(); };

  return (
    <div className="flex flex-col gap-3">
      {/* 알약 모양 그대로 둔다 — 항목이 일곱 개라 가로로 길고, 눌러서 거르는 '필터' 에 가깝다. 공용 Tabs 가 주던 것
          (역할·선택 상태)은 손으로 붙여 둔다. 누르는 자리는 위아래로 넓힌다(tap-y) */}
      <div ref={재무탭줄} role="tablist" aria-label="재무제표 항목"
           className={`tap-y-row flex gap-1 overflow-x-auto scrollbar-hide ${재무탭줄흐림}`}>
        {재무항목들.map(({ value, label }) => (
          <button key={value} role="tab" aria-selected={finSubTab === value}
            onClick={() => setFinSubTab(value)}
            className={`tap-y px-3 py-1.5 text-sm font-semibold rounded-full whitespace-nowrap transition-all flex-shrink-0 ${
              finSubTab === value
                ? "bg-accent-blue text-white"
                : "bg-bg-card border border-border text-text-muted hover:text-text-primary hover:border-accent-blue/40"
            }`}
          >{label}</button>
        ))}
      </div>

      {재무실패 && 이력실패 ? (
        <div className="rounded-xl border border-border bg-bg-card">
          <못불러옴 사유={재무질의.error ?? 이력질의.error} 다시={다시받기} />
        </div>
      ) : (
        <>
          {(재무실패 || 이력실패) && (
            <div role="status" className="flex items-center justify-between gap-3 rounded-xl border border-warn/40 bg-warn/10 px-4 py-2.5">
              <p className="text-xs text-text-primary break-keep">
                {재무실패 ? "재무제표" : "지표 추이"}를 못 받아 일부 칸이 비어 있어요.
              </p>
              <button onClick={다시받기}
                className="tap-y shrink-0 px-2.5 py-1 rounded-lg border border-border text-2xs font-semibold text-text-muted hover:text-accent-blue">
                다시 시도
              </button>
            </div>
          )}
          {/* 연도 고르기와 원화환산 — 한 줄(사용자: "재무제표에서 연도선택과 원화환산 버튼 1줄로 오도록 해줘"). 예전엔
              '연도' 이름표와 '6/6개 보는 중' 까지 있어 휴대폰에서 두 줄이 되고, 원화 단추는 또 그 아래 혼자 한 줄이었다.
              해가 둘 이하면 고를 것이 없다. 글씨를 아주 크게 쓰는 사람만 원화 단추가 아랫줄로 간다 */}
          {(모든해.length > 2 || !isKR) && (
            <div data-testid="연도범위" className="flex flex-wrap items-center gap-1.5 text-xs">
              {모든해.length > 2 && (
                <>
                  <해고르기칸 이름="처음 해" 값={보일표.allYears[0] ?? ""} 해들={모든해} 글={해이름}
                    고르기={(y) => set범위((앞) => ({ ...앞, 시작: y }))} />
                  <span className="text-text-dim" aria-hidden="true">~</span>
                  <해고르기칸 이름="끝 해" 값={보일표.allYears[보일표.allYears.length - 1] ?? ""} 해들={모든해} 글={해이름}
                    고르기={(y) => set범위((앞) => ({ ...앞, 끝: y }))} />
                  {범위좁힘 && (
                    <button type="button" onClick={() => set범위(전체범위)}
                      className="tap-y px-2 py-1 rounded-lg border border-border font-semibold text-text-muted whitespace-nowrap hover:text-accent-blue hover:border-accent-blue/40">
                      전체
                    </button>
                  )}
                </>
              )}
              {!isKR && <원화단추 showKRW={showKRW} setShowKRW={setShowKRW} exchangeRate={exchangeRate} className="ml-auto" />}
            </div>
          )}
          <FinancialTab
            customMetricKeys={customMetricKeys}
            d={d}
            exchangeRate={exchangeRate}
            finPeriod={finPeriod}
            finSubTab={finSubTab}
            finTabData={보일표}
            financials={재무질의.data}
            isKR={isKR}
            isMobile={isMobile}
            loadingFin={재무질의.isLoading || 재무오는중}
            loadingMetrics={이력질의.isFetching && !이력질의.data}
            market={market}
            selectedMetric={selectedMetric}
            setFinPeriod={setFinPeriod}
            setSelectedMetric={setSelectedMetric}
            setShowCustomSelector={setShowCustomSelector}
            showCustomSelector={showCustomSelector}
            showKRW={showKRW}
            symbol={symbol}
            updateCustomMetricKeys={updateCustomMetricKeys}
          />
          {장부돈 && 금액항목 && (
            <p data-testid="장부돈" className="text-2xs text-text-dim">{돈이름(장부돈)} 장부를 지금 환율로 바꾼 값이에요</p>
          )}
        </>
      )}
    </div>
  );
}
