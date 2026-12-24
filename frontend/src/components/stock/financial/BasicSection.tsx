/** 재무제표 탭 — 기본 지표(하나를 골라 그래프로, 표는 모두). */
import { TransTable } from "@/components/stock/DetailBits";
import { 계열색찾기 } from "@/utils/chartTheme";
import { 칩바탕 } from "@/utils/chipBackground";
import { 재무구획 } from "./FinancialSection";
import type { 재무보기 } from "./useFinancialView";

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

export default function 기본지표({ selectedMetric, setSelectedMetric, 보기 }: {
  selectedMetric: string;
  setSelectedMetric: (지표: string) => void;
  보기: 재무보기;
}) {
  const { 표, fmtFin, 돈눈금, 기간이름, 차트줄, chartH, 막대그래프, 비었을때 } = 보기;
  const curr = BASIC_METRICS.find(m => m.key === selectedMetric) ?? BASIC_METRICS[0];
  const 배 = curr.종류 === "ratio_pct" ? 100 : 1;
  const chartData = 차트줄(curr.key).map((r: any) => ({ ...r, [curr.key]: r[curr.key] != null ? r[curr.key] * 배 : null }));
  const 표글 = (종류: string, v: number) =>
    종류 === "fin" ? fmtFin(v) : 종류 === "ratio_pct" ? `${(v * 100).toFixed(0)}%` : `${v.toFixed(1)}%`;
  return (
    <재무구획 제목="기본 지표" 보기={보기}>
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
      }))} {...표} />
    </재무구획>
  );
}
