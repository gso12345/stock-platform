/**
 * 자산배분 백테스트 — 결과 화면.
 *
 * ── 이 화면이 지켜야 할 한 가지 ────────────────────────────
 *
 * **넣은 돈과 번 돈을 섞지 않는다.**
 *
 * 매달 넣는 사람에게 '초기 대비 몇 %' 는 새빨간 거짓말이다. 1,000만원으로
 * 시작해 8년간 매달 50만원씩 넣으면 원금만 5,800만원인데, 최종 7,000만원을
 * '초기 대비 600%' 로 적으면 수익이 열 배로 부풀려진다.
 *
 * 그래서 맨 위에 **총납입 → 최종평가액** 을 먼저 놓고, 수익률은 그
 * 아래에 둔다. 사람이 제일 먼저 보는 자리에 '내가 넣은 돈' 이 있어야
 * 뒤의 수를 제대로 읽는다.
 *
 * 연환산도 **두 개를 나란히** 적는다. 하나만 보여 주면 적립식의 핵심인
 * 그 차이가 통째로 사라진다.
 */
import { Fragment, lazy, Suspense, useMemo, useState } from "react";
import { Card, ChipTabs, 고른칩 } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors, 오름색, 내림색 } from "@/hooks/usePnlColors";
import { 짧은돈 } from "@/utils/formatters";
import type { 자산배분결과, 낙폭점, 낙폭구간 } from "@/api/stocks";
import { AlertTriangle, Bookmark, ChevronDown, Download, Info, Share2 } from "lucide-react";
import { 과와, 은는 } from "@/utils/koreanParticles";
import { csv내려받기 } from "@/utils/csv";
import { 결과CSV } from "./exportResult";
import { 달마다표 } from "./AnalysisParts";
import { 큰지표, 작은지표, 머리단추, 그래프범례, 견줌툴팁, 짧은날 } from "./ResultParts";
import { 자산마다칸, 상관칸, 롤링칸 } from "./AllocationAnalysis";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 가로축, 그래프높이, 기준점선, 끝값, 달눈금, 툴팁, 견줌색, 선커서, 면투명, 조각색, 원조각 } from "@/utils/chartTheme";

const 차트틀 = lazy(() => import("@/components/chart/ChartFrame"));

/** 세로축 눈금 — 통화에 맞는 단위로 줄인다.
 *
 *  처음에는 `${Math.round(v / 10000)}만` 하나로 끝냈는데 두 가지가 틀렸다.
 *
 *  ① **통화를 안 봤다.** 달러로 보고 있어도 '만' 이 붙는다. $10,000 이
 *     '1만' 으로 나오는데, 달러를 만 단위로 세는 사람은 없다.
 *  ② **큰 수에서 무너진다.** 축 너비가 54px 인데 '1000000000만' 같은
 *     라벨이 나와 그래프를 덮는다(실제로 찍어 보고 알았다).
 *
 *  원화는 이 저장소가 이미 쓰는 만/억/조 규칙(짧은돈)을 그대로 따른다 —
 *  화면마다 다른 규칙을 쓰면 같은 금액이 자리마다 다르게 보인다. */
export function 눈금글(v: number, 통화: "KRW" | "USD"): string {
  if (!v) return "0";
  const a = Math.abs(v);
  if (통화 === "KRW") {
    /* 짧은돈 은 조 단위에 소수 한 자리를 붙인다 — 배당 달력에서는
       그 위가 안 나오니 맞는 선택이다. 여기서는 30년 적립을 돌릴 수
       있어 더 위가 나올 수 있고, '100.0조' 는 여섯 글자라 축을 넘는다.
       그 구간만 소수를 뗀다. */
    if (a >= 99_950_000_000_000) return `${Math.round(v / 1e12)}조`;
    return 짧은돈(v);
  }
  if (a >= 1e12) return `${(v / 1e12).toFixed(1)}T`;
  if (a >= 1e9) return `${(v / 1e9).toFixed(1)}B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `${Math.round(v / 1e3)}K`;
  return String(Math.round(v));
}

/** 못 잰 값은 '—' 로 적는다.
 *
 *  서버는 잴 수 없는 것을 null 로 준다(1년 미만의 연환산 등).
 *  물음표 접근자만 쓰면 'undefined%' 가 찍힌다 — 이 저장소에서
 *  이미 같은 것을 한 번 고쳤다.
 *
 *  소수 자리는 **늘 같게** 적는다. 끝의 0 을 떼면 같은 줄에 '+7.94% · +8.1% · -20%' 가 나란히 서고, 견주는 칸에서는
 *  '-20%' 옆에 '-25.7%' 가 와서 자릿수가 어긋난다(화면을 찍어 보고 찾았다). */
function 수(v: number | null | undefined, 자리 = 2, 앞 = "", 뒤 = "") {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${앞}${v.toLocaleString("ko-KR", { minimumFractionDigits: 자리, maximumFractionDigits: 자리 })}${뒤}`;
}

/** 최대 낙폭 — 서버는 양수로 준다. 0 이면 빼기를 안 붙인다('-0.0%' 는 빠진 것처럼 읽힌다) */
function 낙폭수(v: number | null | undefined) {
  return 수(v, 1, v ? "-" : "", "%");
}

function 돈(v: number | null | undefined, 통화: "KRW" | "USD") {
  if (v == null || !Number.isFinite(v)) return "—";
  const 기호 = 통화 === "KRW" ? "₩" : "$";
  return `${기호}${Math.round(v).toLocaleString("ko-KR")}`;
}

/* ═══════════════════════════════════════════════════════════
   자산 흐름 — 로그 축과 벤치마크 겹치기
   ═══════════════════════════════════════════════════════════ */

/** 두 곡선을 **날짜로 맞춰** 한 배열로 합친다.
 *
 *  그냥 두 배열을 나란히 그리면 안 된다. 내 조합과 벤치마크는 겹치는
 *  거래일이 다를 수 있다 — 한국 자산이 섞이면 휴장일이 어긋나고, 월
 *  데이터로 재면 솎인 날이 다르다. 칸 번호로 짝지으면 2020년 값이
 *  2021년 자리에 그려지는데, 그래프는 멀쩡해 보인다.
 *
 *  내 곡선의 날짜를 기준으로 삼고, 벤치마크는 그 날에 있는 값만 얹는다.
 *  없는 날은 비워 둔다(recharts 가 알아서 잇는다). */
export function 맞춰합치기(
  내것: { date: string; value: number; invested?: number }[],
  벤치?: { date: string; value: number }[],
): { date: string; 내것: number; 벤치?: number; 넣은?: number }[] {
  const 표 = new Map((벤치 ?? []).map((x) => [x.date, x.value]));
  return 내것.map((x) => {
    const b = 표.get(x.date);
    const 칸: { date: string; 내것: number; 벤치?: number; 넣은?: number } =
      b == null ? { date: x.date, 내것: x.value } : { date: x.date, 내것: x.value, 벤치: b };
    /* 그날까지 넣은 돈 — 평가액이 이 선 위면 번 것이다(예전 응답에는 없다) */
    if (x.invested != null) 칸.넣은 = x.invested;
    return 칸;
  });
}

