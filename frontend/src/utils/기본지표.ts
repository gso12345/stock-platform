/**
 * 종목의 기본 지표(PER·EPS·ROE·마진…) — 세 출처를 차례로 메운다.
 *
 *   detail(시세와 같이 오는 값) → fundamentals(지표 응답) → 지표 이력(연간 최근값)
 *
 * 통계(차트 아래)와 재무제표 탭의 '기본 지표' 가 **같은 함수**로 셈한다. 예전엔 재무 탭 안에서만 셈하고 통계는 그
 * 결과를 빌려 썼는데, 탭을 나누면서 둘이 따로 셈하게 되면 한 화면에서 PER 이 두 값이 될 수 있다.
 *
 * 지표 이력의 최근값은 **연간**에서 꺼낸다(없으면 분기). 예전엔 재무 탭에서 고른 연간/분기를 따라가서, 분기를 고른
 * 사람에게는 통계의 PER 이 바뀌었다 — 고른 것은 표의 기간이지 지금 PER 의 출처가 아니다.
 */

/** 0 도 '없음' 으로 본다 — PER 0배·EPS 0원인 회사는 없다. 서버가 못 구하면 0.0 을 주는 곳이 있어(kis_service)
 *  그대로 두면 뒤의 출처가 채워져 있어도 0 이 이겼다. 마진·부채비율처럼 0 이 실제 값일 수 있는 칸에는 안 쓴다 */
export const 유효 = (v: unknown): number | null =>
  typeof v === "number" && v !== 0 && Number.isFinite(v) ? v : null;

type 행 = Record<string, any>;

/** 이력에서 값이 있는 가장 최근 행 */
export function 최근행(행들: readonly 행[] | undefined): 행 {
  const 있는 = (행들 ?? []).filter((r) =>
    r && (r.revenue != null || r.op_income != null || r.net_income != null || r.per != null || r.pbr != null || r.roe != null));
  return [...있는].sort((a, b) => String(b.period).localeCompare(String(a.period)))[0] ?? {};
}

export interface 기본지표값 {
  per: number | null; pbr: number | null; psr: number | null; eps: number | null; bps: number | null;
  roe: number | null; roa: number | null; op_margin: number | null; net_margin: number | null;
  gross_margin: number | null; debt_ratio: number | null; current_ratio: number | null; quick_ratio: number | null;
  forward_per: number | null; peg: number | null; ev_ebitda: number | null; ev_revenue: number | null;
  enterprise_value: number | null; forward_eps: number | null; beta: number | null; payout_ratio: number | null;
  market_cap: number | null; week52_high: number | null; week52_low: number | null; dividend_yield: number | null;
}

/**
 * @param d       detail 응답(시세와 같이 온 지표)
 * @param fd      fundamentals 응답
 * @param 이력    metrics-history 응답({annual, quarterly})
 * @param 다음EPS 가장 가까운 연간 컨센서스 EPS 추정치 — 선행 PER 이 없을 때 현재가 ÷ 이것으로 어림한다
 */
