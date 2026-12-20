/**
 * 배당 달력 — 내 종목이 언제 얼마를 주는가.
 *
 * 지금까지 배당은 '배당수익률 2.1%' 라는 숫자 하나로만 있었다. 배당을
 * 보고 사는 사람이 정작 알고 싶은 것은 **언제** 들어오느냐다.
 *
 * ── 왜 월별 막대인가 ──
 *
 * 처음에는 '다음 배당일' 을 날짜순으로 늘어놓기만 했다. 그런데 배당을
 * 보고 사는 사람이 실제로 하는 일은 '한 해 얼마 받고, 어느 달이 비는가'
 * 를 보는 것이다. 목록만으로는 그게 안 보인다 — 2·5·8·11월에만 주는
 * 종목을 잔뜩 갖고 있어도 모른다.
 *
 * 그래서 열두 달을 막대로 세우고, 막대를 누르면 그 달 내역이 아래에
 * 펼쳐지게 했다. 배당 앱들이 다 이 모양인 데는 이유가 있다.
 *
 * ── 정직하게 보여야 하는 것 ──
 *
 *   1) 확정과 예상을 섞지 않는다. 회사가 공시한 날짜와 '지난 주기로
 *      미뤄 본 날짜' 는 다른 말이다. 예상 날짜는 '10월 초' 로 뭉갠다.
 *   2) 안 갖고 있는 종목에는 금액을 안 쓴다. 수량이 0인데 '0원' 이라고
 *      적으면 '배당을 안 준다' 로 읽힌다.
 *   3) 달러 종목은 원화로 환산해 합치되 **원래 금액도 같이 적는다** —
 *      환산값만 있으면 맞는지 확인할 길이 없다.
 *   4) 이번 회차 날짜를 아는 달에만 D-day 를 적는다. 다른 달은 아직
 *      날짜를 모른다 — 지어내지 않는다.
 */
import { useMemo, useState } from "react";
import { CalendarDays, CalendarPlus, ChevronDown } from "lucide-react";
import { ics만들기, ics받기, type 일정 } from "@/utils/캘린더";
import { type 배당줄 } from "@/api/stocks";
import { use배당달력 } from "@/hooks/useDividendCalendar";
import { Card, 못불러옴 } from "@/components/ui";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { use돈 } from "@/hooks/useMoney";

/** "2026-09-30" → "9월 30일" */
export function 날짜글(day: string): string {
  const [, m, d] = day.split("-");
  return m && d ? `${Number(m)}월 ${Number(d)}일` : day;
}

/** 예상 날짜는 하루까지 맞다고 말하면 안 된다 — 순으로 뭉갠다 */
export function 어림날짜글(day: string): string {
  const [, m, d] = day.split("-");
  if (!m || !d) return day;
  const n = Number(d);
  const 순 = n <= 10 ? "초" : n <= 20 ? "중순" : "말";
  return `${Number(m)}월 ${순}`;
}

/** 오늘로부터 며칠 남았나 */
export function 남은날(day: string, 오늘 = new Date()): number {
  const 그날 = new Date(`${day}T00:00:00`);
  const 기준 = new Date(오늘.getFullYear(), 오늘.getMonth(), 오늘.getDate());
  return Math.round((그날.getTime() - 기준.getTime()) / 86_400_000);
}

/**
 * 배당에 붙는 원천징수 세율.
 *
 *   국내 15.4%  소득세 14% + 지방소득세 1.4%. 받을 때 이미 떼고 들어온다.
 *   해외 15%    미국에서 떼는 몫. 한·미 조세조약상 15% 이고, 국내 세율
 *               14% 보다 높아 국내에서 더 떼지 않는다.
 *
 * ── 이 숫자로 다 되는 건 아니다 ──
 *
 * 한 해 금융소득이 2,000만원을 넘으면 종합과세로 넘어가 사람마다 세율이
 * 달라진다. 그래서 화면에 '어림' 이라고 적고 계산 근거를 같이 쓴다.
 * 정확한 척하는 게 제일 나쁘다 — 그 숫자로 세금 계획을 세울 사람이 있다.
 */
export const 원천징수 = { 국내: 0.154, 해외: 0.15 } as const;

/** 통화로 국내/해외를 가른다.
 *
 *  market 이 아니라 통화로 보는 이유 — 배당을 어느 나라에서 주느냐가
 *  세금을 정하는데, 시장 구분(KR/US/ETF)에는 국내 상장 해외 ETF 처럼
 *  애매한 것이 섞인다. 원화로 주면 국내에서 떼고 들어온 돈이다. */
export function 세율(currency?: string): number {
  return currency === "KRW" ? 원천징수.국내 : 원천징수.해외;
}

/** 주당 금액 하나를 내 몫 원화로 */
function _원화로(r: 배당줄, 주당: number, 환율: number, 세후로: boolean): number {
  const 수량 = r.shares || 0;
  if (!수량 || !주당) return 0;
  const 배수 = r.currency === "KRW" ? 1 : 환율;
  const 세전 = 주당 * 수량 * 배수;
  return 세후로 ? 세전 * (1 - 세율(r.currency)) : 세전;
}

/**
 * 한 종목이 **이번 회차**에 주는 돈 — 원화로.
 *
 * last_amount(마지막으로 준 회차)를 쓰고 있었다. 분기배당은 회차마다
 * 금액이 다르므로(결산배당이 붙는 분기가 특히 크다) 마지막 회차는
 * 다음 회차와 아무 상관이 없다. 0.20/0.25/0.30/0.35 를 주는 종목이
 * 다음에 0.20 을 줄 차례인데 마지막이 0.35 였으면 75% 를 더 받는다고
 * 말하게 된다 — 그 값으로 생활비 계획을 세우는 사람이 있다.
 *
 * 서버가 그 달에 실제로 준 금액을 골라 next_amount 로 준다.
 */
export function 회차금액(r: 배당줄, 환율: number, 세후로 = false): number {
  return _원화로(r, r.next_amount ?? r.last_amount ?? 0, 환율, 세후로);
}

/**
 * 그 달에 실제로 받았던 내역 — 최근 것부터.
 *
 * 아래 목록이 '지난 배당' 으로 마지막 세 회차를 그냥 보여 주고 있었다.
 * 3월을 보고 있는데 12·9·6월 금액이 나오는 셈이라, 옆에 적힌 '3월 예상'
 * 을 검산하는 데 아무 도움이 안 된다.
 *
 * 같은 달만 골라 해마다 얼마였는지 보여 준다 — 그게 그 예상값의 근거다.
 */
export function 그달지난배당(r: 배당줄, 달: number, 몇개 = 2): { year: number; amount: number }[] {
  /* 서버가 해·달별 합계를 미리 묶어 준다.
     예전에는 지난 지급 원본(recent)을 통째로 받아 여기서 합쳤다.
     주배당이면 한 종목에 104건이라 열두 종목 응답의 절반이 그 배열
     이었는데, 화면이 쓰는 것은 두 줄뿐이다.

     해마다 한 줄로 묶는 것이 요점이다. 주배당은 같은 달에 네다섯 건이
     있어서 그냥 자르면 '2026 · 2026' 처럼 같은 해가 두 번 찍힌다 —
     해마다 얼마였나를 보려고 만든 자리인데 아무것도 못 비교하게 된다. */
  if (r.월별지난) {
    return r.월별지난
      .filter((x) => x.month === 달)
      .sort((a, b) => b.year - a.year)
      .map(({ year, amount }) => ({ year, amount }))
      .slice(0, 몇개);
  }

  /* 옛 응답(월별지난이 없는 것) — 원본에서 직접 묶는다 */
  const 해별 = new Map<number, number>();
  for (const x of (r.recent ?? [])) {
    if (Number(x.date.split("-")[1]) !== 달) continue;
    const y = Number(x.date.split("-")[0]);
    해별.set(y, (해별.get(y) ?? 0) + x.amount);
  }
  return [...해별.entries()]
    .map(([year, amount]) => ({ year, amount: Math.round(amount * 1e6) / 1e6 }))
    .sort((a, b) => b.year - a.year)
    .slice(0, 몇개);
}

