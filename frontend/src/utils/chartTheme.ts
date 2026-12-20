/**
 * 차트의 '틀' — 축·격자·툴팁·높이. 막대 그래프(종목 상세 재무·수급)와 선 그래프(내 자산 추이·종목 상세
 * 수익 흐름·백테스트)가 여기 한 곳의 값을 쓴다.
 *
 * 예전에는 화면마다 #232840, #64748b, #141824 를 손으로 적어 넣었다. 전부
 * 다크 테마의 값이라 라이트 모드에서는 차트만 어두운 채 남아 화면과 따로
 * 놀았다. 앱에는 theme: light | dark | system 설정이 실제로 있다.
 *
 * CSS 변수로 넘긴다. recharts 는 이 값을 SVG 속성과 인라인 스타일에 그대로
 * 흘려보내고, 브라우저가 그릴 때 그때의 테마 값으로 푼다 — 테마가 바뀌어도
 * 차트를 다시 만들 필요가 없다.
 *
 * 선 그래프도 화면마다 손으로 적었더니 백테스트만 다른 모양이 되었다 — 눈금이 '2018-02-15' 처럼 길고,
 * 세로축 숫자가 왼쪽을 먹고, 툴팁이 다른 상자였다. 높이도 220px 에 묶여 PC 에서 선이 눌렸다
 * (사용자: "백테스트 결과 그래프를 다른메뉴 그래프를 기준으로 통일해줘(그래프도 너무 작은 거 같아)").
 *
 * 지표 선 색(파랑·초록·보라…)은 여기 없다. 그건 '어느 선이 무엇인가' 를
 * 가리키는 정보라 테마와 무관하게 같아야 한다.
 */

/** 그래프 글자 — rem 이라 넓은 화면에서 뿌리 글자가 커질 때(index.css)·설정의 글씨 크기를 키울 때 같이
 *  커진다. px 로 박아 두면 화면은 커지는데 눈금만 그대로 작았다. 보통·휴대폰(14px) 기준 10·11·12px */
export const 그래프글자 = { 눈금: "0.72rem", 범례: "0.79rem", 툴팁: "0.86rem" } as const;

/** 격자 — 가로줄만, 실선 머리카락. 점선 격자는 '기준선·예상' 처럼 읽혀(최고·최저 점선과 헷갈렸다) 소리만 더했다.
 *  세로줄은 막대·날짜와 겹쳐 읽기를 방해해 뺀다(사용자: "차트부분 통일해주고") */
export const 격자 = { stroke: "var(--border-default)", strokeOpacity: 0.6, vertical: false } as const;

/* ── 계열 색 — 어느 선·막대·조각이 무엇인지 ──────────────────────────────────────────
   index.css 의 --chart-1..10(색맹·대비 검사를 통과한 순서). 차례대로 쓰고 돌려 쓰지 않는다 — 열하나째는 '기타'.
   여덟이던 것을 열로 늘렸다 — 원 그래프가 상위 열 + 기타를 보인다(사용자: "원그래프 상위 10종목 까지는 나오도록").
   같은 것은 어느 그래프에서나 같은 색이다: 매출은 늘 1번, 영업이익은 2번, 순이익은 3번 … 예전엔 화면마다 색을
   손으로 적어(70곳 남짓) 같은 매출이 탭마다 다른 색이었다 */
export const 계열색 = [
  "var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)",
  "var(--chart-5)", "var(--chart-6)", "var(--chart-7)", "var(--chart-8)",
  "var(--chart-9)", "var(--chart-10)",
] as const;
/** 열을 넘는 나머지(원 그래프의 작은 조각 묶음 따위) — 회색 */
export const 기타색 = "var(--chart-other)";

/** i 번째(0부터) 계열 색. 열을 넘으면 기타색 — 열하나째 색을 지어내면 색맹 검사를 못 지킨다 */
export function 계열(i: number): string {
  return Number.isInteger(i) && i >= 0 && i < 계열색.length ? 계열색[i] : 기타색;
}

