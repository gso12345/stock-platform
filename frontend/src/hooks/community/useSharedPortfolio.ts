/** 글에 붙이는 내 포트폴리오 — 고르기, 그 안의 종목과 지금 시세, 미리보기 차트 자료, 서버에 보낼 사본. */
import { useCallback, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { dashboardApi, portfolioApi, watchlistApi, type 글보유종목 } from "@/api/stocks";
import type { PfPortfolioForChart } from "@/components/portfolio/PortfolioChart";
import { 시세대상, 시세열쇠 } from "@/constants/portfolioQuery";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { usePricesStream } from "@/hooks/useWebSocket";
import { useAuthStore } from "@/store/authStore";
import { indexPricesBySymbol, lookupPrice, mergeEffectivePrices } from "@/utils/prices";

/** 글 하나에 붙일 수 있는 종목 수 — 서버와 같다. 넘으면 비중 큰 것부터 */
const 공유최대 = 50;

/** @param 켜짐 '포트폴리오 공유' 를 고른 동안만 받는다 */
export function use공유포트폴리오(켜짐: boolean) {
  const { isLoggedIn } = useAuthStore();
  const 받기 = isLoggedIn && 켜짐;
  /** null = 전체 */
  const [selectedPfId, setSelectedPfId] = useState<number | null>(null);

  // 내자산과 동일한 queryKey → 캐시 공유
  const { data: portfoliosData = [], isLoading: loadingPf } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.getPortfolios,
    enabled: 받기,
    staleTime: 300_000,
  });

  const { data: allItems = [] } = use보유목록(받기);

  const { data: fxData } = useQuery({
    queryKey: ["exchange-rate"],
    queryFn: () => dashboardApi.getExchangeRate(),
    staleTime: 300_000,
    /* 서버가 이 값을 300초 담아 둔다. 60초마다 물으면 다섯 번 중
       네 번은 같은 답을 받으려고 왕복하는 셈이다 — CPU 0.15개에서는
       그 왕복 자체가 비용이다 */
    refetchInterval: 300_000,
    enabled: 받기,
  });
  const liveExchangeRate: number = (fxData as any)?.value ?? 0;

  // 선택된 포트폴리오 아이템 (클라이언트 필터링)
  const pfItems = useMemo(() => {
    if (!켜짐) return [];
    if (selectedPfId === null) return allItems as any[];
    return (allItems as any[]).filter((i: any) => i.portfolioId === selectedPfId);
  }, [allItems, selectedPfId, 켜짐]);

  // 내자산과 동일: 전체 아이템 기준 가격 조회 → 캐시 공유
  /* 시세 대상을 고르는 규칙과 조회 이름표는 한 군데서만 만든다
     (constants/portfolioQuery). 손으로 적으면 반드시 어긋나고, 어긋나면
     보유 목록에 딸려 온 시세가 **다른 서랍에 들어가** 그냥 버려진다 —
     화면에는 아무 표시가 안 나고 그냥 왕복이 한 번 더 늘 뿐이다. */
  const priceableItemsForFeed = useMemo(() => 시세대상(allItems as any[]), [allItems]);

  const { data: allBatchPrices } = useQuery({
    queryKey: 시세열쇠(allItems as any[]),
    queryFn: () => watchlistApi.getPrices(
      priceableItemsForFeed.map((i: any) => i.symbol),
      priceableItemsForFeed.map((i: any) => i.market)
    ),
    enabled: 받기 && priceableItemsForFeed.length > 0,
    staleTime: 120_000,
  });

  // Portfolio.tsx와 동일: WebSocket 실시간 가격 (HTTP 배치 보완)
  const [wsFeedPrices, setWsFeedPrices] = useState<any[] | null>(null);
  const feedPriceSymbols = useMemo(() => priceableItemsForFeed.map((i: any) => i.symbol), [priceableItemsForFeed]);
  const feedPriceMarkets = useMemo(() => priceableItemsForFeed.map((i: any) => i.market), [priceableItemsForFeed]);
  usePricesStream(feedPriceSymbols, feedPriceMarkets, useCallback((prices: any[]) => {
    setWsFeedPrices(prices);
  }, []), 30);
  const feedEffectivePrices = useMemo(
    () => mergeEffectivePrices(wsFeedPrices, allBatchPrices),
    [wsFeedPrices, allBatchPrices],
  );

  // 내자산과 동일: item.id 기준 priceMap (배열 순서가 아닌 심볼로 매칭)
  const feedPriceBySymbol = useMemo(() => indexPricesBySymbol(feedEffectivePrices), [feedEffectivePrices]);
  const feedPriceMap = useMemo(() => {
    const map: Record<number, number> = {};
    priceableItemsForFeed.forEach((item: any) => {
      const d = lookupPrice(feedPriceBySymbol, item.symbol);
      if (d?.price != null) map[item.id] = d.price;
    });
    return map;
  }, [priceableItemsForFeed, feedPriceBySymbol]);

  // 내자산과 동일한 방식으로 차트 데이터 구성
  const pfForChart: PfPortfolioForChart[] = pfItems.length > 0 ? [{
    id: selectedPfId ?? 0,
    name: selectedPfId === null ? "전체 포트폴리오" : ((portfoliosData as any[]).find((p: any) => p.id === selectedPfId)?.name ?? "포트폴리오"),
    items: pfItems.map((item: any) => {
      const currentPrice = feedPriceMap[item.id];
      const isUSDStock = item.market === "US" || item.market === "ETF";
      const fx = isUSDStock ? liveExchangeRate : 1;
      const currentValueKRW = currentPrice != null && currentPrice > 0 && fx > 0
        ? currentPrice * fx * item.shares
        : undefined;
      return {
        symbol: item.symbol,
        market: item.market,
        name: item.name || item.symbol,
        avgPrice: item.avgPrice ?? 0,
        shares: item.shares,
        currency: item.currency,
        inputExchangeRate: item.inputExchangeRate ?? null,
        currentValueKRW,
      };
    }),
  }] : [];

  /** 서버에 보낼 사본 — 글을 쓴 때의 종목과 비중. 수량·평균단가는 함께 보이기로 했을 때만 보낸다 */
  const 사본 = (수량까지: boolean): 글보유종목[] => {
    const 값들 = (pfForChart[0]?.items ?? []).map((x) => {
      const fx = x.currency === "USD" ? x.inputExchangeRate ?? liveExchangeRate : 1;
      return x.currentValueKRW ?? x.avgPrice * fx * x.shares;
    });
    const 합 = 값들.reduce((s, v) => s + v, 0);
    return pfItems
      .map((i: any, 몇째: number) => ({
        symbol: i.symbol,
        market: i.market,
        name: i.name || i.symbol,
        asset_class: i.assetClass ?? null,
        weight: 합 > 0 ? 값들[몇째] / 합 : 0,
        ...(수량까지 && {
          shares: i.shares,
          avg_price: i.avgPrice ?? 0,
          currency: i.currency ?? "KRW",
          input_exchange_rate: i.inputExchangeRate ?? null,
          current_price: feedPriceMap[i.id] ?? null,
        }),
      }))
      .filter((x) => x.weight > 0)
      .sort((a, b) => b.weight - a.weight)
      .slice(0, 공유최대);
  };

  return { portfoliosData, loadingPf, selectedPfId, setSelectedPfId, pfItems, pfForChart, liveExchangeRate, 사본 };
}
export type 공유포트폴리오 = ReturnType<typeof use공유포트폴리오>;