/** 그 달 금액이 실제 지급에서 나온 것인가. 아니면 평균으로 메운 칸이다 */
export function 실제값인가(r: 배당줄, 달: number): boolean {
  const 칸 = r.schedule?.find((x) => x.month === 달);
  if (!칸) return false;
  /* actual 이 없는 옛 응답은 실제로 친다 — 그때는 메우는 칸이
     schedule 에 안 들어 있었다 */
  return 칸.actual !== false;
}

/**
 * 그 달에 받는 돈 — 원화로.
 *
 * ── 왜 달마다 따로 보나 ──
 *
 * 예전에는 마지막 회차 금액(last_amount)을 모든 달에 똑같이 썼다.
 * 그런데 분기배당은 회차마다 금액이 다르다 — 결산배당이 붙는 분기가
 * 특히 크다. 마지막 회차가 그 큰 회차면 한 해 예상이 통째로 부풀고,
 * 작은 회차면 반대로 깎인다.
 *
 * 예: 0.20 / 0.25 / 0.30 / 0.35 를 주는 종목이면 한 해 1.10 인데,
 * 마지막(0.35)을 네 번 곱하면 1.40 — 27% 를 더 받는 것으로 나온다.
 *
 * 이제 서버가 달마다 **실제로 준 금액**(schedule)을 준다. 그게 없는
 * 옛 응답에만 예전 방식으로 떨어진다.
 */
export function 달금액(r: 배당줄, 달: number, 환율: number, 세후로 = false): number {
  const 칸 = r.schedule?.find((x) => x.month === 달);
  if (칸) return _원화로(r, 칸.amount, 환율, 세후로);
  if (!r.months?.includes(달)) return 0;
  // 옛 응답 — 마지막 회차 금액으로 어림한다
  const 회차 = r.per_month && r.per_month > 1 ? r.per_month : 1;
  return 회차금액(r, 환율, 세후로) * 회차;
}

/** 한 달치 — 주배당은 한 달에 네 번쯤 들어온다.
 *
 *  달을 안 정하고 부르면 '한 달 평균' 이다(목록 정렬용). */
export function 한달금액(r: 배당줄, 환율: number, 세후로 = false): number {
  const 회차 = r.per_month && r.per_month > 1 ? r.per_month : 1;
  return 회차금액(r, 환율, 세후로) * 회차;
}

/**
 * 달마다 얼마 들어오나 — 열두 칸.
 *
 * 종목이 '몇 월에 주는지'(months)를 서버가 알려 준다. 분기배당이라도
 * 회사마다 달이 달라서(2·5·8·11 vs 3·6·9·12) 그걸 안 쓰면 한 해 그림이
 * 통째로 틀린다.
 */
/**
 * 그 달 칸이 **올해 실제로 받은 것**인가.
 *
 * "작년이랑 올해는 배당금이 다르잖아" — 맞는 말이다. 한 종목의 열두
 * 칸은 서로 다른 해에서 나온다. 오늘이 9월이면 1~9월은 올해 실제로
 * 받은 값이고, 10~12월은 작년 값에 올해 흐름을 얹은 **예상**이다.
 *
 * 그 둘을 한 숫자로 더해 '연간 배당금' 이라고 적으면, 절반이 예상인
 * 값을 확정처럼 보여 주는 셈이다. 갈라 놓는다.
 *
 * 평균으로 메운 칸(year 가 없다)도 확정이 아니다 — 여러 해 평균이라
 * 작년이 섞여 있다.
 */
export function 올해확정칸인가(r: 배당줄, 달: number, 오늘 = new Date()): boolean {
  const 칸 = r.schedule?.find((x) => x.month === 달);
  if (!칸 || 칸.year == null) return false;
  return 칸.올해확정 ?? (칸.year === 오늘.getFullYear());
}

/**
 * 달마다 얼마 — 확정과 예상을 갈라서.
 *
 * 예전에는 둘을 더해 하나로 줬다. 그래서 '연간 배당금' 이 확정처럼
 * 보였는데, 연초에는 그 값의 대부분이 작년 값이다.
 */
export function 달마다갈라(줄들: 배당줄[], 환율: number, 세후로 = false, 오늘 = new Date()): {
  확정: number[]; 예상: number[];
} {
  const 확정: number[] = Array(12).fill(0);
  const 예상: number[] = Array(12).fill(0);
  for (const r of 줄들) {
    const 달들 = r.schedule?.length ? r.schedule.map((x) => x.month) : (r.months ?? []);
    for (const m of 달들) {
      if (m < 1 || m > 12) continue;
      const 값 = 달금액(r, m, 환율, 세후로);
      (올해확정칸인가(r, m, 오늘) ? 확정 : 예상)[m - 1] += 값;
    }
  }
  return { 확정, 예상 };
}

export function 달마다(줄들: 배당줄[], 환율: number, 세후로 = false): number[] {
  const 칸: number[] = Array(12).fill(0);
  for (const r of 줄들) {
    /* 서버가 준 달만 돈다. schedule 이 있으면 그 달들, 없으면 months.
       달마다 금액이 다르므로 한 값을 열두 번 더하면 안 된다 */
    const 달들 = r.schedule?.length ? r.schedule.map((x) => x.month) : (r.months ?? []);
    for (const m of 달들) {
      if (m >= 1 && m <= 12) 칸[m - 1] += 달금액(r, m, 환율, 세후로);
    }
  }
  return 칸;
}

/** 그 달에 주는 날 — 서버가 실제로 준 날에서 뽑은 값 */
export function 그달날(r: 배당줄, 달: number): number | null {
  return r.schedule?.find((x) => x.month === 달)?.day ?? null;
}

/**
 * 그 달 칸이 **몇 년 것인지** 한 줄로 적는다.
 *
 * 여기가 거짓말을 하고 있었다. 이번 회차가 아닌 달에는 조건 없이
 * '작년 기준' 이 붙었다 — 연도를 한 번도 안 봤다.
 *
 * 그런데 한 종목의 열두 칸은 **서로 다른 해에서 나온다.** 오늘이
 * 8월이면 1~8월 칸은 올해 실제로 받은 값이고 9~12월 칸만 작년 것이다.
 * 즉 열두 달 중 여덟 달의 라벨이 틀렸다. "작년 기준이 아니라 올해
 * 확정된 데이터로 계산해 달라" 는 말이 나온 이유가 이것이다 —
 * 계산은 이미 올해 것을 쓰고 있었고, 라벨만 아니라고 우겼다.
 */
export function 기준글(r: 배당줄, 달: number, 오늘 = new Date()): string | null {
  const 칸 = r.schedule?.find((x) => x.month === 달);
  if (!칸) return null;
  /* 평균으로 메운 칸에는 연도가 없다. '평균' 은 주당 금액 옆에 이미
     적으므로 여기서 또 적지 않는다 */
  if (칸.year == null) return null;
  if (칸.올해확정 ?? (칸.year === 오늘.getFullYear())) return "올해 확정";

  /* "작년이랑 올해랑 다를 텐데" — 맞는 말이다. 그래서 서버가 올해
     이미 받은 달들로 흐름을 재서 안 온 달에 얹는다. 얹었으면 그
     사실을 적는다. 근거를 안 밝히면 '작년 기준' 이라고 해 놓고 작년과
     다른 숫자를 보여 주는 셈이라 더 헷갈린다. */
  const 조정 = 칸.조정;
  if (조정 != null && Math.abs(조정 - 1) >= 0.005) {
    const 퍼센트 = Math.round((조정 - 1) * 100);
    return `${칸.year}년 기준 · 올해 ${퍼센트 >= 0 ? "+" : ""}${퍼센트}% 반영`;
  }
  return `${칸.year}년 기준`;
}

