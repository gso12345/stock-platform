/**
 * 재무 탭 표·그래프의 값 — 지표 이력(야후)·재무제표(국내 DART / 해외 FMP)·컨센서스를 한 표로 맞춘다.
 *
 * 예전엔 StockDetail.tsx 안의 finTabData(useMemo)였다. 탭을 나누면서 재무 탭 묶음(FinancialTabContainer.tsx)이 이것을 쓰고,
 * 검사할 수 있게 화면에서 떼어 냈다. 계산은 예전 그대로다.
 */
type 행 = Record<string, any>;

export interface 재무표자료 {
  mh: 행[];
  fcst: 행[];
  periodLabel: (p: string) => string;
  mhYears: string[];
  allYears: string[];
  getVal: (key: string, year: string) => number | null;
}

/* 화면 이름 → 서버가 주는 이름. 해외(야후)는 eps_est · revenue_est · growth_est 셋뿐이라 op_income_est ·
   net_income_est 는 해외 종목에서 늘 '—' 다. 국내는 네이버 컨센서스(source 'naver')가 op_income_est ·
   net_income_est · roe_est · bps_est · per_est · pbr_est · op_margin_est … 까지 더 준다(서버 get_forecasts).
   매핑에 없는 칸은 '{칸}_est' 로 찾는다 */
const 예측키: Record<string, string> = {
  revenue: "revenue_est", op_income: "op_income_est",
  net_income: "net_income_est", eps: "eps_est",
};

/** 표를 만들 때 함께 쓰는 것 — 현재가는 예상(E) 열의 PER·PBR(지금 주가 ÷ 그해 예상 EPS·BPS)에 쓴다 */
export interface 재무표선택 {
  현재가?: number | null;
}

const 소수 = (v: number, 자리: number) => Math.round(v * 10 ** 자리) / 10 ** 자리;
const 수인가 = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/** 서버 _add_growth 와 같은 셈 — (이번 − 앞) ÷ |앞| × 100. 앞이 0·없음이면 없음 */
function 성장률(이번: number | null, 앞: number | null): number | null {
  if (!수인가(이번) || !수인가(앞) || 앞 === 0 || 이번 === 0) return null;
  return 소수(((이번 - 앞) / Math.abs(앞)) * 100, 2);
}

/** 숫자가 하나라도 있는 줄인가. 야후는 가장 오래된 해를 값 없이 줄 때가 있다(애플 2022) — 그대로 두면 표 맨 앞에 온통
 *  '—' 인 열이 선다 */
const 값있나 = (r: 행) => Object.entries(r).some(([칸, v]) => 칸 !== "period" && 수인가(v));