/** 세로축 설정 — 로그인가 아닌가.
 *
 *  차트 안에 직접 적으면 jsdom 에서는 검사할 수가 없다(recharts 가
 *  레이아웃을 안 그린다). 값을 돌려주는 함수로 빼 두면 로그를 켜고
 *  껐을 때 축이 실제로 바뀌는지 확인할 수 있다.
 *
 *  로그 축에서는 domain 을 auto 로 둬야 한다 — recharts 가 밑을 0 으로
 *  잡으면 log(0) 이라 아무것도 안 그린다. */
export function 축설정(로그켬: boolean) {
  return 로그켬
    ? { scale: "log" as const, domain: ["auto", "auto"] as const }
    : { scale: "auto" as const, domain: undefined };
}

/** 로그 축을 쓸 수 있나.
 *
 *  로그는 0 이나 음수를 못 그린다. 평가액이 0 이 되는 일은 드물지만
 *  전액 손실이면 실제로 0 이 나온다 — 그때 로그를 켜면 그래프가 통째로
 *  사라지고, 사용자는 앱이 고장 난 줄 안다. 못 쓸 때는 단추를 아예
 *  안 보여 준다. */
export function 로그가능(칸들: { 내것: number; 벤치?: number }[]): boolean {
  return 칸들.every((x) => x.내것 > 0 && (x.벤치 == null || x.벤치 > 0));
}