/**
 * 그 달에 실제로 받은 날들 — 주배당은 네다섯 번이다.
 *
 * 서버가 접기 전의 (날짜, 금액) 쌍을 그대로 실어 준다. 접힌 칸 하나는
 * 날짜가 '그 달 마지막 회차' 인데 금액은 '그 달 합계' 라 둘의 기준이
 * 어긋난다 — 나란히 찍으면 그냥 틀린 줄이다.
 */
export function 그달날들(r: 배당줄, 달: number): { date: string; amount: number }[] {
  return r.schedule?.find((x) => x.month === 달)?.days ?? [];
}

/** 앞으로 받을 날 중 그 달 것 — 주·월배당만 온다. **전부 추정이다** */
export function 앞으로그달(r: 배당줄, 달: number): { date: string; amount: number }[] {
  return (r.upcoming ?? []).filter((x) => Number(x.date.split("-")[1]) === 달);
}

/** 배당월 → "3·6·9·12월". 한 달짜리와 열두 달(월·주배당)은 적을 뜻이 없어 null */
export function 배당월글(months: number[] | null | undefined): string | null {
  if (!months || months.length < 2 || months.length >= 12) return null;
  return `${[...months].sort((a, b) => a - b).join("·")}월`;
}

/** "2026-09-03" → "3일 (목)" — 날짜별 목록에서 요일까지 보여 준다 */
export function 날과요일(day: string): string {
  const d = new Date(`${day}T00:00:00`);
  if (Number.isNaN(d.getTime())) return day;
  return `${d.getDate()}일 (${"일월화수목금토"[d.getDay()]})`;
}

/** "2026-08-25" → "08.25" — 날짜 머리글에 쓴다 */
export function 점날짜(day: string): string {
  const [, m, d] = day.split("-");
  return m && d ? `${m}.${d}` : day;
}

export interface 날짜줄 { r: 배당줄; 주당: number; 금액: number }
export interface 날짜칸 {
  date: string;
  /** 아직 안 들어온 돈인가. 지난 기록과 추정을 절대 섞지 않는다 */
  예상: boolean;
  줄들: 날짜줄[];
  합계: number;
}

/**
 * 고른 달을 **날짜별로** 묶는다.
 *
 * 종목별 목록만으로는 주배당을 못 읽는다. 주배당(연 52회)은 한 달에
 * 네다섯 번 들어오는데, 종목별로 접으면 한 줄에 '그 달 합계' 만 남아서
 * "이번 주 금요일에 얼마 들어오나" 를 아무 데서도 못 본다. 배당 앱들이
 * 날짜를 머리글로 세우고 그 밑에 종목을 다는 이유가 그것이다.
 *
 *   08.25
 *     MSFO   22주 × 195원   3,631원
 *     NVDY   23주 × 166원   3,251원
 *
 * ── 섞지 않는 것 ──
 *
 * 지난 기록(schedule.days)은 실제로 들어온 돈이고 앞으로의 것
 * (upcoming)은 추정이다. 한 칸에 같이 담으면 어느 쪽이 사실인지
 * 알 길이 없어진다. 그래서 칸마다 예상 여부를 달아 둔다.
 *
 * 날짜를 하나도 모르는 종목(분기배당인데 그 달 일정만 아는 경우)은
 * schedule 의 day 로 하루를 만든다. 그것도 없으면 이 목록에서 빠진다 —
 * 없는 날짜를 지어내느니 종목별 목록에서 보는 편이 낫다.
 */
export function 날짜별로(줄들: 배당줄[], 달: number, 환율: number, 세후로 = false): 날짜칸[] {
  const 칸: Map<string, 날짜칸> = new Map();
  const 담기 = (date: string, 예상: boolean, r: 배당줄, 주당: number) => {
    const 금액 = _원화로(r, 주당, 환율, 세후로);
    if (!금액) return;                 // 수량 0 이면 '0원' 줄만 남는다
    const 기존 = 칸.get(date) ?? { date, 예상, 줄들: [], 합계: 0 };
    /* 한 날짜에 지난 것과 추정이 같이 오면 추정으로 본다 —
       덜 확신하는 쪽으로 기울이는 것이 안전하다 */
    기존.예상 = 기존.예상 || 예상;
    기존.줄들.push({ r, 주당, 금액 });
    기존.합계 += 금액;
    칸.set(date, 기존);
  };

  for (const r of 줄들) {
    const 받은날들 = 그달날들(r, 달);
    const 받을날들 = 앞으로그달(r, 달);
    for (const x of 받은날들) 담기(x.date, false, r, x.amount);
    for (const x of 받을날들) 담기(x.date, true, r, x.amount);
    if (받은날들.length || 받을날들.length) continue;

    /* 날짜별 기록이 없는 종목 — 그 달 일정에서 하루를 만든다 */
    const 그것 = r.schedule?.find((x) => x.month === 달);
    if (!그것?.day || !그것.amount) continue;
    const 해 = 그것.year ?? new Date().getFullYear();
    const 날 = `${해}-${String(달).padStart(2, "0")}-${String(그것.day).padStart(2, "0")}`;
    담기(날, 날 > new Date().toISOString().slice(0, 10), r, 그것.amount);
  }

  return [...칸.values()]
    .map((c) => ({ ...c, 줄들: c.줄들.sort((a, b) => b.금액 - a.금액) }))
    // 최근 것부터. 사진의 앱도 위가 최신이다
    .sort((a, b) => b.date.localeCompare(a.date));
}

/** 내 보유 몫 — 배당률의 분모가 되는 값들.
 *
 *  배당금(분자)은 서버가 주는데, '얼마를 넣어서 그만큼 받나'(분모)는
 *  내 자산 화면만 안다. 그래서 위에서 내려받는다 — 새 요청을 하나 더
 *  보내지 않으려는 것이기도 하다(무료 서버는 0.15 CPU 다). */
/**
 * 왼쪽 칸에 뭐라고 적을까 — 'D-3' 인가 '오늘' 인가 '입금 D-2' 인가.
 *
 * 여기가 틀린 말을 하고 있었다. 화면을 찍어 보고 알았다.
 *
 *   기준일 8월 22일 · 오늘 8월 28일  →  화면에는 **"오늘"**
 *
 * 남은날()이 음수(-6)를 주는데 `남음 <= 0` 을 '오늘' 로 묶었기 때문이다.
 * 이미 엿새 지난 날을 오늘이라고 한 셈이고, 그 말을 믿으면 오늘 사도
 * 이번 배당을 받는 줄 안다 — 기준일이 지났으면 못 받는다.
 *
 * 게다가 이 상태(기준일은 지났고 지급일은 아직)가 배당에서 제일 흔하다.
 * 그때 정작 알고 싶은 것은 '언제 통장에 꽂히나' 다.
 *
 *   기준일이 아직   → D-3        (그날까지 갖고 있어야 받는다)
 *   기준일이 오늘   → 오늘
 *   기준일은 지났고 입금일이 아직 → 입금 D-2
 *   둘 다 지났다   → 완료
 */
export function 남은글(r: { date: string; pay_date?: string | null },
                       오늘 = new Date()): { 글: string; 강조: boolean } {
  const 기준 = 남은날(r.date, 오늘);
  if (기준 > 0) return { 글: `D-${기준}`, 강조: false };
  if (기준 === 0) return { 글: "오늘", 강조: true };
  if (r.pay_date) {
    const 입금 = 남은날(r.pay_date, 오늘);
    if (입금 > 0) return { 글: `입금 D-${입금}`, 강조: false };
    if (입금 === 0) return { 글: "입금일", 강조: true };
  }
  /* 기준일이 지났는데 지급일을 모르면 '완료' 라고 못 한다 — 아직 안
     들어왔을 수도 있다. 지난 일이라는 것만 말한다 */
  return { 글: r.pay_date ? "완료" : "지남", 강조: false };
}

