/**
 * 단일 종목 백테스트 결과 — 사용자: "백테스팅 결과를 더 상세분석할 수 있도록 하고 앱느낌나도록 사용자편의성과 디자인을
 * 업데이트해줘", "결과나오면 저장을 어떻게해".
 *
 * 예전엔 카드 넷(성과·들고 있기·수익 곡선·거래 내역)을 위아래로 늘어놓았고, 결과 위에는 공유 단추 하나뿐이었다.
 * 자산배분 결과처럼 **칩으로 나눈다** — 요약(얼마나 벌었나) · 낙폭(얼마나 아팠나) · 기간별(언제 벌고 잃었나) ·
 * 거래(어떻게 사고팔았나). 칩 줄 오른쪽 끝에 저장·공유·CSV.
 *
 * 낙폭·해마다는 자산배분과 **같은 부품**(AllocationResult 의 낙폭칸·해마다칸)을, 숫자는 서버가 같은 함수로 잰 것
 * (analysis)을 쓴다 — 같은 화면의 두 탭이 다른 규칙으로 그리면 나란히 놓고 볼 수 없다. 견줄 상대는 '그냥 사서
 * 들고 있기'(같은 종목·같은 기간·같은 수수료)다.
 */
import { Fragment, useMemo, useState } from "react";
import { Bookmark, Download, Share2 } from "lucide-react";
import { Card, ChangeBadge, ChipTabs, 고른칩, cn } from "@/components/ui";
import 차트틀 from "@/components/chart/ChartFrame";
import { 가로축, 그래프높이, 기준점선, 끝값, 달눈금, 견줌색, 선커서, 면투명 } from "@/utils/chartTheme";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors } from "@/hooks/usePnlColors";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 표머리, 표머리줄, 표머리칸, 표줄, 표칸, 표글자 } from "@/components/common/StockTable";
import type { 단일결과 } from "@/api/stocks";
import { 낙폭칸 } from "@/components/backtest/allocation/Drawdown";
import { 해마다칸 } from "@/components/backtest/allocation/YearlyReturns";
import { 눈금글 } from "@/components/backtest/allocation/resultText";
import { 달마다표, 거래분석칸 } from "./AnalysisParts";
import { 숫자, 큰지표, 작은지표, 머리단추, 그래프범례, 견줌툴팁 } from "./ResultParts";
import { formatNumber } from "@/utils/formatters";

/* 결과 부품은 자산배분과 같이 쓰려고 ResultParts.tsx 로 옮겼다 — 예전 이름으로 부르던 곳을 위해 그대로 내보낸다 */
export { 숫자, 머리단추 };

/** 요청한 날보다 **의미 있게 늦게** 시작했나 — 주말·연휴로 하루이틀 밀린 것은 말하지 않는다(일주일 넘을 때만) */
export function 많이늦게시작(요청: string, 실제?: string | null): boolean {
  if (!실제) return false;
  const 밀린날 = (new Date(실제).getTime() - new Date(요청).getTime()) / 86_400_000;
  return Number.isFinite(밀린날) && 밀린날 > 7;
}

/** 결과 금액의 돈 — 환율을 못 받은 미국 종목만 달러, 그 밖은 원화 */
export function 금액돈(r: Pick<단일결과, "currency">): "KRW" | "USD" {
  return r.currency === "USD" ? "USD" : "KRW";
}

/** 금액 한 줄 — 원은 앱의 다른 금액처럼 '1234.6만원', 달러는 '$12,345,678'('$1234.6만' 처럼 섞지 않는다) */
export function 금액글(v: number, 돈: "KRW" | "USD"): string {
  return 돈 === "USD" ? `$${Math.round(v).toLocaleString("en-US")}` : `${formatNumber(v)}원`;
}

/** 원/달러가 시작 날에서 끝 날까지 얼마나 움직였나 — '1,380.5원 → 1,452.1원(+5.2%)' */
export function 환율글(fx: { start: number; end: number }): string {
  const 퍼 = fx.start > 0 ? (fx.end / fx.start - 1) * 100 : 0;
  const 원 = (x: number) => `${x.toLocaleString("ko-KR", { maximumFractionDigits: 1 })}원`;
  return `${원(fx.start)} → ${원(fx.end)}(${퍼 > 0 ? "+" : ""}${퍼.toFixed(1)}%)`;
}

