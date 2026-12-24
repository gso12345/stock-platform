/** 글을 걸 종목 — 고르기 전에는 찾는 칸, 고르면 칩이 된다. */
import { useEffect, useRef, useState } from "react";
import { Search, X } from "lucide-react";
import { useStockSearch } from "@/hooks/useStockSearch";

export type 고른종목 = { symbol: string; market: string; name: string };

/** 한 번에 보여 줄 후보 수 */
const 후보수 = 6;

export function 종목고르기({ 고른것, 고르기, 지우기 }: {
  고른것: 고른종목 | null;
  고르기: (종목: 고른종목) => void;
  지우기: () => void;
}) {
  const { query, setQuery, results, searching } = useStockSearch();
  const [접힘, set접힘] = useState(false);
  const 칸 = useRef<HTMLDivElement>(null);

  /* 바깥을 누르면 후보를 접는다. 적은 말은 남고, 다시 적으면 또 뜬다 */
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (칸.current && !칸.current.contains(e.target as Node)) set접힘(true);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const 후보 = results.slice(0, 후보수);
  return (
    <div className="relative" ref={칸}>
      {고른것 ? (
        <div className="flex items-center gap-2 flex-wrap">
          <span className="flex items-center gap-1.5 pl-2.5 pr-1.5 py-1 rounded-full bg-accent-blue/15 text-sm font-semibold text-accent-blue">
            {고른것.name || 고른것.symbol}
            <span className="text-2xs font-normal text-accent-blue/70">{고른것.market} {고른것.symbol}</span>
            <button onClick={지우기} aria-label="종목 지우기"
              className="p-0.5 rounded-full hover:bg-accent-blue/20 transition-colors">
              <X size={13} />
            </button>
          </span>
          <span className="text-xs text-text-dim">에 대한 의견</span>
        </div>
      ) : (
        <>
          <div className="relative">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-text-dim pointer-events-none" />
            <input
              autoFocus
              value={query}
              onChange={(e) => { setQuery(e.target.value); set접힘(false); }}
              aria-label="종목"
              placeholder="종목 검색 (예: 삼성전자, AAPL)"
              className="w-full pl-8 pr-3 py-2 bg-bg-elevated border border-border rounded-full text-sm text-text-primary placeholder:text-text-dim focus:outline-none focus:border-accent-blue/50"
            />
          </div>
          {!접힘 && (후보.length > 0 || searching) && (
            <div className="absolute top-full left-0 right-0 mt-1 bg-bg-card border border-border rounded-xl shadow-float z-20 overflow-hidden">
              {searching && 후보.length === 0 && <div className="px-3 py-2 text-xs text-text-dim">검색 중...</div>}
              {후보.map((r, i) => (
                <button
                  key={i}
                  onClick={() => {
                    setQuery("");
                    고르기({ symbol: r.symbol, market: r.market, name: r.name || r.symbol });
                  }}
                  className="w-full text-left px-3 py-2.5 hover:bg-bg-elevated transition-colors flex items-center gap-2"
                >
                  <span className="text-2xs font-bold text-text-dim w-8">{r.market}</span>
                  <span className="text-sm font-semibold text-text-primary">{r.symbol}</span>
                  <span className="text-xs text-text-dim truncate flex-1">{r.name}</span>
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
