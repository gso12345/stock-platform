/**
 * 팩터 전략 백테스트 결과 — 사용자: "팩터전략백테스트 만들어줘".
 *
 *   · 한 줄 — 위쪽 묶음이 기준(같은 종목 전부를 똑같이)보다 나았나, 그래도 진 해는 몇 해인가, 꾸준했나
 *   · 큰 숫자 셋 — 위쪽 연 수익 · 기준보다 · 가장 크게 빠진 폭
 *   · 곡선 — 위쪽 · 아래쪽 · 기준(처음 100). 아래쪽은 '반대로 샀다면' — 팩터가 정말 가르는지 본다
 *   · 작은 숫자 — 이긴 해 · 이긴 달 · 앞 절반과 뒤 절반 · 아래쪽과 기준의 차이 · 바꾼 몫 · 비용
 *   · 해마다 · 지금 신호로 고르면(참고 — 추천이 아니다) · 주의(오늘 기준 목록 · 배당 뺌)
 * 숫자는 서버가 셈한 그대로 적는다(여기서 다시 셈하지 않는다).
 */
import { lazy, Suspense, useMemo, useState } from "react";
import { Layers } from "lucide-react";
import type { 팩터결과 } from "@/api/stocks";
import { Card, cn } from "@/components/ui";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { usePnlColors } from "@/hooks/usePnlColors";
import { useSettingsStore } from "@/store/settingsStore";
import { 가로축, 그래프높이, 기준점선, 끝값, 달눈금, 견줌색, 선커서 } from "@/utils/chartTheme";
import { 큰지표, 작은지표, 그래프범례, 견줌툴팁 } from "./ResultParts";
import { 결과한줄, 신호값글, 퍼센트, 포인트 } from "./factors";

const 차트틀 = lazy(() => import("@/components/chart/ChartFrame"));

/** 선 색 — 위쪽은 내 것(파랑), 기준은 견줄 것(주황), 아래쪽은 흐린 점선(반대로 샀다면) */
const 선색 = { top: 견줌색.내것, all: 견줌색.견줄것, bottom: "var(--text-muted)" } as const;
/** 지금 고른 종목 — 처음에 보일 수(위쪽 30% 면 미국은 아흔 곳이 넘는다) */
const 처음보일 = 10;

