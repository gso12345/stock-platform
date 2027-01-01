/** 자산 그래프의 자료 — 고를 수 있는 기간과 견줄 지수, 미리 받기, 지수와 견주는 셈. */
import { type QueryClient } from "@tanstack/react-query";
import { portfolioApi, type 자산흐름점 } from "@/api/stocks";
import { 하루수명 } from "@/constants/portfolioQuery";
import type { OHLCV } from "@/types";

/**
 * 볼 수 있는 기간.
 *
 * 예전에는 일수(30·90·365) 그 자체가 상태였고, 지수 기간은 그 숫자에서
 * 되짚었다(30 이하면 1mo …). 그 방식으로는 '올해' 를 넣을 수가 없다 —
 * 올해가 238일이면 '1년' 과 구분이 안 돼 지수만 1년치로 그려진다.
 * 그래서 고른 것 자체를 상태로 두고, 일수와 지수 기간을 따로 적는다.
 *
 * '올해' 의 지수는 1년치를 받는다. 견주기() 가 내 기록과 겹치는 첫날부터 재므로 앞이 남는 것은 상관없다. 예전에는 ytd 를
 * 보냈는데 서버가 받지 않는 값이라, 올해를 고르면 지수 선이 말없이 사라졌다.
 */
export const 기간들 = [
  { id: "1개월", label: "1개월", 일수: 30,   지수: "1mo" },
  { id: "3개월", label: "3개월", 일수: 90,   지수: "3mo" },
  { id: "1년",   label: "1년",   일수: 365,  지수: "1y"  },
  { id: "올해",  label: "올해",  일수: null, 지수: "1y"  },
  { id: "전체",  label: "전체",  일수: 3650, 지수: "max" },
] as const;

export type 기간id = (typeof 기간들)[number]["id"];

/** 탭을 열면 처음 보이는 기간. 아래 useState 와 미리받기가 같이 본다 —
 *  갈리면 미리 받아 둔 것이 다른 서랍에 들어가 아무 효과가 없다 */
export const 첫기간: 기간id = "3개월";

/**
 * 자산 흐름 조회의 이름표.
 *
 * 그리는 쪽과 미리 받는 쪽이 각자 만들면 반드시 어긋난다 — 일수 하나만
 * 달라도 서랍이 갈려서, 미리 받아 둔 것이 그냥 버려진다. 그런 어긋남은
 * 화면에 오류로 안 보이고 '여전히 느리다' 로만 보인다.
 */
export function 흐름열쇠(고른: 기간id, portfolioId?: number | null) {
  const 기간 = 기간들.find((g) => g.id === 고른) ?? 기간들[1];
  return ["portfolio-history", 고른, 기간.일수 ?? 올해일수(), portfolioId ?? 0] as const;
}

/**
 * 추이 탭을 열기 **전에** 미리 받아 둔다.
 *
 * 이 탭은 눌러야 요청이 나갔다. 그래서 누른 사람은 매번 왕복 한 번을
 * 통째로 기다렸다 — 이미 화면에 있는 정보로 그릴 수 있는 것이 아니라,
 * 서버에만 있는 기록이라서다.
 *
 * 처음 보이는 기간만 받는다. 다섯 기간을 다 받으면 안 볼 것까지
 * 받느라 0.15 CPU 서버를 다섯 배로 두드리는 셈이다.
 */
export function 흐름미리받기(qc: QueryClient, portfolioId?: number | null) {
  const 기간 = 기간들.find((g) => g.id === 첫기간) ?? 기간들[1];
  const 일수 = 기간.일수 ?? 올해일수();
  return qc.prefetchQuery({
    queryKey: 흐름열쇠(첫기간, portfolioId),
    queryFn: () => portfolioApi.getHistory(일수, portfolioId ?? undefined),
    staleTime: 하루수명,
  });
}

/**
 * 1월 1일부터 오늘까지 며칠인가.
 *
 * 서버가 days 를 최소 7 로 받는다(그보다 짧으면 선이 안 그려진다).
 * 1월 1일~7일 사이에 '올해' 를 누르면 그 밑으로 내려가 422 가 난다.
 */