/** 미국 종목 — 그날 환율로 원화로 바꿨다는 것과 원/달러가 얼마나 움직였는지. 못 받았으면 달러라고 */
export function 환율안내({ r }: { r: Pick<단일결과, "currency" | "fx"> }) {
  if (r.fx) {
    return (
      <p className="text-2xs text-text-dim break-keep">
        미국 종목이라 그날 환율로 원화로 바꿔 적었어요 · 원/달러 {환율글(r.fx)}. 수익률·낙폭에 환율 변화가 들어 있어요(거래
        가격은 달러)
      </p>
    );
  }
  if (r.currency === "USD") {
    return <p className="text-2xs text-accent-yellow break-keep">환율을 못 받아 금액을 달러로 적었어요</p>;
  }
  return null;
}

/** '2020-03-02' → '20.03.02' — 거래 카드 한 줄에 날짜 둘이 들어가게 */
function 짧은날(d: string | null | undefined): string {
  return d && d.length >= 10 ? `${d.slice(2, 4)}.${d.slice(5, 7)}.${d.slice(8, 10)}` : (d ?? "");
}

const 결과칩 = [
  { id: "요약", label: "요약" }, { id: "낙폭", label: "낙폭" },
  { id: "기간별", label: "기간별" }, { id: "거래", label: "거래" },
];

