/** 재무제표 탭 — 재무건전성. */
import { StatCell, TransTable } from "@/components/stock/DetailBits";
import { 계열표 } from "@/utils/chartTheme";
import { 높을수록 } from "./goodOrWarn";
import { 재무구획 } from "./FinancialSection";
import type { 재무보기 } from "./useFinancialView";

export default function 재무건전성({ 보기 }: { 보기: 재무보기 }) {
  const { 지금값있음, dEnhanced, 표, 기간이름, 차트줄, chartHSm, 막대그래프 } = 보기;
  const 자료 = 차트줄("current_ratio", "quick_ratio", "debt_ratio").map((r: any) => ({
    ...r,
    current_ratio: r.current_ratio != null ? r.current_ratio * 100 : null,
    quick_ratio: r.quick_ratio != null ? r.quick_ratio * 100 : null,
  }));
  return (
    <재무구획 제목="재무건전성" 보기={보기}>
      {/* 현재 지표 */}
      {지금값있음 && (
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
      {자료.length > 0 && 막대그래프({
        열쇠: "건전성",
        자료, 높이: chartHSm, 눈금: (v) => `${Number(v.toFixed(0))}%`, 값글: (v) => `${v.toFixed(0)}%`,
        계열들: [
          { 칸: "current_ratio", 이름: "유동비율", 색: 계열표.안정성.current_ratio },
          { 칸: "quick_ratio",   이름: "당좌비율", 색: 계열표.안정성.quick_ratio },
          { 칸: "debt_ratio",    이름: "부채비율", 색: 계열표.안정성.debt_ratio },
        ],
        설명: `유동비율·당좌비율·부채비율 막대 그래프, ${자료.length}개 ${기간이름}`,
      })}
      {/* 전치 테이블 */}
      <TransTable rows={[
        { key:"debt_ratio",    label:"부채비율",   fmt:(v)=>`${v.toFixed(0)}%`,        색: 계열표.안정성.debt_ratio },
        { key:"current_ratio", label:"유동비율",   fmt:(v)=>`${(v*100).toFixed(0)}%`,  색: 계열표.안정성.current_ratio },
        { key:"quick_ratio",   label:"당좌비율",   fmt:(v)=>`${(v*100).toFixed(0)}%`,  색: 계열표.안정성.quick_ratio },
      ]} {...표} />
    </재무구획>
  );
}