export function 올해일수(오늘 = new Date()): number {
  const 첫날 = new Date(오늘.getFullYear(), 0, 1);
  const 지난날 = Math.ceil((오늘.getTime() - 첫날.getTime()) / 86_400_000);
  return Math.max(7, 지난날);
}

/**
 * 견줄 지수. 서버 KR_INDICES·US_INDICES 에 있는 이름만 쓴다.
 *
 * 여러 개를 한꺼번에 켤 수 있다. 코스피와 나스닥을 같이 올려 놓고
 * 봐야 '국내가 빠진 달인가, 내가 못한 건가' 가 갈린다 — 하나씩
 * 번갈아 켜서는 그 둘을 머릿속에서 겹쳐 봐야 한다.
 *
 * 색은 지수마다 못 박는다. 켠 순서에 따라 색이 바뀌면, 코스피를 끄고
 * 다시 켰을 때 다른 색이 되어 방금 보던 선이 어느 것인지 놓친다.
 * '없음' 은 목록에 안 둔다 — 그건 지수가 아니라 '다 끄기' 다.
 */
/* 색 — 계열 색(--chart-n) 가운데, 내 자산 선(오름·내림 색: 초록·빨강·파랑)과도 지수끼리도 색맹 시뮬레이션에서
   가장 잘 갈리는 차례를 셈으로 골랐다. 예전 색은 보라 코스피와 파랑 내림 선이 거의 같았고(ΔE 1.3), 주황 S&P 와
   노랑 나스닥도 붙어 보였다. 코스피(가장 많이 켠다)는 세 주선 모두와 갈리는 호박색, 코스피와 같이 켜는 S&P 500 은
   보라로 */
export const 벤치마크들 = [
  { id: "KOSPI",  label: "코스피",   색: "var(--chart-4)", 색이름: "--chart-4" },
  { id: "KOSDAQ", label: "코스닥",   색: "var(--chart-3)", 색이름: "--chart-3" },
  { id: "SP500",  label: "S&P 500", 색: "var(--chart-7)", 색이름: "--chart-7" },
  { id: "NASDAQ", label: "나스닥",   색: "var(--chart-2)", 색이름: "--chart-2" },
] as const;

/** recharts 의 dataKey 로 쓸 이름. 지수마다 한 칸씩 붙는다 */
export function 지수키(id: string): string {
  return `지수_${id}`;
}

