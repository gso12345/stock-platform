/** 손가락·마우스가 가리킨 봉 읽기와 눈금 글. */

/** 본 차트(가격 칸)의 값 표기 — 축과 읽는 줄이 같이 쓴다. 종목은 돈(₩·$), 지수는 포인트.
 *  예전엔 지수 캔들도 ₩5,296 · $6,000 으로 적어 코스피가 '원' 인 것처럼 읽혔다 */
export function 본값글(v: number, isKR: boolean, 포인트 = false, 반올림 = true): string {
  if (포인트) return v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (isKR) return `₩${(반올림 ? Math.round(v) : v).toLocaleString("ko-KR")}`;
  return `$${v.toFixed(2)}`;
}

/** 십자선이 가리키는 봉 하나. 화면 맨 위 '읽는 줄' 에 그대로 쓴다 */
export interface 읽은봉 {
  날짜: string;
  시가: number; 고가: number; 저가: number; 종가: number;
  거래량: number;
  /** 앞 봉(전날)의 종가 — 시·고·저를 이것과 견줘 색을 고른다. 첫 봉은 견줄 것이 없어 null */
  전일종가: number | null;
  /** 전날 종가 대비. 첫 봉은 비교할 것이 없어 null */
  등락률: number | null;
  /** 켜 둔 지표들의 그날 값 — 이름 → 값 */
  지표: Record<string, number>;
}

const 두자리 = (n: number) => String(n).padStart(2, "0");

/** 분봉 시각(유닉스 초) → 'MM-DD HH:mm'. 봉을 만들 때(preprocessData) 브라우저 시각으로 읽었으니 되돌릴 때도
 *  브라우저 시각으로 — 그래야 받은 그대로의 시각이 나온다. 예전엔 숫자(1755738000)가 그대로 찍혔다 */
export function 분봉시각글(초: number): string {
  const d = new Date(초 * 1000);
  return `${두자리(d.getMonth() + 1)}-${두자리(d.getDate())} ${두자리(d.getHours())}:${두자리(d.getMinutes())}`;
}

/** 시간축 눈금 — 일봉은 날짜, 분봉의 '시각' 눈금(lightweight-charts TickMarkType.Time=3·TimeWithSeconds=4)은
 *  'HH:mm'. 예전엔 분봉도 모든 눈금이 같은 날짜라 몇 시인지 알 수 없었다 */
export function 눈금글(time: unknown, 종류?: number): string {
  try {
    const d = typeof time === "number" ? new Date(time * 1000) : new Date(String(time));
    if (Number.isNaN(d.getTime())) return "";
    if (typeof time === "number" && (종류 === 3 || 종류 === 4)) return `${두자리(d.getHours())}:${두자리(d.getMinutes())}`;
    return `${d.getFullYear()}.${두자리(d.getMonth() + 1)}.${두자리(d.getDate())}`;
  } catch { return ""; }
}

/** 봉 하나를 읽는 줄에 쓸 모양으로. 화면과 떼어 놔야 검사할 수 있다 */
export function 봉읽기(
  봉들: { time?: unknown; date?: unknown; open: number; high: number; low: number; close: number; volume?: number }[],
  칸: number,
  지표: Record<string, number> = {},
): 읽은봉 | null {
  const b = 봉들[칸];
  if (!b) return null;
  const 앞 = 칸 > 0 ? 봉들[칸 - 1] : null;
  const 날 = String(b.time ?? b.date ?? "");
  return {
    날짜: typeof b.time === "number" ? 분봉시각글(b.time) : 날.length >= 10 ? 날.slice(0, 10) : 날,
    시가: b.open, 고가: b.high, 저가: b.low, 종가: b.close,
    거래량: b.volume ?? 0,
    /* 등락률과 같은 규칙 — 앞 종가가 0 이면(망가진 자료) 견줄 것이 없다 */
    전일종가: 앞 && 앞.close ? 앞.close : null,
    /* 첫 봉은 전날이 없다. 0 으로 두면 '안 움직였다' 는 거짓말이 된다 */
    등락률: 앞 && 앞.close ? ((b.close - 앞.close) / 앞.close) * 100 : null,
    지표,
  };
}
