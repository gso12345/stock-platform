/** 재무제표 탭 — 현금흐름. */
import { TransTable } from "@/components/stock/DetailBits";
import { 계열표 } from "@/utils/chartTheme";
import { 재무구획 } from "./FinancialSection";
import type { 재무보기 } from "./useFinancialView";

export default function 현금흐름({ 보기 }: { 보기: 재무보기 }) {
  const { 표, fmtFin, 돈눈금, 기간이름, 차트줄, chartH, chartHSm, 막대그래프 } = 보기;
  const 흐름자료 = 차트줄("operating_cf", "investing_cf", "financing_cf").filter((r: any) => r.operating_cf != null);
  const 잉여자료 = 차트줄("free_cf");
  return (
    <재무구획 제목="현금흐름" 보기={보기}>
      {/* 현금흐름 바 차트 */}
      {흐름자료.length > 0 && (
        <div>
          <h3 className="text-sm text-text-muted font-semibold mb-2">영업 / 투자 / 재무 현금흐름</h3>
          {막대그래프({
            열쇠: "현금흐름",
            자료: 흐름자료, 높이: chartH, 눈금: 돈눈금, 값글: (v) => fmtFin(v),
            계열들: [
              { 칸: "operating_cf", 이름: "영업현금흐름", 색: 계열표.현금흐름.operating_cf },
              { 칸: "investing_cf", 이름: "투자현금흐름", 색: 계열표.현금흐름.investing_cf },
              { 칸: "financing_cf", 이름: "재무현금흐름", 색: 계열표.현금흐름.financing_cf },
            ],
            설명: `영업·투자·재무 현금흐름 막대 그래프, ${흐름자료.length}개 ${기간이름}`,
          })}
        </div>
      )}
      {/* FCF 차트 */}
      {잉여자료.length > 0 && (
        <div>
          <h3 className="text-sm text-text-muted font-semibold mb-2">잉여현금흐름 (FCF)</h3>
          {막대그래프({
            열쇠: "FCF",
            자료: 잉여자료, 높이: chartHSm, 눈금: 돈눈금, 값글: (v) => fmtFin(v),
            계열들: [{ 칸: "free_cf", 이름: "FCF", 색: 계열표.현금흐름.free_cf }],
            설명: `잉여현금흐름 막대 그래프, ${잉여자료.length}개 ${기간이름}`,
          })}
        </div>
      )}
      {/* 전치 테이블 */}
      <TransTable rows={[
        { key:"operating_cf", label:"영업현금흐름", fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.operating_cf },
        { key:"investing_cf", label:"투자현금흐름", fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.investing_cf },
        { key:"financing_cf", label:"재무현금흐름", fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.financing_cf },
        { key:"free_cf",      label:"FCF",         fmt:(v)=>fmtFin(v), 색: 계열표.현금흐름.free_cf },
        { key:"capex",        label:"CAPEX",        fmt:(v)=>fmtFin(v) },
        { key:"da",           label:"감가상각비",   fmt:(v)=>fmtFin(v) },
      ]} {...표} />
    </재무구획>
  );
}
