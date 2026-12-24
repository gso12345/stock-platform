/** 로그인 전에 보여 주는 예시 보유 종목 — 수량만 예시고 시세는 실제 값이다. */
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { 시세수명 } from "@/constants/portfolioQuery";
import { watchlistApi } from "@/api/stocks";
import { indexPricesBySymbol, lookupPrice } from "@/utils/prices";
import { withNativeValues, 오늘변화원화, 전일대비주당, 매입금액원화, 평가금액원화, 비중매기기 } from "@/utils/holdings";
import type { EnrichedItem } from "@/types/portfolio";
import { PREVIEW_ENRICHED, PREVIEW_PRICEABLE } from "@/components/portfolio/previewHoldings";

export function use예시보유(isLoggedIn: boolean, exchangeRate: number, 환율등락: number | null) {
  /* ── 비로그인 미리보기용 실시간 현재가 (예시 보유종목도 실제 시세로 표시) ── */
  const { data: previewBatchPrices } = useQuery({
    queryKey:       ["portfolio-preview-prices"],
    queryFn:        () => watchlistApi.getPrices(PREVIEW_PRICEABLE.map((i) => i.symbol), PREVIEW_PRICEABLE.map((i) => i.market)),
    enabled:        !isLoggedIn,
    staleTime:      시세수명,
    refetchInterval: 시세수명,
  });
  // 실시간 현재가를 아직 못 불러왔으면(=null) 정적 예시가를 절대 보여주지 않음 — 실데이터 도착 후에만 표시
  const previewLoaded = previewBatchPrices != null;

  const previewEnrichedLive = useMemo<EnrichedItem[]>(() => {
    /* 배열 순서가 아니라 종목코드로 짝짓는다. 서버가 한 종목을 건너뛰면
       그 뒤가 통째로 한 칸씩 밀려 엉뚱한 가격이 붙는다 — 실제로 겪은 일이다 */
    const bySymbol = indexPricesBySymbol(previewBatchPrices);
    const list = PREVIEW_ENRICHED.map((base) => {
      const d = base.assetClass === "현금" ? null : lookupPrice(bySymbol, base.symbol);
      const currentPriceNative = d?.price ?? base.currentPriceNative;
      const isUSDStock = base.market === "US" || base.market === "ETF";
      //: 로그인했을 때와 **같은 함수**로 센다(utils/holdings). 미리보기만
      //  따로 세면 로그인 전후로 같은 포트폴리오가 다른 비중을 보인다.
      const currentValueKRW = 평가금액원화(base, currentPriceNative, exchangeRate);
      const costKRW = 매입금액원화(base, exchangeRate);
      const pnlKRW = currentValueKRW - costKRW;
      const pnlRate = costKRW !== 0 ? (pnlKRW / costKRW) * 100 : 0;

      /* 오늘 등락 — 로그인했을 때와 같은 방법으로 센다.
         예전에는 미리보기만 0 으로 두었다. 그런데 시세는 실제로 받아 오므로
         등락률도 같이 온다. 안 세면 미리보기의 '오늘' 칸만 늘 0 이 되고,
         로그인해야 비로소 값이 나타나는 이상한 화면이 된다. */
      const changeRate = d?.change_rate ?? null;
      const dailyChangeKRW = 오늘변화원화(currentValueKRW, changeRate, 환율등락, isUSDStock) ?? 0;
      const 전일대비액 = d?.price != null ? 전일대비주당(currentPriceNative, changeRate) : null;

      return withNativeValues(
        { ...base, currentPriceNative, currentValueKRW, costKRW, pnlKRW, pnlRate, weight: 0,
          dailyChangeKRW, 전일대비율: changeRate, 전일대비액 },
        exchangeRate,
      );
    });
    return 비중매기기(list, (e) => e.currentValueKRW);
  }, [previewBatchPrices, exchangeRate, 환율등락]);

  return { previewLoaded, previewEnrichedLive };
}
