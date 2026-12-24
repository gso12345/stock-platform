/** 최근 조회한 종목과 그 시세 — '최근조회' 탭을 볼 때만 받는다. */
import { useState, useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { watchlistApi } from "@/api/stocks";
import { indexPricesBySymbol } from "@/utils/prices";
import { getRecentlyViewed, type RecentStock } from "@/utils/recentlyViewed";

export function use최근조회(보는중: boolean) {
  const [recentStocks, setRecentStocks] = useState<RecentStock[]>([]);
  useEffect(() => {
    if (보는중) setRecentStocks(getRecentlyViewed());
  }, [보는중]);
  const recentSymbols = useMemo(() => recentStocks.map((r) => r.symbol), [recentStocks]);
  const recentMarkets = useMemo(() => recentStocks.map((r) => r.market === "KR" ? "KR" : "US"), [recentStocks]);
  const { data: recentPrices } = useQuery({
    queryKey: ["recent-viewed-prices", recentSymbols.join(",")],
    queryFn: ({ signal }) => watchlistApi.getPrices(recentSymbols, recentMarkets, signal),
    enabled: 보는중 && recentSymbols.length > 0,
    staleTime: 30_000,
  });
  /* 응답 배열의 순서에 의존하지 않도록 종목코드로 색인한다.
     예전에는 "i번째 종목 = i번째 가격"으로 짝지었는데, 서버가 순서를 바꿔 주면
     가격이 통째로 다른 종목에 붙는다 (다른 화면들은 이미 이 방식으로 바꿨다) */
  const recentPriceMap = useMemo(
    () => indexPricesBySymbol(recentPrices),
    [recentPrices],
  );

  return { recentStocks, recentPriceMap };
}