function 자산흐름({ r }: { r: 자산배분결과 }) {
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

/** 해마다 % — 늘 소수 둘째 자리, 플러스면 '+'. 반올림해서 0 이면 '-0.00%'·'+0.00%' 가 아니라 '0.00%' */
export const 해글 = (v: number) => {
  const 글 = v.toFixed(2);
  if (Number(글) === 0) return "0.00%";
  return `${v > 0 ? "+" : ""}${글}%`;
};

/** 낙폭 % 를 늘 소수 둘째 자리로 — 서버의 -34.0 은 그대로 적으면 '-34%' 가 되어 바로 아래 '-5.23%' 와 자릿수가 어긋난다 */
export const 낙폭글 = (v: number) => `${v.toFixed(2)}%`;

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


/* ═══════════════════════════════════════════════════════════
   주요 지표 비교 · 폭락 때
   ═══════════════════════════════════════════════════════════ */

/** 한 줄 — 이름 · 내 값 · 벤치마크 값. */
function 비교줄({ 이름, 내것, 벤것, 색 }: {
  이름: string; 내것: React.ReactNode; 벤것?: React.ReactNode; 색?: string;
}) {
  return (
    <>
      <span className="text-xs text-text-muted whitespace-nowrap">{이름}</span>
      <span className={`text-xs font-mono tabular-nums text-right font-semibold ${색 ?? "text-text-primary"}`}>
        {내것}
      </span>
      <span className="text-xs font-mono tabular-nums text-right text-text-dim">
        {벤것 ?? "—"}
      </span>
    </>
  );
}

/** 해마다의 수익률 — 벤치마크가 있으면 **해별로 나란히** 견준다.
 *
 *  ── 왜 해마다 견줘야 하나 ─────────────────────────────────
 *
 *  전체 수익률 하나로는 '언제 이겼나' 를 알 수 없다. 8년 중 6년을
 *  지고도 한 해에 몰아쳐서 총합만 이긴 조합과, 해마다 조금씩 꾸준히
 *  이긴 조합은 전혀 다른 것인데 합계는 비슷하게 나온다. 앞엣것은
 *  운이었을 수 있고 뒤엣것은 실력일 수 있다.
 *
 *  2008년·2022년 같은 하락장에서 어땠는지도 여기서만 보인다. '내 것이
 *  -35%, S&P500 이 -37%' 는 총 수익률 어디에도 안 나온다.
 *
 *  ── 어떻게 그리나 ─────────────────────────────────────────
 *
 *  내 것은 **막대**, 벤치마크는 그 위의 **점**이다. 점이 막대 끝보다
 *  왼쪽이면 내가 앞선 해, 오른쪽이면 뒤진 해 — 한눈에 읽힌다. 막대 둘을
 *  위아래로 쌓으면 길이 차이를 눈으로 재야 하는데, 같은 자 위의 점은
 *  잴 것도 없이 보인다.
 *
 *  ── 0 이 가운데 있어야 한다 ───────────────────────────────
 *
 *  점을 같은 자에 놓으려면 **0 의 자리가 있어야 한다.** 예전처럼 왼쪽
 *  끝에서 길이만 늘리면 부호가 색으로만 남는데, 그러면 -37% 점이
 *  +22% 막대보다 오른쪽에 찍혀 '더 좋아 보이는' 그림이 된다. 숫자와
 *  그림이 정반대를 말하는 셈이다.
 *
 *  0 을 가운데 두면 부호가 **자리**로 드러난다. 색 설정(초록 상승/
 *  빨강 상승)을 바꿔도, 색을 구분 못 하는 사람에게도 그대로 읽힌다.
 *
 *  ── 자 ────────────────────────────────────────────────────
 *
 *  **두 줄이 같은 자로 재야 한다.** 각자 최대에 맞춰 늘리면 -5% 와
 *  -37% 가 같은 길이로 그려져, 눈으로 보는 것과 숫자가 서로 다른 말을
 *  한다. 그래서 둘을 통틀어 제일 큰 값에 맞춘다.
 */
/** 해마다 막대에 필요한 것 — 자산배분 결과도, 단일 종목 결과(서버 _신호분석)도 이 모양이다 */
export interface 해마다자료 {
  yearly: { year: number; return: number }[];
  benchmark?: { name: string; yearly?: { year: number; return: number }[]; index_only?: boolean } | null;
}

export function 해마다칸({ r, 내이름 = "내 조합", 설명 }: {
  r: 해마다자료;
  /** 자산배분이면 '내 조합', 단일 종목이면 '내 전략' */
  내이름?: string;
  /** 막대 위의 설명 — 기본은 자산배분(넣은 돈을 빼고 잰다) */
  설명?: string;
}) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor } = usePnlColors(배색);
  const b = r.benchmark;

  /** {해: 벤치마크 수익률}. 해로 짝짓는다 — 차례로 짝지으면 한 해가
   *  비었을 때 그 뒤가 통째로 한 칸씩 밀려 엉뚱한 해와 견주게 된다. */
  const 벤해 = useMemo(() => {
    const m = new Map<number, number>();
    for (const y of b?.yearly ?? []) m.set(y.year, y.return);
    return m;
  }, [b]);

  const 견줄수있나 = 벤해.size > 0;

  /** 막대를 재는 자 — 두 줄을 통틀어 제일 큰 값. */
  const 자 = useMemo(() => {
    const 값들 = [...r.yearly.map((y) => Math.abs(y.return)),
                  ...[...벤해.values()].map((v) => Math.abs(v))];
    //: 다 0 이면 0 으로 나눈다. 최소 1%는 두어 막대가 사라지지 않게.
    return Math.max(1, ...값들);
  }, [r.yearly, 벤해]);

  /** 몇 해 중 몇 해를 앞섰나 — 표를 다 읽지 않아도 알 수 있게. */
  const 이긴해 = useMemo(() => {
    if (!견줄수있나) return null;
    let 이김 = 0, 잰해 = 0;
    for (const y of r.yearly) {
      const v = 벤해.get(y.year);
      if (v == null) continue;
      잰해 += 1;
      if (y.return > v) 이김 += 1;
    }
    return 잰해 > 0 ? { 이김, 잰해 } : null;
  }, [r.yearly, 벤해, 견줄수있나]);

  /** 값이 자 위에서 어디쯤인가 — 0 은 가운데(50%), 양 끝이 ±자. */
  const 자리 = (값: number) =>
    50 + Math.max(-1, Math.min(1, 값 / 자)) * 50;

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between gap-2 flex-wrap">
        <span className="text-base font-semibold text-text-primary">해마다</span>
        {견줄수있나 && 이긴해 && (
          /* 표를 다 읽지 않아도 되는 한 줄. **이겼다/졌다 로 말하지
             않는다** — 지난 성적이 앞으로를 뜻하지 않는데, 'X 를
             이겼어요' 는 그렇게 읽힌다. 센 것만 적는다. */
          <span className="text-2xs text-text-muted">
            {이긴해.잰해}년 중 {이긴해.이김}년은 {내이름}이 더 높았어요
          </span>
        )}
      </div>

      <p className="text-2xs text-text-dim break-keep -mt-2">
        {설명 ?? "넣은 돈의 영향을 지우고 잰 값이에요(시간가중) — 그해 시장이 준 만큼이라, 매달 넣어도 넣은 돈이 수익으로 섞이거나 늦게 넣은 돈 때문에 깎이지 않아요."}
        {" 가운데 선이 0%예요."}
        {/* '안쪽' 이 아니라 '왼쪽' — 둘 다 마이너스인 해(2008·2022)에 벤치마크가 덜 빠졌으면 점이 막대 **안쪽**에
            찍히는데 그해는 벤치마크가 높았다. 자는 왼쪽이 낮은 쪽이라 '점이 막대 끝보다 왼쪽' 이 늘 맞는다 */}
        {견줄수있나 && ` 점이 막대 끝보다 왼쪽이면 그해는 ${내이름}이 더 높았어요.`}
      </p>

      {/* 막대와 점이 뭘 뜻하는지 — 안 적으면 보고 추측하게 되고,
          추측이 반대면 결론이 통째로 뒤집힌다 */}
      {견줄수있나 && (
        <div className="flex items-center gap-3 text-2xs text-text-dim -mt-1 flex-wrap">
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-2 rounded-sm bg-text-muted opacity-60" />
            {내이름}
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-text-primary ring-2 ring-bg-card" />
            {b?.name}
          </span>
        </div>
      )}

      <div className="flex flex-col gap-1.5">
        {r.yearly.map((y) => {
          const 벤 = 벤해.get(y.year);
          const 내자리 = 자리(y.return);
          const 색 = y.return >= 0 ? 오름색(배색) : 내림색(배색);
          return (
            <div key={y.year} className="flex items-center gap-2">
              <span className="text-xs text-text-muted w-10 flex-shrink-0 tabular-nums">
                {y.year}
              </span>

              {/* 0 을 가운데 둔 자. 막대는 가운데에서 자라고,
                  벤치마크는 같은 자 위의 점으로 찍힌다. */}
              <div className="relative flex-1 min-w-0 h-4 bg-bg-elevated rounded">
                {/* 0 선 — 이게 없으면 가운데가 어디인지 알 수 없다 */}
                <div className="absolute inset-y-0 left-1/2 w-px bg-border" />
                <div
                  className="absolute inset-y-1 rounded-sm opacity-60"
                  style={{
                    left: `${Math.min(내자리, 50)}%`,
                    width: `${Math.abs(내자리 - 50)}%`,
                    backgroundColor: 색,
                  }}
                />
                {벤 != null && (
                  /* 점은 **색을 안 쓴다.** 막대와 색으로 다투면 어느
                     것이 무엇인지 헷갈리고, 부호는 이미 자리로 드러나
                     있어 색이 할 일이 없다. 테두리를 둘러 막대 위에
                     겹쳐도 보이게 한다. */
                  <div
                    className="absolute top-1/2 w-2 h-2 -translate-y-1/2 -translate-x-1/2
                               rounded-full bg-text-primary ring-2 ring-bg-card"
                    style={{ left: `${자리(벤)}%` }}
                    title={`${b?.name} ${벤 >= 0 ? "+" : ""}${벤}%`}
                  />
                )}
              </div>

              {/* 소수 둘째 자리까지 **늘 같게** — 서버의 23.0 을 그대로 적으면 '+23%' 가 '+3.62%' 와 나란히 선다 */}
              <div className="w-16 flex-shrink-0 flex flex-col gap-0.5 text-right">
                <span className={`text-xs font-mono tabular-nums ${pnlColor(y.return)}`}>
                  {해글(y.return)}
                </span>
                {벤 != null && (
                  <span className="text-2xs font-mono tabular-nums text-text-dim">
                    {해글(벤)}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* 지수는 배당이 없다. 해마다 몇 %p 씩 불리하게 나오므로,
          이 표를 읽기 전에 알아야 한다. */}
      {견줄수있나 && b?.index_only && (
        <p className="text-2xs text-text-dim break-keep">
          {은는(b.name)} 지수라 배당이 빠져 있어요. 배당까지 받은 내 조합과는
          그만큼 기준이 달라요.
        </p>
      )}
    </Card>
  );
}

/** ── 성과 ── 단일 종목 결과와 같은 모양(큰 숫자 셋 + 작은 숫자 줄). 예전엔 카드 셋(넣은 돈→최종·연환산·위험)에
 *  숫자마다 테두리 상자를 둘러 다른 메뉴와 모양이 달랐다(사용자: "디자인도 다른메뉴를 기준으로 통일시켜줘").
 *
 *  **넣은 돈은 최종 평가액 바로 아래** — 이 화면의 한 가지 원칙(맨 위 주석)을 그대로 지킨다. */
export function 성과칸({ r }: { r: 자산배분결과 }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor, gain, loss } = usePnlColors(배색);
  const 벌었나 = (r.profit ?? 0) >= 0;
  const 번색 = 벌었나 ? gain : loss;
  const 적립했나 = r.contributed > 0 && (r.curve[0]?.invested ?? r.contributed) < r.contributed;
  const 최종 = 돈(r.final_value, r.currency);
  return (
    <Card className="flex flex-col gap-4">
      <div className="flex items-baseline justify-between gap-2 flex-wrap">
        <span className="text-base font-semibold text-text-primary">성과</span>
        <span className="text-2xs text-text-dim num">{r.start_date} ~ {r.end_date} · {r.years}년</span>
      </div>
      <div className="flex flex-col gap-1">
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-xs text-text-muted">최종 평가액</span>
          <span className="text-2xs text-text-dim">{r.currency} 기준</span>
        </div>
        <span className={`${최종.length > 15 ? "text-lg" : "text-2xl"} font-bold font-mono tabular-nums text-text-primary break-all`}>
          {최종}
        </span>
        <span className="text-xs text-text-muted">
          넣은 돈 <span className="font-mono tabular-nums text-text-secondary">{돈(r.contributed, r.currency)}</span>
          {적립했나 && <span className="text-text-dim"> (초기 금액 + 추가 납입 전부)</span>}
        </span>
        {/* flex-wrap 이 없으면 금액이 길 때 옆의 퍼센트가 화면 밖으로 밀려 나간다 */}
        <span className={`flex items-baseline gap-1.5 flex-wrap text-sm font-semibold font-mono tabular-nums ${번색}`}>
          <span className="font-sans font-normal text-xs text-text-muted">수익</span>
          {(r.profit ?? 0) < 0 ? "-" : 벌었나 ? "+" : ""}{돈(r.profit == null ? null : Math.abs(r.profit), r.currency)}
          <span>({수(r.total_return, 2, 벌었나 ? "+" : "", "%")})</span>
        </span>
      </div>
      <div className="grid grid-cols-3 gap-3 pt-3 border-t border-border">
        <큰지표 이름="연환산 (TWR)" 값={수(r.twr_annual, 2, (r.twr_annual ?? 0) > 0 ? "+" : "", "%")}
          색={r.twr_annual == null ? undefined : pnlColor(r.twr_annual)} />
        <큰지표 이름="내 수익률 (IRR)" 값={수(r.irr_annual, 2, (r.irr_annual ?? 0) > 0 ? "+" : "", "%")}
          색={r.irr_annual == null ? undefined : pnlColor(r.irr_annual)} />
        <큰지표 이름="최대 낙폭" 값={낙폭수(r.mdd)} 색={r.mdd ? loss : undefined}
          밑={r.mdd_date ? `바닥 ${r.mdd_date}` : undefined} />
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-3 pt-3 border-t border-border">
        <작은지표 이름="연 변동성" 값={수(r.volatility, 1, "", "%")} />
        {/* 샤프는 '무위험으로 그냥 둬도 얻었을 것' 을 뺀 수다. 무엇을 뺐는지 안 적으면 자기 기준으로 읽는다 */}
        <작은지표 이름="샤프 비율" 값={수(r.sharpe, 2)} 밑={`무위험 ${r.risk_free_rate ?? 0}% 기준`} />
        <작은지표 이름="소티노" 값={수(r.sortino, 2)} 밑="내려간 흔들림만" />
        {/* 오른 달이 몇 달 중 몇 달인가 — 연 수익률만 보면 한 해 안의 출렁임이 사라진다 */}
        <작은지표 이름="오른 달" 값={r.total_months ? `${r.positive_months} / ${r.total_months}` : "—"} />
        {r.dividends != null && <작은지표 이름="배당 재투자" 값={돈(r.dividends, r.currency)} />}
        {/* 현금을 담아 이자를 받았을 때만 — 이자율은 아래 가정 줄에 늘 적는다 */}
        {(r.cash_interest ?? 0) > 0 && (
          <작은지표 이름="현금 이자" 값={돈(r.cash_interest, r.currency)} 밑={`연 ${r.cash_rate}%`} />
        )}
      </div>
      {/* **무엇을 가정하고 잰 수인가**를 적는다 — 가정을 감추는 것이 가정 자체보다 나쁘다 */}
      <p className="text-2xs text-text-dim break-keep">
        수익률은 <b>넣은 돈 전부</b>를 기준으로 잰 값이에요. 초기 금액만으로 재면 매달 넣은 돈이 수익으로 둔갑해요.
        TWR 은 넣은 때의 영향을 지운 값(다른 조합과 견줄 때), IRR 은 늦게 넣은 돈이 덜 굴렀다는 게 반영된 값이에요.
        낙폭은 넣은 돈을 뺀 기준이에요 · {(r.cash_rate ?? 0) > 0 ? `현금 이자 연 ${r.cash_rate}%` : "현금은 이자 없음"}.
      </p>
      {r.twr_annual == null && (
        <p className="text-2xs text-text-dim break-keep -mt-2">
          1년이 안 되는 기간은 연으로 늘리지 않아요. 짧은 성적을 연으로 부풀리면 터무니없는 수가 나와요.
        </p>
      )}
    </Card>
  );
}

/** ── 견주기 + 모든 지표 ── 예전엔 '견주기' 카드(요약 칩)와 '주요 지표' 카드(지표 칩)가 따로였다. 한 카드에 두고,
 *  견주기 넷을 먼저 · 나머지는 '지표 모두 보기' 로 편다(앱처럼 — 처음엔 요점만).
 *
 *  색이 두 가지 뜻이라 **두 칸으로 나눈다** — 견주기 줄은 '내 쪽이 나으면 오름 색'(차이로), 모든 지표 줄은
 *  '플러스면 오름 색'(값으로). 한 표에서 섞으면 같은 빨강이 두 뜻이 된다. */
export function 지표칸({ r }: { r: 자산배분결과 }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor } = usePnlColors(배색);
  const [다보기, set다보기] = useState(false);
  const b = r.benchmark;
  /* 벤치마크 자료가 내 조합보다 늦게 시작했나 — 그러면 '같은 기간' 이 아니다. 최종 평가액·연환산이 서로 다른 기간의
     수라 그대로 견주면 틀린 결론이 난다(1993년부터 잰 SPY 조합 대 2003년부터 잰 6040) */
  const 벤치짧음 = !!b?.start_date && b.start_date > r.start_date;
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between gap-2 flex-wrap">
        <span className="text-base font-semibold text-text-primary">
          {/* 조사는 이름의 받침에 맞춘다 — 'S&P500 와' 처럼 박아 두면 절반은 틀린다 */}
          {b ? `${과와(b.name)} 견주기` : "주요 지표"}
        </span>
        {/* 같은 기간·같은 납입·같은 비용으로 돌린 것이라고 말해 준다 — 기간이 다르면 그렇다고 */}
        {b && <span className="text-2xs text-text-dim">{벤치짧음 ? "같은 납입 · 기간은 다름" : "같은 기간 · 같은 납입"}</span>}
      </div>
      {b && 벤치짧음 && (
        <p className="text-2xs text-accent-yellow/90 break-keep">
          {은는(b.name)} 자료가 {b.start_date!.replace(/-/g, ".")}부터 있어서 그때부터 잰 값이에요
          {b.years != null && r.years != null && r.years - b.years >= 0.1
            ? ` — 내 조합보다 ${(r.years - b.years).toFixed(1)}년 짧아요` : ""}.
          최종 평가액·연환산은 기간이 달라 그대로 견주기 어려워요.
        </p>
      )}
      {b && (
        <div className="grid grid-cols-[1fr_1fr_1fr] gap-x-2 gap-y-1.5 items-baseline">
          <span className="text-2xs text-text-dim" />
          <span className="text-2xs text-text-muted font-medium text-right">내 조합</span>
          <span className="text-2xs text-text-dim text-right truncate">{b.name}</span>
          {([
            /* 견주는 칸에서는 금액을 **줄여서** 적는다 — 세 칸을 390px 에 나누면 20자리 수가 잘린다 */
            ["최종 평가액", 눈금글(r.final_value, r.currency), 눈금글(b.final_value, r.currency),
             (r.final_value ?? 0) - (b.final_value ?? 0)],
            ["연환산 (TWR)", 수(r.twr_annual, 2, "", "%"), 수(b.twr_annual, 2, "", "%"),
             (r.twr_annual ?? 0) - (b.twr_annual ?? 0)],
            /* 낙폭만 작을수록 좋다 — 부호를 뒤집어야 '내가 나음' 이 맞는다 */
            ["최대 낙폭", 낙폭수(r.mdd), 낙폭수(b.mdd), (b.mdd ?? 0) - (r.mdd ?? 0)],
            ["샤프", 수(r.sharpe, 2), 수(b.sharpe, 2), (r.sharpe ?? 0) - (b.sharpe ?? 0)],
          ] as [string, string, string, number][]).map(([이름, 내것, 벤것, 차]) => (
            <Fragment key={이름}>
              <span className="text-xs text-text-muted">{이름}</span>
              <span className={`text-xs font-mono tabular-nums text-right font-semibold truncate ${pnlColor(차)}`}>{내것}</span>
              <span className="text-xs font-mono tabular-nums text-right text-text-dim truncate">{벤것}</span>
            </Fragment>
          ))}
        </div>
      )}
      {b && (
        <p className="text-2xs text-text-dim break-keep">
          내 숫자가 오름 색이면 그 항목은 내 조합이 나아요. 낙폭은 작은 쪽이 나은 거예요.
        </p>
      )}
      {/* 지수는 **배당이 없다** — 토탈 리턴으로 잰 내 조합과 견주면 지수가 실제보다 나빠 보인다. 감추지 않고 적는다 */}
      {b?.index_only && r.dividends != null && (
        <p className="text-2xs text-accent-yellow/90 break-keep">
          {은는(b.name)} ETF 가 아니라 <b>지수</b>예요 — 배당이 안 들어 있어서 실제로 그 지수를 담았을 때보다 낮게 나와요.
        </p>
      )}
      {/* 견줄 것이 없으면 접을 것도 없다 — 제목(주요 지표) 바로 아래 표만 */}
      {(다보기 || !b) && <모든지표 r={r} 머리={!!b} />}
      {b && (
        <button type="button" onClick={() => set다보기((v) => !v)} aria-expanded={다보기}
          className="self-center inline-flex items-center gap-1 text-xs text-accent-blue py-1">
          {다보기 ? "접기" : "지표 모두 보기"}
          <ChevronDown size={14} className={`transition-transform ${다보기 ? "rotate-180" : ""}`} />
        </button>
      )}
    </Card>
  );
}

