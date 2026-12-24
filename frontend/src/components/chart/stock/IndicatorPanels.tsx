/** 본 차트 아래 지표 칸들의 자리와 이름표 — 그 안의 그림은 indicatorCharts 가 그린다. */
import type { ReactNode, RefObject } from "react";
import type { 아래칸들 } from "./indicatorCharts";
import type { ChartSettings } from "./settings";

/** 칸 하나 — 왼쪽 위에 이름, 그 아래 차트 자리 */
function 지표칸({ 자리, children }: { 자리: RefObject<HTMLDivElement>; children: ReactNode }) {
  return (
    <div className="relative border-t border-border">
      <span className="absolute top-1 left-2 z-10 text-2xs text-text-muted font-semibold bg-bg-card px-1 rounded">{children}</span>
      <div ref={자리} className="w-full"/>
    </div>
  );
}

export function 지표칸들({ s, 자리, 오름클래스, 내림클래스 }: {
  s: ChartSettings;
  자리: 아래칸들;
  오름클래스: string;
  내림클래스: string;
}) {
  return (
    <>
      {s.rsi && <지표칸 자리={자리.rsi}>RSI({s.rsiPeriod})</지표칸>}
      {s.macd && <지표칸 자리={자리.macd}>MACD({s.macdFast},{s.macdSlow},{s.macdSignal})</지표칸>}
      {s.stoch && <지표칸 자리={자리.stoch}>Stoch(%K{s.stochK},%D{s.stochD})</지표칸>}
      {s.cci && <지표칸 자리={자리.cci}>CCI({s.cciPeriod})</지표칸>}
      {s.atr && <지표칸 자리={자리.atr}>ATR({s.atrPeriod})</지표칸>}
      {s.obv && <지표칸 자리={자리.obv}>OBV</지표칸>}
      {s.williams && <지표칸 자리={자리.williams}>Williams%R({s.williamsPeriod})</지표칸>}
      {/* +DI·−DI 이름표도 선과 같은 설정의 오름·내림 색 — 예전엔 초록·빨강으로 박혀 선 색과 어긋났다 */}
      {s.adx && <지표칸 자리={자리.adx}>ADX({s.adxPeriod}) <span className={오름클래스}>+DI</span> <span className={내림클래스}>−DI</span></지표칸>}
      {s.roc && <지표칸 자리={자리.roc}>ROC({s.rocPeriod})</지표칸>}
      {s.mfi && <지표칸 자리={자리.mfi}>MFI({s.mfiPeriod})</지표칸>}
    </>
  );
}
