/**
 * 종목 흐름 — 이 종목이 얼마나 움직였나.
 *
 * ── 왜 만들었나 ──
 *
 * 종목 상세를 열면 캔들 차트가 먼저 나왔다. 캔들은 잘 쓰면 많은 것을
 * 말하지만, 대부분은 그 화면에서 **'얼마나 올랐나'** 하나를 보러 온다.
 * 그걸 알려면 캔들에서 첫 봉과 마지막 봉을 눈으로 찾아 암산해야 했다.
 * 봉 종류·캔들/라인/영역·LOG 같은 컨트롤이 차트보다 먼저 나오는 것도
 * 같은 문제다 — 고를 것이 많다는 건 아직 아무것도 안 보여 줬다는 뜻이다.
 *
 * 내 자산의 자산 흐름은 그 답을 먼저 크게 말한다. 여기도 같게 만든다.
 * 앱 안에서 같은 모양의 그래프가 같은 방식으로 읽히는 편이, 화면마다
 * 다른 규칙을 익히게 하는 것보다 낫다.
 *
 * 캔들이 필요 없어진 것은 아니다. '자세히' 를 누르면 그대로 나온다.
 *
 * ── 자산 흐름과 무엇을 나눠 쓰나 ──
 *
 * 기간 칩·퍼센트 표기·최고최저 계산은 AssetHistory 에서 그대로 들여온다.
 * 두 벌로 두면 언젠가 한쪽만 고쳐져서, 같아 보이는 두 그래프가 다른
 * 규칙으로 그려진다.
 *
 * ── 그림은 SVG 로 직접 ──
 * 선 하나와 옅은 면, 점선 둘이 전부인데 그래프 묶음(recharts, 압축해도 134KB)을 받아야 그려졌다. 종목 상세를 열면
 * 가장 먼저 보이는 그림이라, 그 묶음이 다 올 때까지 첫 그림이 늦었다(점검). 같은 모양을 SVG 로 그린다 — 모양·
 * 색·툴팁·최고최저 점선은 예전 그대로다.
 */
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { stocksApi } from "@/api/stocks";
import { 차트자리, 차트빈자리 } from "@/components/chart/ChartState";
import { 그래프글자, 기준점선, 면투명 } from "@/utils/chartTheme";
import { 선줄이기, 흐름점상한 } from "@/utils/downsampleLine";
import { use저장된값 } from "@/hooks/useSaved";
import { 못불러옴 } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors, 오름색, 내림색 } from "@/hooks/usePnlColors";
import { 퍼센트글, 최고최저 } from "@/components/portfolio/historySeries";
import { 빌때재촉 } from "@/utils/refetch";
import type { OHLCV } from "@/types";

/** 칩 하나 — 기간·간격은 서버에 그대로 묻는 값, 일수는 화면에서 자를 길이 */
export interface 기간항목 { id: string; label: string; 일수: number; 기간: string; 간격: string }

/** 봉을 어디서 받나 — 안 주면 종목(stocksApi). 지수 상세는 지수 길로 받는다 */
export interface 흐름원천 {
  /** react-query 열쇠 — 같은 봉을 받는 다른 화면과 같은 열쇠를 써야 두 번 안 묻는다 */
  열쇠: (기간: string, 간격: string) => readonly unknown[];
  받기: (기간: string, 간격: string) => Promise<OHLCV[]>;
}

/**
 * 기간 칩.
 *
 * 자산 흐름의 기간표(1개월·3개월·1년·올해·전체)를 그대로 쓰고 있었다.
 * 그런데 종목 차트에서 보고 싶은 기간은 다르다 — 오늘 하루가 어땠는지,
 * 몇 해에 걸쳐 어떤 자리에 와 있는지. 그래서 여기만 따로 둔다.
 *
 * '올해' 는 뺐다. 서버가 모르는 값이라(yfinance PERIOD_MAP 에 ytd 가
 * 없다) 1년치를 받아 화면에서 자르는 특례가 필요했는데, 3년·10년이
 * 들어오면서 칩이 여덟 개가 된다. 자를 게 아니라 줄일 자리다.
 */
