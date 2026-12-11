/**
 * CSV 만들기 — 칸 안의 쉼표·따옴표·줄바꿈을 **감싸서** 넣는다.
 *
 * 그냥 join(",") 하면 'Apple Inc., Class A' 같은 이름이 두 칸으로 갈라져
 * 그 뒤의 숫자가 전부 한 칸씩 밀린다. 엑셀에서 열면 PER 자리에 가격이
 * 들어가 있는데, 틀린 줄 모르고 쓰게 된다.
 *
 * 앞에 BOM 을 붙인다 — 없으면 엑셀이 한글을 깨뜨린다.
 */
export type CSV칸 = string | number | null | undefined;

/** 수처럼 생긴 글 — '-12.34', '+5%', '1,234' 같은 것. 이건 수식이 아니라 값이다 */
const 수꼴 = /^[-+]?\d[\d,]*(\.\d+)?%?$/;

/** **수식으로 읽히지 않게.** 엑셀·구글 시트는 =·+·-·@ 로 시작하는 칸을 수식으로 실행한다 — 종목·실험 이름처럼
 *  남이 적은 글이 '=HYPERLINK(…)' 이면 파일을 연 사람의 시트에서 그대로 돈다(CSV 수식 주입). 그런 글 앞에 '
 *  를 붙여 글자로 남긴다. 수처럼 생긴 글(-12.3%)은 그대로 둔다 — 음수가 글자가 되면 시트에서 셈이 안 된다 */
function 수식막기(s: string): string {
  return /^[=+\-@\t\r]/.test(s) && !수꼴.test(s) ? `'${s}` : s;
}

export function csv칸(v: CSV칸): string {
  if (v == null || (typeof v === "number" && !Number.isFinite(v))) return "";
  const s = typeof v === "string" ? 수식막기(v) : String(v);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function csv글(줄들: CSV칸[][]): string {
  return 줄들.map((줄) => 줄.map(csv칸).join(",")).join("\r\n");
}

export function csv내려받기(파일이름: string, 줄들: CSV칸[][]) {
  const blob = new Blob(["﻿" + csv글(줄들)], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = 파일이름;
  a.click();
  URL.revokeObjectURL(url);
}
