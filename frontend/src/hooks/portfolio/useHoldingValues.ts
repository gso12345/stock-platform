/** 보유 종목의 지금 값 — 목록과 시세(실시간 + HTTP)를 받아 원화 평가금액·손익·오늘 변화·비중을 셈한다. */
import { useState, useMemo, useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import { 시세수명, 재촉주기, 재촉_횟수, 시세열쇠, 시세대상 } from "@/constants/portfolioQuery";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { watchlistApi } from "@/api/stocks";
import { useLivePrices } from "@/hooks/useLivePrices";
import { mergeEffectivePrices, indexPricesBySymbol, lookupPrice } from "@/utils/prices";
import { withNativeValues, 오늘변화원화, 전일대비주당, 매입금액원화, 평가금액원화, 비중매기기 } from "@/utils/holdings";
import type { PortfolioItem, EnrichedItem } from "@/types/portfolio";
import type { 포트폴리오묶음 } from "./usePortfolioGroups";

/* 주기는 내 자산 화면 전체가 한 곳에서 가져다 쓴다.
   예전에는 여기 3초, 배당에 4초, 뉴스에 5초가 각각 박혀 있었다 —
   고른 값이 아니라 각자 정한 값이라, 같은 '받는 중' 상태인데 탭마다
   다른 속도로 깜빡였고 하나를 고치려면 세 파일을 찾아야 했다. */
const 평소주기 = 시세수명;

export function use보유현황(isLoggedIn: boolean, 묶음: 포트폴리오묶음, exchangeRate: number, 환율등락: number | null) {
  const { isAllView, selectedPortfolioId, excludedPortfolioIds } = 묶음;
  /* ── 서버 데이터 ──
     전체(view_all) 한 번만 불러와서 캐시해두고, 특정 포트폴리오 탭은 그 결과를
     클라이언트에서 필터링만 한다 — 탭마다 매번 새로 불러오면 전환할 때마다
     로딩이 보여서 느리게 느껴지는 문제를 없앤다 */
  const { data: allItems = [], isLoading: itemsLoading, isError: 못받음, error: 실패사유, refetch: 다시받기 } = use보유목록(isLoggedIn);

  const items = useMemo(() => {
    if (isAllView || selectedPortfolioId == null) return allItems;
    return allItems.filter((i) => i.portfolioId === selectedPortfolioId);
  }, [allItems, isAllView, selectedPortfolioId]);

  /* ── 현재가 조회 (배치 1회 요청 — 종목별 개별 요청 대신, 전체 종목 기준으로
     한 번만 캐시해서 탭을 바꿔도 다시 불러오지 않도록 함) ──
     현금 항목은 시세가 없으므로 가격 조회 대상에서 제외 (인덱스 정합성 유지) ── */
  const priceableItems = useMemo(() => 시세대상(allItems), [allItems]);

  /* ── 실시간 WebSocket 가격 (기존 120초 폴링 대체) ── */
  const [wsPrices, setWsPrices] = useState<any[] | null>(null);
  const priceSymbols = useMemo(() => priceableItems.map((i) => i.symbol), [priceableItems]);
  const priceMarkets = useMemo(() => priceableItems.map((i) => i.market), [priceableItems]);
  /* 연결이 오래 끊기면 받아둔 스냅샷을 버린다. 예전에는 이 초기화가 없어
     끊긴 시점의 가격이 HTTP로 새로 받은 시세를 영원히 덮어썼고,
     평가금액·손익이 통째로 과거 값에 멈춰 있었다 */
  const live = useLivePrices(
    priceSymbols, priceMarkets,
    useCallback((prices: any[]) => setWsPrices(prices), []),
    useCallback(() => setWsPrices(null), []),
  );

  const { data: batchPrices, isLoading: pricesLoading, isError: 시세못받음 } = useQuery({
    /* 이름표는 시세열쇠() 한 군데서만 만든다 — 보유목록에 딸려 온 시세를
       꽂아 두는 쪽과 여기가 한 글자라도 다르면 서랍이 갈려서, 미리 꽂은
       것이 아무 효과가 없는데 화면에는 아무 표시도 안 난다 */
    queryKey:       시세열쇠(allItems),
    queryFn:        () => watchlistApi.getPrices(priceableItems.map((i) => i.symbol), priceableItems.map((i) => i.market)),
    enabled:        priceableItems.length > 0,
    staleTime:      시세수명,
    /* 두 가지 이유로 다시 물어본다.
     *
     * 1) WebSocket 은 서버 상한 때문에 최대 50종목만 흘려준다. 이 조회가
     *    한 번만 돌면 51번째부터는 첫 값에 고정된다.
     * 2) **아직 시세를 못 받은 종목이 남아 있을 때.**
     *    서버는 시세를 모으는 데 3초까지만 쓰고, 못 채운 종목은 price 를
     *    비운 채 돌려준다 — 화면이 통째로 멈추는 것을 막으려는 것이다.
     *    (상한이 없던 시절 실측 9초였고, 그동안 평가금액도 보유 목록의
     *    합계도 배당 배지도 전부 뼈대였다.)
     *    못 받은 것은 서버가 배경에서 마저 받아 캐시에 넣으므로, 몇 초 뒤
     *    한 번 더 물어보면 그때는 곧바로 나온다. 화면이 멈추는 대신
     *    채워지면서 완성된다.
     *
     * 다 채워지면 평소 주기로 돌아간다 — 계속 두드리면 그 자체가 부담이다. */
    refetchInterval: (q) => {
      const 아직 = (q.state.data ?? []).filter((p: { price?: number | null }) => p?.price == null).length;
      if (아직 === 0) return 평소주기;
      /* 다만 몇 번만 재촉한다. 영영 못 받는 종목이 섞여 있으면
         (상장폐지·오타·야후가 모르는 심볼) 3초마다 영원히 두드리게 된다 —
         그건 서버를 제일 세게 때리는 짓이고, 그런다고 값이 생기지도 않는다. */
      return q.state.dataUpdateCount <= 재촉_횟수 ? 재촉주기 : 평소주기;
    },
    refetchIntervalInBackground: false,
  });

  /* 종목별로 WebSocket 값을 우선하되, WS가 다루지 못한 종목(스트리밍 상한 50개
     초과분·가격 미수신분)은 HTTP 조회값으로 채운다 */
  const effectivePrices = useMemo(
    () => mergeEffectivePrices(wsPrices, batchPrices),
    [wsPrices, batchPrices],
  );

  /* ── 심볼 → 시세 (배열 순서에 의존하지 않도록 심볼로 짝지음) ──
     WebSocket은 심볼을 정렬해 구독하므로 응답 순서가 보유종목 순서와 다를 수 있다.
     인덱스로 짝지으면 종목별 가격이 뒤바뀌므로 반드시 심볼 기준으로 매칭한다. */
  const priceBySymbol = useMemo(() => indexPricesBySymbol(effectivePrices), [effectivePrices]);

  const priceMap = useMemo(() => {
    const map: Record<number, number> = {};
    priceableItems.forEach((item) => {
      const d = lookupPrice(priceBySymbol, item.symbol);
      if (d?.price != null && d.price > 0) map[item.id] = d.price;
    });
    return map;
  }, [priceableItems, priceBySymbol]);

  /* ── 일일 등락률 맵 (현재가 조회 결과의 change_rate, % 단위) ── */
  const changeRateMap = useMemo(() => {
    const map: Record<number, number> = {};
    priceableItems.forEach((item) => {
      const d = lookupPrice(priceBySymbol, item.symbol);
      if (d?.change_rate != null) map[item.id] = d.change_rate;
    });
    return map;
  }, [priceableItems, priceBySymbol]);

  /* ── 전체 보기에서 제외된 포트폴리오의 종목은 집계에서 빼기 ── */
  const filteredItems = useMemo(() => {
    if (!isAllView || excludedPortfolioIds.size === 0) return items;
    return items.filter((i) => i.portfolioId == null || !excludedPortfolioIds.has(i.portfolioId));
  }, [items, isAllView, excludedPortfolioIds]);

  /* ── KRW 환산 enriched items ── */
  const enriched = useMemo<EnrichedItem[]>(() => {
    const list = filteredItems.map((raw) => {
      const item: PortfolioItem = {
        ...raw,
        currency: raw.currency ?? (raw.market === "KR" ? "KRW" : "USD"),
      };
      // US/ETF API는 항상 USD로 반환 → 저장된 currency 무관하게 항상 환율 곱셈
      const isUSDStock = item.market === "US" || item.market === "ETF";
      const hasLivePrice = priceMap[item.id] != null;

      // 매입가는 저장된 통화 기준
      const fxForCost = item.currency === "USD"
        ? (item.inputExchangeRate ?? exchangeRate)
        : 1; // 평단가를 원화로 입력했으면 이미 원화 금액이므로 환율을 다시 곱하지 않음
      /* 매입금액·평가금액은 **utils/holdings 한 군데**에서만 센다.
         같은 셈을 백테스트의 '포트폴리오 그대로 담기' 도 쓰는데, 두 벌로
         두면 같은 포트폴리오인데 화면은 30%, 백테스트는 28% 라고 말하게
         된다 — 어느 쪽이 맞는지 코드만 봐서는 알 수 없다. */
      const costKRW = 매입금액원화(item, exchangeRate);

      // 현재가를 아직 못 불러왔으면 avgPrice를 그대로 "현지가"로 쓰면 안 됨 —
      // 원화로 입력한 해외종목의 경우 avgPrice가 이미 원화 금액이라 환율을 또 곱하는
      // 사고가 나므로, 가격 미수신 시엔 매입금액을 그대로 평가금액으로 폴백(손익 0)
      const currentPriceNative = hasLivePrice
        ? priceMap[item.id]
        : (isUSDStock ? item.avgPrice / fxForCost : item.avgPrice);

      const currentValueKRW = 평가금액원화(
        item, hasLivePrice ? priceMap[item.id] : null, exchangeRate);

      const pnlKRW = currentValueKRW - costKRW;
      const pnlRate = costKRW !== 0 ? (pnlKRW / costKRW) * 100 : 0;

      /* 일일 등락(원화 기준) — 어제 평가금액을 역산한다.
         해외 종목은 환율 등락도 같이 곱한다(utils/holdings 주석 참고).

         시세를 못 받았을 때는 환율도 안 곱한다. 그때 평가금액은 오늘
         환율로 잰 값이 아니라 **매입금액 그대로**(costKRW)라서, 환율이
         움직여도 그 숫자는 안 바뀐다 — 곱하면 없는 변화를 지어낸다. */
      const changeRate = changeRateMap[item.id];
      const dailyChangeKRW = 오늘변화원화(
        currentValueKRW,
        hasLivePrice ? changeRate : null,
        환율등락,
        isUSDStock && hasLivePrice,
      ) ?? 0;
      /* 한 주가 어제보다 얼마 움직였는지. 화면에 '전일대비'로 나간다.
         수익률(매입가 대비)과는 다른 숫자다 — 어제 산 사람과 3년 전에 산
         사람에게 오늘 하루의 움직임은 같지만 수익률은 전혀 다르다. */
      const 전일대비율 = changeRate ?? null;
      const 전일대비액 = hasLivePrice ? 전일대비주당(currentPriceNative, changeRate) : null;

      return withNativeValues(
        { ...item, currentPriceNative, currentValueKRW, costKRW, pnlKRW, pnlRate, weight: 0,
          dailyChangeKRW, 전일대비율, 전일대비액 },
        exchangeRate,
      );
    });

    return 비중매기기(list, (e) => e.currentValueKRW);
  }, [filteredItems, priceMap, changeRateMap, exchangeRate, 환율등락]);

  const isLoading = itemsLoading || pricesLoading;

  /**
   * 시세를 **하나도** 못 받았나.
   *
   * 여기가 조용히 거짓말을 하고 있었다. 시세가 없으면 평가금액이
   * 매입금액으로 떨어지도록 만들어 뒀는데(그래야 원화로 입력한 해외
   * 종목에 환율을 두 번 곱하는 사고가 안 난다), 화면은 그 사실을
   * 어디에도 안 적었다. 그래서 시세 조회가 통째로 실패하면 —
   *
   *     평가금액 = 매입금액,  평가손익 +0원 (0.00%)
   *
   * 이 나온다. 사람은 이걸 '본전' 으로 읽는다. 실제로는 **모른다** 가
   * 맞는 답이다. 둘은 전혀 다른 말이다.
   *
   * 한 종목도 못 받았을 때만 센다. 몇 개만 빠진 것은 서버가 배경에서
   * 마저 받아 오므로 곧 채워진다(위 재촉 주기).
   */
  const 시세전부실패 = useMemo(() => {
    if (!isLoggedIn || priceableItems.length === 0 || pricesLoading) return false;
    if (시세못받음) return true;
    return priceableItems.every((i) => priceMap[i.id] == null);
  }, [isLoggedIn, priceableItems, pricesLoading, 시세못받음, priceMap]);

  return {
    itemsLoading, 못받음, 실패사유, 다시받기, items, priceSymbols, live, pricesLoading, priceMap, enriched, isLoading,
    시세전부실패,
  };
}

export type 보유현황 = ReturnType<typeof use보유현황>;