export const 기간표 = [
  /* 1일은 일봉으로는 점이 하나뿐이라 선이 안 그려진다. 5분봉을 받는다 */
  { id: "1일",   label: "1일",   일수: 1,      기간: "1d",  간격: "5m" },
  { id: "1개월", label: "1개월", 일수: 30,     기간: "1mo", 간격: "1d" },
  { id: "3개월", label: "3개월", 일수: 90,     기간: "3mo", 간격: "1d" },
  { id: "1년",   label: "1년",   일수: 365,    기간: "1y",  간격: "1d" },
  { id: "3년",   label: "3년",   일수: 1095,   기간: "3y",  간격: "1d" },
  /* 10년·전체는 주봉·월봉 — 일봉 전체는 미국 대형주면 1만 줄(약 1MB)인데 모양만 보는 그래프에 다 그릴 수 없어
     어차피 줄여(LTTB) 그렸다(점검: 응답 80~95% 줄어든다). 지수 칩(지수기간표)과 같은 규칙이다 */
  { id: "10년",  label: "10년",  일수: 3650,   기간: "10y", 간격: "1wk" },
  { id: "전체",  label: "전체",  일수: 36500,  기간: "max", 간격: "1mo" },
] as const;

export type 기간id = (typeof 기간표)[number]["id"];

/**
 * 지수 칩 — 지수 길(/dashboard/index/{이름}/ohlcv)이 받는 기간·간격만 쓴다(사용자: "대시보드 지수도 간단한 차트가
 * 가능하도록"). 지수 길은 분봉을 안 받아 '1일' 이 없고(오늘 움직임은 위 현재값이 말한다), 3년(3y)도 안 받아 5년을
 * 받아 3년만 쓴다. 10년·전체는 주·월봉 — 일봉 전체는 S&P 500 이면 2만 5천 점이라 모양만 보는 그래프에는 너무 많다
 */
export const 지수기간표: readonly 기간항목[] = [
  { id: "1개월", label: "1개월", 일수: 30,    기간: "1mo", 간격: "1d" },
  { id: "3개월", label: "3개월", 일수: 90,    기간: "3mo", 간격: "1d" },
  { id: "1년",   label: "1년",   일수: 365,   기간: "1y",  간격: "1d" },
  { id: "3년",   label: "3년",   일수: 1095,  기간: "5y",  간격: "1d" },
  { id: "10년",  label: "10년",  일수: 3650,  기간: "10y", 간격: "1wk" },
  { id: "전체",  label: "전체",  일수: 36500, 기간: "max", 간격: "1mo" },
];

/** 분봉인가 — '5m'·'15m' 따위. 주봉(1wk)·월봉(1mo)은 분봉이 아니다(날짜만 남긴다) */
export const 분봉인가 = (간격: string) => /^\d+m$/.test(간격);

/** 축 라벨. 일봉은 "8/26", 분봉은 "09:30" — 하루치인데 날짜만 적으면
 *  모든 눈금이 같은 글자가 된다 */
export function 짧은날(day: string): string {
  const 시각 = day.match(/[T ](\d{2}:\d{2})/);
  if (시각) return 시각[1];
  const [, m, d] = day.split("-");
  return m && d ? `${Number(m)}/${Number(d)}` : day;
}

export interface 흐름점 { day: string; close: number; 수익: number }

/**
 * 봉을 '첫날 대비 %' 로 바꾼다.
 *
 * 값(원·달러)이 아니라 %로 그리는 이유는 자산 흐름과 같다 — 세로축을
 * 숨겼기 때문에 값 자체는 어차피 안 보이고, 보이는 것은 모양뿐이다.
 * 그 모양을 읽을 자를 하나로 맞춘다.
 *
 * 기간 안에 값이 하나뿐이면 선이 안 그려진다. 그때는 빈 배열을 준다 —
 * 점 하나짜리 선은 그리면 고장으로 보인다.
 */
