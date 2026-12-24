/** '최근조회' 탭 — 들여다본 종목이 쌓이는 목록. */
import { Card, 빈화면 } from "@/components/ui";
import { lookupPrice } from "@/utils/prices";
import { 관심표머리, 간단관심줄 } from "./ItemRow";
import { Clock } from "lucide-react";
import { useNavigate } from "react-router-dom";
import type { RecentStock } from "@/utils/recentlyViewed";
import type { 시세행 } from "@/types";
import type { 지표묶음 } from "@/hooks/watchlist/useWatchlistMetrics";

export function 최근조회목록({ recentStocks, recentPriceMap, 지표들 }: {
  recentStocks: RecentStock[];
  recentPriceMap: Record<string, 시세행>;
  지표들: 지표묶음;
}) {
  const navigate = useNavigate();
  return (
    <Card className="p-0 overflow-hidden">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-border bg-bg-card">
        <Clock size={13} className="text-accent-blue" />
        <span className="flex-1 text-sm font-semibold text-text-primary">최근 조회한 종목</span>
        <span className="text-xs text-text-muted bg-bg-secondary px-2 py-0.5 rounded-full">{recentStocks.length}</span>
      </div>
      {recentStocks.length === 0 ? (
        <빈화면
          compact
          icon={Clock}
          title="최근 조회한 종목이 없어요"
          hint="종목을 한 번 들여다보면 여기에 쌓여요"
          action={{ label: "종목 둘러보기", onClick: () => navigate("/") }}
        />
      ) : (
        <>
          <관심표머리 간단 />
          {recentStocks.map((r) => {
            const p = lookupPrice(recentPriceMap, r.symbol);
            return (
              <간단관심줄 key={`${r.market}-${r.symbol}`} market={r.market} symbol={r.symbol} name={r.name}
                price={p?.price != null ? Number(p.price) : null} change={p?.change ?? null}
                change_rate={p?.change_rate ?? null} 지표={지표들?.[`${r.market}:${r.symbol}`]}
                onNavigate={() => navigate(`/stocks/${r.market}/${encodeURIComponent(r.symbol)}`)} />
            );
          })}
        </>
      )}
    </Card>
  );
}