/** 같은 것은 같은 색 — 재무·추정·수급 그래프가 같이 쓴다(차례가 곧 색이다) */
export const 계열표 = {
  손익: { revenue: 계열(0), op_income: 계열(1), net_income: 계열(2) },
  추정: { revenue_est: 계열(0), op_income_est: 계열(1), net_income_est: 계열(2), eps_est: 계열(0) },
  이익률: { gross_margin: 계열(0), op_margin: 계열(1), net_margin: 계열(2) },
  배수: { per: 계열(0), pbr: 계열(1), psr: 계열(2) },
  주당: { eps: 계열(0), bps: 계열(1) },
  현금흐름: { operating_cf: 계열(0), investing_cf: 계열(1), financing_cf: 계열(2), free_cf: 계열(3) },
  안정성: { current_ratio: 계열(0), quick_ratio: 계열(1), debt_ratio: 계열(2) },
  수급: { foreign: 계열(0), institution: 계열(1), individual: 계열(2) },
} as const;

/** 이름(revenue·per…)으로 계열 색 — 계열표에 없으면 1번. 한 계열만 그리는 그래프·표의 색 점이 쓴다 */
export function 계열색찾기(칸: string): string {
  for (const 묶음 of Object.values(계열표) as Record<string, string>[]) {
    if (Object.prototype.hasOwnProperty.call(묶음, 칸)) return 묶음[칸];
  }
  return 계열(0);
}

/** 막대 — 굵기 상한 40px(칸을 꽉 채우지 않는다), 끝만 4px 둥글게(밑동은 네모), 움직임 없음.
 *  예전엔 막대마다 radius 2·굵기 20~35px 가 제각각이고, 탭을 바꿀 때마다 1.5초씩 자라났다. 그다음 24px 로
 *  맞췄더니 PC 에서 5년치 막대가 넓은 칸에 실처럼 가늘었다(사용자: "재무제표 그래프가 얇은 거 같아 좀 더 두껍게,
 *  다른 부분도 통일해줘") — 재무·추정·수급 막대가 다 이 값을 쓴다 */
export const 막대 = { radius: [4, 4, 0, 0] as [number, number, number, number], maxBarSize: 40, isAnimationActive: false };
/** 막대 묶음 — 나란한 막대 사이 2px 틈(테두리 대신 바탕이 가른다), 묶음 사이 여백. 여백이 칸의 44%(22%씩 양쪽)
 *  이던 것을 28% 로 — 폰·분기처럼 칸이 좁을 때 막대가 칸에 눌려 가늘어지던 것을 덜어 준다 */
export const 막대묶음 = { barGap: 2, barCategoryGap: "14%" } as const;

/** 범례 — 작은 글자·버금 글자색. 막대·면은 네모, 선은 짧은 선(그래프의 모양을 그대로) */
const 범례바탕 = { wrapperStyle: { fontSize: 그래프글자.범례, color: "var(--text-secondary)", paddingTop: 4 }, iconSize: 10 };
export const 막대범례 = { ...범례바탕, iconType: "square" as const };
export const 선범례 = { ...범례바탕, iconType: "plainline" as const };

/** 마우스를 올렸을 때 — 선은 가는 세로선이 가장 가까운 날을 찾고, 막대는 그 칸에 옅은 바탕.
 *  recharts 기본(#ccc 상자)은 어두운 화면에서 칸 하나가 하얗게 번쩍였다 */
export const 선커서 = { stroke: "var(--text-dim)", strokeWidth: 1 } as const;
export const 막대커서 = { fill: "var(--bg-hover)", fillOpacity: 0.6 } as const;

/** 면 그래프 아래 칠 — 선 색을 위에서 옅게, 아래로 사라지게(진한 덩어리가 아니라 옅은 물) */
export const 면투명 = { 위: 0.24, 아래: 0 } as const;

/** 원 그래프 조각 색 — 앞의 열은 계열 색, 나머지는 한데 묶어 기타(회색). 몇 개든 색이 돌지 않는다.
 *  예전엔 일곱·여덟 + 기타라 분산된 포트폴리오에서 회색 '기타' 가 너무 커 보였다(사용자: "기타라고 표시되는 부분의
 *  비중이 너무 많은 거 같아", "원그래프 상위 10종목 까지는 나오도록 해주고 그 후에 기타로"). 색맹 검사를 통과한 열 색을 다 쓴다 */
