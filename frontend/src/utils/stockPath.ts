/**
 * 종목 주소 — 종목 상세로 가는 길을 한 규칙으로 만든다.
 *
 * 점검: 글·댓글·피드·표가 저마다 `/stocks/${market}/${symbol}` 을 손으로 이어 붙였다. 서버가 준 기호에 '/'·'?'·'#'
 * 같은 글자가 섞이면 엉뚱한 주소가 되고, 글에 적힌 태그(사용자가 쓴 글자)가 그대로 주소가 되기도 했다. 종목 상세도
 * 주소의 기호를 검사 없이 받아 API 를 불렀다.
 *
 * 종목 기호는 서버(_공용._SYMBOL_PATTERN)와 같은 꼴만 — 글자·숫자로 시작하고 글자·숫자·점·하이픈만, 20자까지
 * (005930 · 005930.KS · 0193W0 · AAPL · BRK-B · BRK.B).
 */
export const 종목꼴 = /^[A-Z0-9][A-Z0-9.\-]{0,19}$/;

const 시장들 = new Set(["KR", "US", "ETF"]);

/** 종목 기호로 쓸 수 있는 글자인가(대문자로 바꿔 본다) */
export function 올바른종목인가(symbol: string | null | undefined): boolean {
  return 종목꼴.test(String(symbol ?? "").trim().toUpperCase());
}

/** 종목 기호를 견줄 꼴로 — 'BRK.B' · 'brk/b' → 'BRK-B' */
export function 기호꼴(s: string | null | undefined): string {
  return String(s ?? "").trim().toUpperCase().replace(/[./]/g, "-");
}

/** 종목 상세 주소 — 시장·기호가 올바르지 않으면 null(링크를 만들지 않는다) */
export function 종목주소(market: string | null | undefined, symbol: string | null | undefined): string | null {
  const 시장 = String(market ?? "").trim().toUpperCase();
  const 종목 = String(symbol ?? "").trim().toUpperCase();
  if (!시장들.has(시장) || !종목꼴.test(종목)) return null;
  return `/stocks/${시장}/${encodeURIComponent(종목)}`;
}
