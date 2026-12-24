/**
 * 종목 상세의 재무제표 탭 — 통계·손익·재무상태·현금흐름·투자지표·사용자설정을 그래프와 표로 보여 준다.
 *
 * 필요한 값은 전부 인자로 받는다 — 하나라도 빠지면 빌드가 짚어 준다. 받아 오는 일은 FinancialTabContainer 가 맡는다.
 *
 * 그래프는 한 모양(FinancialBars 의 재무막대)으로 그린다 — 색은 계열표(매출은 어느 칸에서나 1번 색), 막대는 40px
 * 이하(chartTheme 막대 — 추정·수급과 같다)·끝만 둥글게·움직임 없이, 음수가 있으면 0 선. 계열이 여럿이면 아래
 * 이름표(계열토글)를 눌러 그 계열을 빼고 넣는다 — PER·PBR·PSR 을 한꺼번에 보다가 PER 을 빼면 PBR·PSR 이 제 눈금으로
 * 커진다(사용자: "PER PBR PSR을 한꺼번에 보되 PER을 누르면 PER이 삭제되고 또 한번 누르면 다시 생기도록 … 다른 곳도
 * 통일해줘"). 막대 밑의 연도도 같다 — 누르면 그 해가 빠지고, 아랫줄에 남은 것을 누르면 다시 들어온다(해토글).
 *
 * 값을 적는 규칙은 종목 상세 한 자리(utils/stockFormat)를 따른다 — PER·PBR·PSR·EV/EBITDA 는 어디서나 '12.34배'
 * (예전엔 통계 '12.34배' · 여기 '12.3배' · 사용자설정 '12.30x' 가 같은 값이었다).
 *
 * 좋다·나쁘다(ROE·영업이익률·부채비율·유동비율)는 good·warn 색이다. 초록·빨강을 쓰면 빨강=오름으로 보는 사람에게
 * 높은 부채비율이 '올랐다(좋다)' 로 읽혔다. 베타·배당수익률은 좋고 나쁨이 사람마다 달라 칠하지 않는다.
 */
import React from "react";
import type { Market } from "@/types";
import BasicSection from "./financial/BasicSection";
import CashflowSection from "./financial/CashflowSection";
import CustomSection from "./financial/CustomSection";
import HealthSection from "./financial/HealthSection";
import IncomeSection from "./financial/IncomeSection";
import ProfitabilitySection from "./financial/ProfitabilitySection";
import ValuationSection from "./financial/ValuationSection";
import { use재무보기 } from "./financial/useFinancialView";

export default function 재무제표탭({
  customMetricKeys, d, exchangeRate, finPeriod, finSubTab, finTabData, financials, isKR, isMobile, loadingFin, loadingMetrics, market, selectedMetric, setFinPeriod, setSelectedMetric, setShowCustomSelector, showCustomSelector, showKRW, symbol, updateCustomMetricKeys,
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
  const 보기 = use재무보기({
    d, exchangeRate, finPeriod, setFinPeriod, finTabData, isKR, isMobile, loadingFin, loadingMetrics, market, symbol, showKRW,
  });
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

      {finSubTab === "income" && <IncomeSection 보기={보기} />}
      {finSubTab === "valuation" && <ValuationSection 보기={보기} market={market} symbol={symbol} />}
      {finSubTab === "basic" && <BasicSection 보기={보기} selectedMetric={selectedMetric} setSelectedMetric={setSelectedMetric} />}
      {finSubTab === "profitability" && <ProfitabilitySection 보기={보기} />}
      {finSubTab === "health" && <HealthSection 보기={보기} />}
      {finSubTab === "cashflow" && <CashflowSection 보기={보기} />}
      {finSubTab === "custom" && (
        <CustomSection 보기={보기} customMetricKeys={customMetricKeys} updateCustomMetricKeys={updateCustomMetricKeys}
          showCustomSelector={showCustomSelector} setShowCustomSelector={setShowCustomSelector} />
      )}
    </div>
  );
}
