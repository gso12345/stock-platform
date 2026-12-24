/** 글에 붙이는 종목 태그 — 붙인 것과 찾는 말. 글쓰기·종목 게시판·글 고치기가 같이 쓴다. */
import { useState } from "react";
import { useStockSearch } from "@/hooks/useStockSearch";

export type 종목태그 = { symbol: string; market: string; name?: string };

/** 손으로 붙일 수 있는 태그 수 */
export const 태그최대 = 5;

export function use종목태그(처음: 종목태그[] = []) {
  const [태그들, set태그들] = useState<종목태그[]>(처음);
  const { query: 찾는말, setQuery: set찾는말, results: 찾은것 } = useStockSearch();

  const 붙이기 = (t: 종목태그) => {
    if (태그들.length >= 태그최대) return;
    if (!태그들.some((x) => x.symbol === t.symbol && x.market === t.market)) {
      set태그들((prev) => [...prev, { symbol: t.symbol, market: t.market, name: t.name }]);
    }
    set찾는말("");
  };
  const 떼기 = (symbol: string) => set태그들((prev) => prev.filter((x) => x.symbol !== symbol));

  return { 태그들, set태그들, 붙이기, 떼기, 찾는말, set찾는말, 찾은것 };
}
export type 종목태그칸 = ReturnType<typeof use종목태그>;
