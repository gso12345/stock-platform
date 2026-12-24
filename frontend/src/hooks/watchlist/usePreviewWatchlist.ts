/** 로그인 전에 보여 주는 예시 관심종목 — 종목만 예시고 시세는 실제 값이다. */
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { watchlistApi } from "@/api/stocks";
import { 시세갱신주기 } from "@/hooks/useLivePrices";
import { lookupPrice, indexPricesBySymbol } from "@/utils/prices";
import { PREVIEW_WATCHLIST, type PreviewItem } from "@/components/watchlist/Preview";

export function use예시관심(isPreview: boolean) {
  /* 비로그인 미리보기용 실시간 현재가 (예시 관심종목도 실제 시세로 표시) */
  const { data: previewPrices } = useQuery({
    queryKey: ["watchlist-preview-prices"],
    queryFn: () => watchlistApi.getPrices(PREVIEW_WATCHLIST.map((i) => i.symbol), PREVIEW_WATCHLIST.map((i) => i.market)),
    enabled: isPreview,
    staleTime: 60_000,
    refetchInterval: 시세갱신주기(PREVIEW_WATCHLIST.map((i) => i.market)),
  });
  const previewWatchlistLive: PreviewItem[] = useMemo(() => {
    // 실시간 현재가를 아직 못 불러왔으면 정적 예시가를 보여주지 않고 로딩 상태로 표시
    if (!previewPrices) return PREVIEW_WATCHLIST.map((base) => ({ ...base, hasPrice: false }));
    /* 배열 순서가 아니라 종목코드로 짝짓는다. 서버가 한 종목을 건너뛰면
       그 뒤가 통째로 한 칸씩 밀려 엉뚱한 가격이 붙는다 — 내 자산 쪽에서
       이미 겪고 고친 일인데 여기만 인덱스로 남아 있었다 */
    const bySymbol = indexPricesBySymbol(previewPrices);
    return PREVIEW_WATCHLIST.map((base) => {
      const d = lookupPrice(bySymbol, base.symbol);
      /* 값이 있는지 한 번만 판정해서 그 뒤로는 그 결과만 쓴다.
         예전에는 hasPrice 로 거른 뒤에도 d.price 를 다시 꺼내 썼는데,
         '걸렀으니 값이 있다' 는 것은 사람만 아는 사실이었다 */
      const 받은값 = d?.price ?? null;
      const hasPrice = 받은값 != null;
      return {
        ...base,
        price: 받은값 ?? base.price,
        change_rate: hasPrice ? (d?.change_rate ?? base.change_rate) : base.change_rate,
        /* 얼마가 올랐는지. 이걸 안 넘겨서 미리보기만 퍼센트만 나왔다 —
           "+500 (1.23%)" 의 앞부분이 통째로 비어 있었다 */
        change: hasPrice ? d?.change ?? null : null,
        hasPrice,
      };
    });
  }, [previewPrices]);

  return { previewWatchlistLive };
}
