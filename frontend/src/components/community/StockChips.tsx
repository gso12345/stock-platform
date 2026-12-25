/**
 * 글이 다루는 종목 — 코드 대신 이름으로(사용자가 고른 4번).
 *
 * 예전에는 'KR 005930' 처럼 시장과 코드만 보여 줘서, 무슨 종목 글인지 알려면 코드를 외우고 있어야 했다.
 * 이름은 서버가 같이 보낸다(_종목이름). 이름을 모르면 코드를 쓴다. 시장은 색으로 남긴다(국내 파랑·해외
 * 초록·ETF 보라 — 예전 배지와 같은 색). 마우스를 올리면 시장과 코드가 보인다. 누르면 종목 화면.
 */
import { Link } from "react-router-dom";
import { cn } from "@/components/ui";
import { 종목주소 } from "@/utils/stockPath";

const 시장색: Record<string, string> = {
  KR:  "bg-accent-blue/10 text-accent-blue hover:bg-accent-blue/20",
  US:  "bg-accent-green/10 text-accent-green hover:bg-accent-green/20",
  ETF: "bg-accent-purple/10 text-accent-purple hover:bg-accent-purple/20",
};

export function 종목이름(name: string | null | undefined, symbol: string): string {
  return name?.trim() || symbol;
}

/** 태그에 적을 글자 — 국내 종목과 한글 이름이 있는 해외 종목은 이름, 영문 이름만 아는 종목은 짧은 코드 */
export function 태그이름(t: { symbol: string; market?: string; name?: string | null }): string {
  const 이름 = t.name?.trim();
  return 이름 && (t.market === "KR" || /^\d/.test(t.symbol) || /[가-힣]/.test(이름)) ? 이름 : t.symbol;
}

/** 글의 종목 태그 가운데 갈 수 있는 것만 — 주소(종목주소)를 붙여 돌려준다. 태그는 글쓴이가 적은 글자라, 손으로
 *  `/stocks/${market}/${symbol}` 을 이으면 '/'·'?' 가 섞인 태그가 엉뚱한 주소가 됐다. 종목 꼴이 아닌 것은 뺀다 */
export function 갈수있는태그<T extends { market: string; symbol: string }>(
  tags: readonly T[] | null | undefined,
): (T & { 주소: string })[] {
  return (tags ?? []).flatMap((t) => {
    const 주소 = 종목주소(t.market, t.symbol);
    return 주소 ? [{ ...t, 주소 }] : [];
  });
}

export default function 종목칩({ symbol, market, name, onClick, className }: {
  symbol: string;
  market: string;
  name?: string | null;
  /** 창 안에서 누르면 창을 닫는 등 */
  onClick?: () => void;
  className?: string;
}) {
  /* 주소는 종목주소 한 규칙으로 — 기호를 손으로 이어 붙이면 '/'·'?'·'#' 이 섞인 기호가 엉뚱한 주소가 됐다.
     종목 꼴이 아니면 갈 곳이 없으니 링크를 만들지 않고 이름만 둔다(눌러도 없는 화면이 열리지 않게) */
  const 주소 = 종목주소(market, symbol);
  const 색 = 시장색[market] ?? 시장색.KR;
  const 모양 = (색들: string) => cn("inline-flex items-center max-w-[9rem] px-2 py-0.5 rounded-lg text-xs font-semibold transition-colors",
    색들, className);
  if (!주소) {
    return (
      /* 눌리지 않으니 올렸을 때 짙어지지도 않는다 */
      <span title={`${market} ${symbol}`} className={모양(색.replace(/\s*hover:\S+/g, ""))}>
        <span className="truncate">{종목이름(name, symbol)}</span>
      </span>
    );
  }
  return (
    <Link to={주소} onClick={onClick} title={`${market} ${symbol}`} className={모양(색)}>
      <span className="truncate">{종목이름(name, symbol)}</span>
    </Link>
  );
}
