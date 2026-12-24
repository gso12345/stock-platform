/** 재무제표 탭의 구획 하나 — 제목 줄(오른쪽에 연간·분기)과 그 아래 내용. */
import type { ReactNode } from "react";
import { PeriodToggle } from "@/components/stock/DetailBits";
import type { 재무보기 } from "./useFinancialView";

export function 재무구획({ 제목, 보기, children }: { 제목: string; 보기: 재무보기; children: ReactNode }) {
  return (
    <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border">
        {/* 묶음 이름은 제목(h2) — 화면 읽기가 제목으로 건너뛸 수 있게. 예전엔 그냥 글자(span)라 탭 안에 제목이 없었다 */}
        <h2 className="text-base font-semibold text-text-primary">{제목}</h2>
        <PeriodToggle finPeriod={보기.finPeriod} setFinPeriod={보기.setFinPeriod} />
      </div>
      <div className="p-4 flex flex-col gap-4">{children}</div>
    </div>
  );
}
