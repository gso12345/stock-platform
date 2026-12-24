/** 보유 목록의 합계와 정렬 — 요약 카드·표의 합계 줄·미리보기가 같이 쓴다. */
import type { EnrichedItem } from "@/types/portfolio";
import type { SortField } from "./HoldingRow";

/** 합계 — 어떤 보유 목록이 들어와도 같은 방식으로 낸다. 자산유형 탭을 '국내주식'으로 바꾸면 아래 표만 국내주식으로
 *  걸러지고 위 합계는 전체 그대로여서, 표와 합계가 서로 다른 것을 말하고 있었다. */
export function 합계내기(rows: EnrichedItem[]) {
  const totalValue = rows.reduce((s, e) => s + e.currentValueKRW, 0);
  const totalCost  = rows.reduce((s, e) => s + e.costKRW, 0);
  const totalPnl   = totalValue - totalCost;
  const totalRate  = totalCost !== 0 ? (totalPnl / totalCost) * 100 : 0;
  const totalDailyChangeKRW = rows.reduce((s, e) => s + (e.dailyChangeKRW ?? 0), 0);
  const prevTotalValue = totalValue - totalDailyChangeKRW;
  const totalDailyChangeRate = prevTotalValue !== 0 ? (totalDailyChangeKRW / prevTotalValue) * 100 : 0;
  return { totalValue, totalCost, totalPnl, totalRate, totalDailyChangeKRW, totalDailyChangeRate };
}

export type 보유합계 = ReturnType<typeof 합계내기>;

/** 정렬 — 로그인 여부와 무관하게 같은 규칙을 쓴다. 예전에는 미리보기에서 표 머리글을 눌러도 아무 일이 없어, 정렬이
 *  되는 화면인지조차 알 수 없었다. 화면 안에서 줄 순서만 바꾸는 일이라 막을 이유가 없다. */
export function 정렬하기(rows: EnrichedItem[], sortField: SortField | null, sortDir: "asc" | "desc"): EnrichedItem[] {
  if (!sortField) return rows;
  return [...rows].sort((a, b) => {
    if (sortField === "name") {
      const av = a.name || a.symbol, bv = b.name || b.symbol;
      return sortDir === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
    }
    const map: Record<SortField, number> = {
      name: 0, shares: a.shares, value: a.currentValueKRW, pnl: a.pnlKRW, pnlRate: a.pnlRate, weight: a.weight,
    };
    const bmap: Record<SortField, number> = {
      name: 0, shares: b.shares, value: b.currentValueKRW, pnl: b.pnlKRW, pnlRate: b.pnlRate, weight: b.weight,
    };
    return sortDir === "asc" ? map[sortField] - bmap[sortField] : bmap[sortField] - map[sortField];
  });
}
