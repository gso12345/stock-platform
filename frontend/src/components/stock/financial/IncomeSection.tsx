/** 재무제표 탭 — 손익계산서. */
import { 차트자리 } from "@/components/chart/ChartState";
import { TransTable } from "@/components/stock/DetailBits";
import { 계열표 } from "@/utils/chartTheme";
import { 재무구획 } from "./FinancialSection";
import type { 재무보기 } from "./useFinancialView";

export default function 손익계산서({ 보기 }: { 보기: 재무보기 }) {
  const { loadingFin, getVal, finPeriod, 표, fmtFin, fmtEpsBps, 돈눈금, 기간이름, 차트줄, chartH, 막대그래프 } = 보기;
  const 자료 = 차트줄("revenue", "op_income", "net_income");

  // 받는 동안엔 그래프·표와 같은 자리를 옅게 — 예전엔 가운데 도는 원 하나라, 다 오면 아래가 한꺼번에 밀렸다
  if (loadingFin) {
    return (
      <재무구획 제목="손익계산서" 보기={보기}>
        <차트자리 높이={chartH} />
        <TransTable rows={[]} allYears={[]} getVal={getVal} finPeriod={finPeriod} 받는중 />
      </재무구획>
    );
  }
  return (
    <재무구획 제목="손익계산서" 보기={보기}>
      {/* 표와 같은 값으로(차트줄) — 예전엔 재무제표 응답만 봐서, 거기 매출이 빠지면(야후 줄 이름이 바뀌었을 때)
          아래 표에는 있는 매출이 그래프에서만 사라졌다 */}
      {자료.length > 0 && 막대그래프({
        열쇠: "손익",
        자료, 높이: chartH, 눈금: 돈눈금, 값글: (v) => fmtFin(v),
        계열들: [
          { 칸: "revenue",    이름: "매출",       색: 계열표.손익.revenue },
          { 칸: "op_income",  이름: "영업이익",   색: 계열표.손익.op_income },
          { 칸: "net_income", 이름: "당기순이익", 색: 계열표.손익.net_income },
        ],
        설명: `매출·영업이익·당기순이익 막대 그래프, ${자료.length}개 ${기간이름}`,
      })}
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
      ]} {...표} />
    </재무구획>
  );
}