export function 재무표만들기(
  이력: Record<string, 행[] | undefined> | null | undefined,
  재무: Record<string, 행[] | undefined> | null | undefined,
  전망연간: 행[] | null | undefined,
  기간: "annual" | "quarterly",
  선택: 재무표선택 = {},
): 재무표자료 {
  const mh: 행[] = (이력?.[기간] ?? []).filter((r) =>
    r.revenue != null || r.op_income != null || r.net_income != null ||
    r.per != null || r.pbr != null || r.roe != null);
  const fcst: 행[] = (전망연간 ?? []).filter((r) => r.type === "forecast");

  /* 기간 이름표 — 연간 'YYYY', 분기 'YYYY-MM'. 야후 '2024-12-31' · DART '2024'·'2024Q1' · FMP '2024-03' 을 같은
     이름표로 줄여야 한다. 안 줄이면 같은 자료가 '2025'(야후) 와 '2025-06-30'(재무제표 응답이 야후 폴백을 탄 것)
     두 열로 서서, 값이 똑같은 칸이 나란히 찍혔다 */
  const periodLabel = (p: string) => (기간 === "quarterly" ? p.slice(0, 7) : p.slice(0, 4));

  /* 표가 지표 이력(야후)만 보던 때, 국내 종목은 야후가 비어 위 막대는 DART 값으로 그려지는데 아래 표는 통째로
     비었다. 재무제표 응답을 두 번째 출처로 쓴다(이미 받아 둔 것). 분기는 DART 의 분기 개념(1분기·반기·3분기)이
     달라 야후와 섞으면 열이 어긋나므로, 야후 쪽이 아예 비었을 때만 쓴다 */
  const finRaw: 행[] = 재무?.[기간]?.filter(값있나) ?? [];
  const fin: 행[] = (기간 === "annual" || mh.length === 0) ? finRaw : [];
  const finByPeriod = new Map<string, 행>(fin.map((r) => [periodLabel(String(r.period)), r]));

  const mhYears = [...new Set([
    ...mh.map((r) => periodLabel(String(r.period))),
    ...fin.map((r) => periodLabel(String(r.period))),
  ])].sort();

  /* 컨센서스(예측) 해를 실적 옆에 붙인다 — 분기 보기에는 안 붙인다(컨센서스는 연간으로만 온다). 실적이 이미 있는 해의
     추정치는 'E' 열로 또 세우지 않는다(연초에는 지난해 컨센서스가 아직 남아 있다) */
  const fcstYears = 기간 === "annual"
    ? [...new Set(fcst.map((r) => String(r.period).slice(0, 4)))]
        .filter((y) => !mhYears.includes(y))
        .sort()
        .map((y) => `${y}E`)
    : [];
  const allYears = [...mhYears, ...fcstYears];

  const 현재가 = 수인가(선택.현재가) && 선택.현재가 > 0 ? 선택.현재가 : null;

  /** 바로 앞 열(실적이든 예상이든)의 값 — 예상 열의 성장률을 셈한다 */
  const 앞열값 = (key: string, year: string): number | null => {
    const i = allYears.indexOf(year);
    return i > 0 ? getVal(key, allYears[i - 1]) : null;
  };

  /** 예상(E) 열 — 서버가 준 추정치, 없으면 추정치끼리·지금 주가로 셈한다.
   *  예전엔 매출·EPS 두 줄만 찼다(사용자: "예상 매출액나오는 건 좋은데 다른 지표는 없어서 허전해") */
  const 예상값 = (row: 행, key: string, year: string): number | null => {
    const 칸 = row as Record<string, number | null | undefined>;
    /* 배수는 지금 주가로 먼저 셈한다 — 위 칸의 PER(선행)(지금 주가 ÷ 예상 EPS)과 같은 값이 되게. 네이버가 준 PER·PBR 은
       네이버가 받아 둔 때의 주가로 셈한 것이라(서버가 하루 담아 둔다) 지금 주가를 모를 때만 쓴다. 예상 EPS 가 0 이하면
       (적자 예상) 배수를 비운다 */
    if (key === "per" || key === "forward_per") {
      // 예상 해의 PER 은 그 자체로 선행 PER 이다(네이버 'PER(E)' 와 같은 셈)
      const e = 칸.eps_est;
      if (현재가 && 수인가(e)) return e > 0 ? 소수(현재가 / e, 2) : null;
      return 수인가(칸.per_est) ? 칸.per_est : null;
    }
    if (key === "pbr") {
      const b = 칸.bps_est;
      if (현재가 && 수인가(b)) return b > 0 ? 소수(현재가 / b, 2) : null;
      return 수인가(칸.pbr_est) ? 칸.pbr_est : null;
    }
    const 직접 = 칸[예측키[key] ?? `${key}_est`];
    if (수인가(직접)) return 직접;
    switch (key) {
      case "op_margin": {
        const r = 칸.revenue_est, o = 칸.op_income_est;
        return 수인가(r) && r > 0 && 수인가(o) ? 소수((o / r) * 100, 2) : null;
      }
      case "net_margin": {
        const r = 칸.revenue_est, n = 칸.net_income_est;
        return 수인가(r) && r > 0 && 수인가(n) ? 소수((n / r) * 100, 2) : null;
      }
      case "revenue_growth":    return 성장률(예상값(row, "revenue", year), 앞열값("revenue", year));
      case "op_income_growth":  return 성장률(예상값(row, "op_income", year), 앞열값("op_income", year));
      case "net_income_growth": return 성장률(예상값(row, "net_income", year), 앞열값("net_income", year));
      case "eps_growth": {
        /* 야후는 EPS 성장률 추정(growth_est, 0.12 = 12%)을 따로 준다 — 야후의 EPS 추정은 조정 EPS 라 실적(회계 EPS)과
           견주면 부풀려진다. 그래서 야후 줄은 그것을 쓴다. 네이버 줄(국내)은 EPS 가 실적과 같은 기준이라 앞 열과 견준다
           — 같은 줄에 야후가 채운 growth_est 가 있어도 그것은 야후 EPS 의 성장률이다 */
        if ((row as 행).source !== "naver" && 수인가(칸.growth_est)) return 소수(칸.growth_est * 100, 2);
        return 성장률(예상값(row, "eps", year), 앞열값("eps", year));
      }
      default:
        return null;
    }
  };

  /** 지난 해의 선행 PER — 그해 말 주가 ÷ 다음 해 EPS(실적, 아직 없으면 예상). 그때의 예상치는 어디에도 남아 있지
   *  않아 다음 해 실제 EPS 로 셈한다(사용자: "선행 PER은 과거 자료가 없는 거야? 사용자설정에서 선행PER이 안나와서
   *  허전해"). 연간만 — 분기는 '다음 해' 가 없다 */
  const 지난선행PER = (year: string): number | null => {
    if (기간 !== "annual" || !/^\d{4}$/.test(year)) return null;
    const row = mh.find((r) => periodLabel(String(r.period)) === year) ?? finByPeriod.get(year);
    if (!row) return null;
    const per = row.per, eps = row.eps;
    const 종가 = 수인가(row.period_close) && row.period_close > 0 ? row.period_close
      : 수인가(per) && 수인가(eps) && per > 0 && eps > 0 ? per * eps : null;
    if (!종가) return null;
    const 다음 = String(Number(year) + 1);
    const 다음EPS = mhYears.includes(다음) ? getVal("eps", 다음) : getVal("eps", `${다음}E`);
    return 수인가(다음EPS) && 다음EPS > 0 ? 소수(종가 / 다음EPS, 2) : null;
  };

  const getVal = (key: string, year: string): number | null => {
    if (year.endsWith("E")) {
      const y = year.slice(0, -1);
      const row = fcst.find((r) => String(r.period).slice(0, 4) === y);
      if (!row) return null;
      return 예상값(row, key, year);
    }
    const row = mh.find((r) => periodLabel(String(r.period)) === year);
    const v = row?.[key];
    if (v != null) return v;
    /* 야후가 못 준 칸은 DART(국내)·FMP(해외) 값으로 채운다 — 이게 없으면 국내 종목 표가 통째로 비어 보였다 */
    const 메움 = finByPeriod.get(year)?.[key];
    if (메움 != null) return 메움;
    return key === "forward_per" ? 지난선행PER(year) : null;
  };

  return { mh, fcst, periodLabel, mhYears, allYears, getVal };
}

