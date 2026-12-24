/** 낙폭 — 가장 높던 때에서 얼마나 떨어져 있었나, 되찾기까지 걸린 기간. */
import { Suspense, useMemo, useState } from "react";
import { Card, 고른칩 } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors, 내림색 } from "@/hooks/usePnlColors";
import type { 낙폭점, 낙폭구간 } from "@/api/stocks";
import { 그래프범례, 견줌툴팁, 짧은날 } from "@/components/backtest/ResultParts";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 가로축, 그래프높이, 기준점선, 끝값, 달눈금, 견줌색, 선커서, 면투명 } from "@/utils/chartTheme";
import { 낙폭글 } from "./resultText";
import { 차트틀 } from "@/components/chart/LazyChartFrame";

/* ═══════════════════════════════════════════════════════════
   낙폭 — 그래프와 순위
   ═══════════════════════════════════════════════════════════ */

/** '1975일' 은 읽어도 감이 안 온다. '5년 5개월' 로 적는다. */
export function 걸린기간(날: number | null | undefined): string {
  if (날 == null) return "—";
  if (날 < 31) return `${날}일`;
  const 달 = Math.round(날 / 30.44);
  if (달 < 12) return `${달}개월`;
  const 해 = Math.floor(달 / 12);
  const 남은달 = 달 % 12;
  return 남은달 ? `${해}년 ${남은달}개월` : `${해}년`;
}

/** 낙폭 그래프·깊었던 순서에 필요한 것 — 자산배분 결과도, 단일 종목 결과(서버 _신호분석)도 이 모양이다 */
export interface 낙폭자료 {
  drawdown?: 낙폭점[];
  drawdowns?: 낙폭구간[];
  benchmark?: { name: string; drawdown?: 낙폭점[] } | null;
}

/** 낙폭 — 그래프와 깊었던 순서. 단일 종목도 같은 부품을 쓴다(사용자: "백테스팅 결과를 더 상세분석할 수 있도록").
 *  내이름은 자산배분이면 '내 조합', 단일 종목이면 '내 전략' */