/** 모든 지표 — 예전 '주요 지표' 칩의 표 그대로. 색은 **값으로**(플러스면 오름 색).
 *  머리: 견주기 넷 아래에 펼 때만 줄을 긋고 '모든 지표' 라고 적는다(벤치마크가 없으면 카드 제목이 곧 이 표의 제목) */
function 모든지표({ r, 머리 }: { r: 자산배분결과; 머리: boolean }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor, loss } = usePnlColors(배색);
  const b = r.benchmark;
  const 퍼 = (v: number | null | undefined) => 수(v, 2, "", "%");

  return (
    <div data-testid="모든지표" className={`flex flex-col gap-3 ${머리 ? "pt-3 border-t border-border" : ""}`}>
      {머리 && <span className="text-xs font-semibold text-text-secondary">모든 지표</span>}
      <div className="grid grid-cols-[1fr_auto_auto] gap-x-3 gap-y-2 items-baseline">
        <span className="text-2xs text-text-dim" />
        <span className="text-2xs text-text-muted font-medium text-right">내 조합</span>
        <span className="text-2xs text-text-dim text-right truncate max-w-[6rem]">
          {b?.name ?? "—"}
        </span>

        <비교줄 이름="기간 수익률" 내것={퍼(r.total_return)} 벤것={퍼(b?.total_return)}
                색={pnlColor(r.total_return ?? 0)} />
        <비교줄 이름="연환산 (TWR)" 내것={퍼(r.twr_annual)} 벤것={퍼(b?.twr_annual)}
                색={pnlColor(r.twr_annual ?? 0)} />
        <비교줄 이름="이번 달" 내것={퍼(r.this_month)} 벤것={퍼(b?.this_month)}
                색={pnlColor(r.this_month ?? 0)} />
        <비교줄 이름="올해" 내것={퍼(r.ytd)} 벤것={퍼(b?.ytd)} 색={pnlColor(r.ytd ?? 0)} />

        <div className="col-span-3 h-px bg-border my-0.5" />

        <비교줄 이름="월 최고" 내것={퍼(r.best_month)} 벤것={퍼(b?.best_month)}
                색={pnlColor(r.best_month ?? 0)} />
        <비교줄 이름="월 최저" 내것={퍼(r.worst_month)} 벤것={퍼(b?.worst_month)}
                색={pnlColor(r.worst_month ?? 0)} />
        {/* 오른 달이 몇 달 중 몇 달인가 — 연 수익률만 보면 한 해 안의
            출렁임이 통째로 사라진다. */}
        {/* 예전 응답(공유 주소로 연 옛 결과)에는 달 수가 없다 — 'undefined / undefined' 를 찍지 않는다 */}
        <비교줄 이름="오른 달"
                내것={r.total_months ? `${r.positive_months} / ${r.total_months}` : "—"}
                벤것={b?.total_months ? `${b.positive_months} / ${b.total_months}` : undefined} />

        <div className="col-span-3 h-px bg-border my-0.5" />

        <비교줄 이름="연 변동성" 내것={퍼(r.volatility)} 벤것={퍼(b?.volatility)} />
        <비교줄 이름="최대 낙폭" 내것={낙폭수(r.mdd)} 벤것={낙폭수(b?.mdd)}
                색={loss} />
        {/* 같은 -30% 라도 2008년이었는지 작년이었는지에 따라 읽는 뜻이
            전혀 다르다. */}
        <비교줄 이름="낙폭 바닥" 내것={r.mdd_date ?? "—"} 벤것={b?.mdd_date ?? undefined} />
        <비교줄 이름="샤프" 내것={수(r.sharpe, 2)} 벤것={수(b?.sharpe, 2)} />
        {/* 샤프는 오르내림을 가리지 않는다 — 크게 오르기만 해도 '위험' 으로
            잡힌다. 소티노는 내려간 흔들림만 센다. */}
        <비교줄 이름="소티노" 내것={수(r.sortino, 2)} 벤것={수(b?.sortino, 2)} />

        <div className="col-span-3 h-px bg-border my-0.5" />

        {([["1년", r.return_1y, b?.return_1y], ["3년", r.return_3y, b?.return_3y],
           ["5년", r.return_5y, b?.return_5y]] as const).map(([이름, a, c]) => (
          <비교줄 key={이름} 이름={`최근 ${이름}`} 내것={퍼(a)} 벤것={퍼(c)}
                  색={pnlColor(a ?? 0)} />
        ))}
        {([["1년", r.std_1y, b?.std_1y], ["3년", r.std_3y, b?.std_3y],
           ["5년", r.std_5y, b?.std_5y]] as const).map(([이름, a, c]) => (
          <비교줄 key={`s${이름}`} 이름={`${이름} 표준편차`} 내것={퍼(a)} 벤것={퍼(c)} />
        ))}
      </div>

      {/* 자료가 거기까지 없으면 '—' 다. 3개월치를 '1년 수익률' 이라
          적으면 안 되므로 억지로 채우지 않는다. */}
      <p className="text-2xs text-text-dim break-keep">
        '—' 는 잴 자료가 없다는 뜻이에요 — 없는 수를 지어내지 않아요.
      </p>
    </div>
  );
}