export default function 팩터결과화면({ r }: { r: 팩터결과 }) {
  const { pnlColor } = usePnlColors(useSettingsStore((s) => s.colorScheme));
  const 넓음 = use넓은화면();
  const 높이 = 그래프높이.큰[넓음 ? 1 : 0];
  const [다보기, set다보기] = useState(false);
  const v = r.versus;
  const 위 = r.stats.top;
  const 기준 = r.stats.all;
  const 끝점 = useMemo(() => 끝값(r.curve.flatMap((x) => [x.top, x.all, x.bottom])), [r.curve]);
  const 마지막 = r.curve[r.curve.length - 1];
  const 이름 = `위쪽 ${r.pick_pct}%`;
  const 고른것 = 다보기 ? r.picks.items : r.picks.items.slice(0, 처음보일);
  const 점 = (x: number) => (x / 100).toFixed(2);

  return (
    <div className="flex flex-col gap-4">
      <Card className="p-0 overflow-hidden">
        <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 min-w-0">
            <Layers size={14} className="text-accent-blue" />
            <span className="text-base font-semibold text-text-primary truncate">
              {r.factor_label} · {이름}
            </span>
          </div>
          <span className="text-text-muted text-xs">
            {r.symbols_used}/{r.symbols_total}종목 · {r.rebalance === "monthly" ? "매달" : "석 달마다"} 갈아타기
          </span>
        </div>
        {/* 생존 편향을 결과 바로 위에 — 목록이 '오늘 살아남은 것들' 이라 실제보다 좋게 나온다(유니버스와 같은 자리) */}
        <p className="px-4 py-2.5 text-2xs text-accent-yellow bg-accent-yellow/10 border-b border-border break-keep">
          ⚠ {r.생존편향}
        </p>
        <div className="px-4 py-4 flex flex-col gap-4">
          <p className="text-sm font-semibold text-text-primary break-keep" data-testid="팩터한줄">{결과한줄(r)}</p>
          <div className="grid grid-cols-3 gap-3">
            <큰지표 이름={`${이름} 연 수익`} 값={퍼센트(위.cagr)} 색={pnlColor(위.cagr)} 밑={`기준 ${퍼센트(기준.cagr)}`} />
            <큰지표 이름="기준보다" 값={포인트(v.excess)} 색={pnlColor(v.excess)}
              밑={`아래쪽은 ${포인트(v.excess_bottom)}`} />
            <큰지표 이름="가장 크게 빠진 폭" 값={퍼센트(위.mdd, 0)} 밑={`기준 ${퍼센트(기준.mdd, 0)}`} />
          </div>
        </div>
      </Card>

      <Card className="flex flex-col gap-3">
        <span className="text-base font-semibold text-text-primary">흐름 (처음 = 1)</span>
        <Suspense fallback={<div style={{ height: 높이 }} className="rounded-lg bg-bg-elevated animate-pulse" />}>
          <차트틀 height={높이}>
            {(R: any) => (
              <R.LineChart data={r.curve} margin={{ top: 10, right: 4, bottom: 0, left: 4 }}>
                <R.XAxis dataKey="date" tickFormatter={달눈금} {...가로축} />
                <R.YAxis hide domain={["dataMin", "dataMax"]} />
                <R.Tooltip cursor={선커서} content={<견줌툴팁 날글={(d) => d.replace(/-/g, ".")}
                  줄들={[{ 키: "top", 이름, 색: 선색.top, 글: 점 },
                         { 키: "all", 이름: "기준", 색: 선색.all, 글: 점 },
                         { 키: "bottom", 이름: `아래쪽 ${r.pick_pct}%`, 색: 선색.bottom, 점선: true, 글: 점 }]}
                  차이={{ 가: "top", 나: "all", 색: pnlColor, 글: (x) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x / 100).toFixed(2)}` }} />} />
                {끝점 && (
                  <>
                    <R.ReferenceLine y={끝점.최고} {...기준점선} />
                    <R.ReferenceLine y={끝점.최저} {...기준점선} />
                  </>
                )}
                <R.Line dataKey="bottom" stroke={선색.bottom} strokeWidth={1.5} strokeDasharray="4 3" dot={false} isAnimationActive={false} />
                <R.Line dataKey="all" stroke={선색.all} strokeWidth={2} dot={false} isAnimationActive={false} />
                <R.Line dataKey="top" stroke={선색.top} strokeWidth={2} dot={false} isAnimationActive={false} />
              </R.LineChart>
            )}
          </차트틀>
        </Suspense>
        <그래프범례 끝={마지막 ? 마지막.date.replace(/-/g, ".") : null}
          선들={[{ 이름, 색: 선색.top, 값: 마지막 ? 점(마지막.top) : null },
                { 이름: "기준", 색: 선색.all, 값: 마지막 ? 점(마지막.all) : null },
                { 이름: `아래쪽 ${r.pick_pct}%`, 색: 선색.bottom, 점선: true, 값: 마지막 ? 점(마지막.bottom) : null }]} />
        <p className="text-2xs text-text-dim break-keep">
          기준은 같은 종목 전부를 똑같은 비중으로 산 것, 아래쪽은 신호가 가장 약한 {r.pick_pct}%를 산 것이에요.
          세 선이 벌어질수록 그 팩터가 종목을 가른 거예요.
        </p>
        <div className="grid grid-cols-3 gap-3 pt-1">
          <작은지표 이름="기준을 이긴 해" 값={`${v.years_won}/${v.years}`} />
          <작은지표 이름="기준을 이긴 달" 값={`${Math.round(v.months_won * 100)}%`} />
          <작은지표 이름="앞 절반 → 뒤 절반" 값={`${포인트(v.first_half)} → ${포인트(v.second_half)}`} />
          <작은지표 이름="갈아탈 때 바뀐 몫" 값={`${Math.round(v.turnover * 100)}%`} 밑={`종목 ${r.avg_picked}곳쯤 들고 있어요`} />
          <작은지표 이름="거래 비용(연)" 값={퍼센트(-v.cost_drag, 2)} 밑={`한쪽 ${r.cost_rate}%`} />
          <작은지표 이름="출렁임(연)" 값={`${Math.round(위.vol * 100)}%`} 밑={`기준 ${Math.round(기준.vol * 100)}%`} />
        </div>
      </Card>

      <Card className="flex flex-col gap-2">
        <span className="text-base font-semibold text-text-primary">해마다</span>
        <table className="w-full text-sm" aria-label="해마다 수익">
          <thead>
            <tr className="text-2xs text-text-muted">
              <th className="text-left font-medium py-1">해</th>
              <th className="text-right font-medium py-1">{이름}</th>
              <th className="text-right font-medium py-1">기준</th>
              <th className="text-right font-medium py-1">아래쪽</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle">
            {r.years.map((y) => (
              <tr key={y.year}>
                <td className="py-1.5 text-text-secondary">
                  {y.year}{y.months < 12 && <span className="text-2xs text-text-dim"> ({y.months}개월)</span>}
                </td>
                <td className={cn("py-1.5 text-right font-mono tabular-nums", pnlColor(y.top))}>
                  {퍼센트(y.top)}{y.top > y.all && <span className="sr-only"> 이김</span>}
                </td>
                <td className="py-1.5 text-right font-mono tabular-nums text-text-secondary">{퍼센트(y.all)}</td>
                <td className="py-1.5 text-right font-mono tabular-nums text-text-dim">{퍼센트(y.bottom)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {r.picks.items.length > 0 && (
        <Card className="flex flex-col gap-2">
          <div>
            <span className="text-base font-semibold text-text-primary">지금 신호로 고르면</span>
            <p className="text-2xs text-text-dim break-keep">
              {r.picks.date.replace(/-/g, ".")} 종가까지로 고른 {이름}예요. 참고만 하세요 — 사라는 말이 아니에요
            </p>
          </div>
          <ul className="flex flex-col divide-y divide-border-subtle" aria-label="지금 신호로 고른 종목">
            {고른것.map((x) => (
              <li key={x.symbol} className="py-1.5 flex items-center justify-between gap-3 text-sm">
                <span className="text-text-primary truncate">{x.name}</span>
                <span className="text-xs text-text-secondary font-mono tabular-nums shrink-0">{신호값글(r.factor, x.value)}</span>
              </li>
            ))}
          </ul>
          {r.picks.items.length > 처음보일 && (
            <button type="button" onClick={() => set다보기((x) => !x)}
              className="self-start text-xs font-semibold text-accent-blue hover:underline">
              {다보기 ? "접기" : `모두 보기 (${r.picks.items.length}곳)`}
            </button>
          )}
        </Card>
      )}

      <p className="text-2xs text-text-dim break-keep px-1">
        배당은 빼고 주가로만 셈했어요(배당을 많이 주는 종목에 조금 불리해요). 갈아탈 때 바뀐 종목만큼 거래 비용을 뺐고,
        들고 있는 종목의 비중을 다시 맞추는 작은 거래는 뺐어요. 지난 성적은 앞날을 약속하지 않아요.
      </p>
    </div>
  );
}
