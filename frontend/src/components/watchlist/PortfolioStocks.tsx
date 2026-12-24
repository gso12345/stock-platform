/** 계좌(포트폴리오) 탭 — 그 계좌에 담은 종목을 관심종목처럼 보여 준다. */
import { Card, InlineSpinner, 빈화면 } from "@/components/ui";
import LiveBadge from "@/components/ui/LiveBadge";
import { lookupPrice, PRICEABLE_SYMBOL } from "@/utils/prices";
import { 관심표머리, 간단관심줄 } from "./ItemRow";
import { Wallet } from "lucide-react";
import { 시장글 } from "@/utils/etf";
import { useNavigate } from "react-router-dom";
import type { 시세행 } from "@/types";
import type { PortfolioItem } from "@/types/portfolio";
import type { useLivePrices } from "@/hooks/useLivePrices";
import type { 지표묶음 } from "@/hooks/watchlist/useWatchlistMetrics";

export function 계좌종목목록({ 이름, 받는중, 종목들, marketTab, livePrices, live, 지표들 }: {
  이름: string | undefined;
  받는중: boolean;
  종목들: PortfolioItem[];
  marketTab: string;
  livePrices: Record<string, 시세행>;
  live: ReturnType<typeof useLivePrices>;
  지표들: 지표묶음;
}) {
  const navigate = useNavigate();
  return (
    <Card className="p-0 overflow-hidden">
      <div className="flex items-center gap-2 px-4 py-3 border-b border-border bg-bg-card">
        <Wallet size={13} className="text-accent-blue" />
        <span className="flex-1 text-sm font-semibold text-text-primary">
          {이름 ?? "포트폴리오"}
        </span>
        <LiveBadge status={live.status} updatedAt={live.updatedAt}
                   session={live.session} sessionLabel={live.sessionLabel} />
        <span className="text-xs text-text-muted bg-bg-secondary px-2 py-0.5 rounded-full">{종목들.length}</span>
      </div>
      {받는중 ? (
        <div className="flex justify-center py-8">
          <InlineSpinner className="w-5 h-5" />
        </div>
      ) : 종목들.length === 0 ? (
        <빈화면
          compact
          icon={Wallet}
          title="이 포트폴리오에 보유종목이 없어요"
          hint="산 종목을 넣어두면 여기서 시세와 함께 볼 수 있어요"
          action={{ label: "내 자산에서 추가", onClick: () => navigate("/portfolio") }}
        />
      ) : (
        <>
          <관심표머리 간단 />
          {종목들
            .filter((i) => marketTab === "전체" || 시장글(i.market, i.name) === marketTab)
            .map((item) => {
              // 관심종목과 같은 실시간 시세 맵을 본다 — 탭을 누른 순간
              // 이미 값이 있고, WebSocket 으로 함께 갱신된다
              const p = lookupPrice(livePrices, item.symbol);
              // 현금·금 처럼 시세가 없는 자산은 영원히 '조회 중'으로 남는다.
              // 기다리면 나올 것처럼 보이면 안 되므로 구분해서 표시한다
              const 시세없는자산 = !PRICEABLE_SYMBOL.test(item.symbol);
              return (
                // 같은 종목을 두 번 담을 수 있으므로 id 로 구분한다.
                // symbol 을 키로 쓰면 중복 시 React 가 한 행만 그린다
                <간단관심줄 key={item.id ?? item.symbol} market={item.market} symbol={item.symbol} name={item.name}
                  price={p?.price != null ? Number(p.price) : null} change={p?.change ?? null}
                  change_rate={p?.change_rate ?? null} 시세없음글={시세없는자산 ? "시세 없음" : "조회 중"}
                  지표={지표들?.[`${item.market}:${item.symbol}`]}
                  onNavigate={() => navigate(`/stocks/${item.market}/${encodeURIComponent(item.symbol)}`)} />
              );
            })}
        </>
      )}
    </Card>
  );
}