export const 원조각최대: number = 계열색.length;

/** 몇 개까지는 접지 않고 다 제 색으로 그리나 — 하나 남는 것을 '기타 1개' 로 묶을 까닭은 없지만(최대 + 1),
 *  계열 색이 모자라면 그럴 수 없다(열하나째 색은 없다). 카드의 작은 원(최대 다섯)은 여섯까지, 큰 원(열)은 열까지 */
export function 접지않는수(최대: number): number {
  return Math.min(최대 + 1, 계열색.length);
}

/** 원 그래프 자료를 열 + 기타로 접는다(값 큰 차례). 기타는 이름 '기타' 와 묶인 개수를 단다 */
export function 원조각접기<T extends { name: string; value: number }>(
  조각들: T[], 최대 = 원조각최대,
): (T | { name: string; value: number; 묶음: number })[] {
  const 큰차례 = [...조각들].filter((x) => Number.isFinite(x.value) && x.value > 0).sort((a, b) => b.value - a.value);
  if (큰차례.length <= 접지않는수(최대)) return 큰차례;
  const 앞 = 큰차례.slice(0, 최대);
  const 뒤 = 큰차례.slice(최대);
  return [...앞, { name: "기타", value: 뒤.reduce((s, x) => s + x.value, 0), 묶음: 뒤.length }];
}

/** 원 그래프 i 번째 조각의 색 — 접은 자료의 '기타' 는 회색 */
export function 원색(조각: { name: string; 묶음?: number }, i: number): string {
  return "묶음" in 조각 && 조각.묶음 != null ? 기타색 : 계열(i);
}

/** n 개(큰 차례) 가운데 i 번째의 색 — 원 그래프와 그 옆 목록·띠가 같이 쓴다. 열하나 이상이면 원은 열 + 기타로
 *  접히므로(원조각접기) 열하나째부터는 목록에서도 기타 색(회색). 예전엔 열한 색을 돌려 써 열둘째가 첫째와 같은 색이었다 */
export function 조각색(i: number, n: number, 최대 = 원조각최대): string {
  if (n > 접지않는수(최대) && i >= 최대) return 기타색;
  return 계열(i);
}

/** 원 조각 — 조각 사이를 바탕색 2px 로 가른다(recharts 기본은 흰 선이라 어두운 화면에서 하얀 금이 갔다), 움직임 없음 */
export const 원조각 = { stroke: "var(--bg-card)", strokeWidth: 2, isAnimationActive: false } as const;

export const 축 = {
  tick: { fill: "var(--text-muted)", fontSize: 그래프글자.눈금 },
  tickLine: false,
} as const;

/** 선 그래프의 가로축 — 흐린 글자, 축선·눈금선 없이 */
export const 가로축 = {
  tick: { fill: "var(--text-dim)", fontSize: 그래프글자.눈금 },
  axisLine: false,
  tickLine: false,
  minTickGap: 24,
} as const;

/** 툴팁 — 카드와 같은 바탕·테두리. 막대 그래프와 선 그래프가 같은 상자를 쓴다 */
export const 툴팁 = {
  contentStyle: {
    background: "var(--bg-card)",
    border: "1px solid var(--border-default)",
    borderRadius: 10,
    fontSize: 그래프글자.툴팁,
    /* 배경만 바꾸면 라이트 모드에서 글자가 흰 바탕에 흐리게 남는다.
       recharts 는 label 색을 따로 정하므로 둘 다 지정한다 */
    color: "var(--text-primary)",
  },
  labelStyle: { color: "var(--text-muted)" },
} as const;

/** 툴팁 상자 그 자체 — recharts 의 기본 툴팁 말고 직접 그리는 툴팁(결과부품 견줌툴팁)이 같은 상자를 쓰게 */
export const 툴팁상자 = 툴팁.contentStyle;

