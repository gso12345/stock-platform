/** 배당 달력의 날짜 — 배당락일까지 남은 날, 날짜 적기, 날짜마다 묶기. */
import { type 배당줄 } from "@/api/stocks";
import { _원화로 } from "./amounts";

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

/** 그 달에 주는 날 — 서버가 실제로 준 날에서 뽑은 값 */
export function 그달날(r: 배당줄, 달: number): number | null {
  return r.schedule?.find((x) => x.month === 달)?.day ?? null;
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

/** 오늘(이 기기 날짜) 'YYYY-MM-DD' */
export function 오늘글(오늘: Date): string {
  const 두 = (n: number) => String(n).padStart(2, "0");
  return `${오늘.getFullYear()}-${두(오늘.getMonth() + 1)}-${두(오늘.getDate())}`;
}
