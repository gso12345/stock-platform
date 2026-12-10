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
 */
import { useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { stocksApi } from "@/api/stocks";
import 차트틀, { 그래프미리받기 } from "@/components/chart/ChartFrame";
import { 차트자리, 차트빈자리 } from "@/components/chart/차트상태";
import { 가로축, 기준점선, 툴팁, 선커서, 면투명 } from "@/utils/chartTheme";
import { 선줄이기, 흐름점상한 } from "@/utils/선줄이기";
import { use저장된값 } from "@/hooks/useSaved";
import { 못불러옴 } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors, 오름색, 내림색 } from "@/hooks/usePnlColors";
import { 퍼센트글, 최고최저 } from "@/components/portfolio/AssetHistory";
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
  { id: "10년",  label: "10년",  일수: 3650,   기간: "10y", 간격: "1d" },
  { id: "전체",  label: "전체",  일수: 36500,  기간: "max", 간격: "1d" },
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
export function 흐름만들기(봉들: OHLCV[] | undefined, 일수: number, 분봉 = false): 흐름점[] {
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

  const 처음 = 최종[0].close;
  return 최종.map((b) => ({ ...b, 수익: ((b.close - 처음) / 처음) * 100 }));
}

export default function PriceTrend({
  market = "", symbol = "", 원천, 기간들 = 기간표, 통화 = "KRW", 자세히, height = 400, 기억열쇠 = "흐름기간:종목", 이름,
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
  /** 그래프 높이. 자세히 차트와 같은 값을 받아야 오갈 때 화면이
   *  안 튄다 — 160px 로 못 박혀 있어서, 자세히를 눌렀다 돌아오면
   *  차트가 3분의 1로 쪼그라들었다 */
  height?: number;
  /** 고른 기간을 이 기기에 남겨 둘 칸 — 종목·지수가 따로 기억한다. 예전엔 열 때마다 3개월로 돌아가 1년을 보는
   *  사람은 매번 다시 눌렀다 */
  기억열쇠?: string;
  /** 화면 읽기가 그래프 대신 읽을 설명의 앞머리(종목·지수 이름) */
  이름?: string;
}) {
  const [고른기간, set고른기간] = use저장된값<string>(기억열쇠, "3개월");
  /* 오름·내림 색은 설정을 따른다(초록/빨강 · 빨강/파랑). 이 그래프만
     안 따르면 같은 화면 안에서 빨강의 뜻이 둘이 된다 */
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor } = usePnlColors(배색);
  const 오름 = 오름색(배색);
  const 내림 = 내림색(배색);

  const 기간 = 기간들.find((g) => g.id === 고른기간) ?? 기간들.find((g) => g.id === "3개월") ?? 기간들[0];
  const 일수 = 기간.일수;
  /* 예전엔 '1d 가 아니면 분봉' 이었다 — 지수 칩의 주봉(1wk)·월봉(1mo)이 분봉으로 셈해져 날짜에 시각이 붙고 너무
     자주(1분) 다시 물을 뻔했다 */
  const 분봉 = 분봉인가(기간.간격);
  const 받는법: 흐름원천 = 원천 ?? {
    열쇠: (기간값, 간격) => ["stock-ohlcv", market, symbol, 간격, 기간값],
    받기: (기간값, 간격) => stocksApi.getOHLCV(market, symbol, 기간값, 간격),
  };

  /* 가격을 묻는 동안 그래프 코드도 같이 받는다 — 종목 상세의 기본 차트라,
     데이터가 온 뒤에 코드를 받기 시작하면 첫 그림이 왕복 하나만큼 늦다 */
  useEffect(() => { 그래프미리받기(); }, []);

  const { data, isLoading, isError, error, refetch, isPlaceholderData } = useQuery<OHLCV[]>({
    /* 열쇠의 인자 순서를 **종목상세와 같게** 둔다.
     *
     *  여기만 (기간, 간격) 이고 종목상세는 (간격, 기간) 이었다. 그래서
     *  '3개월 일봉' 을 두 화면이 서로 다른 열쇠로 담아, 똑같은 요청이
     *  두 번 나가고 캐시에도 두 벌이 쌓였다. 0.15 CPU 서버에서 왕복
     *  하나가 그대로 화면 대기다.
     *
     *  부르는 쪽 인자 순서(period, interval)와 열쇠 순서(interval,
     *  period)가 다른 것이 헷갈림의 뿌리인데, 열쇠 쪽을 바꾸면 종목상세
     *  세 곳을 다 고쳐야 한다. 수가 적은 이쪽을 맞춘다. */
    queryKey: 받는법.열쇠(기간.기간, 기간.간격),
    queryFn: () => 받는법.받기(기간.기간, 기간.간격),
    enabled: !!원천 || !!symbol,
    /* 일봉은 자주 안 바뀐다. 분봉은 장중에 계속 바뀌므로 짧게 본다 —
       '1일' 을 눌렀는데 여섯 시간 전 값이면 보는 뜻이 없다. 지수는 캔들 차트(지수 상세)와 같은 5분 */
    staleTime: 분봉 ? 60_000 : 원천 ? 300_000 : 21_600_000,
    placeholderData: (prev) => prev,
    /* 지수 길은 원천을 받는 동안 빈 것을 준다 — 캔들 차트처럼 몇 번만 재촉한다(utils/refetch) */
    refetchInterval: 원천 ? 빌때재촉<OHLCV[]>(false) : undefined,
  });

  const 점들 = useMemo(() => 흐름만들기(data, 일수, 분봉), [data, 일수, 분봉]);
  /* 그리는 점은 상한까지만 — '전체' 는 일봉이 만 개를 넘어 마우스를 움직일 때마다 버벅였다. 꼭짓점을 지키며 줄이고
     (LTTB), 수익·최고·최저는 줄이기 전 점들로 셈한다 */
  const 그릴점 = useMemo(() => 선줄이기(점들, 흐름점상한, (p) => p.수익), [점들]);
  const 변화 = 점들.length ? 점들[점들.length - 1].수익 : null;
  const 선색 = (변화 ?? 0) >= 0 ? 오름 : 내림;
  /* 칠 무늬 id 에 색을 섞는다. 고정 id 로 두면 색이 다른 그래프가 한
     화면에 둘 이상 있을 때 먼저 그려진 쪽 색으로 둘 다 칠해진다 —
     SVG 는 문서 전체에서 id 하나를 찾는다 */
  const 칠id = `종목흐름칠-${선색.replace("#", "")}`;

  const 끝점 = useMemo(() => 최고최저(
    점들.map((p) => ({ day: p.day, value: p.close, cost: 0, 내수익: p.수익 })),
    "내수익",
  ), [점들]);

  /** 값 적기 — 국내는 원, 해외는 달러, 지수는 포인트(단위 없이) */
  const 값글 = (v: number) =>
    통화 === "USD"
      ? `$${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
      : 통화 === "PT"
      ? v.toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
      : `${Math.round(v).toLocaleString()}원`;

  const 머리 = (
    <div className="flex items-center justify-between gap-2">
      <span className="text-sm font-semibold text-text-primary shrink-0">흐름</span>
      {/* 칩이 다섯 개라 좁은 화면에서 넘친다. 넘치면 잘리는 대신 옆으로
          밀리게 둔다 — 잘린 칩은 있는 줄도 모른다 */}
      <div className="flex rounded-lg border border-border overflow-x-auto scrollbar-hide">
        {기간들.map((g) => (
          <button
            key={g.id}
            onClick={() => set고른기간(g.id)}
            aria-pressed={기간.id === g.id}
            className={`px-2.5 py-1 text-2xs font-medium transition-colors whitespace-nowrap shrink-0 ${
              기간.id === g.id ? "bg-accent-blue/15 text-accent-blue" : "text-text-muted hover:bg-bg-elevated"
            }`}
          >{g.label}</button>
        ))}
      </div>
      {/* ── '간단히' 와 같은 자리에 둔다 ──
          캔들 쪽 '간단히' 는 머리줄 오른쪽 끝에 있는데 이 버튼은 카드
          맨 아래 가운데에 있었다. 그래서 오갈 때마다 버튼이 화면
          반대편으로 뛰었다 — 되돌아오려고 눈으로 다시 찾아야 한다.
          같은 일을 하는 버튼은 같은 자리에 있어야 한다. */}
      {자세히 && (
        <button
          onClick={자세히}
          className="shrink-0 px-2.5 py-1 rounded-lg border border-border text-2xs font-semibold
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
    + (끝점 ? `, 최고 ${퍼센트글(끝점.최고)}, 최저 ${퍼센트글(끝점.최저)}` : "");

  return 틀(
    <>
      {/* 이 화면에 온 이유를 제일 크게 적는다 — '얼마나 올랐나' */}
      <div className="flex flex-col gap-0.5 -mt-1">
        <span className="text-2xs text-text-muted">
          {기간.label} 수익
          <span className="text-text-dim"> · {점들[0].day.replace(/-/g, ".")}부터</span>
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
      <차트틀 height={height} 설명={설명} 흐림={isPlaceholderData}>
        {(R) => (
          <R.AreaChart data={그릴점} margin={{ top: 10, right: 4, bottom: 0, left: 4 }}>
            <defs>
              <linearGradient id={칠id} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%"   stopColor={선색} stopOpacity={면투명.위} />
                <stop offset="100%" stopColor={선색} stopOpacity={면투명.아래} />
              </linearGradient>
            </defs>
            <R.XAxis dataKey="day" tickFormatter={짧은날} {...가로축} />
            {/* 세로축은 안 그린다. 좁은 화면에서 '1,234,567원' 눈금이
                가로폭의 3분의 1을 먹는다. 값은 위 숫자가 이미 말한다 */}
            <R.YAxis hide domain={["dataMin", "dataMax"]} />
            <R.Tooltip
              {...툴팁}
              cursor={선커서}
              /* %만 적으면 그날 얼마였는지가 사라진다. 둘 다 적는다 */
              formatter={(v: number, _n: string, 항: { payload?: 흐름점 }) => [
                `${퍼센트글(Number(v))} · ${값글(항?.payload?.close ?? 0)}`, "종가",
              ]}
            />
            {/* ── 최고·최저 ──
                눈금이 하나도 없어서, 선이 오르내리는 모양은 보여도
                **얼마나** 오르내렸는지는 안 보였다. 두 줄만 그으면
                그 사이가 곧 눈금이 된다 */}
            {끝점 && (
              <>
                <R.ReferenceLine y={끝점.최고} {...기준점선} />
                <R.ReferenceLine y={끝점.최저} {...기준점선} />
              </>
            )}
            <R.Area type="monotone" dataKey="수익" name="종가"
                    stroke={선색} strokeWidth={2}
                    fill={`url(#${칠id})`} dot={false} isAnimationActive={false} />
          </R.AreaChart>
        )}
      </차트틀>

      {끝점 && (
        <p className="text-center text-2xs text-text-dim tabular-nums -mt-1">
          최고 {퍼센트글(끝점.최고)} · 최저 {퍼센트글(끝점.최저)}
        </p>
      )}
    </>,
  );
}