export function 낙폭칸({ r, 내이름 = "내 조합" }: { r: 낙폭자료; 내이름?: string }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const 내림 = 내림색(배색);
  const { pnlColor } = usePnlColors(배색);
  const [벤치보기, set벤치보기] = useState(true);

  /* **두 줄의 날을 다 모은다.** 서버는 두 줄을 따로 솎는다(묶음마다 제일 깊은 날) — 그래서 고른 날이 대개 다르다.
     예전엔 내 날짜에만 맞춰서 벤치마크 점이 거의 다 빠졌고, 벤치마크의 바닥(2009년 -55% 같은)이 그래프에서
     사라져 실제보다 덜 빠진 선으로 그려졌다. 없는 쪽은 비워 두고 선은 이어 그린다(connectNulls). */
  const 합친것 = useMemo(() => {
    const 칸 = new Map<string, { date: string; 내것?: number; 벤치?: number }>();
    for (const x of r.drawdown ?? []) 칸.set(x.date, { date: x.date, 내것: x.dd });
    for (const x of r.benchmark?.drawdown ?? []) {
      const 있던것 = 칸.get(x.date);
      if (있던것) 있던것.벤치 = x.dd;
      else 칸.set(x.date, { date: x.date, 벤치: x.dd });
    }
    return [...칸.values()].sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
  }, [r.drawdown, r.benchmark]);
  const 벤치있음 = 합친것.some((x) => x.벤치 != null);
  const 순위 = r.drawdowns ?? [];
  const 넓음 = use넓은화면();
  const 높이 = 그래프높이.낮은[넓음 ? 1 : 0];
  /* 가장 깊었던 곳에 점선 하나 — 0 은 그래프 맨 위다 */
  const 바닥 = useMemo(() => 끝값(합친것.map((x) => x.내것))?.최저 ?? null, [합친것]);
  const 벤치이름 = r.benchmark?.name ?? "벤치마크";
  const 벤치그림 = 벤치있음 && 벤치보기;

  return (
    <Card className="p-0 overflow-hidden">
      <div className="px-4 pt-4 pb-2 flex items-center justify-between gap-2 flex-wrap">
        <span className="text-base font-semibold text-text-primary">낙폭</span>
        {벤치있음 && (
          <고른칩 작게 고름={벤치보기} onClick={() => set벤치보기((v) => !v)}
                  ariaLabel={`${r.benchmark!.name} 같이 보기`}>
            {r.benchmark!.name}
          </고른칩>
        )}
      </div>
      {/* 낙폭은 '고점에서 얼마나 내려와 있나' 다. 0 이 맨 위고 아래로
          떨어진다 — 물에 잠긴 깊이처럼 읽힌다. 수익 곡선만 보면 오르는
          그림만 남아서, 중간에 얼마나 오래 잠겨 있었는지가 안 보인다. */}
      <div className="px-4 pb-4 flex flex-col gap-3">
        <Suspense fallback={<div style={{ height: 높이 }} className="rounded-lg bg-bg-elevated animate-pulse" />}>
          <차트틀 height={높이}>
            {(R: any) => (
              <R.AreaChart data={합친것} margin={{ top: 10, right: 4, bottom: 0, left: 4 }}>
                <defs>
                  {/* 내 것은 **파랑**(견줌색) — 다른 견주는 그래프와 같은 색. 내림 색을 쓰면 초록-빨강 설정에서 빨강이 되는데,
                      빨강과 견줄 것의 주황은 거의 같은 색이라(ΔE 3.4) 두 선을 못 가른다. 낙폭이라는 것은 0 아래로 내려가는
                      모양이 이미 말한다 */}
                  <linearGradient id="bt-dd" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={견줌색.내것} stopOpacity={0.04} />
                    <stop offset="100%" stopColor={견줌색.내것} stopOpacity={면투명.위} />
                  </linearGradient>
                </defs>
                <R.XAxis dataKey="date" tickFormatter={달눈금} {...가로축} />
                <R.YAxis hide domain={["dataMin", 0]} />
                {/* 차이 = 내 낙폭 − 견줄 것의 낙폭. 플러스면 내 쪽이 덜 빠졌다(오름 색) */}
                <R.Tooltip cursor={선커서} content={<견줌툴팁 날글={(d) => d.replace(/-/g, ".")}
                  줄들={[{ 키: "내것", 이름: 내이름, 색: 견줌색.내것, 글: 낙폭글 },
                         ...(벤치그림 ? [{ 키: "벤치", 이름: 벤치이름, 색: 견줌색.견줄것, 글: 낙폭글 }] : [])]}
                  차이={벤치그림 ? { 가: "내것", 나: "벤치", 색: pnlColor,
                                     글: (v) => `${v > 0 ? "+" : ""}${v.toFixed(2)}%p` } : undefined} />} />
                {바닥 != null && 바닥 < 0 && <R.ReferenceLine y={바닥} {...기준점선} />}
                <R.Area type="monotone" dataKey="내것" name="내것" stroke={견줌색.내것}
                        fill="url(#bt-dd)" strokeWidth={2} dot={false} connectNulls isAnimationActive={false} />
                {벤치그림 && (
                  <R.Area type="monotone" dataKey="벤치" name="벤치" stroke={견줌색.견줄것}
                          fill="none" strokeWidth={2} dot={false} connectNulls isAnimationActive={false} />
                )}
              </R.AreaChart>
            )}
          </차트틀>
        </Suspense>
        <그래프범례 끝={바닥 != null && 바닥 < 0 ? `가장 깊었을 때 ${낙폭글(바닥)}` : null}
          선들={[{ 이름: 내이름, 색: 견줌색.내것 },
                ...(벤치그림 ? [{ 이름: 벤치이름, 색: 견줌색.견줄것 }] : [])]} />
      </div>

      {/* ── 깊은 낙폭 순위 ──
          최대 낙폭 하나만 보면 '한 번 크게 맞았다' 는 것밖에 모른다.
          실제로 견딜 수 있는지는 **얼마나 오래 잠겨 있었나**가 더 크게
          좌우한다 — -50% 를 1년 만에 회복한 것과 -35% 로 7년을 보낸
          것은 전혀 다른 경험이다. */}
      {순위.length > 0 && (
        <div className="border-t border-border">
          <div className="px-4 py-2.5 flex items-baseline justify-between gap-2">
            <span className="text-base font-semibold text-text-primary">깊었던 순서</span>
            <span className="text-2xs text-text-dim">얼마나 오래 잠겼나까지</span>
          </div>
          {/* ── 줄마다 두 줄 ── 위: **얼마나 깊었나 · 얼마나 오래 잠겼나**(제일 중요한 둘), 아래: 고점 → 바닥 → 회복.
              예전엔 다섯 칸 표라 폰(390px)에서 회복 날짜가 화면 밖으로 밀렸다(찍어 보고 찾았다). 날짜는 '24.07.29' 로 줄인다 */}
          <ul className="border-t border-border divide-y divide-border/40" aria-label="깊었던 순서">
            {순위.map((d) => (
              <li key={d.start} className="px-4 py-2.5 flex flex-col gap-0.5">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="text-sm font-mono font-semibold tabular-nums" style={{ color: 내림 }}>{낙폭글(d.depth)}</span>
                  <span className="text-xs text-text-secondary whitespace-nowrap">
                    <span>{걸린기간(d.underwater_days)}</span>
                    {!d.end && <span className="text-accent-yellow"> +</span>}
                    <span className="text-text-dim"> 잠김</span>
                  </span>
                </div>
                <div className="text-2xs text-text-dim font-mono tabular-nums flex flex-wrap gap-x-1.5">
                  <span>고점 {짧은날(d.start)}</span><span aria-hidden>→</span>
                  <span>바닥 {짧은날(d.trough)}</span><span aria-hidden>→</span>
                  {/* 아직 못 되찾았으면 **그렇다고 적는다.** 마지막 날짜를 넣으면 회복한 것처럼 읽힌다 */}
                  <span>회복 {d.end ? 짧은날(d.end) : <span className="text-accent-yellow font-sans">아직</span>}</span>
                </div>
              </li>
            ))}
          </ul>
          {순위.some((d) => !d.end) && (
            <p className="px-4 py-2.5 text-2xs text-text-dim break-keep">
              '아직' 은 마지막 날까지 고점을 못 되찾았다는 뜻이에요. 잠긴 기간 뒤의
              <b> +</b>는 더 늘어날 수 있다는 표시예요.
            </p>
          )}
        </div>
      )}
    </Card>
  );
}