export interface 보유몫 { 수량: number; 원가: number; 평가: number }

/**
 * 서버가 센 수량을 화면이 보고 있는 몫으로 줄인다.
 *
 * 전체 보기에서 포트폴리오 하나를 빼 두면, 화면의 합계는 줄어드는데
 * 배당은 여전히 전량 기준으로 나온다. 그러면 '내 자산의 8% 가 배당' 같은
 * 말도 안 되는 배당률이 찍힌다. 화면이 보고 있는 수량으로 맞춘다.
 */
/**
 * 보유 몫을 찾는 열쇠 — **시장까지** 넣는다.
 *
 * 심볼만 쓰면 같은 심볼을 두 시장에 담아 둔 사람(예: 미국 상장 SCHD 와
 * 국내 상장 같은 이름)의 배당이 두 배로 세어진다. 서버는 (심볼, 시장)
 * 으로 나눠 보내는데 화면이 심볼로만 합쳤기 때문이다.
 */
export function 배당키(market: string, symbol: string): string {
  return `${market}:${symbol}`;
}

export function 내몫으로(줄들: 배당줄[], 보유?: Record<string, 보유몫>): 배당줄[] {
  if (!보유) return 줄들;
  const 결과: 배당줄[] = [];
  for (const r of 줄들) {
    const 몫 = 보유[배당키(r.market, r.symbol)];
    if (!몫 || 몫.수량 <= 0) continue;      // 화면에서 빠진 종목
    결과.push(몫.수량 === r.shares ? r : { ...r, shares: 몫.수량 });
  }
  return 결과;
}

/* 짧은돈 은 utils/formatters 로 옮겼다 — 백테스트 결과 화면도 같은
   규칙이 필요한데, 여기서 가져가면 그 화면에 배당 달력 묶음이 통째로
   딸려 온다(같은 이유로 읽을수있는오류 도 옮긴 적이 있다).
   이 파일의 검사가 짧은돈 을 여기서 가져오므로 그대로 다시 내보낸다. */
import { 짧은돈 } from "@/utils/formatters";
export { 짧은돈 };



/**
 * 원화 종목이면 원, 아니면 달러.
 *
 * 자릿수를 값에 맞춰 늘린다. 주배당 ETF 는 한 주에 $0.063 처럼 아주
 * 작은 금액을 주는데, 두 자리로 자르면 $0.06 이 되어 5% 를 깎아
 * 보여 준다. '주당 얼마' 는 사람이 눈으로 검산하는 값이라 틀리면 안 된다.
 */
export function 원본돈(v: number, currency?: string): string {
  if (currency === "KRW") {
    // 원화도 소수가 나올 수 있다(환산이 아닌 원본이라 드물지만)
    return v >= 1 || v === 0
      ? `${Math.round(v).toLocaleString("ko-KR")}원`
      : `${v.toFixed(2)}원`;
  }
  const 자리 = Math.abs(v) > 0 && Math.abs(v) < 0.1 ? 4 : 2;
  return `$${v.toFixed(자리)}`;
}

/** 오늘(이 기기 날짜) 'YYYY-MM-DD' */
function 오늘글(오늘: Date): string {
  const 두 = (n: number) => String(n).padStart(2, "0");
  return `${오늘.getFullYear()}-${두(오늘.getMonth() + 1)}-${두(오늘.getDate())}`;
}

/** 캘린더에 넣을 배당 일정 — **공시된 날짜만**(기준일·입금일). 지난 주기로 미뤄 본 날짜는 '10월 초' 처럼
 *  뭉개서 보여 주는 값이라 캘린더에 하루로 박으면 확정처럼 보인다 — 빼고 몇 곳인지 센다 */
export function 배당일정들(줄들: 배당줄[], 오늘: Date = new Date()): { 일정들: 일정[]; 빠진수: number } {
  const 오늘날 = 오늘글(오늘);
  const 일정들: 일정[] = [];
  let 빠진수 = 0;
  for (const r of 줄들) {
    const 돈 = r.expected != null && r.expected > 0
      ? `받을 돈(세전) 약 ${r.currency === "USD" ? `$${r.expected.toFixed(2)}` : `${Math.round(r.expected).toLocaleString("ko-KR")}원`}`
      : null;
    const 열쇠 = `div-${r.market}-${r.symbol}`.replace(/[^A-Za-z0-9.-]/g, "");
    let 넣음 = false;
    if (r.confirmed && r.date >= 오늘날) {
      일정들.push({ 제목: `[배당 기준일] ${r.name}`, 시작: r.date, 고유: `${열쇠}-${r.date}-rec`,
        설명: ["그날까지 갖고 있어야 이번 배당을 받아요.", 돈].filter(Boolean).join("\n") });
      넣음 = true;
    }
    if (r.pay_date && r.pay_date >= 오늘날) {
      일정들.push({ 제목: `[배당 입금] ${r.name}`, 시작: r.pay_date, 고유: `${열쇠}-${r.pay_date}-pay`,
        설명: 돈 ?? undefined });
      넣음 = true;
    }
    if (!넣음 && !r.confirmed && r.date >= 오늘날) 빠진수 += 1;
  }
  일정들.sort((a, b) => a.시작.localeCompare(b.시작));
  return { 일정들, 빠진수 };
}

/** 배당 일정을 캘린더 파일로 — 배당 달력 머리에 붙는다 */
function 배당캘린더단추({ 줄들, 이름 }: { 줄들: 배당줄[]; 이름?: string }) {
  const [알림, set알림] = useState<string | null>(null);
  const { 일정들, 빠진수 } = useMemo(() => 배당일정들(줄들), [줄들]);
  const 받기 = () => {
    if (!일정들.length) {
      set알림(빠진수 ? `공시된 배당 날짜가 아직 없어요(예상 날짜 ${빠진수}곳은 공시되면 넣을 수 있어요)` : "앞으로 남은 배당 날짜가 없어요");
      return;
    }
    ics받기("dividends.ics", ics만들기(일정들, 이름 ? `배당 · ${이름}` : "배당 일정"));
    set알림(`${일정들.length}개 일정을 받았어요${빠진수 ? ` · 예상 날짜 ${빠진수}곳은 공시되면 다시 받으세요` : ""}`);
  };
  return (
    <span className="relative inline-flex">
      <button type="button" onClick={받기} title="공시된 기준일·입금일을 캘린더 파일로 받아요(아이폰·삼성·아웃룩)"
        className="inline-flex items-center gap-0.5 text-2xs font-semibold text-text-muted hover:text-accent-green">
        <CalendarPlus size={11} />캘린더
      </button>
      {알림 && (
        <span role="status" className="absolute right-0 top-full mt-1 z-10 w-60 rounded-lg border border-border bg-bg-elevated px-2.5 py-1.5 text-2xs text-text-secondary shadow-float break-keep"
          onClick={() => set알림(null)}>
          {알림}
        </span>
      )}
    </span>
  );
}