function 폭락표({ r }: { r: 자산배분결과 }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { loss } = usePnlColors(배색);
  const 것들 = r.crises ?? [];
  if (!것들.length) return null;
  /* 벤치마크는 key 로 짝짓는다 — 차례로 짝지으면 한 구간이 비었을 때
     그 뒤가 통째로 밀려 코로나 줄에 금융위기 수가 들어간다. */
  const 벤치 = new Map((r.benchmark?.crises ?? []).map((x) => [x.key, x]));

  return (
    <Card className="p-0 overflow-hidden">
      <div className="px-4 py-3 border-b border-border">
        <span className="text-base font-semibold text-text-primary">폭락 때 어땠나</span>
        {/* '최대 낙폭 -30%' 만으로는 언제 어떤 일로 그랬는지 모른다.
            사람은 '코로나 때' 로 기억하므로, 기억에 걸리는 이름이
            붙어야 수가 읽힌다. */}
        <p className="text-2xs text-text-dim mt-0.5 break-keep">
          시장이 고점에서 바닥까지 간 구간마다, 그 구간을 지나는 동안
          제일 많이 빠졌을 때(최대 낙폭)예요.
        </p>
      </div>
      {/* 세 칸 — 언제(이름 아래 기간) · 내 조합 · 벤치마크. 예전엔 기간이 넷째 칸이라 폰에서 화면 밖으로 잘렸다 */}
      <table className="w-full text-xs">
        <thead className="bg-bg-secondary border-b border-border">
          <tr className="text-text-muted">
            <th className="text-left px-3 py-2 font-medium">언제</th>
            <th className="text-right px-3 py-2 font-medium whitespace-nowrap">내 조합</th>
            <th className="text-right px-3 py-2 font-medium max-w-[6rem] truncate">{r.benchmark?.name ?? "—"}</th>
          </tr>
        </thead>
        <tbody>
          {것들.map((x) => {
            const 벤 = 벤치.get(x.key);
            return (
              <tr key={x.key} className="border-b border-border/30 last:border-b-0">
                <td className="px-3 py-2">
                  <span className="block text-text-primary">
                    {x.name}
                    {/* 일부만 겹쳤으면 그렇다고 적는다 — 2020-02-19 부터라고 적어 놓고 3월 2일부터 쟀으면 그 차이가 곧
                        결과의 차이다 */}
                    {x.partial && <span className="text-accent-yellow text-2xs ml-1">일부</span>}
                  </span>
                  <span className="block text-2xs text-text-dim font-mono tabular-nums">
                    {x.partial ? `${짧은날(x.measured_start)} ~ ${짧은날(x.measured_end)}` : `${짧은날(x.start)} ~ ${짧은날(x.end)}`}
                  </span>
                </td>
                {/* 소수 둘째 자리로 맞춘다 — 서버의 -12.7 을 그대로 적으면 옆 줄의 -14.69% 와 자릿수가 어긋난다 */}
                <td className={`px-3 py-2 text-right font-mono font-semibold tabular-nums whitespace-nowrap ${loss}`}>
                  {낙폭글(x.mdd)}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-text-dim whitespace-nowrap">
                  {벤 == null ? "—" : 낙폭글(벤.mdd)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {것들.some((x) => x.partial) && (
        <p className="px-4 py-2.5 text-2xs text-text-dim break-keep">
          '일부' 는 그 구간에 자료가 일부만 걸쳤다는 뜻이에요 — 이름 아래 적힌 기간이
          실제로 잰 구간이에요.
        </p>
      )}
    </Card>
  );
}

/** 무엇을 어떤 비중으로 담았나.
 *
 *  결과만 보고 있으면 **무슨 조합이었는지 잊는다** — 특히 저장해 둔
 *  실험을 나중에 열었을 때 그렇다. 설정 화면으로 돌아가 확인해야 하는데,
 *  그러면 결과가 화면에서 사라진다.
 *
 *  서버가 준 비중을 그대로 쓴다. 화면에서 다시 계산하면 '동일 비중' 이나
 *  '합이 100이 아닌 입력' 을 서버와 다르게 풀 수 있고, 그러면 결과를
 *  낸 비중과 화면에 적힌 비중이 달라진다. */
/** **누구 때문에 기간이 짧아졌나.**
 *
 *  ── 무엇이 문제였나 ──────────────────────────────────────
 *
 *  모든 자산에 값이 있는 날만 잰다. 2015년에 생긴 ETF 와 1993년부터
 *  있는 지수를 같이 담으면 2015년부터만 재진다 — 그 처리 자체는 맞다.
 *  없는 쪽을 0 으로 치면 포트폴리오가 반토막 난 것처럼 보이고, 마지막
 *  값을 끌어다 쓰면 상장 전에 이미 갖고 있던 셈이 된다.
 *
 *  문제는 **말을 안 했다는 것**이다. 화면에는 '2015-01-02 ~ 2024-12-31'
 *  만 떴다. 1993년부터 재려던 사람은 왜 사라졌는지 알 수 없고, 기간을
 *  늘려도 또 같은 결과가 나오고, 무엇을 빼야 길어지는지도 모른다.
 *  '20년을 쟀다' 고 믿은 채 10년짜리 성적을 읽는 일도 생긴다.
 *
 *  ── 누구를 지목하나 ──────────────────────────────────────
 *
 *  **시작을 늦춘 자산**은 자료가 제일 늦게 시작하는 것이고, 그게 곧
 *  결과의 시작일이다. 같은 날 시작하는 자산이 둘이면 둘 다 적는다 —
 *  하나만 빼서는 기간이 안 늘어나기 때문이다.
 *
 *  끝을 앞당긴 자산도 같은 식으로 본다(상장폐지·거래정지).
 */
/** 이만큼은 '짧아졌다' 고 안 본다.
 *
 *  요청한 시작일이 주말·휴장일이면 자료는 다음 거래일부터고, 끝을 오늘로 잡으면 자료는 마지막 거래일까지다.
 *  그때마다 '모든 자산의 시세가 11-07부터라 못 쟀어요 — 빼거나 확장을 켜세요' 라고 하면 **거짓 경고**다(담은 자산을
 *  전부 범인으로 몬다. 실제로 토요일을 시작일로 돌려 보고 찾았다). 추석·설 연휴는 7일까지 쉬므로 열흘을 둔다 —
 *  10년을 재다가 열흘이 빠지는 것은 결과를 바꾸지 않는다. */
export const 봐줄날 = 10;
const 날차이 = (가: string, 나: string) => Math.abs(Date.parse(나) - Date.parse(가)) / 86_400_000;

/** 시작을 늦춘·끝을 앞당긴 자산의 이름들 — 없으면 둘 다 빈 목록(경고 상자를 그릴지도 이걸로 본다) */
export function 짧아진자산(r: 자산배분결과): { 늦게시작: string[]; 일찍끝남: string[] } {
  const 범위 = r.asset_range;
  if (!범위) return { 늦게시작: [], 일찍끝남: [] };

  const 이름 = (심볼: string) =>
    (r.assets ?? []).find((a) => a.symbol === 심볼)?.name || 심볼;

  /** 그 날짜에 걸린 자산들 — 같은 날이면 다 적는다 */
  const 걸린것 = (뽑기: "first" | "last", 날: string) =>
    Object.entries(범위)
      .filter(([, v]) => v[뽑기] === 날)
      .map(([심볼]) => 이름(심볼));

  //: 요청보다 늦게 시작했나 / 일찍 끝났나
  const 늦게시작 = r.requested_start && r.start_date > r.requested_start
    && 날차이(r.requested_start, r.start_date) > 봐줄날
    ? 걸린것("first", r.start_date) : [];
  const 일찍끝남 = r.requested_end && r.end_date < r.requested_end
    && 날차이(r.end_date, r.requested_end) > 봐줄날
    ? 걸린것("last", r.end_date) : [];

  return { 늦게시작, 일찍끝남 };
}

/** 결과 아래 안내 한 칸 — 경고면 노란 상자와 느낌표, 아니면 흐린 상자와 i */
function 안내상자({ 경고 = false, children }: { 경고?: boolean; children: React.ReactNode }) {
  return (
    <div className={`flex items-start gap-2 rounded-xl px-3 py-2.5 ${경고
      ? "bg-accent-yellow/10 border border-accent-yellow/25" : "bg-bg-elevated/60"}`}
         role={경고 ? "note" : undefined}>
      {경고
        ? <AlertTriangle size={14} aria-hidden className="text-accent-yellow flex-shrink-0 mt-0.5" />
        : <Info size={14} aria-hidden className="text-text-dim flex-shrink-0 mt-0.5" />}
      <div className="flex-1 min-w-0 flex flex-col gap-1">{children}</div>
    </div>
  );
}

function 기간이짧아진이유({ r }: { r: 자산배분결과 }) {
  const { 늦게시작, 일찍끝남 } = 짧아진자산(r);
  if (!늦게시작.length && !일찍끝남.length) return null;

  return (
    <p className="text-xs text-text-secondary break-keep">
      {늦게시작.length > 0 && (
        <>
          <b className="text-text-primary">{늦게시작.join(" · ")}</b>의 시세가 {r.start_date}부터라
          그 앞은 못 쟀어요{r.requested_start && ` (${r.requested_start}부터 요청)`}.
          {" "}그 자산을 빼거나, ETF라면 ‘확장’을 켜면 더 길게 잴 수 있어요.
        </>
      )}
      {늦게시작.length > 0 && 일찍끝남.length > 0 && <br />}
      {일찍끝남.length > 0 && (
        <>
          <b className="text-text-primary">{일찍끝남.join(" · ")}</b>의 시세가 {r.end_date}까지라
          그 뒤는 못 쟀어요{r.requested_end && ` (${r.requested_end}까지 요청)`}.
        </>
      )}
    </p>
  );
}

function 담은자산({ r }: { r: 자산배분결과 }) {
  const 것들 = r.assets ?? [];
  if (!것들.length) return null;
  /* 서버는 비율(0.6)로 준다 — 합으로 나눈 값이다. 퍼센트로 보여 준다. */
  const 합 = 것들.reduce((a, x) => a + (Number(x.weight) || 0), 0);
  const 조각들 = 것들.map((a, i) => ({
    key: `${a.market}:${a.symbol}`,
    name: a.name || a.symbol,
    몫: 합 > 0 ? (Number(a.weight) || 0) / 합 * 100 : 0,
    색: 조각색(i, 것들.length),
  }));
  /* 비중 0 인 자산은 원에 안 그린다 — 빈 조각은 선 하나로 남아 헷갈린다 */
  const 그릴것 = 조각들.filter((x) => x.몫 > 0);
  const 넓음 = use넓은화면();
  const 원높이 = 넓음 ? 220 : 180;
  return (
    <Card className="flex flex-col gap-3">
      <span className="text-base font-semibold text-text-primary">담은 자산</span>
      {/* 내 자산 화면과 같은 모양 — 원그래프 옆에 색 점과 비중 */}
      <div className="flex flex-col sm:flex-row gap-3 sm:gap-4 items-center sm:items-start">
        <div className="flex-shrink-0 w-full sm:w-44 lg:w-56" data-testid="담은자산-원">
          <Suspense fallback={<div style={{ height: 원높이 }} />}>
            <차트틀 height={원높이}>
              {(R: any) => (
                <R.PieChart>
                  <R.Pie data={그릴것} dataKey="몫" nameKey="name"
                         cx="50%" cy="50%" outerRadius={넓음 ? 92 : 72} innerRadius={넓음 ? 40 : 30}
                         {...원조각}>
                    {그릴것.map((x) => <R.Cell key={x.key} fill={x.색} />)}
                  </R.Pie>
                  <R.Tooltip {...툴팁} itemStyle={{ color: "var(--text-primary)" }} formatter={(v: number, n: string) => [`${v.toFixed(1)}%`, n]} />
                </R.PieChart>
              )}
            </차트틀>
          </Suspense>
        </div>
        <div className="flex-1 min-w-0 w-full self-center flex flex-col gap-1.5">
          {조각들.map((x) => (
            <div key={x.key} className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: x.색 }} />
              <span className="text-xs text-text-primary truncate flex-1 min-w-0">{x.name}</span>
              <div className="w-16 h-1.5 bg-bg-elevated rounded-full overflow-hidden flex-shrink-0 hidden sm:block">
                <div className="h-full rounded-full" style={{ width: `${Math.min(x.몫, 100)}%`, background: x.색 }} />
              </div>
              <span className="text-xs font-mono tabular-nums text-text-secondary w-12 text-right flex-shrink-0">
                {x.몫.toFixed(1)}%
              </span>
            </div>
          ))}
        </div>
      </div>
      {/* 실제로 계산에 쓴 비중이라고 말해 준다 — '동일 비중' 을 골랐으면
          내가 적은 수와 다를 수 있다. */}
      <p className="text-2xs text-text-dim break-keep">
        계산에 실제로 쓴 비중이에요.
      </p>
    </Card>
  );
}

export default function 자산배분결과화면({ r, 공유하기, 저장하기 }: {
  r: 자산배분결과;
  /** 결과 머리의 공유 단추 — 설정을 주소에 실어 보낸다(있을 때만 그린다) */
  공유하기?: () => void;
  /** 결과 머리의 저장 단추 — 이름을 묻는 창은 부르는 쪽(자산배분탭)이 연다. 예전엔 저장이 설정 칸에만 있어서
   *  결과가 나와 설정이 접히면 저장할 길이 안 보였다(사용자: "결과나오면 저장을 어떻게해") */
  저장하기?: () => void;
}) {
  /* 결과를 넷으로 나눠 본다 — 단일 종목 결과와 **같은 순서**(요약·낙폭·기간별 + 그 화면만의 하나).
     예전엔 수익률·낙폭·지표·세부였고, '수익률' 칩 하나에 카드가 일곱 개라 폰에서 2,300px 을 내려야 했다 */
  const [보기, set보기] = useState("요약");
  const 짧은 = 짧아진자산(r);
  const 짧아짐 = 짧은.늦게시작.length > 0 || 짧은.일찍끝남.length > 0;
  const 이음 = Object.keys(r.extended_from ?? {}).length > 0;

  return (
    <div className="flex flex-col gap-4">
      {/* 서버가 무엇을 못 했는지 **먼저** 알린다.
          자산 하나를 조용히 빼고 계산하면 사용자는 다 담은 줄 알고
          덜 담긴 결과를 본다 — 백테스트에서 가장 나쁜 실패다 */}
      {(r.skipped.length > 0 || r.fx_skipped.length > 0) && (
        <Card className="flex flex-col gap-1 border-accent-yellow/40">
          <span className="text-sm font-semibold text-accent-yellow">일부 자산을 빼고 계산했어요</span>
          {r.skipped.length > 0 && (
            <span className="text-xs text-text-muted break-keep">
              시세를 못 받음: {r.skipped.join(", ")}
            </span>
          )}
          {r.fx_skipped.length > 0 && (
            <span className="text-xs text-text-muted break-keep">
              환율을 못 맞춤: {r.fx_skipped.join(", ")}
            </span>
          )}
        </Card>
      )}

      {/* ── 탭 ── 요약(얼마나 벌었나) · 낙폭(얼마나 아팠나) · 기간별(언제 벌고 잃었나) · 자산(누가 벌었나·같이
          움직였나). **경고는 탭 밖에 둔다** — 자산 하나를 빼고 계산한 사실이 탭 안에 숨으면, 그 탭을 안 연 사람은
          덜 담긴 결과를 온전한 것으로 읽는다. 칩 줄 오른쪽 끝에 저장·공유·CSV(단일 종목 결과와 같은 자리) */}
      <div className="flex items-center gap-1">
        <ChipTabs
          ariaLabel="결과 보기"
          idPrefix="결과"
          className="flex-1 min-w-0"
          tabs={[{ id: "요약", label: "요약" }, { id: "낙폭", label: "낙폭" },
                 { id: "기간별", label: "기간별" }, { id: "자산", label: "자산" }]}
          active={보기}
          onChange={set보기}
        />
        {저장하기 && <머리단추 이름="결과 저장" 누르기={저장하기}><Bookmark size={16} /></머리단추>}
        {공유하기 && <머리단추 이름="결과 공유" 누르기={공유하기}><Share2 size={16} /></머리단추>}
        {/* 엑셀에서 더 보고 싶은 사람을 위해. 화면의 숫자를 그대로 옮긴다 */}
        <머리단추 이름="CSV로 내보내기"
          누르기={() => csv내려받기(`자산배분_${r.start_date}_${r.end_date}.csv`, 결과CSV(r))}>
          <Download size={16} />
        </머리단추>
      </div>

      {/* 탭 내용은 한 칸 — 고른 탭의 것만 그린다(칩이 이 칸을 가리킨다) */}
      <div role="tabpanel" id="결과-panel" aria-labelledby={`결과-tab-${보기}`} className="flex flex-col gap-4">
        {보기 === "요약" && (<>
          <성과칸 r={r} />
          <지표칸 r={r} />
          {r.curve.length > 1 && <자산흐름 r={r} />}
        </>)}
        {보기 === "낙폭" && (<>
          {(r.drawdown?.length ?? 0) > 1 && <낙폭칸 r={r} />}
          <폭락표 r={r} />
        </>)}
        {보기 === "기간별" && (<>
          {/* 해마다(벤치마크가 있으면 해별로 나란히) · 달마다 · 언제 샀느냐에 따라 */}
          {r.yearly.length > 0 && <해마다칸 r={r} />}
          {(r.monthly?.length ?? 0) > 0 && <달마다표 monthly={r.monthly} yearly={r.yearly} />}
          <롤링칸 r={r} />
        </>)}
        {보기 === "자산" && (<>
          {/* 자산마다(비중·성적·번 돈) — 예전 응답(공유 주소로 연 옛 결과)에는 없으니 그때는 비중 원만 */}
          {(r.asset_stats?.length ?? 0) > 0 ? <자산마다칸 r={r} /> : <담은자산 r={r} />}
          <상관칸 r={r} />
        </>)}
      </div>

      {/* ── 무엇을 넣고 무엇을 뺐는지 ── **탭 밖에 둔다** ──

          이건 결과의 각주가 아니라 **보고 있는 숫자의 조건**이다.
          수수료를 안 넣고 잰 수익률을 '세부' 탭에 숨기면, 그 탭을 안 연
          사람은 수수료가 반영된 수로 읽는다. 월 데이터로 재서 낙폭이
          작게 나온 것도 마찬가지다.

          탭으로 나눈 것은 카드가 많아서지, 감추려는 것이 아니다. */}
      {/* 경고(노란 상자 + 느낌표)와 참고(흐린 상자 + i). 예전엔 노란 글자만 덩그러니 있어 결과의 일부인지 안내인지
          갈리지 않았다. 색만으로 말하지 않는다 — 아이콘이 같이 있다 */}
      <div className="flex flex-col gap-2">
        {(짧아짐 || 이음) && (
          <안내상자 경고>
            <기간이짧아진이유 r={r} />
            {/* 지수로 이은 구간이 있으면 **반드시** 말한다.
                조용히 이으면 사용자는 1980년치 SPY 자료가 있는 줄 안다 */}
            {이음 && (
              <p className="text-xs text-text-secondary break-keep">
                {Object.entries(r.extended_from).map(([s, d]) => `${은는(s)} ${d}`).join(", ")}부터
                지수로 이었어요. 그 구간은 <b className="text-text-primary">배당과 운용보수가 빠진 지수</b>라
                실제 ETF와 조금 달라요.
              </p>
            )}
          </안내상자>
        )}
        <안내상자>
          {r.costs_included ? (
            <p className="text-2xs text-text-dim break-keep">
              거래비용 {r.cost_rate != null ? `${+(r.cost_rate * 100).toFixed(3)}%` : ""} 반영 —
              모두 {돈(r.costs, r.currency)}를 수수료로 냈어요. 살 때도 팔 때도 매겼어요.
            </p>
          ) : (
            <p className="text-2xs text-text-dim break-keep">
              수수료·세금·슬리피지는 반영하지 않았어요. 실제 성과는 이보다 조금 낮아요 —
              설정에서 거래비용을 고르면 넣어 드려요.
            </p>
          )}
        </안내상자>
      </div>
    </div>
  );
}
