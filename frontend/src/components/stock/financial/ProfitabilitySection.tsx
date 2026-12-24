/** 재무제표 탭 — 수익성. */
import { StatCell, TransTable } from "@/components/stock/DetailBits";
import { 계열표 } from "@/utils/chartTheme";
import { 높을수록 } from "./goodOrWarn";
import { 재무구획 } from "./FinancialSection";
import type { 재무보기 } from "./useFinancialView";

export default function 수익성({ 보기 }: { 보기: 재무보기 }) {
  const { 지금값있음, dEnhanced, 표, fmtEpsBps, 기간이름, 차트줄, chartHSm, 막대그래프 } = 보기;
  const 자료 = 차트줄("gross_margin", "op_margin", "net_margin");
  return (
    <재무구획 제목="수익성" 보기={보기}>
      {지금값있음 && (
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
      {자료.length > 0 && 막대그래프({
        열쇠: "이익률", 자료, 높이: chartHSm, 눈금: (v) => `${Number(v.toFixed(1))}%`, 값글: (v) => `${v.toFixed(1)}%`,
        계열들: [
          { 칸: "gross_margin", 이름: "매출총이익률", 색: 계열표.이익률.gross_margin },
          { 칸: "op_margin",    이름: "영업이익률",   색: 계열표.이익률.op_margin },
          { 칸: "net_margin",   이름: "순이익률",     색: 계열표.이익률.net_margin },
        ],
        설명: `매출총이익률·영업이익률·순이익률 막대 그래프, ${자료.length}개 ${기간이름}`,
      })}
      <TransTable rows={[
        { key:"gross_margin", label:"매출총이익률", fmt:(v)=>`${v.toFixed(1)}%`, 색: 계열표.이익률.gross_margin },
        { key:"op_margin",    label:"영업이익률",   fmt:(v)=>`${v.toFixed(1)}%`, 색: 계열표.이익률.op_margin },
        { key:"net_margin",   label:"순이익률",     fmt:(v)=>`${v.toFixed(1)}%`, 색: 계열표.이익률.net_margin },
        { key:"roe",          label:"ROE",          fmt:(v)=>`${v.toFixed(1)}%` },
        { key:"roa",          label:"ROA",          fmt:(v)=>`${v.toFixed(1)}%` },
        { key:"eps",          label:"EPS",          fmt:(v)=>fmtEpsBps(v)! },
      ]} {...표} />
    </재무구획>
  );
}