export function 흐름만들기(봉들: OHLCV[] | undefined, 일수: number, 분봉 = false, 기준값?: number | null): 흐름점[] {
  const 자를날 = new Date();
  자를날.setDate(자를날.getDate() - 일수);
  const 기준 = 자를날.toISOString().slice(0, 10);

  /* 분봉은 하루 안에 봉이 수십 개다. 날짜만 남기면 전부 같은 값이
     되어 점이 하나로 뭉친다 — 1일 칩이 빈 화면이 되는 이유가 그것이다 */
  const 자르기 = (d: unknown) => (분봉 ? String(d) : String(d).slice(0, 10));

  const 쓸것 = (봉들 ?? [])
    .filter((b) => b?.date && Number.isFinite(b.close) && b.close > 0)
    .map((b) => ({ day: 자르기(b.date), close: b.close }))
    .sort((a, b) => a.day.localeCompare(b.day));

  /* 받아 온 것이 고른 기간보다 짧으면 있는 대로 다 보여 준다. 잘라서
     둘 이하가 되면 '기간을 늘렸는데 선이 사라졌다' 가 된다 */
  const 자른것 = 쓸것.filter((b) => b.day.slice(0, 10) >= 기준);
  const 최종 = 자른것.length >= 2 ? 자른것 : 쓸것;
  if (최종.length < 2) return [];

  /* 기준 — 보통은 기간의 첫 값. '1일' 은 전일 종가를 준다: 첫 5분봉에 견주면 오늘 시가의 갭이 빠져, 머리의 등락률
     (전일 종가 대비)과 다른 숫자가 됐다(점검) */
  const 처음 = 기준값 != null && Number.isFinite(기준값) && 기준값 > 0 ? 기준값 : 최종[0].close;
  return 최종.map((b) => ({ ...b, 수익: ((b.close - 처음) / 처음) * 100 }));
}

/** 가로축 눈금으로 쓸 점 — 끝 둘과 그 사이를 고르게, 점이 적으면 있는 만큼 */
export function 눈금자리(개수: number, 칸수 = 4): number[] {
  if (개수 <= 0) return [];
  if (개수 <= 칸수) return Array.from({ length: 개수 }, (_, i) => i);
  return Array.from({ length: 칸수 }, (_, i) => Math.round((i * (개수 - 1)) / (칸수 - 1)));
}

/** SVG 좌표 — 선·면 경로와 값 → y. 값이 모두 같으면 위아래로 1 씩 벌려 가운데에 긋는다 */
export function 흐름좌표(값들: number[], 넓이: number, 높이: number, 여백 = { 위: 10, 아래: 22, 좌: 4, 우: 4 }, 꼭넣을값: number[] = []) {
  const n = 값들.length;
  let 아래값 = Math.min(...값들, ...꼭넣을값);
  let 위값 = Math.max(...값들, ...꼭넣을값);
  if (!(위값 - 아래값 > 1e-9)) { 위값 += 1; 아래값 -= 1; }
  const 그릴넓이 = Math.max(1, 넓이 - 여백.좌 - 여백.우);
  const 바닥 = 높이 - 여백.아래;
  const x = (i: number) => 여백.좌 + (n <= 1 ? 그릴넓이 / 2 : (i / (n - 1)) * 그릴넓이);
  const y = (v: number) => 여백.위 + (1 - (v - 아래값) / (위값 - 아래값)) * (바닥 - 여백.위);
  const 선 = 값들.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const 면 = n ? `${선}L${x(n - 1).toFixed(1)},${바닥}L${x(0).toFixed(1)},${바닥}Z` : "";
  /** 화면 x(그림 안 좌표) → 가장 가까운 점의 차례 */
  const 차례 = (px: number) => (n <= 1 ? 0 : Math.max(0, Math.min(n - 1, Math.round(((px - 여백.좌) / 그릴넓이) * (n - 1)))));
  return { x, y, 선, 면, 바닥, 차례 };
}

