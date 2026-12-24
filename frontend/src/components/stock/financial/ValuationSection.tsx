/** 재무제표 탭 — 밸류에이션(배수·주당 값·가치 위치). */
import { StatCell, TransTable } from "@/components/stock/DetailBits";
import 가치위치 from "@/components/stock/ValuationPosition";
import { 계열표 } from "@/utils/chartTheme";
import { fmtNum } from "@/utils/formatters";
import { 배수글 } from "@/utils/stockFormat";
import type { Market } from "@/types";
import type { 계열줄 } from "./FinancialBars";
import { 선행PER설명 } from "./ForwardPerNote";
import { 재무구획 } from "./FinancialSection";
import type { 재무보기 } from "./useFinancialView";

/** PER·PBR·PSR 을 한꺼번에 — 아래 이름표를 누르면 그 지표가 빠지고 다시 누르면 생긴다. PER(15배) 를 빼면
 *  PBR·PSR(1~2배) 이 제 눈금으로 커진다. 지난 배수가 없으면 EPS, 그것도 없으면 지금 값 하나라도 */
function 배수그래프({ 보기 }: { 보기: 재무보기 }) {
  const { dEnhanced, fmtEpsBps, 기간이름, 차트줄, chartHSm, 막대그래프 } = 보기;
  const 배수계열: 계열줄[] = [
    { 칸: "per", 이름: "PER", 색: 계열표.배수.per },
    { 칸: "pbr", 이름: "PBR", 색: 계열표.배수.pbr },
    { 칸: "psr", 이름: "PSR", 색: 계열표.배수.psr },
  ];
  const 배수눈금 = (v: number) => `${Number(v.toFixed(2))}배`;
  /* 툴팁도 위 칸·아래 표와 같은 '12.34배'(예전엔 PER 만 '12.3배') */
  const 배수값 = (v: number) => 배수글(v) ?? "—";
  const eps계열: 계열줄[] = [{ 칸: "eps", 이름: "EPS", 색: 계열표.주당.eps }];
  const 배수자료 = 차트줄("per", "pbr", "psr");
  if (배수자료.length) {
    const 있는 = 배수계열.filter((g) => 배수자료.some((r: any) => r[g.칸] != null));
    return 막대그래프({
      열쇠: "배수", 자료: 배수자료, 높이: chartHSm, 눈금: 배수눈금, 값글: 배수값, 계열들: 있는,
      설명: `${있는.map((g) => g.이름).join("·")} 막대 그래프, ${배수자료.length}개 ${기간이름}`,
    });
  }
  const eps자료 = 차트줄("eps");
  if (eps자료.length) {
    return 막대그래프({
      열쇠: "EPS", 자료: eps자료, 높이: chartHSm, 눈금: (v) => fmtEpsBps(v)!, 값글: (v) => fmtEpsBps(v)!,
      계열들: eps계열, 설명: `EPS 막대 그래프, ${eps자료.length}개 ${기간이름}`,
    });
  }
  // 지난 자료가 없으면 지금 값 하나라도(위 칸과 같은 값)
  const 지금: Record<string, any> = { period: "현재", per: dEnhanced.per, pbr: dEnhanced.pbr, psr: dEnhanced.psr, eps: dEnhanced.eps };
  const 지금배수 = 배수계열.filter((g) => 지금[g.칸] != null);
  if (지금배수.length) {
    return 막대그래프({
      열쇠: "배수", 자료: [지금], 높이: chartHSm, 눈금: 배수눈금, 값글: 배수값, 계열들: 지금배수,
      설명: `지금 ${지금배수.map((g) => g.이름).join("·")} 막대 그래프`,
    });
  }
  if (지금.eps != null) {
    return 막대그래프({
      열쇠: "EPS", 자료: [지금], 높이: chartHSm, 눈금: (v) => fmtEpsBps(v)!, 값글: (v) => fmtEpsBps(v)!,
      계열들: eps계열, 설명: "지금 EPS 막대 그래프",
    });
  }
  return null;
}

export default function 밸류에이션({ market, symbol, 보기 }: { market: Market; symbol: string; 보기: 재무보기 }) {
  const { 지금값있음, dEnhanced, finPeriod, 표, fmtFinVal, fmtEpsBps } = 보기;
  return (
    <재무구획 제목="밸류에이션" 보기={보기}>
      {/* 현재 지표 — detail 없으면 metricsHistory 최신값 사용 */}
      {지금값있음 && (
        <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
          <StatCell label="PER(현재)"    value={배수글(dEnhanced.per)} />
          <StatCell label="PER(선행)"    value={배수글(dEnhanced.forward_per)} />
          <StatCell label="EPS(선행)"    value={fmtEpsBps(dEnhanced.forward_eps)} />
          <StatCell label="PEG"          value={dEnhanced.peg          != null ? fmtNum(dEnhanced.peg, 2) : null} />
          <StatCell label="PBR"          value={배수글(dEnhanced.pbr)} />
          <StatCell label="PSR"          value={배수글(dEnhanced.psr)} />
          <StatCell label="EV/EBITDA"    value={배수글(dEnhanced.ev_ebitda)} />
          <StatCell label="시가총액"     value={fmtFinVal(dEnhanced.market_cap)} />
          <StatCell label="기업가치(EV)" value={fmtFinVal(dEnhanced.enterprise_value)} />
        </div>
      )}
      <배수그래프 보기={보기} />
      {/* 전치 테이블 */}
      <TransTable rows={[
        { key:"per",  label:"PER",  fmt:(v)=>배수글(v) ?? "—", 색: 계열표.배수.per },
        /* 선행PER — 사용자: "선행 PER은 과거 자료가 없는 거야?" 그때의 예상치는 남아 있지 않아 다음 해 EPS 로 셈한다(재무표) */
        ...(finPeriod === "annual" ? [{ key:"forward_per", label:"선행PER", fmt:(v: number)=>배수글(v) ?? "—" }] : []),
        { key:"pbr",  label:"PBR",  fmt:(v)=>배수글(v) ?? "—", 색: 계열표.배수.pbr },
        { key:"psr",  label:"PSR",  fmt:(v)=>배수글(v) ?? "—", 색: 계열표.배수.psr },
        { key:"eps",  label:"EPS",  fmt:(v)=>fmtEpsBps(v)! },
        { key:"bps",  label:"BPS",  fmt:(v)=>fmtEpsBps(v)! },
      ]} {...표} />
      {finPeriod === "annual" && <선행PER설명 />}
      {/* 가치 위치 — 위 PER·PBR 이 이 종목의 지난날(최대 5년) 가운데 어디쯤인지. 연도별 표 밑에 둔다(사용자: "가치위치를
          표 밑에 해줘"). 주가예측 메뉴를 지우며 이것만 옮겼다. 이 칸을 열 때만 묻는다 */}
      <가치위치 market={market} symbol={symbol} />
    </재무구획>
  );
}
