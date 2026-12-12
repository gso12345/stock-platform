/**
 * 재무제표 탭 묶음 — 받기·고른 것(연간/분기·항목·사용자 지표)·서브탭 줄을 여기 둔다. 그리기는 FinancialTab.
 *
 * 예전엔 이 상태와 질의가 모두 StockDetail.tsx(1,800줄) 본체에 있었다. 그러면 재무 탭에서 무엇을 하든(항목을 바꾸든,
 * 연간을 분기로 바꾸든) 종목 상세 전체가 다시 그려졌고, 재무 탭을 안 여는 사람도 그 코드를 같이 받았다. 이 묶음은
 * 필요할 때 받는다(StockDetail 의 lazy).
 */
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { stocksApi, financialsApi } from "@/api/stocks";
import { use저장된값 } from "@/hooks/useSaved";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { 못불러옴 } from "@/components/ui";
import { FIN_CUSTOM_KEY } from "@/constants/finMetrics";
import { 재무표만들기, 다음해EPS } from "@/utils/재무표";
import { 기본지표채우기 } from "@/utils/기본지표";
import FinancialTab from "@/components/stock/FinancialTab";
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

  const 재무질의 = useQuery({
    queryKey: ["stock-financials", market, symbol],
    queryFn: () => financialsApi.get(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000,
  });
  const 지표질의 = useQuery({
    queryKey: ["stock-fundamentals", market, symbol],
    queryFn: () => stocksApi.getFundamentals(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000,
  });
  const 이력질의 = useQuery({
    queryKey: ["metrics-history", market, symbol],
    queryFn: () => stocksApi.getMetricsHistory(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000,
  });
  /* 컨센서스는 밸류에이션(선행 PER)에서만 묻는다 — 야후를 여러 번 부르는 비싼 요청이다. 투자의견 탭과 같은 열쇠라
     거기서 받아 둔 것이 있으면 표의 '…E' 열에도 그대로 쓴다 */
  const 전망질의 = useQuery({
    queryKey: ["forecasts", market, symbol],
    queryFn: () => stocksApi.getForecasts(market, symbol),
    enabled: !!symbol && finSubTab === "valuation",
    retry: 1, staleTime: 900_000,
  });

  /* 표·그래프 값. 기본 지표(dEnhanced)는 통계(차트 아래)와 **같은 함수**로 셈한다 — 한 화면에서 PER 이 두 값이 되지 않게 */
  const forecasts = 전망질의.data;
  const finTabData = useMemo(() => {
    const 표 = 재무표만들기(이력질의.data as any, 재무질의.data as any, forecasts?.annual, finPeriod);
    const dEnhanced = 기본지표채우기(d, 지표질의.data as any, 이력질의.data as any, 다음해EPS(forecasts?.annual));
    return { ...표, dEnhanced };
  }, [이력질의.data, 재무질의.data, forecasts, 지표질의.data, finPeriod, d]);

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
          <FinancialTab
            customMetricKeys={customMetricKeys}
            d={d}
            exchangeRate={exchangeRate}
            finPeriod={finPeriod}
            finSubTab={finSubTab}
            finTabData={finTabData}
            financials={재무질의.data}
            isKR={isKR}
            isMobile={isMobile}
            loadingFin={재무질의.isLoading}
            loadingMetrics={이력질의.isFetching && !이력질의.data}
            market={market}
            selectedMetric={selectedMetric}
            setFinPeriod={setFinPeriod}
            setSelectedMetric={setSelectedMetric}
            setShowCustomSelector={setShowCustomSelector}
            setShowKRW={setShowKRW}
            showCustomSelector={showCustomSelector}
            showKRW={showKRW}
            symbol={symbol}
            updateCustomMetricKeys={updateCustomMetricKeys}
          />
        </>
      )}
    </div>
  );
}