/** 견주는 두 선 — 내 것은 파랑, 견줄 것(벤치마크·그냥 들고 있기)은 주황. **둘 다 실선**이다.
 *
 *  예전엔 견줄 것을 보라 점선으로 그렸다. 보라(#8b5cf6)는 파랑(#3b82f6)과 색맹 시뮬레이션에서 거의 같은 색이라
 *  (ΔE 1.3 — 기준은 8 이상) 점선 모양만이 둘을 갈랐고, 점선은 '예상·기준선' 처럼 읽혀 견주기가 어려웠다(사용자: "벤치마크랑
 *  내 자산그래프랑 비교가 보기 좋게 해줘(점선보다 실선이 더 나을 거 같아)"). 주황은 파랑과 다크·라이트 바탕 모두에서
 *  색 검사를 통과한다(색맹 ΔE 30, 보통 눈 36). 빨강과는 못 가른다(ΔE 3.4) — 그래서 낙폭 그래프의 내 것도 내림 색이
 *  아니라 파랑이다. 점선은 기준선(넣은 돈·초기자본)에만 남긴다 */
export const 견줌색 = { 내것: "var(--chart-1)", 견줄것: "var(--chart-bench)" } as const;

/** 0 을 기준으로 위아래가 갈리는 차트에서 그 선 */
export const 영점 = { stroke: "var(--text-muted)" };

/** 최고·최저 점선 — 선 그래프는 세로축 대신 이 두 줄을 긋고, 숫자는 그래프 아래 한 줄에 적는다 */
export const 기준점선 = { stroke: "var(--text-dim)", strokeDasharray: "2 4", strokeWidth: 1 } as const;

/** 선 그래프 높이(px) — [휴대폰, 넓은 화면]. 넓은 화면에서 1,000px 넘게 늘어난 선이 낮게 눌리면 오르내림이 안 보인다 */
export const 그래프높이 = {
  /** 내 자산 추이처럼 한 화면의 한 부분 */
  보통: [160, 260],
  /** 백테스트 자산 흐름·수익 곡선 — 결과의 본론 */
  큰: [220, 360],
  /** 낙폭처럼 곁에 붙는 것 */
  낮은: [150, 220],
} as const;

/** 금액 눈금 — 원화는 조·억·만, 달러는 B·M·K. 열 아래는 소수 한 자리까지(0.5조 간격 눈금이 '1조 · 2조 · 2조' 로
 *  겹쳐 읽혔다). 재무·컨센서스 그래프가 같이 쓴다 — 예전엔 같은 식을 그래프마다 한 줄로 적어 다섯 벌이었다 */
export function 돈눈금(v: number, 원화: boolean): string {
  if (!Number.isFinite(v)) return "";
  const a = Math.abs(v);
  const 줄 = (n: number) => String(Number(n.toFixed(Math.abs(n) >= 10 ? 0 : 1)));
  if (원화) return a >= 1e12 ? `${줄(v / 1e12)}조` : a >= 1e8 ? `${줄(v / 1e8)}억` : a >= 1e4 ? `${줄(v / 1e4)}만` : String(Math.round(v));
  return a >= 1e9 ? `${줄(v / 1e9)}B` : a >= 1e6 ? `${줄(v / 1e6)}M` : a >= 1e3 ? `${줄(v / 1e3)}K` : String(Number(v.toFixed(2)));
}

/** "2018-02-15" → "2018.02" — 몇 해를 잇는 그래프의 눈금. 해를 빼면 어느 해인지 모르고, 날까지 적으면 길다 */
export function 달눈금(day: string): string {
  const [y, m] = day.split("-");
  return y && m ? `${y}.${m}` : day;
}

/** 값들의 최고·최저 — 점선 두 줄과 그 아래 한 줄. 값이 없으면 null */
export function 끝값(값들: (number | null | undefined)[]): { 최고: number; 최저: number } | null {
  const 수들 = 값들.filter((v): v is number => typeof v === "number" && Number.isFinite(v));
  return 수들.length ? { 최고: Math.max(...수들), 최저: Math.min(...수들) } : null;
}