export default function DividendCalendar({ portfolioId, 이름, 보유, 미리보기 }: {
  /** 지금 보고 있는 포트폴리오. 없으면(전체 보기) 가진 것 전부 */
  portfolioId?: number;
  /** 포트폴리오 이름 — 무엇의 배당인지 제목에 밝힌다 */
  이름?: string;
  /** 심볼 → 내 몫. 배당률의 분모이자, 화면이 보고 있는 수량의 기준 */
  보유?: Record<string, 보유몫>;
  /** 로그인 전 미리보기. 주면 /portfolio/dividends(로그인 필요)를 안 부른다.
   *
   *  값은 지어낸 것이 아니다 — 공개 경로(/stocks/{market}/{symbol}/dividends)로
   *  받은 **실제 배당**에 예시 수량을 곱한 것이다. 두 경로가 같은 캐시를
   *  본다(hooks/usePortfolioPreview). */
  미리보기?: { items: 배당줄[]; pending: number };
}) {
  const 환율 = useExchangeRate();
  const 돈 = use돈();
  const 이번달 = new Date().getMonth() + 1;
  const [고른달, set고른달] = useState<number>(이번달);
  /* 세전으로 시작한다. 세후가 기본이면 '내가 아는 배당금과 다른데?' 가
     먼저 오고, 왜 다른지는 한참 뒤에야 눈에 띈다 */
  const [세후로, set세후로] = useState(false);
  /* 종목별로 볼까 날짜별로 볼까 — **날짜별이 기본이다.**

     이 화면이 답해야 할 질문은 '언제 얼마 들어오나' 다. 종목별로 접으면
     그 달 합계만 남아서, 주배당(연 52회)은 "이번 주 금요일에 얼마" 를
     아무 데서도 못 본다. 배당 앱들이 날짜를 머리글로 세우고 그걸
     첫 화면으로 두는 이유가 그것이다.

     종목별은 '어느 종목이 제일 많이 주나' 를 볼 때 쓴다 — 궁금할 때
     한 번 누르는 쪽이지, 매번 먼저 보는 쪽이 아니다. */
  const [보기, set보기] = useState<"종목" | "날짜">("날짜");
  /* 종목별 줄에서 근거(주기·배당월·지난 같은 달 금액)를 펴 놓은 종목들.
     기본은 다 접힘이다 — 매번 보고 싶은 것은 '몇 주 × 얼마 = 얼마' 뿐이고,
     근거는 그 예상이 어디서 나왔나를 따질 때만 본다. */
  const [펼친것, set펼친것] = useState<Set<string>>(() => new Set());
  const 펴기 = (키: string) => set펼친것((앞) => {
    const 뒤 = new Set(앞);
    // eslint-disable-next-line @typescript-eslint/no-unused-expressions
    뒤.has(키) ? 뒤.delete(키) : 뒤.add(키);
    return 뒤;
  });

  const { data, isLoading, isError, error, refetch } =
    use배당달력(portfolioId, !미리보기);      // 미리보기는 공개 경로로 따로 받는다

  const 받은것 = 미리보기 ?? data;
  const 줄들 = useMemo<배당줄[]>(
    // 예시에는 '내 몫' 이 따로 없다 — 예시 수량이 곧 내 몫이다
    () => (미리보기 ? 미리보기.items : 내몫으로(data?.items ?? [], 보유)),
    [data, 보유, 미리보기],
  );
  const 아직 = 받은것?.pending ?? 0;

  /* 확정과 예상을 갈라서 센다. 큰 숫자는 둘을 더한 한 해 전체라 '올해 예상 배당' 이라 부르고, 그 밑에 받은 몫과
     예상 몫을 갈라 적는다 — 더한 값을 '받은 배당' 처럼 적으면 절반이 작년 값인 숫자를 확정처럼 보여 주는 셈이다 */
  const { 확정: 월별확정, 예상: 월별예상 } =
    useMemo(() => 달마다갈라(줄들, 환율, 세후로), [줄들, 환율, 세후로]);
  const 월별 = useMemo(() => 월별확정.map((v, i) => v + 월별예상[i]), [월별확정, 월별예상]);
  const 한해확정 = useMemo(() => 월별확정.reduce((s, v) => s + v, 0), [월별확정]);
  const 한해예상 = useMemo(() => 월별예상.reduce((s, v) => s + v, 0), [월별예상]);
  const 한해 = 한해확정 + 한해예상;
  const 최대 = useMemo(() => Math.max(...월별, 1), [월별]);

  /* ── 배당률 두 가지 ──
     투자배당률  한 해 배당 ÷ 내가 넣은 돈. 내가 산 가격이 기준이라
                 오래 가진 사람일수록 높아진다 — '내 배당률' 이다.
     시가배당률  한 해 배당 ÷ 지금 평가금액. 지금 사는 사람이 받게 될
                 배당률에 가깝다.
     둘은 다른 이야기이고, 배당 앱들이 나란히 놓는 이유가 그것이다. */
  const 분모 = useMemo(() => {
    if (!보유) return null;
    let 원가 = 0, 평가 = 0;
    for (const v of Object.values(보유)) { 원가 += v.원가; 평가 += v.평가; }
    return { 원가, 평가 };
  }, [보유]);
  const 투자배당률 = 분모 && 분모.원가 > 0 ? (한해 / 분모.원가) * 100 : null;
  const 시가배당률 = 분모 && 분모.평가 > 0 ? (한해 / 분모.평가) * 100 : null;

  /** 고른 달에 주는 종목들 — 금액 큰 순 */
  const 그달것 = useMemo(() => 줄들
    .filter((r) => (r.schedule?.length
      ? r.schedule.some((x) => x.month === 고른달)
      : r.months?.includes(고른달)))
    /* 그 달의 **실제** 금액을 쓴다. 예전에는 마지막 회차 금액을 모든
       달에 똑같이 써서, 결산배당이 붙는 달과 아닌 달이 같아 보였다 */
    .map((r) => ({ r, 금액: 달금액(r, 고른달, 환율, 세후로) }))
    .sort((a, b) => b.금액 - a.금액), [줄들, 고른달, 환율, 세후로]);

  /** 같은 달을 날짜 머리글로 묶은 것 */
  const 날짜칸들 = useMemo(
    () => 날짜별로(줄들, 고른달, 환율, 세후로), [줄들, 고른달, 환율, 세후로]);
  /* 날짜를 하나도 모르는 달이면 '날짜별' 이 텅 빈다. 그럴 때 칩을
     보여 주면 눌러 놓고 빈 화면을 보게 된다 */
  const 날짜로볼수있나 = 날짜칸들.length > 0;
  const 실제보기 = 날짜로볼수있나 ? 보기 : "종목";

  const 틀 = (속: React.ReactNode) => (
    <Card className="flex flex-col gap-3">
      <div className="flex items-center gap-1.5">
        <CalendarDays size={14} className="text-accent-green" />
        <span className="text-sm font-semibold text-text-primary">배당 달력</span>
        {미리보기 && <span className="text-2xs font-medium text-text-dim">예시 수량 · 실제 배당</span>}
        {/* 탭을 바꾸면 목록도 바뀐다. 무엇의 배당인지 안 적으면
            '왜 아까랑 다르지' 가 된다 */}
        {이름 && <span className="text-2xs text-text-dim truncate">{이름}</span>}
        <span className="ml-auto shrink-0 flex items-center gap-2">
          {아직 > 0 && <span className="text-2xs text-text-dim">{아직}개 확인 중</span>}
          {/* 예시(로그인 전)에는 안 붙인다 — 내 종목이 아니다 */}
          {!미리보기 && 줄들.length > 0 && <배당캘린더단추 줄들={줄들} 이름={이름} />}
        </span>
      </div>
      {속}
    </Card>
  );

  if (!미리보기 && isError) return 틀(<못불러옴 사유={error} 다시={() => refetch()} compact />);
  if (!미리보기 && isLoading) return 틀(<div className="h-24 rounded-lg bg-bg-elevated animate-pulse" />);

  if (줄들.length === 0) {
    return 틀(
      <p className="py-4 text-center text-xs text-text-dim break-keep">
        {아직 > 0
          ? "배당 일정을 확인하는 중이에요. 잠시 뒤 다시 열어 보세요."
          : portfolioId
            ? "이 포트폴리오에는 배당을 주는 종목이 없어요."
            : "배당을 주는 종목이 아직 없어요."}
      </p>,
    );
  }

  return 틀(
    /* 넓은 화면(lg)에서는 두 칸 — 왼쪽 한 해(합계·배당률·월별 막대), 오른쪽 고른 달 내역. 한 줄로 쌓으면 PC 에서
       막대가 화면 폭을 다 쓰고 내역은 그 아래로 밀려, 막대를 누를 때마다 눈이 위아래로 오갔다 */
    <div className="flex flex-col gap-3 lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:gap-x-6 lg:items-start">
      <div className="flex flex-col gap-3 min-w-0">
      {/* ── 세전 / 세후 ──
          배당 앱들이 '세금 0% 적용' 같은 칩으로 켜고 끈다. 실제로 통장에
          꽂히는 돈은 세후인데, 어느 쪽을 보고 있는지 안 적으면 두 화면이
          말이 안 맞는다 */}
      <div className="flex items-center justify-between gap-2 -mt-0.5">
        <span className="text-2xs text-text-muted">한 해 {세후로 ? "실수령" : "예상"}</span>
        <div className="flex rounded-lg border border-border overflow-hidden shrink-0" role="group" aria-label="세금 적용">
          {([false, true] as const).map((v) => (
            <button
              key={String(v)}
              onClick={() => set세후로(v)}
              aria-pressed={세후로 === v}
              className={`px-2.5 py-1 text-2xs font-semibold transition-colors ${
                세후로 === v ? "bg-accent-green text-white" : "text-text-muted hover:text-text-primary hover:bg-bg-elevated"
              }`}
            >{v ? "세후" : "세전"}</button>
          ))}
        </div>
      </div>

      {/* 한 해에 얼마 — 이 화면에서 제일 먼저 보고 싶은 숫자.
          그 옆에 배당률 둘. 금액만 있으면 '많이 받는 건가' 를 알 수 없다 */}
      {/* 좁은 화면에서는 금액이 한 줄을 다 쓴다.
          세 칸을 나란히 두면 휴대폰 폭에서 '1,234,567원' 이 잘려
          '1,234,5…' 가 된다 — 제일 먼저 보고 싶은 숫자가 못 읽히는 셈이다.
          넓은 화면에서는 셋을 나란히 둔다(자리가 남는다) */}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 -mt-1">
        <div className="flex flex-col gap-0.5 col-span-2 sm:col-span-1 min-w-0">
          <span className="text-2xs text-text-dim whitespace-nowrap flex items-center gap-1">
            올해 예상 배당
            {/* 아직 못 받은 종목이 있으면 이 숫자는 **부분합**이다.
                그걸 안 밝히면 사람은 이 값을 전체로 믿는다 — 실제로
                '전체가 포트폴리오 하나보다 작다' 는 제보가 그래서 나왔다.
                곧 채워지므로 오류가 아니라 '아직' 이라고 적는다. */}
            {아직 > 0 && (
              <span className="text-accent-yellow font-medium">· {아직}개 빠짐</span>
            )}
          </span>
          {/* 1~12월 한 해 전체 — 이미 받은 달 + 남은 달 예상(사용자: "올해받은배당을 올해예상배당으로 바꾸고 1~12월까지
              한해 받을 배당을 모두 반영해줘"). 막대 열두 칸의 합과 같고, 배당률 둘도 이 값으로 낸다 */}
          <span className={`text-xl sm:text-lg leading-tight font-mono font-bold num truncate ${
            아직 > 0 ? "text-text-secondary" : "text-text-primary"
          }`} data-testid="한해배당">
            {돈.원(한해)}
            {아직 > 0 && <span className="text-sm text-text-dim">＋</span>}
          </span>
          {/* ── 받은 것과 예상은 갈라 적는다 ──
              "작년이랑 올해는 배당금이 다르잖아" — 맞는 말이다. 아직
              안 온 달은 작년 값에 올해 흐름을 얹은 **예상**이지 확정이
              아니다. 한 숫자 아래에 무엇이 확정이고 무엇이 예상인지 적는다 */}
          {/* 자르지 않고 묶음마다 줄을 바꾼다 — PC 두 칸 배치(1280px)에서 '남은 달 예상' 금액이 '…' 로 가려졌다 */}
          {한해예상 > 0 && (
            <span className="text-2xs text-text-dim leading-snug" data-testid="예상배당">
              <span className="whitespace-nowrap">받은 {돈.원(한해확정)}</span>
              {" · "}
              <span className="whitespace-nowrap">남은 달 예상 {돈.원(한해예상)}</span>
              <span className="opacity-70 whitespace-nowrap"> · 작년 기준</span>
            </span>
          )}
        </div>
        {([
          { 이름: "투자 배당률", 값: 투자배당률, 설명: "내가 넣은 돈 대비" },
          { 이름: "시가 배당률", 값: 시가배당률, 설명: "지금 평가금액 대비" },
        ] as const).map((c) => (
          <div key={c.이름} className="flex flex-col gap-0.5 min-w-0">
            <span className="text-2xs text-text-dim whitespace-nowrap" title={c.설명}>{c.이름}</span>
            <span className="text-lg leading-tight font-mono font-bold text-accent-green num">
              {/* 분모를 모르면 안 쓴다. 0% 로 적으면 '배당이 없다' 가 된다 */}
              {c.값 == null ? "—" : `${c.값.toFixed(2)}%`}
            </span>
          </div>
        ))}
      </div>

      {세후로 && (
        <p className="text-2xs text-text-dim break-keep -mt-1.5">
          국내 {(원천징수.국내 * 100).toFixed(1)}%(소득세+지방소득세), 해외 {(원천징수.해외 * 100).toFixed(0)}%(미국 원천징수)를
          뗀 어림값이에요. 한 해 금융소득이 2,000만원을 넘으면 종합과세로 달라져요.
        </p>
      )}

      {/* ── 월별 막대 ──
          목록만으로는 '어느 달이 비는가' 가 안 보인다 */}
      <div className="flex items-end gap-1 -mx-0.5">
        {월별.map((v, i) => {
          const m = i + 1;
          const 고름 = m === 고른달;
          const 높이 = v > 0 ? Math.max(6, Math.round((v / 최대) * 44)) : 3;
          /* 이 달 값이 전부 예상인가 — 확정이 한 푼도 없으면 그렇다 */
          const 예상뿐인달 = v > 0 && 월별확정[i] === 0;
          return (
            <button
              key={m}
              onClick={() => set고른달(m)}
              aria-pressed={고름}
              aria-label={`${m}월 ${v > 0 ? `${돈.원(v)}${월별확정[i] === 0 ? " (작년 기준 예상)" : ""}` : "배당 없음"}`}
              className="flex-1 flex flex-col items-center justify-end gap-0.5 group min-w-0"
            >
              <span className={`text-2xs leading-none tabular-nums truncate w-full text-center transition-colors ${
                고름 ? "text-accent-green font-bold" : "text-text-dim"
              }`}>{짧은돈(v)}</span>
              <span
                /* 높이를 변수로 넘겨 화면 폭에 따라 늘린다. 인라인
                   style 로는 반응형을 못 쓴다 — PC 에서 44px 짜리 막대는
                   너무 납작해서 달끼리 비교가 안 된다.

                   확정과 예상은 무늬로 가른다. 아직 안 온 달은 작년 값에
                   올해 흐름을 얹은 예상인데, 같은 색으로 그리면 확정과
                   구분이 안 된다 — 빗금을 넣는다 */
                style={{
                  ["--막대" as string]: `${높이}px`,
                  ...(예상뿐인달 ? {
                    backgroundImage:
                      "repeating-linear-gradient(45deg, transparent 0 3px, rgba(255,255,255,.18) 3px 6px)",
                  } : {}),
                } as React.CSSProperties}
                title={예상뿐인달 ? `${m}월 — 작년 기준 예상` : undefined}
                className={`w-full rounded-t-[3px] transition-colors h-[var(--막대)] sm:h-[calc(var(--막대)*1.6)] lg:h-[calc(var(--막대)*2.2)] ${
                  고름 ? "bg-accent-green"
                       /* 예상뿐인 달은 점선 테두리도 — 옅은 칠과 흰 빗금만으로는 밝은 화면에서 막대가 안 보여,
                          '12월 5만' 글자 아래가 비어 고장처럼 보였다 */
                       : v > 0 ? (예상뿐인달 ? "bg-accent-green/12 group-hover:bg-accent-green/25 border border-dashed border-accent-green/60"
                                             : "bg-accent-green/25 group-hover:bg-accent-green/40")
                               : "bg-bg-elevated"
                }`}
              />
              <span className={`text-2xs leading-none transition-colors ${
                고름 ? "text-accent-green font-bold" : "text-text-dim"
              }`}>{m}</span>
            </button>
          );
        })}
      </div>

      </div>

      {/* ── 고른 달 내역 ── */}
      <div className="flex flex-col gap-3 min-w-0 lg:border-l lg:border-border/50 lg:pl-6" data-testid="고른달내역">
      <div className="flex items-center justify-between gap-2 pt-1 border-t border-border/50 lg:pt-0 lg:border-t-0">
        <span className="text-sm font-semibold text-text-primary shrink-0">
          {고른달}월
          {고른달 === 이번달 && (
            <span className="ml-1 text-2xs text-accent-green font-medium">이번 달</span>
          )}
        </span>
        {/* 종목별 ↔ 날짜별.
            주배당은 날짜별이라야 읽힌다 — 한 달에 네다섯 번 들어오는데
            종목별로 접으면 그 달 합계 한 줄만 남는다 */}
        {날짜로볼수있나 && (
          <div className="flex rounded-lg border border-border overflow-hidden ml-auto" role="group" aria-label="보기 방식">
            {/* 날짜별이 왼쪽이다 — 기본이 왼쪽에 있어야 지금 어느 쪽을
                보고 있는지가 눈에 걸린다 */}
            {(["날짜", "종목"] as const).map((v) => (
              <button
                key={v}
                onClick={() => set보기(v)}
                aria-pressed={실제보기 === v}
                className={`px-2.5 py-1 text-2xs font-semibold transition-colors ${
                  실제보기 === v ? "bg-accent-green text-white" : "text-text-muted hover:text-text-primary hover:bg-bg-elevated"
                }`}
              >{v === "날짜" ? "날짜별" : "종목별"}</button>
            ))}
          </div>
        )}
        <span className="text-sm font-mono font-semibold text-accent-green num shrink-0">
          {월별[고른달 - 1] > 0 ? 돈.원(월별[고른달 - 1]) : "—"}
        </span>
      </div>

      {실제보기 === "날짜" ? (
        /* ── 날짜별 ──
           날짜를 머리글로 세우고 그 밑에 종목을 단다.
             08.25
               MSFO   22주 × 195원   3,631원
           지난 것과 앞으로의 것을 절대 한 칸에 섞지 않는다 — 하나는
           실제로 들어온 돈이고 하나는 추정이다. */
        <ul className="flex flex-col">
          {날짜칸들.map((칸) => (
            <li key={칸.date} className="border-b border-border/50 last:border-b-0 pb-2 mb-1 last:mb-0">
              <div className="flex items-baseline justify-between gap-2 py-1.5">
                <span className="flex items-baseline gap-1.5 min-w-0">
                  <span className="text-xs font-bold text-text-primary tabular-nums">
                    {점날짜(칸.date)}
                  </span>
                  <span className="text-2xs text-text-dim shrink-0">
                    {"일월화수목금토"[new Date(`${칸.date}T00:00:00`).getDay()]}
                  </span>
                  {/* 올해가 아니면 몇 년 것인지 밝힌다. 안 적으면
                      작년 8월 기록이 올해 것으로 읽힌다 */}
                  {칸.date.slice(0, 4) !== String(new Date().getFullYear()) && (
                    <span className="text-2xs text-text-dim shrink-0">{칸.date.slice(0, 4)}년</span>
                  )}
                  {칸.예상 && (
                    <span className="text-2xs px-1 py-px rounded bg-bg-elevated text-text-dim shrink-0">예상</span>
                  )}
                </span>
                <span className={`text-xs font-mono font-semibold num whitespace-nowrap ${
                  칸.예상 ? "text-text-secondary" : "text-accent-green"
                }`}>{돈.원(칸.합계)}</span>
              </div>
              <ul className="flex flex-col gap-1 pl-2.5 border-l-2 border-border/50">
                {칸.줄들.map(({ r, 주당, 금액 }) => (
                  <li key={`${r.market}:${r.symbol}`}
                      className="flex items-baseline justify-between gap-2">
                    <span className="text-xs text-text-primary truncate min-w-0">{r.name}</span>
                    {/* 사진의 앱과 같은 모양 — '22주 × 195원'.
                        곱셈이 보이면 그 아래 금액을 눈으로 검산할 수 있다 */}
                    <span className="text-2xs text-text-dim whitespace-nowrap ml-auto shrink-0">
                      {r.shares ? `${r.shares.toLocaleString("ko-KR")}주 × ` : ""}
                      {원본돈(주당, r.currency)}
                    </span>
                    <span className="text-2xs font-mono text-text-secondary num whitespace-nowrap shrink-0 w-[4.5rem] text-right">
                      {돈.원(금액)}
                    </span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      ) : 그달것.length === 0 ? (
        <p className="py-3 text-center text-2xs text-text-dim">이 달에는 들어오는 배당이 없어요</p>
      ) : (
        <ul className="flex flex-col">
          {그달것.map(({ r, 금액 }) => {
            /* 이번 회차(r.date)가 이 달이면 확정/추정 날짜와 D-day 를 적는다.
               다른 달도 이제는 날짜를 안다 — 서버가 그 달에 **실제로 준 날**
               (schedule.day)을 보내 준다. 예전에는 '3월' 이라고만 적었다. */
            const 예정 = 고른달 === Number(r.date.split("-")[1]);
            /* 'D-3' / '오늘' / '입금 D-2' / '지남' 을 한자리에서 고른다.
               예전에는 여기서 남은날() <= 0 을 죄다 '오늘' 로 묶었다 —
               엿새 지난 기준일에도 '오늘' 이 찍혔다 */
            const 남은 = 예정 ? 남은글(r) : null;
            const 그날 = 그달날(r, 고른달);
            const 주당 = r.schedule?.find((x) => x.month === 고른달)?.amount
              ?? (예정 ? (r.next_amount ?? r.last_amount) : r.last_amount);
            const 실제 = 실제값인가(r, 고른달);
            const 지난것 = 그달지난배당(r, 고른달);
            const 기준 = 기준글(r, 고른달);
            /* 그 달에 실제로 받은 날들 / 앞으로 받을 날들.
               주배당은 한 달에 네다섯 번이라 한 줄로는 못 적는다 */
            const 받은날들 = 그달날들(r, 고른달);
            const 받을날들 = 앞으로그달(r, 고른달);
            const 여러번 = 받은날들.length > 1 || 받을날들.length > 1;
            const 키 = 배당키(r.market, r.symbol);
            const 펼침 = 펼친것.has(키);

            /* 그 달에 정말 얼마였나 — 같은 달만 골라 해마다.
               예전에는 마지막 세 회차를 그냥 보여 줬다. 3월을 보고 있는데
               12·9·6월 금액이 나오니, 옆의 '3월 예상' 을 검산하는 데
               아무 도움이 안 됐다.

               좁은 화면에서는 이름 아래에, 넓은 화면에서는 따로 칸에
               둔다 — 한 줄에 넷을 나란히 두면 휴대폰에서 다 뭉개진다. */
            const 근거있나 = !!(r.cycle
              || 배당월글(r.months)
              || 지난것.length > 0
              || (r.pay_date && r.pay_date !== r.date));
            const 지난배당글 = 지난것.length > 0
              ? `${고른달}월 ${지난것.map((x) => `${x.year} ${원본돈(x.amount, r.currency)}`).join(" · ")}`
              : null;

            return (
              /* 칸을 격자로 잡는다.
                 flex 로 두면 넓은 화면에서 가운데 칸(flex-1)이 남는
                 자리를 통째로 먹어, 종목 이름과 금액이 1,000px 떨어져
                 앉는다 — 눈이 그 사이를 건너다녀야 해서 한 줄로 안 읽힌다.
                 격자로 잡으면 남는 자리가 칸끼리 나뉜다. */
              <li key={`${r.market}:${r.symbol}`}
                  className="grid grid-cols-[3.5rem_minmax(0,1fr)_auto] sm:grid-cols-[4rem_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-1 py-2.5 border-b border-border/50 last:border-b-0">
                <div className="flex flex-col items-center pt-0.5">
                  {예정 && 남은 ? (
                    <>
                      <span className={`text-2xs font-semibold ${
                        남은.강조 ? "text-accent-green"
                                  : r.confirmed ? "text-accent-green/80" : "text-text-dim"
                      }`}>{남은.글}</span>
                      <span className="text-2xs text-text-dim whitespace-nowrap">
                        {r.confirmed ? 날짜글(r.date) : 어림날짜글(r.date)}
                      </span>
                      {/* 이 화면이 답해야 할 질문은 '언제 들어오나' 다.
                          위 날짜는 **기준일**(그날까지 갖고 있어야 받는 날)
                          이지 입금일이 아니다. 둘은 보통 몇 주 차이가 난다.
                          공시된 지급일이 있으면 같이 적는다 — 어느 날짜를
                          세고 있는지 화면이 안 밝히는 게 제일 나쁘다. */}
                      {r.pay_date && r.pay_date !== r.date && (
                        <span className="text-2xs text-accent-green whitespace-nowrap">
                          입금 {날짜글(r.pay_date).replace("월 ", "/").replace("일", "")}
                        </span>
                      )}
                    </>
                  ) : 그날 != null ? (
                    <>
                      <span className="text-2xs text-text-secondary whitespace-nowrap">
                        {고른달}월 {그날}일
                      </span>
                      {/* 몇 년 것인지 그대로 적는다.
                          예전에는 조건 없이 '작년 기준' 이었다 — 올해 이미
                          받은 달에도 그 말이 찍혔다. 한 종목의 열두 칸은
                          서로 다른 해에서 나온다. */}
                      {기준 && (
                        <span className={`text-2xs ${
                          기준 === "올해 확정" ? "text-accent-green" : "text-text-dim"
                        }`}>{기준}</span>
                      )}
                    </>
                  ) : (
                    <span className="text-2xs text-text-dim">{고른달}월</span>
                  )}
                </div>

                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <p className="text-xs font-medium text-text-primary truncate">{r.name}</p>
                    {/* 확정과 예상을 섞지 않는다 */}
                    {예정 && (
                      <span className={`text-2xs px-1 py-px rounded shrink-0 ${
                        r.confirmed
                          ? "bg-accent-green/15 text-accent-green"
                          : "bg-bg-elevated text-text-dim"
                      }`}>{r.confirmed ? "확정" : "예상"}</span>
                    )}
                  </div>
                  {/* ── 한 줄로 줄인다 ──

                      '정보가 너무 많이 나온다' 는 말을 들었다. 실제로
                      찍어 보니 한 종목에 이름·배지·수량·주당·회차·평균·
                      주기·배당월·지난배당까지 아홉 가지가 깔려 있었다.

                      매번 보고 싶은 것은 셋뿐이다 — **무엇을, 몇 주 ×
                      얼마로, 얼마 받나.** 나머지(주기·배당월·지난 같은 달
                      금액)는 '이 예상이 어디서 나왔나' 를 따질 때 보는
                      근거다. 지우지 않고 눌러서 펴 보게 접어 둔다. */}
                  <p className="text-2xs text-text-dim truncate">
                    {r.shares ? `${r.shares.toLocaleString("ko-KR")}주 × ` : ""}
                    {원본돈(주당 ?? 0, r.currency)}
                    {/* 한 달에 여러 번 주는 종목이면 그 달 **합계**다.
                        회차 수를 안 적으면 한 번에 그만큼 준다고 읽힌다 */}
                    {여러번 && <span className="text-text-muted"> ({받은날들.length || 받을날들.length}회 합계)</span>}
                    {/* 실제로 받은 값이 아니면 그렇다고 적는다.
                        주·월배당은 아직 한 해가 안 찬 종목의 빈 달을
                        평균으로 메운다 — 그걸 실제인 척 두면, 그 숫자로
                        한 해 계획을 세우는 사람이 생긴다 */}
                    {!실제 && <span className="text-text-muted"> (평균)</span>}
                  </p>

                  {/* 근거는 눌러야 나온다 */}
                  {근거있나 && (
                    <button
                      onClick={() => 펴기(키)}
                      aria-expanded={펼침}
                      className="mt-0.5 inline-flex items-center gap-0.5 text-2xs text-text-dim hover:text-accent-green transition-colors"
                    >
                      {펼침 ? "접기" : "자세히"}
                      <ChevronDown size={11} className={펼침 ? "rotate-180 transition-transform" : "transition-transform"} />
                    </button>
                  )}
                  {펼침 && (
                    <div className="mt-1 flex flex-col gap-0.5">
                      {/* 주기와 배당월은 한 줄 — '분기배당 · 3·6·9·12월'.
                          예전엔 '분기배당' 과 '배당월 3·6·9·12' 가 두 줄로 갈라져
                          있었다(사용자: "분기배당 / 배당월 1,3,6 이런식으로 줄바꿈
                          하는 것도 별로야"). 달 목록은 중간에서 꺾지 않는다.
                          몇 월에 주는지는 분기배당이라도 회사마다 다르다.
                          한 달짜리·열두 달은 안 적는다 — '8월' 은 바로 위에 적힌
                          것을 한 번 더 말하고, 열두 달은 '월배당' 이 이미 말한다 */}
                      {(r.cycle || 배당월글(r.months)) && (
                        <p className="text-2xs text-text-dim whitespace-nowrap" data-testid="배당주기">
                          {[r.cycle ? `${r.cycle}배당` : null, 배당월글(r.months)].filter(Boolean).join(" · ")}
                        </p>
                      )}
                      {지난배당글 && (
                        <p className="text-2xs text-text-muted break-keep">지난 {지난배당글}</p>
                      )}
                      {r.pay_date && r.pay_date !== r.date && (
                        <p className="text-2xs text-text-dim">
                          <span className="whitespace-nowrap">기준일 {날짜글(r.date)}</span>
                          {" · "}
                          <span className="whitespace-nowrap">입금일 {날짜글(r.pay_date)}</span>
                        </p>
                      )}
                    </div>
                  )}
                </div>

                {/* 수량이 0이면 금액을 안 쓴다 — '0원' 은 '배당을 안 준다'
                    로 읽힌다 */}
                {금액 > 0 && (
                  <div className="flex flex-col items-end">
                    <span className="text-xs sm:text-sm font-mono font-semibold text-accent-green num whitespace-nowrap">
                      {돈.원(금액)}
                    </span>
                    {/* 환산값만 있으면 맞는지 확인할 길이 없다 */}
                    {r.currency !== "KRW" && (
                      <span className="text-2xs text-text-dim whitespace-nowrap">
                        {돈.글(원본돈(금액 / (환율 || 1), r.currency))}
                      </span>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      </div>
    </div>,
  );
}