/** 흐름 그림 — 선 하나·옅은 면·최고최저 점선·가리키면 그날 값. SVG 로 직접 그린다(위 머리 주석) */
function 흐름그림({ 점들, 높이, 선색, 칠id, 최고, 최저, 기준선, 값글, 설명, 흐림 }: {
  점들: 흐름점[];
  높이: number;
  선색: string;
  칠id: string;
  최고?: number;
  최저?: number;
  /** 0% 에 그을 줄 — '1일' 의 전일 종가 */
  기준선?: boolean;
  값글: (v: number) => string;
  설명: string;
  흐림?: boolean;
}) {
  const 칸 = useRef<HTMLDivElement>(null);
  const [넓이, set넓이] = useState(0);
  const [가리킴, set가리킴] = useState<number | null>(null);
  /* 넓이를 재서 그린다 — viewBox 로 늘리면 선 굵기까지 늘어난다 */
  useLayoutEffect(() => {
    const 재기 = () => set넓이(Math.floor(칸.current?.getBoundingClientRect().width ?? 0));
    재기();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(재기) : null;
    if (ro && 칸.current) ro.observe(칸.current);
    window.addEventListener("resize", 재기);
    return () => { ro?.disconnect(); window.removeEventListener("resize", 재기); };
  }, []);

  const 그릴넓이 = 넓이 > 0 ? 넓이 : 320;
  const 꼭넣을 = 기준선 ? [0] : [];
  const 좌표 = useMemo(() => 흐름좌표(점들.map((p) => p.수익), 그릴넓이, 높이, undefined, 꼭넣을),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [점들, 그릴넓이, 높이, 기준선]);
  const 눈금 = 눈금자리(점들.length);
  const 고른점 = 가리킴 != null ? 점들[가리킴] : null;

  const 가리키기 = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    set가리킴(좌표.차례(e.clientX - r.left));
  };

  return (
    <div ref={칸} className="relative w-full" style={{ height: 높이, opacity: 흐림 ? 0.55 : 1 }}
         role="img" aria-label={설명} aria-busy={흐림 || undefined}>
      <svg width={그릴넓이} height={높이} className="block touch-pan-y select-none" aria-hidden
           data-testid="흐름그림" data-points={점들.length}
           onPointerMove={가리키기} onPointerDown={가리키기} onPointerLeave={() => set가리킴(null)}>
        <defs>
          <linearGradient id={칠id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%"   stopColor={선색} stopOpacity={면투명.위} />
            <stop offset="100%" stopColor={선색} stopOpacity={면투명.아래} />
          </linearGradient>
        </defs>
        {/* ── 최고·최저 ── 눈금이 하나도 없어서, 선이 오르내리는 모양은 보여도 **얼마나** 오르내렸는지는 안 보였다.
            두 줄만 그으면 그 사이가 곧 눈금이 된다 */}
        {[최고, 최저].map((v, i) => v == null ? null : (
          <line key={i} data-testid="기준선" data-y={v.toFixed(2)}
                x1={0} x2={그릴넓이} y1={좌표.y(v)} y2={좌표.y(v)}
                stroke={기준점선.stroke} strokeDasharray={기준점선.strokeDasharray} strokeWidth={기준점선.strokeWidth} />
        ))}
        {기준선 && (
          <line data-testid="전일선" x1={0} x2={그릴넓이} y1={좌표.y(0)} y2={좌표.y(0)}
                stroke="var(--text-muted)" strokeDasharray="4 3" strokeWidth={1} />
        )}
        <path d={좌표.면} fill={`url(#${칠id})`} stroke="none" />
        <path d={좌표.선} fill="none" stroke={선색} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"
              data-testid="흐름선" data-stroke={선색} />
        {/* 가로축 — 흐린 글자, 축선·눈금선 없이(예전 recharts 의 가로축과 같은 모양) */}
        {눈금.map((i, k) => (
          <text key={i} x={좌표.x(i)} y={높이 - 6} fill="var(--text-dim)" style={{ fontSize: 그래프글자.눈금 }}
                textAnchor={k === 0 ? "start" : k === 눈금.length - 1 ? "end" : "middle"}>
            {짧은날(점들[i].day)}
          </text>
        ))}
        {고른점 && (
          <>
            <line x1={좌표.x(가리킴!)} x2={좌표.x(가리킴!)} y1={0} y2={좌표.바닥} stroke="var(--text-dim)" strokeWidth={1} />
            <circle cx={좌표.x(가리킴!)} cy={좌표.y(고른점.수익)} r={4} fill={선색} stroke="var(--bg-card)" strokeWidth={2} />
          </>
        )}
      </svg>
      {/* 가리킨 날 — %만 적으면 그날 얼마였는지가 사라진다. 둘 다 적는다 */}
      {고른점 && (
        <div className="pointer-events-none absolute top-1 z-10 rounded-[10px] border border-border bg-bg-card px-2.5 py-1.5 shadow-float"
             style={{ left: Math.min(Math.max(좌표.x(가리킴!) - 70, 0), Math.max(0, 그릴넓이 - 150)), fontSize: 그래프글자.툴팁 }}
             data-testid="흐름툴팁">
          <div className="text-text-muted">{고른점.day.replace("T", " ").slice(0, 16)}</div>
          <div className="text-text-primary font-mono tabular-nums">{퍼센트글(고른점.수익)} · {값글(고른점.close)}</div>
        </div>
      )}
    </div>
  );
}

