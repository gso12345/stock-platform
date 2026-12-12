/**
 * 재무 탭 표·그래프의 값 — 지표 이력(야후)·재무제표(국내 DART / 해외 FMP)·컨센서스를 한 표로 맞춘다.
 *
 * 예전엔 StockDetail.tsx 안의 finTabData(useMemo)였다. 탭을 나누면서 재무 탭 묶음(재무탭묶음.tsx)이 이것을 쓰고,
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

/* 화면 이름 → 서버가 주는 이름. 서버(get_forecasts)가 실제로 넣는 추정치는 eps_est · revenue_est · growth_est 셋뿐이다.
   op_income_est · net_income_est 는 서버 어디에도 없다 — 컨센서스 표의 영업이익·순이익 예상 칸은 처음부터 늘 '—'
   였다. 줄을 지우지는 않는다 — 서버가 그 값을 넣기 시작하면 이 매핑이 그대로 살아난다 */
const 예측키: Record<string, string> = {
  revenue: "revenue_est", op_income: "op_income_est",
  net_income: "net_income_est", eps: "eps_est",
};

export function 재무표만들기(
  이력: Record<string, 행[] | undefined> | null | undefined,
  재무: Record<string, 행[] | undefined> | null | undefined,
  전망연간: 행[] | null | undefined,
  기간: "annual" | "quarterly",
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
  const finRaw: 행[] = 재무?.[기간] ?? [];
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

  const getVal = (key: string, year: string): number | null => {
    if (year.endsWith("E")) {
      const y = year.slice(0, -1);
      const row = fcst.find((r) => String(r.period).slice(0, 4) === y);
      if (!row) return null;
      /* 배수(PER·PBR)는 추정치가 없다 — 매핑에 없는 키는 그대로 찾고, 없으면 null 이라 표에 '—' */
      return (row as Record<string, number | null | undefined>)[예측키[key] ?? key] ?? null;
    }
    const row = mh.find((r) => periodLabel(String(r.period)) === year);
    const v = row?.[key];
    if (v != null) return v;
    /* 야후가 못 준 칸은 DART(국내)·FMP(해외) 값으로 채운다 — 이게 없으면 국내 종목 표가 통째로 비어 보였다 */
    return finByPeriod.get(year)?.[key] ?? null;
  };

  return { mh, fcst, periodLabel, mhYears, allYears, getVal };
}

/** 가장 가까운 연간 컨센서스 EPS 추정치 — 선행 PER 이 없을 때 현재가 ÷ 이것으로 어림한다(기본지표채우기) */
export function 다음해EPS(전망연간: 행[] | null | undefined): number | null {
  const 추정 = (전망연간 ?? []).filter((r) => r.type === "forecast")
    .sort((a, b) => String(a.period).localeCompare(String(b.period)));
  const v = 추정[0]?.eps_est;
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}
