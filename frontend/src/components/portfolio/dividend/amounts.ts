/** 배당 달력의 금액 — 내 주식 수로 셈하기, 원천징수, 원화로, 달마다 나누기(확정과 예상). */
import { type 배당줄 } from "@/api/stocks";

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
export function _원화로(r: 배당줄, 주당: number, 환율: number, 세후로: boolean): number {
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