export default function PriceTrend({
  market = "", symbol = "", 원천, 기간들 = 기간표, 통화 = "KRW", 자세히, height = 400, 기억열쇠 = "흐름기간:종목", 이름,
  기준값, 환율,
}: {
  market?: string;
  symbol?: string;
  /** 종목이 아닌 것(지수)의 봉 — 주면 market·symbol 대신 이것으로 받는다 */
  원천?: 흐름원천;
  /** 기간 칩 — 기본은 종목 칩(기간표). 지수는 지수기간표 */
  기간들?: readonly 기간항목[];
  /** 값을 어떻게 적을까 — 툴팁과 최고·최저 줄에 쓴다. PT 는 지수 포인트(단위 없이 소수 둘째 자리) */
  통화?: "KRW" | "USD" | "PT";
  /** '자세히' 를 눌렀을 때. 안 주면 그 버튼을 안 그린다 */
  자세히?: () => void;
  /** 그래프 높이. 자세히 차트와 같은 값을 받아야 오갈 때 화면이 안 튄다 */
  height?: number;
  /** 고른 기간을 이 기기에 남겨 둘 칸 — 종목·지수가 따로 기억한다 */
  기억열쇠?: string;
  /** 화면 읽기가 그래프 대신 읽을 설명의 앞머리(종목·지수 이름) */
  이름?: string;
  /** 전일 종가 — '1일'(분봉)의 수익을 이것과 견준다. 머리의 등락률과 같은 기준이다 */
  기준값?: number;
  /** 해외 종목을 원화로 볼 때의 원/달러 — 값(툴팁·현재가)에 곱한다. %는 그대로 */
  환율?: number;
}) {
  const [고른기간, set고른기간] = use저장된값<string>(기억열쇠, "3개월");
  /* 오름·내림 색은 설정을 따른다(초록/빨강 · 빨강/파랑). 이 그래프만 안 따르면 같은 화면 안에서 빨강의 뜻이 둘이 된다 */
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor } = usePnlColors(배색);
  const 오름 = 오름색(배색);
  const 내림 = 내림색(배색);

  const 기간 = 기간들.find((g) => g.id === 고른기간) ?? 기간들.find((g) => g.id === "3개월") ?? 기간들[0];
  const 일수 = 기간.일수;
  /* 예전엔 '1d 가 아니면 분봉' 이었다 — 지수 칩의 주봉(1wk)·월봉(1mo)이 분봉으로 셈해졌다 */
  const 분봉 = 분봉인가(기간.간격);
  /* 전일 종가와 견주는 것은 하루치(분봉)일 때만 — 몇 달짜리는 그 기간의 첫 값이 기준이다 */
  const 쓸기준 = 분봉 && 기준값 != null && 기준값 > 0 ? 기준값 : undefined;
  const 받는법: 흐름원천 = 원천 ?? {
    열쇠: (기간값, 간격) => ["stock-ohlcv", market, symbol, 간격, 기간값],
    받기: (기간값, 간격) => stocksApi.getOHLCV(market, symbol, 기간값, 간격),
  };

  const { data, isLoading, isError, error, refetch, isPlaceholderData } = useQuery<OHLCV[]>({
    /* 열쇠의 인자 순서를 **종목상세와 같게** 둔다 — (간격, 기간). 예전엔 여기만 (기간, 간격) 이라 '3개월 일봉' 을
       두 화면이 서로 다른 열쇠로 담아 똑같은 요청이 두 번 나갔다. 수가 적은 이쪽을 맞춘다 */
    queryKey: 받는법.열쇠(기간.기간, 기간.간격),
    queryFn: () => 받는법.받기(기간.기간, 기간.간격),
    enabled: !!원천 || !!symbol,
    /* 일봉은 자주 안 바뀐다. 분봉은 장중에 계속 바뀌므로 짧게 본다. 지수는 캔들 차트(지수 상세)와 같은 5분 */
    staleTime: 분봉 ? 60_000 : 원천 ? 300_000 : 21_600_000,
    placeholderData: (prev) => prev,
    /* 지수 길은 원천을 받는 동안 빈 것을 준다 — 캔들 차트처럼 몇 번만 재촉한다(utils/refetch) */
    refetchInterval: 원천 ? 빌때재촉<OHLCV[]>(false) : undefined,
  });

  const 점들 = useMemo(() => 흐름만들기(data, 일수, 분봉, 쓸기준), [data, 일수, 분봉, 쓸기준]);
  /* 그리는 점은 상한까지만 — '전체' 가 수천 점이면 가리킬 때마다 버벅인다. 꼭짓점을 지키며 줄이고(LTTB),
     수익·최고·최저는 줄이기 전 점들로 셈한다 */
  const 그릴점 = useMemo(() => 선줄이기(점들, 흐름점상한, (p) => p.수익), [점들]);
  const 변화 = 점들.length ? 점들[점들.length - 1].수익 : null;
  const 선색 = (변화 ?? 0) >= 0 ? 오름 : 내림;
  /* 칠 무늬 id 에 색을 섞는다 — SVG 는 문서 전체에서 id 하나를 찾아, 색이 다른 그래프가 둘이면 먼저 그려진 쪽
     색으로 둘 다 칠해진다 */
  const 칠id = `종목흐름칠-${선색.replace("#", "")}`;

  const 끝점 = useMemo(() => 최고최저(
    점들.map((p) => ({ day: p.day, value: p.close, cost: 0, 내수익: p.수익 })),
    "내수익",
  ), [점들]);

  /** 값 적기 — 국내는 원, 해외는 달러(원화로 보면 원), 지수는 포인트. 원은 '₩71,500' — 종목 상세 어디서나 같은
   *  모양(점검: 머리 '₩71,500' · 흐름 '71,500원' · 통계 '71,500' 이 섞여 있었다) */
  const 값글 = (v: number) =>
    통화 === "PT"
      ? v.toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
      : 통화 === "USD" && !(환율 && 환율 > 0)
      ? `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
      : `₩${Math.round(환율 && 환율 > 0 ? v * 환율 : v).toLocaleString("ko-KR")}`;

  const 머리 = (
    <div className="flex items-center justify-between gap-2">
      <h2 className="text-sm font-semibold text-text-primary shrink-0">흐름</h2>
      {/* 칩이 넘치면 잘리는 대신 옆으로 밀리게 둔다 — 잘린 칩은 있는 줄도 모른다.
          손가락이 닿는 자리는 위아래로 넓힌다(tap-y) — 칩이 20px 남짓이라 휴대폰에서 누르기 어려웠다(점검) */}
      <div className="tap-y-row overflow-x-auto scrollbar-hide">
        <div className="flex w-max rounded-lg border border-border">
          {기간들.map((g) => (
            <button
              key={g.id}
              onClick={() => set고른기간(g.id)}
              aria-pressed={기간.id === g.id}
              className={`tap-y px-2.5 py-1 text-2xs font-medium transition-colors whitespace-nowrap shrink-0 first:rounded-l-lg last:rounded-r-lg ${
                기간.id === g.id ? "bg-accent-blue/15 text-accent-blue" : "text-text-muted hover:bg-bg-elevated"
              }`}
            >{g.label}</button>
          ))}
        </div>
      </div>
      {/* '간단히' 와 같은 자리에 둔다 — 같은 일을 하는 버튼은 같은 자리에 있어야 한다 */}
      {자세히 && (
        <button
          onClick={자세히}
          className="tap-y shrink-0 px-2.5 py-1 rounded-lg border border-border text-2xs font-semibold
                     text-text-muted hover:text-accent-blue hover:border-accent-blue/40
                     transition-colors whitespace-nowrap"
        >자세히</button>
      )}
    </div>
  );

  const 틀 = (속: React.ReactNode) => (
    <div className="flex flex-col gap-3 rounded-xl border border-border bg-bg-card p-4">
      {머리}{속}
    </div>
  );

  if (isError) return 틀(<못불러옴 사유={error} 다시={() => refetch()} compact />);
  if (isLoading && !data) return 틀(<차트자리 높이={height} />);
  if (점들.length < 2) return 틀(<차트빈자리 높이={height} 글="이 기간에 그릴 값이 없어요" />);

  const 설명 = `${이름 ? `${이름} ` : ""}${기간.label} 흐름 — ${퍼센트글(변화 ?? 0)}`
    + (쓸기준 ? " (전일 종가 대비)" : "")
    + (끝점 ? `, 최고 ${퍼센트글(끝점.최고)}, 최저 ${퍼센트글(끝점.최저)}` : "");

  return 틀(
    <>
      {/* 이 화면에 온 이유를 제일 크게 적는다 — '얼마나 올랐나' */}
      <div className="flex flex-col gap-0.5 -mt-1">
        <span className="text-2xs text-text-muted">
          {기간.label} 수익
          <span className="text-text-dim"> · {쓸기준 ? "전일 종가 대비" : `${점들[0].day.slice(0, 10).replace(/-/g, ".")}부터`}</span>
        </span>
        <div className="flex items-baseline gap-2 flex-wrap">
          <span data-testid="기간수익"
                className={`text-2xl leading-none font-mono font-bold num ${pnlColor(변화 ?? 0)}`}>
            {퍼센트글(변화 ?? 0)}
          </span>
          <span className="text-sm font-mono font-semibold num text-text-secondary">
            {값글(점들[점들.length - 1].close)}
          </span>
        </div>
      </div>

      {/* 다른 기간을 받는 동안 앞 그림을 옅게 둔다 — 빈 상자로 번쩍이며 아래가 밀리지 않게 */}
      <흐름그림 점들={그릴점} 높이={height} 선색={선색} 칠id={칠id}
               최고={끝점?.최고} 최저={끝점?.최저} 기준선={!!쓸기준}
               값글={값글} 설명={설명} 흐림={isPlaceholderData} />

      {끝점 && (
        <p className="text-center text-2xs text-text-dim tabular-nums -mt-1">
          최고 {퍼센트글(끝점.최고)} · 최저 {퍼센트글(끝점.최저)}
        </p>
      )}
    </>,
  );
}