export function 기본지표채우기(d: 행 | null | undefined, fd: 행 | null | undefined,
                               이력: { annual?: 행[]; quarterly?: 행[] } | null | undefined,
                               다음EPS?: number | null): 기본지표값 {
  const 원 = d ?? {};
  const f = fd ?? {};
  const 연간 = 최근행(이력?.annual);
  const 최근 = Object.keys(연간).length ? 연간 : 최근행(이력?.quarterly);
  const 어림선행PER = 원.price && 다음EPS && 다음EPS > 0 ? Math.round((원.price / 다음EPS) * 100) / 100 : null;
  return {
    per:  유효(원.per) ?? 유효(f.per) ?? 최근.per ?? null,
    pbr:  유효(원.pbr) ?? 유효(f.pbr) ?? 최근.pbr ?? null,
    psr:  유효(원.psr) ?? 유효(f.psr) ?? 최근.psr ?? null,
    eps:  유효(원.eps) ?? 유효(f.eps) ?? 최근.eps ?? null,
    bps:  유효(원.bps) ?? 유효(f.bps) ?? 최근.bps ?? null,
    roe:  유효(원.roe) ?? 유효(f.roe) ?? 최근.roe ?? null,
    roa:  원.roa ?? f.roa ?? null,
    op_margin:     원.op_margin     ?? f.op_margin     ?? 최근.op_margin     ?? null,
    net_margin:    원.net_margin    ?? f.net_margin    ?? 최근.net_margin    ?? null,
    gross_margin:  원.gross_margin  ?? f.gross_margin  ?? 최근.gross_margin  ?? null,
    debt_ratio:    원.debt_ratio    ?? f.debt_ratio    ?? 최근.debt_ratio    ?? null,
    current_ratio: 원.current_ratio ?? f.current_ratio ?? 최근.current_ratio ?? null,
    quick_ratio:   원.quick_ratio   ?? f.quick_ratio   ?? 최근.quick_ratio   ?? null,
    forward_per:      원.forward_per      ?? f.forward_per      ?? 어림선행PER ?? null,
    peg:              원.peg              ?? f.peg              ?? 최근.peg ?? null,
    ev_ebitda:        원.ev_ebitda        ?? f.ev_ebitda        ?? null,
    ev_revenue:       원.ev_revenue       ?? f.ev_revenue       ?? null,
    enterprise_value: 원.enterprise_value ?? f.enterprise_value ?? null,
    /* 선행 EPS 도 컨센서스로 채운다 — 위 칸에 PER(선행)은 있는데 EPS(선행)만 '—' 였다(어림선행PER 와 같은 추정치) */
    forward_eps:      원.forward_eps      ?? f.forward_eps      ?? (다음EPS != null && 다음EPS !== 0 ? 다음EPS : null),
    beta:             원.beta             ?? f.beta             ?? null,
    payout_ratio:     원.payout_ratio     ?? f.payout_ratio     ?? null,
    /* 시세와 같이 와야 할 것들 — 미국에 상장한 해외 회사(TSMC·소니)는 시세 원천이 제 나라 주식의 값을 줘서 서버가 비워 보낸다.
       그때는 지표 응답(야후 — 달러)의 것. 0 은 '모른다' 다(ETF 는 원천이 시가총액을 안 줘 '0' 으로 나왔다).
       배당수익률의 0 은 '배당 없음' 이라 그대로 둔다 */
    market_cap:     유효(원.market_cap)  ?? 유효(f.market_cap)  ?? null,
    week52_high:    유효(원.week52_high) ?? 유효(f.week52_high) ?? null,
    week52_low:     유효(원.week52_low)  ?? 유효(f.week52_low)  ?? null,
    dividend_yield: 원.dividend_yield    ?? f.dividend_yield    ?? null,
  };
}

/**
 * 통계의 PER·EPS 를 메우려고 다음 출처를 부를까.
 *
 * 종목을 열 때마다 부르면 요청이 는다(0.15 CPU 서버). 그래서 앞 출처가 못 준 종목에서만 부른다. 다만 점검에서
 * 두 갈래의 헛걸음이 나왔다 —
 *   · ETF 는 PER·EPS 가 원래 없다. 그런데도 detail → fundamentals → metrics-history(가장 비싼 요청, 분당 제한)까지
 *     차례로 불렀다.
 *   · 적자 기업은 EPS 가 음수라 PER 이 원래 안 나온다. EPS 를 이미 아는데도 PER 을 찾으러 끝까지 갔다.
 */
export function 더찾을까(값: { per?: number | null; eps?: number | null } | null | undefined, ETF인가: boolean): boolean {
  if (ETF인가 || !값) return false;
  const eps = 유효(값.eps);
  if (eps == null) return true;                       // EPS 를 모른다
  if (유효(값.per) == null && eps > 0) return true;    // 흑자인데 PER 이 없다
  return false;                                       // 다 있거나, 적자라 PER 이 원래 없다
}