export default function 단일결과화면({ r, 돌린자본, 요청시작, 공유하기, 저장하기, 내보내기 }: {
  r: 단일결과;
  /** 이 결과를 낸 초기 자본 */
  돌린자본: number;
  /** 요청한 시작일 — 시세가 늦게 시작했으면 말한다 */
  요청시작: string;
  공유하기: () => void;
  /** 결과 저장 — 이름을 묻는 창을 연다(로그인 안 했으면 왜 안 되는지 말하는 것도 부르는 쪽이 한다) */
  저장하기: () => void;
  내보내기: () => void;
}) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor, gain, loss } = usePnlColors(배색);
  const 넓음 = use넓은화면();
  /* 거래 내역 — 이 폭부터 표, 그보다 좁으면 한 줄 카드. 일곱 칸 표는 폰에서 옆으로 밀렸다 */
  const 표로 = use넓은화면(768);
  const [보기, set보기] = useState("요약");
  const [들고보기, set들고보기] = useState(true);
  const 거래들 = r.trades ?? [];
  const 분석 = r.analysis;
  const bh = r.buy_and_hold;
  /* 금액의 돈 — 미국 종목은 서버가 그날 환율로 원화로 바꿔 준다(fx). 환율을 못 받았으면 달러(currency USD) 그대로라
     '$' 로 적는다. 거래 가격은 종목의 값이라 미국 종목이면 달러다 */
  const 돈 = 금액돈(r);
  const 금액 = (v: number) => 금액글(v, 돈);
  const 미국 = !!r.fx || r.currency === "USD";
  const 가격 = (v: number) => (미국 ? `$${v.toLocaleString()}` : v.toLocaleString());

  /* 수익 곡선 — 내 전략과 '그냥 들고 있기' 를 같은 축에(서버가 내 곡선 날짜마다 값 하나를 준다) */
  const 곡선 = useMemo(() => (r.equity_curve ?? []).map((x, i) => {
    const 들고 = bh?.curve?.[i];
    return 들고 == null ? { date: x.date, value: x.value } : { date: x.date, value: x.value, 들고 };
  }), [r.equity_curve, bh]);
  const 들고있음 = 곡선.some((x) => "들고" in x);
  const 곡선끝 = 끝값(곡선.map((x) => x.value));
  /* 선 끝 — 점을 찍고 범례에 끝 값을 적는다 */
  const 곡선마지막 = 곡선[곡선.length - 1] as { date: string; value: number; 들고?: number } | undefined;

  /* 낙폭·해마다 부품은 자산배분의 것 — 견줄 상대를 '그냥 들고 있기' 로 넣는다 */
  const 분석표 = useMemo(() => 분석 ? {
    drawdown: 분석.drawdown, drawdowns: 분석.drawdowns, yearly: 분석.yearly,
    benchmark: 분석.buy_and_hold ? { name: "그냥 들고 있기", drawdown: 분석.buy_and_hold.drawdown,
                                     yearly: 분석.buy_and_hold.yearly } : null,
  } : null, [분석]);

  return (
    <div className="flex flex-col gap-4">
      {/* ── 머리 ── 결과 보기 칩 + 저장·공유·CSV. 예전엔 결과가 나오면 저장 단추가 설정 칸과 함께 접혀 사라졌다 */}
      <div className="flex items-center gap-1">
        <ChipTabs ariaLabel="결과 보기" idPrefix="단일결과" className="flex-1 min-w-0"
          tabs={결과칩} active={보기} onChange={set보기} />
        <머리단추 이름="결과 저장" 누르기={저장하기}><Bookmark size={16} /></머리단추>
        <머리단추 이름="결과 공유" 누르기={공유하기}><Share2 size={16} /></머리단추>
        <머리단추 이름="CSV로 내보내기" 누르기={내보내기}><Download size={16} /></머리단추>
      </div>

      <div role="tabpanel" id="단일결과-panel" aria-labelledby={`단일결과-tab-${보기}`} className="flex flex-col gap-4">
        {보기 === "요약" && (<>
          {/* ── 성과 ── 큰 숫자 셋 + 나머지 작게. 서버가 **못 잰 값은 null** 로 준다. 0 이 아니다.
              색은 설정의 오름·내림 색만 쓴다 */}
          <Card className="flex flex-col gap-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-base font-semibold text-text-primary">성과</span>
              <span className="text-2xs text-text-dim truncate num">
                {r.start_date && r.end_date ? `${r.start_date} ~ ${r.end_date}` : null}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <큰지표 이름="총 수익률"
                값={숫자(r.total_return, 1, (r.total_return ?? 0) > 0 ? "+" : "", "%")}
                색={r.total_return == null ? undefined : pnlColor(r.total_return)}
                밑={많이늦게시작(요청시작, r.start_date) ? `${r.start_date}부터 (시세가 그 전에는 없음)` : undefined} />
              <큰지표 이름="최대 낙폭" 값={숫자(r.mdd, 1, "-", "%")} 색={loss} />
              {/* 승률은 **수수료까지 뺀** 손익으로 센다 */}
              <큰지표 이름="승률" 값={숫자(r.win_rate, 1, "", "%")} 밑={r.cost_rate ? "수수료 반영" : undefined} />
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-3 pt-3 border-t border-border">
              <작은지표 이름="연환산"
                값={r.annual_return == null ? <span className="text-text-dim">—</span> : <ChangeBadge value={r.annual_return} />}
                밑={r.annual_return == null && r.years != null ? `${r.years}년치라 연환산 안 함` : undefined} />
              {/* 샤프는 '무위험으로 그냥 둬도 얻었을 것' 을 뺀 수다. 무엇을 뺐는지 안 적으면 자기 기준으로 읽는다 */}
              <작은지표 이름="샤프 비율" 값={숫자(r.sharpe_ratio, 2)} 밑={`무위험 ${r.risk_free_rate ?? 0}% 기준`} />
              <작은지표 이름="총 거래수" 값={String(r.total_trades ?? 0)} />
              <작은지표 이름="평균 수익" 값={숫자(r.avg_profit, 1, "+", "%")}
                색={r.avg_profit == null ? "text-text-dim" : pnlColor(r.avg_profit)} />
              <작은지표 이름="수익비율 (PF)" 값={숫자(r.profit_factor, 2)}
                밑={r.profit_factor == null && (r.total_trades ?? 0) > 0 ? "손실 거래 없음" : "PF > 1.5 우수"} />
            </div>
            {/* 미국 종목 — 수익률·낙폭에 환율이 들어 있다는 것은 숫자 바로 곁에서 알아야 한다 */}
            <환율안내 r={r} />
          </Card>

          {/* ── 그냥 들고 있었으면 ── '연 12%' 만 보면 잘한 것인지 알 수 없다. 색은 **내 값**에 칠한다 */}
          {bh && (
            <Card className="flex flex-col gap-3">
              <div className="flex items-baseline justify-between gap-2 flex-wrap">
                <span className="text-base font-semibold text-text-primary">그냥 사서 들고 있었으면</span>
                <span className="text-2xs text-text-dim">같은 기간 · 같은 수수료</span>
              </div>
              <div className="grid grid-cols-[1fr_1fr_1fr] gap-x-2 gap-y-1.5 items-baseline">
                <span className="text-2xs text-text-dim" />
                <span className="text-2xs text-text-muted font-medium text-right">내 전략</span>
                <span className="text-2xs text-text-dim text-right">들고 있기</span>
                {([
                  ["총 수익률", 숫자(r.total_return, 1, "", "%"), 숫자(bh.total_return, 1, "", "%"),
                   (r.total_return ?? 0) - (bh.total_return ?? 0)],
                  ["연환산", 숫자(r.annual_return, 1, "", "%"), 숫자(bh.annual_return, 1, "", "%"),
                   (r.annual_return ?? 0) - (bh.annual_return ?? 0)],
                  /* 낙폭만 작을수록 좋다 — 부호를 뒤집어야 '내가 나음' 이 맞는다 */
                  ["최대 낙폭", 숫자(r.mdd, 1, "-", "%"), 숫자(bh.mdd, 1, "-", "%"), (bh.mdd ?? 0) - (r.mdd ?? 0)],
                ] as [string, React.ReactNode, React.ReactNode, number][]).map(([이름, 내것, 저것, 차]) => (
                  <Fragment key={이름}>
                    <span className="text-xs text-text-muted">{이름}</span>
                    <span className={`text-xs font-mono tabular-nums text-right font-semibold ${pnlColor(차)}`}>{내것}</span>
                    <span className="text-xs font-mono tabular-nums text-right text-text-dim">{저것}</span>
                  </Fragment>
                ))}
              </div>
              <p className="text-2xs text-text-dim break-keep">
                내 숫자가 오름 색이면 그 항목은 사고파는 쪽이 나아요.
                내림 색이면 그냥 들고 있는 편이 나았다는 뜻이에요. 낙폭은 작은 쪽이 나은 거예요.
              </p>
            </Card>
          )}

          {/* ── 수익 곡선 ── 다른 메뉴 그래프와 같은 모양. '들고 있기' 를 같은 굵기의 주황 실선으로 같이(칩으로 끈다) */}
          <Card className="flex flex-col gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-base font-semibold text-text-primary">수익 곡선</span>
              <div className="flex items-center gap-2">
                {들고있음 && (
                  <고른칩 작게 고름={들고보기} onClick={() => set들고보기((v) => !v)} ariaLabel="그냥 들고 있기 같이 보기">
                    들고 있기
                  </고른칩>
                )}
                <span className="text-2xs text-text-dim">초기자본 {금액(돌린자본)}</span>
              </div>
            </div>
            <차트틀 height={그래프높이.큰[넓음 ? 1 : 0]}>
              {(R) => (
                <R.ComposedChart data={곡선} margin={{ top: 10, right: 4, bottom: 0, left: 4 }}>
                  <defs>
                    <linearGradient id="grad" x1="0" y1="0" x2="0" y2="1">
                      {/* 선과 같은 색을 옅게 — 예전엔 선은 계열 파랑, 칠은 강조 파랑이었다 */}
                      <stop offset="0%" stopColor={견줌색.내것} stopOpacity={면투명.위} />
                      <stop offset="100%" stopColor={견줌색.내것} stopOpacity={면투명.아래} />
                    </linearGradient>
                  </defs>
                  <R.XAxis dataKey="date" tickFormatter={달눈금} {...가로축} />
                  <R.YAxis hide domain={["dataMin", "dataMax"]} />
                  <R.Tooltip cursor={선커서} content={<견줌툴팁 날글={(d) => d.replace(/-/g, ".")}
                    줄들={[{ 키: "value", 이름: "내 전략", 색: 견줌색.내것, 글: (v) => 금액(v) },
                           ...(들고있음 && 들고보기 ? [{ 키: "들고", 이름: "들고 있기", 색: 견줌색.견줄것, 글: (v: number) => 금액(v) }] : [])]}
                    차이={들고있음 && 들고보기 ? { 가: "value", 나: "들고", 색: pnlColor,
                                                   글: (v) => `${v > 0 ? "+" : ""}${금액(Math.round(v))}` } : undefined} />} />
                  {곡선끝 && (
                    <>
                      <R.ReferenceLine y={곡선끝.최고} {...기준점선} />
                      <R.ReferenceLine y={곡선끝.최저} {...기준점선} />
                    </>
                  )}
                  {/* 시작 금액 — 이 선보다 위면 번 것이다. 범위 밖이어도 보이게 축을 늘린다 */}
                  <R.ReferenceLine y={돌린자본} stroke="var(--text-muted)" strokeDasharray="4 4" ifOverflow="extendDomain" />
                  <R.Area type="monotone" dataKey="value" name="value" stroke={견줌색.내것} fill="url(#grad)"
                          strokeWidth={2} dot={false} isAnimationActive={false} />
                  {들고있음 && 들고보기 && (
                    <R.Line type="monotone" dataKey="들고" name="들고" stroke={견줌색.견줄것} strokeWidth={2}
                            dot={false} connectNulls isAnimationActive={false} />
                  )}
                  {/* 선 끝의 점 — 마지막에 누가 위인지(범례의 끝 값과 짝) */}
                  {곡선마지막 && <R.ReferenceDot x={곡선마지막.date} y={곡선마지막.value} r={4} fill={견줌색.내것}
                                               stroke="var(--bg-card)" strokeWidth={2} />}
                  {들고있음 && 들고보기 && 곡선마지막?.들고 != null && (
                    <R.ReferenceDot x={곡선마지막.date} y={곡선마지막.들고} r={4} fill={견줌색.견줄것}
                                    stroke="var(--bg-card)" strokeWidth={2} />
                  )}
                </R.ComposedChart>
              )}
            </차트틀>
            {/* 범례에 선마다 끝 값 — 툴팁을 안 열어도 마지막에 얼마였나를 나란히 */}
            <그래프범례
              선들={[{ 이름: "내 전략", 색: 견줌색.내것, 값: 곡선마지막 ? 눈금글(곡선마지막.value, 돈) : null },
                    ...(들고있음 && 들고보기 ? [{ 이름: "들고 있기", 색: 견줌색.견줄것,
                                                  값: 곡선마지막?.들고 != null ? 눈금글(곡선마지막.들고, 돈) : null }] : []),
                    { 이름: "초기자본", 색: "var(--text-muted)", 점선: true, 값: 눈금글(돌린자본, 돈) }]} />
            {곡선끝 && (
              <p className="text-2xs text-text-dim text-center tabular-nums -mt-2">
                내 전략 최고 {눈금글(곡선끝.최고, 돈)} · 최저 {눈금글(곡선끝.최저, 돈)}
              </p>
            )}
            <환율안내 r={r} />
          </Card>
        </>)}

        {보기 === "낙폭" && (분석표 && (분석표.drawdown?.length ?? 0) > 1
          ? <낙폭칸 r={분석표} 내이름="내 전략" />
          : <Card><p className="text-xs text-text-muted">낙폭을 그릴 만큼 기간이 길지 않아요.</p></Card>)}

        {보기 === "기간별" && (<>
          {분석표 && 분석표.yearly.length > 0 && (
            <해마다칸 r={분석표} 내이름="내 전략"
              설명="그해 첫날의 평가액에서 마지막 날까지 잰 값이에요(첫해는 초기 자본에서)." />
          )}
          {분석 && 분석.monthly.length > 0
            ? <달마다표 monthly={분석.monthly} yearly={분석.yearly} />
            : <Card><p className="text-xs text-text-muted">달마다 나눌 만큼 기간이 길지 않아요.</p></Card>}
        </>)}

        {보기 === "거래" && (<>
          <거래분석칸 거래들={거래들} 시작={r.start_date} 끝={r.end_date} />
          {/* 거래 내역 — 넓으면 스크리닝 표와 같은 머리·줄·칸, 좁으면 한 줄 카드 */}
          <Card className="p-0 overflow-hidden">
            <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-2 flex-wrap">
              <span className="text-base font-semibold text-text-primary">거래 내역</span>
              <div className="flex items-center gap-2">
                {/* 두 칸이 왜 다른지 안 적으면 '숫자가 안 맞는다' 로 읽힌다 */}
                {!!r.cost_rate && (
                  <span className="text-2xs text-text-dim break-keep">
                    수익률은 값이 움직인 폭 · {표로 ? "오른쪽은" : "아래 줄은"} 수수료 {r.cost_rate * 100}%를 뺀 것
                  </span>
                )}
                <span className="text-text-muted text-xs">{거래들.length}건</span>
              </div>
            </div>
            {표로 ? (
              <div className="overflow-x-auto max-h-80 overflow-y-auto">
                <table className={cn("w-full", 표글자)}>
                  <thead className={표머리}>
                    <tr className={표머리줄}>
                      <th className={cn(표머리칸, "text-left")}>유형</th>
                      <th className={표머리칸}>진입일</th>
                      <th className={표머리칸}>청산일</th>
                      <th className={표머리칸}>진입가</th>
                      <th className={표머리칸}>청산가</th>
                      <th className={표머리칸}>수익률</th>
                      {!!r.cost_rate && <th className={표머리칸}>수수료 뺀 것</th>}
                      <th className={표머리칸}>수량</th>
                    </tr>
                  </thead>
                  <tbody>
                    {거래들.map((t, i) => (
                      <tr key={i} className={표줄}>
                        <td className={cn(표칸, "text-left")}>
                          <span className={cn("px-1.5 py-0.5 rounded text-2xs font-semibold whitespace-nowrap bg-bg-elevated",
                            t.type === "손절" ? loss : t.type === "익절" ? gain : "text-text-secondary")}>{t.type}</span>
                        </td>
                        <td className={cn(표칸, "font-mono text-text-secondary")}>{t.entry_date}</td>
                        <td className={cn(표칸, "font-mono text-text-secondary")}>{t.exit_date}</td>
                        <td className={cn(표칸, "font-mono")}>{가격(t.entry_price)}</td>
                        <td className={cn(표칸, "font-mono")}>{가격(t.exit_price)}</td>
                        <td className={표칸}><ChangeBadge value={t.pnl_rate} /></td>
                        {!!r.cost_rate && <td className={표칸}><ChangeBadge value={t.net_pnl_rate ?? t.pnl_rate} /></td>}
                        <td className={cn(표칸, "font-mono text-text-secondary")}>{t.shares.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              /* 폰 — 거래 하나가 한 줄 */
              <ul className="max-h-96 overflow-y-auto divide-y divide-border/60">
                {거래들.map((t, i) => (
                  <li key={i} className="px-4 py-2.5 flex items-center gap-3">
                    <span className={cn("px-1.5 py-0.5 rounded text-2xs font-semibold whitespace-nowrap bg-bg-elevated flex-shrink-0",
                      t.type === "손절" ? loss : t.type === "익절" ? gain : "text-text-secondary")}>{t.type}</span>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs text-text-secondary num truncate">{짧은날(t.entry_date)} → {짧은날(t.exit_date)}</p>
                      <p className="text-2xs text-text-dim num truncate">
                        {가격(t.entry_price)} → {가격(t.exit_price)} · {t.shares.toLocaleString()}주
                      </p>
                    </div>
                    <div className="flex flex-col items-end gap-0.5 flex-shrink-0">
                      <ChangeBadge value={t.pnl_rate} />
                      {!!r.cost_rate && (
                        <span className="flex items-center gap-1 text-2xs text-text-dim">
                          <span>수수료 뺀 것</span>
                          <ChangeBadge value={t.net_pnl_rate ?? t.pnl_rate} />
                        </span>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>)}
      </div>
    </div>
  );
}