/** "+3.21%" — 툴팁과 최고·최저 라벨이 같은 모양을 쓰게 한 자리에 둔다 */
export function 퍼센트글(v: number): string {
  return `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
}

/** "2026-08-26" → "8/26" — 축에는 연도를 안 쓴다. 좁은 화면에서 자리를 다 먹는다 */
export function 짧은날(day: string): string {
  const [, m, d] = day.split("-");
  return m && d ? `${Number(m)}/${Number(d)}` : day;
}

export interface 그릴점 {
  day: string;
  value: number;
  cost: number;
  /** 그날의 평가손익(평가 − 원금).
   *
   *  선 두 개(평가·원금)의 **사이 간격**이 곧 번 돈인데, 눈으로 재는
   *  일은 생각보다 어렵다. 툴팁에 숫자로 같이 적는다. */
  손익?: number;
  /** 기준일 대비 % — 비교를 안 켜도 늘 있다 */
  내수익?: number | null;
  /** 원금도 같은 자로 잰다. 돈을 더 넣으면 이 선이 같이 올라가서,
   *  '벌어서 오른 것' 과 '넣어서 오른 것' 이 눈으로 갈린다 */
  원금수익?: number | null;
  /** 지수마다 한 칸 — 열쇠는 지수키(id) */
  [지수칸: `지수_${string}`]: number | null | undefined;
}

/**
 * 기간 안의 최고·최저 — 어느 값을 보고 있느냐에 따라 다르다.
 *
 * 그래프에 눈금이 하나도 없다(세로축을 숨겼다 — 좁은 화면에서
 * '1,234,567원' 이 가로폭의 3분의 1을 먹는다). 그래서 선이 오르내리는
 * 모양은 보이는데 **얼마나** 오르내렸는지는 안 보인다. 최고·최저 두
 * 줄만 그어 주면 그 사이가 곧 눈금이 된다.
 */
export function 최고최저(점들: 그릴점[], 열쇠: "value" | "내수익"):
  { 최고: number; 최저: number } | null {
  const 값들 = 점들
    .map((p) => p[열쇠])
    .filter((v): v is number => v != null && Number.isFinite(v));
  if (값들.length < 2) return null;
  const 최고 = Math.max(...값들);
  const 최저 = Math.min(...값들);
  /* 둘이 같으면 줄을 두 개 겹쳐 긋는 셈이라 라벨만 뭉친다 */
  return 최고 === 최저 ? null : { 최고, 최저 };
}

/** 견줄 지수 하나 — 아직 안 받아 왔으면 봉들이 비어 있다 */
export interface 견줄지수 { id: string; 봉들: OHLCV[] | undefined }

export interface 견준결과 {
  점들: 그릴점[];
  /** 기준일이 점들의 몇 번째인가. 화면이 '언제부터 잰 값인지' 를 적는다 */
  기준칸: number;
  /** 실제로 그릴 수 있었던 지수 id — 못 받았거나 기간이 안 겹치면 빠진다 */
  쓴지수: string[];
}

/**
 * 모든 선을 **같은 자**(기준일 대비 %)로 잰다.
 *
 * ── 왜 늘 % 인가 ──
 *
 * 예전에는 비교를 켰을 때만 % 였다. 끄면 원화 금액 축으로 돌아갔는데,
 * 그 둘은 그래프의 생김새가 아예 달랐다 — 켜고 끌 때마다 눈이 처음부터
 * 다시 읽어야 했다. 게다가 금액 축에서는 원금 선이 세로 범위를 끌어당겨
 * 정작 보려는 평가금액 선이 얇은 띠로 눌렸다.
 *
 * 이제 늘 % 다. 내 자산·원금·지수가 모두 기준일 0% 에서 출발한다.
 * 금액은 사라지지 않는다 — 위의 큰 숫자와 툴팁이 계속 말한다.
 *
 * 원금도 같은 자로 잰다. 돈을 더 넣으면 원금 선이 같이 올라가므로,
 * '벌어서 오른 것' 과 '넣어서 오른 것' 이 눈으로 갈린다.
 *
 * ── 기준일을 어떻게 잡나 ──
 *
 * 지수는 장이 열린 날만 값이 있고, 내 기록은 서버가 남긴 날만 있다.
 * 날짜가 안 맞으므로 **내 기록의 날짜를 기준**으로 삼고, 그날 이전의
 * 가장 가까운 지수 종가를 쓴다(주말·휴장일 대응).
 *
 * 기준일은 '내 값이 있고 **고른 지수가 전부** 값이 있는 첫날' 이다.
 * 내 기록의 첫날로 잡으면 기록이 지수 범위보다 앞설 때 기준이 없어
 * 비교가 통째로 사라진다 — 사용자에게는 '눌렀는데 아무 일도 안
 * 일어남' 으로 보인다. 겹치는 구간이 있으면 거기서부터 견준다.
 *
 * 겹치는 날이 아예 없는 지수는 **그 지수만** 뺀다. 하나 때문에 나머지
 * 비교까지 없던 일이 되면, 지수를 여럿 켤 수 있게 한 뜻이 없다.
 */
export function 견주기(점들: 자산흐름점[], 지수모음: 견줄지수[] = []): 견준결과 {
  /** 그날 이전(포함)의 마지막 종가 — 주말·휴장일은 직전 값을 쓴다 */
  const 종가함수 = (봉들: OHLCV[] | undefined) => {
    const 오름차순 = [...(봉들 ?? [])]
      .filter((b) => b?.date && Number.isFinite(b.close))
      .sort((a, b) => a.date.localeCompare(b.date));
    if (!오름차순.length) return null;
    return (day: string): number | null => {
      let 값: number | null = null;
      for (const b of 오름차순) {
        if (b.date.slice(0, 10) > day) break;
        값 = b.close;
      }
      return 값;
    };
  };

  const 후보 = 지수모음
    .map((x) => ({ id: x.id, 그날종가: 종가함수(x.봉들) }))
    .filter((x): x is { id: string; 그날종가: (day: string) => number | null } => !!x.그날종가);

  /* 겹치는 날이 하나도 없는 지수는 여기서 뺀다 */
  const 쓸것 = 후보.filter((x) => 점들.some((p) => p.value > 0 && x.그날종가(p.day)));

  /**
   * 기준일은 **온전한 날**에서 고른다.
   *
   * 예전에는 `value > 0` 만 봤다. 그런데 서버 기록에는 시세를 일부만
   * 받은 날이 섞일 수 있다 — 못 받은 종목을 매입가로 세므로 그날 값이
   * 실제보다 낮다(실측 25%까지). 그 날이 기준이 되면 **그 뒤 모든
   * 퍼센트가 부풀려진다**. 그리고 서버가 그 줄을 나중에 고쳐 쓰면
   * 같은 날의 수익률이 볼 때마다 달라진다.
   *
   * priced 는 '시세가 있어야 하는 종목 수', filled 는 '실제로 받은 수' 다.
   * 둘이 같아야 온전하다. 옛 기록에는 이 칸이 없을 수 있어(둘 다 0),
   * 그때는 예전처럼 value 만 보고 넘어간다 — 있는 정보로만 판단한다.
   */
  const 온전한가 = (p: 자산흐름점) => {
    const 쟀어야 = p.priced ?? 0;
    const 받았다 = p.filled ?? 0;
    if (쟀어야 <= 0) return true;          // 옛 기록이거나 현금뿐 — 판단할 근거가 없다
    return 받았다 >= 쟀어야;
  };
  const 온전한칸 = 점들.findIndex(
    (p) => p.value > 0 && 온전한가(p) && 쓸것.every((x) => x.그날종가(p.day)),
  );
  /* 온전한 날이 하나도 없으면 예전처럼 고른다. 기준이 아예 없으면
     비교가 통째로 사라지는데, 그건 조금 어긋난 기준보다 나쁘다 */
  const 기준칸 = 온전한칸 >= 0 ? 온전한칸 : 점들.findIndex(
    (p) => p.value > 0 && 쓸것.every((x) => x.그날종가(p.day)),
  );
  if (기준칸 < 0) {
    /* 값이 있는 점이 하나도 없다 — 잴 자가 없다 */
    return { 점들: 점들.map((p) => ({ ...p })), 기준칸: -1, 쓴지수: [] };
  }

  const 기준자산 = 점들[기준칸].value;
  const 기준원금 = 점들[기준칸].cost;
  const 기준지수 = new Map<string, number>();
  for (const x of 쓸것) {
    const v = x.그날종가(점들[기준칸].day);
    if (v) 기준지수.set(x.id, v);
  }

  const 그릴것: 그릴점[] = 점들.map((p) => {
    const 칸: 그릴점 = {
      ...p,
      내수익: ((p.value - 기준자산) / 기준자산) * 100,
      /* 원금이 0이면 나눌 수가 없다(현금만 있거나 아직 안 담은 상태) */
      원금수익: 기준원금 > 0 ? ((p.cost - 기준원금) / 기준원금) * 100 : null,
    };
    for (const x of 쓸것) {
      const 밑 = 기준지수.get(x.id);
      const 종가 = x.그날종가(p.day);
      /* 기준일보다 앞선 날은 지수에 값이 없다. 0으로 채우면
         '그날 안 움직였다' 는 거짓말이 된다 — 비워 둔다 */
      칸[지수키(x.id) as `지수_${string}`] =
        밑 && 종가 != null ? ((종가 - 밑) / 밑) * 100 : null;
    }
    return 칸;
  });

  return { 점들: 그릴것, 기준칸, 쓴지수: 쓸것.map((x) => x.id) };
}
