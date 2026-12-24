/** 자산 흐름 — 돈이 어떻게 불어났나. 벤치마크와 같이 그린다. */
import { Suspense, useMemo, useState } from "react";
import { Card, 고른칩 } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors } from "@/hooks/usePnlColors";
import type { 자산배분결과 } from "@/api/stocks";
import { 그래프범례, 견줌툴팁 } from "@/components/backtest/ResultParts";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 가로축, 그래프높이, 기준점선, 끝값, 달눈금, 견줌색, 선커서, 면투명 } from "@/utils/chartTheme";
import { 눈금글, 돈, 맞춰합치기, 축설정, 로그가능 } from "./resultText";
import { 차트틀 } from "@/components/chart/LazyChartFrame";

export function 자산흐름({ r }: { r: 자산배분결과 }) {
  const [로그, set로그] = useState(false);
  const [벤치보기, set벤치보기] = useState(true);

  const 합친것 = useMemo(
    () => 맞춰합치기(r.curve, r.benchmark?.curve),
    [r.curve, r.benchmark],
  );
  const 벤치있음 = !!r.benchmark && 합친것.some((x) => x.벤치 != null);
  /* 넣은 돈 선 — 평가액이 이 선보다 위면 번 것이다. 단일 종목 그래프의 '초기자본' 선과 같은 자리 */
  const 넣은있음 = 합친것.some((x) => x.넣은 != null);
  const 쓸수있나 = 로그가능(합친것);
  /* 못 쓰는데 켜져 있으면 끈다 — 다른 실험을 불러와 값이 0 이 될 수 있다 */
  const 로그켬 = 로그 && 쓸수있나;
  const 넓음 = use넓은화면();
  const 높이 = 그래프높이.큰[넓음 ? 1 : 0];
  /* 세로축 대신 최고·최저 — 내 자산 추이·종목 상세 그래프와 같은 방식 */
  const 끝점 = useMemo(() => 끝값(합친것.map((x) => x.내것)), [합친것]);
  const 벤치이름 = r.benchmark?.name ?? "벤치마크";
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor } = usePnlColors(배색);
  const 벤치그림 = 벤치있음 && 벤치보기;
  /* 선 끝 — 점을 찍고 범례에 값을 적는다. 벤치마크는 마지막 날이 비어 있을 수 있어(휴장일이 다르다) 값이 있는 마지막 날 */
  const 마지막 = 합친것[합친것.length - 1];
  const 벤치마지막 = useMemo(() => [...합친것].reverse().find((x) => x.벤치 != null), [합친것]);
  const 줄여 = (v: number | null | undefined) => (v == null ? null : 눈금글(v, r.currency));

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <span className="text-base font-semibold text-text-primary">자산 흐름</span>
        <div className="flex items-center gap-1.5">
          {벤치있음 && (
            <고른칩 작게 고름={벤치보기} onClick={() => set벤치보기((v) => !v)}
                    ariaLabel={`${r.benchmark!.name} 같이 보기`}>
              {r.benchmark!.name}
            </고른칩>
          )}
          {/* 로그 축은 **비율로 읽는 축**이다. 30년을 선형으로 그리면
              초반 10년이 바닥에 눌려 아무것도 안 보인다 — 같은 2배가
              1,000만→2,000만이든 1억→2억이든 똑같은 높이로 보이게 한다.
              쓸 수 없을 때(값이 0 이하) 아예 안 보여 준다. */}
          {쓸수있나 && (
            <고른칩 작게 고름={로그켬} onClick={() => set로그((v) => !v)}
                    ariaLabel="로그 축">로그</고른칩>
          )}
        </div>
      </div>
      <Suspense fallback={<div style={{ height: 높이 }} className="rounded-lg bg-bg-elevated animate-pulse" />}>
        <차트틀 height={높이}>
          {(R: any) => (
            <R.AreaChart data={합친것} margin={{ top: 10, right: 4, bottom: 0, left: 4 }}>
              <defs>
                <linearGradient id="bt-alloc" x1="0" y1="0" x2="0" y2="1">
                  {/* 선과 같은 색(견줌색.내것)을 옅게 — 예전엔 선은 계열 파랑, 칠은 강조 파랑으로 따로 놀았다 */}
                  <stop offset="0%" stopColor={견줌색.내것} stopOpacity={면투명.위} />
                  <stop offset="100%" stopColor={견줌색.내것} stopOpacity={면투명.아래} />
                </linearGradient>
              </defs>
              <R.XAxis dataKey="date" tickFormatter={달눈금} {...가로축} />
              {/* 세로축은 안 그린다 — 좁은 화면에서 금액 눈금이 가로폭을 먹는다. 높이는 최고·최저 점선이 말한다 */}
              <R.YAxis hide {...축설정(로그켬)} domain={축설정(로그켬).domain ?? ["dataMin", "dataMax"]} />
              {/* 툴팁 — 날마다 두 선의 값과 **차이**(내 조합 − 벤치마크). 견줄 때 묻는 것은 '얼마나 앞섰나' 다 */}
              <R.Tooltip cursor={선커서} content={<견줌툴팁 날글={(d) => d.replace(/-/g, ".")}
                줄들={[{ 키: "내것", 이름: "내 조합", 색: 견줌색.내것, 글: (v) => 돈(v, r.currency) },
                       ...(벤치그림 ? [{ 키: "벤치", 이름: 벤치이름, 색: 견줌색.견줄것, 글: (v: number) => 돈(v, r.currency) }] : []),
                       ...(넣은있음 ? [{ 키: "넣은", 이름: "넣은 돈", 색: "var(--text-muted)", 점선: true, 글: (v: number) => 돈(v, r.currency) }] : [])]}
                차이={벤치그림 ? { 가: "내것", 나: "벤치", 색: pnlColor,
                                   글: (v) => `${v > 0 ? "+" : v < 0 ? "-" : ""}${돈(Math.abs(v), r.currency)}` } : undefined} />} />
              {끝점 && (
                <>
                  <R.ReferenceLine y={끝점.최고} {...기준점선} />
                  <R.ReferenceLine y={끝점.최저} {...기준점선} />
                </>
              )}
              <R.Area type="monotone" dataKey="내것" name="내것" stroke={견줌색.내것}
                      fill="url(#bt-alloc)" strokeWidth={2} dot={false} isAnimationActive={false} />
              {넣은있음 && (
                /* 계단 — 넣은 돈은 넣는 날에만 한 번에 는다. **Area(채움 없음)** 로 그린다 — AreaChart 는 그 안의 Line 을
                   아예 안 그린다(범례에만 있고 선이 없는 것을 화면을 찍어 보고 찾았다) */
                <R.Area type="stepAfter" dataKey="넣은" name="넣은" stroke="var(--text-muted)" strokeWidth={1.5}
                        fill="none" strokeDasharray="4 4" dot={false} isAnimationActive={false} />
              )}
              {벤치그림 && (
                /* 벤치마크는 **선만** 그린다 — 면을 두 개 겹치면 색이 섞여 어느 쪽이 위인지 알 수 없다. 내 것과 **같은
                   굵기의 실선**이다(견줌색). 예전엔 보라 점선이었는데, 보라는 파랑과 색맹에게 같은 색이라 점선 모양만이
                   둘을 갈랐고 점선은 '예상선' 처럼 읽혔다 */
                <R.Area type="monotone" dataKey="벤치" name="벤치" stroke={견줌색.견줄것}
                        fill="none" strokeWidth={2} dot={false} connectNulls isAnimationActive={false} />
              )}
              {/* 선 끝의 점 — 마지막에 누가 위인지 한눈에(범례의 끝 값과 짝) */}
              {마지막 && <R.ReferenceDot x={마지막.date} y={마지막.내것} r={4} fill={견줌색.내것}
                                       stroke="var(--bg-card)" strokeWidth={2} />}
              {벤치그림 && 벤치마지막 && <R.ReferenceDot x={벤치마지막.date} y={벤치마지막.벤치} r={4}
                                                        fill={견줌색.견줄것} stroke="var(--bg-card)" strokeWidth={2} />}
            </R.AreaChart>
          )}
        </차트틀>
      </Suspense>
      {/* 범례에 선마다 **끝 값** — 툴팁을 안 열어도 '마지막에 얼마였나' 를 나란히 본다 */}
      <그래프범례
        선들={[{ 이름: "내 조합", 색: 견줌색.내것, 값: 줄여(마지막?.내것) },
              ...(벤치그림 ? [{ 이름: 벤치이름, 색: 견줌색.견줄것, 값: 줄여(벤치마지막?.벤치) }] : []),
              ...(넣은있음 ? [{ 이름: "넣은 돈", 색: "var(--text-muted)", 점선: true, 값: 줄여(마지막?.넣은) }] : [])]} />
      {끝점 && (
        <p className="text-2xs text-text-dim text-center tabular-nums -mt-2">
          {/* 점선 두 줄은 내 조합의 최고·최저다 — 벤치마크가 그 위로 올라가도 헷갈리지 않게 이름을 붙인다 */}
          내 조합 최고 {눈금글(끝점.최고, r.currency)} · 최저 {눈금글(끝점.최저, r.currency)}
        </p>
      )}
      {로그켬 && (
        <p className="text-2xs text-text-dim break-keep -mt-1">
          로그 축이에요 — 같은 높이가 같은 <b>비율</b>이에요. 1,000만원이 2,000만원이
          되는 것과 1억이 2억이 되는 것이 같은 크기로 보여요.
        </p>
      )}
      {벤치그림 && (
        <p className="text-2xs text-text-dim break-keep -mt-1">
          {r.benchmark!.name} 선은 같은 기간·같은 납입·같은 비용으로 돌린 거예요. 그래프를 누르면 그날의 차이가 나와요.
        </p>
      )}
    </Card>
  );
}