/** 표에 보일 해의 처음·끝. null 은 '끝까지'. 이 기기에 남겨 종목을 옮겨도 그대로 둔다 */
export interface 연도범위 {
  시작: string | null;
  끝: string | null;
}

export const 전체범위: 연도범위 = { 시작: null, 끝: null };

/** 고른 범위의 해들 — 사용자: "재무제표 연도설정 가능하도록 만들어줘". 해 이름표는 'YYYY'·'YYYYE'·'YYYY-MM' 이라
 *  글자 차례가 곧 때 차례다('2026' < '2026E' < '2027'). 고른 해가 이 종목에 없으면 가장 가까운 해로 — 처음은 그
 *  뒤 첫 해, 끝은 그 앞 마지막 해(다른 종목에서 '2026(예상)' 까지로 골라 두었는데 이 종목엔 예상이 없으면 2025 까지) */
export function 해고르기(모든해: string[], 범위: 연도범위): string[] {
  const n = 모든해.length;
  if (!n || (!범위.시작 && !범위.끝)) return 모든해;
  let i = 범위.시작 ? 모든해.findIndex((y) => y >= 범위.시작!) : 0;
  let j = n - 1;
  if (범위.끝) {
    j = -1;
    for (let k = n - 1; k >= 0; k--) if (모든해[k] <= 범위.끝) { j = k; break; }
  }
  if (i < 0) i = n - 1;          // 고른 처음이 모든 해보다 뒤 — 마지막 해 하나
  if (j < 0) j = 0;              // 고른 끝이 모든 해보다 앞 — 첫 해 하나
  if (i > j) [i, j] = [j, i];
  return 모든해.slice(i, j + 1);
}

/** 가장 가까운 연간 컨센서스 EPS 추정치 — 선행 PER 이 없을 때 현재가 ÷ 이것으로 어림한다(기본지표채우기) */
export function 다음해EPS(전망연간: 행[] | null | undefined): number | null {
  const 추정 = (전망연간 ?? []).filter((r) => r.type === "forecast")
    .sort((a, b) => String(a.period).localeCompare(String(b.period)));
  const v = 추정[0]?.eps_est;
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}
