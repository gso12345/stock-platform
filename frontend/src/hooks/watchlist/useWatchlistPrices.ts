/** 관심종목 화면의 시세 — 관심종목과 보유종목을 한 묶음으로 묻는다(REST 로 채우고 WebSocket 으로 갱신). */
import { useState, useCallback, useEffect, useRef, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { watchlistApi } from "@/api/stocks";
import { useLivePrices, 시세갱신주기 } from "@/hooks/useLivePrices";
import { normalizeSymbol, PRICEABLE_SYMBOL } from "@/utils/prices";
import type { 시세행 } from "@/types";
import { 관심씨앗시세열쇠 } from "@/hooks/useWatchlistItems";
import { 시세열쇠 } from "@/constants/portfolioQuery";
import { useQueryClient } from "@tanstack/react-query";
import type { WatchlistItem } from "@/types";
import type { PortfolioItem } from "@/types/portfolio";

export function use관심시세(allItems: WatchlistItem[], pfAllItems: PortfolioItem[], 목록받는중: boolean) {
  const qc = useQueryClient();
  const [livePrices, setLivePrices] = useState<Record<string, 시세행>>({});

  /* 가격 조회는 관심종목 + 보유종목을 합친 기준 — 탭 전환해도 캐시 유지.
     한 종목이 양쪽에 있으면 한 번만 조회한다.

     시세가 없는 자산은 빼야 한다. 포트폴리오는 '현금'·'금'·'채권' 처럼 한글
     심볼을 담을 수 있는데, 이걸 시세 조회에 넣자 관심종목 20개의 시세가
     통째로 사라졌다 — 서버가 형식에 안 맞는 심볼 하나를 보고 REST 는 400,
     WebSocket 은 연결을 닫아버렸기 때문이다. 서버도 고쳤지만, 애초에 시세가
     있을 수 없는 것을 보내지 않는 게 맞다. */
  const { symbols, markets } = useMemo(() => {
    const syms: string[] = [];
    const mkts: string[] = [];
    const seen = new Set<string>();
    for (const i of [...allItems, ...pfAllItems]) {
      if (!i?.symbol || !PRICEABLE_SYMBOL.test(i.symbol)) continue;
      const key = normalizeSymbol(i.symbol);
      if (seen.has(key)) continue;
      seen.add(key);
      syms.push(i.symbol);
      mkts.push(i.market === "KR" ? "KR" : "US");
    }
    return { symbols: syms, markets: mkts };
  }, [allItems, pfAllItems]);

  /* REST 배치 가격 조회 — signal을 받아 컴포넌트 언마운트/취소 시 HTTP 요청도 중단 */
  const priceKey = useMemo(() => [...symbols].sort().join(","), [symbols]);
  const { data: restPrices } = useQuery({
    queryKey: ["watchlist-prices", priceKey],
    queryFn: ({ signal }) => watchlistApi.getPrices(symbols, markets, signal),
    /* 두 목록(관심종목·보유)이 다 온 뒤에 묻는다. 먼저 온 쪽만으로 물으면
       뒤엣것이 올 때 이름표가 바뀌어 같은 시세를 한 번 더 받았다 — 첫
       요청은 버려지고 WebSocket 도 다시 붙는다. 그동안 화면은 목록에
       딸려 온 시세(아래 '첫 그림')로 먼저 채워 둔다 */
    enabled: symbols.length > 0 && !목록받는중,
    staleTime: 55_000,
    /* 장이 닫혀 있으면 종가라 값이 안 변한다. 예전에는 장 상태를 안 보고
       늘 60초마다 물었다 — 주말 내내, 밤새도록 같은 값을 받으려고
       1분에 한 번씩 왕복했다 */
    refetchInterval: 시세갱신주기(markets),
  });

  /* 값이 실제로 바뀐 종목만 교체 — 바뀐 게 없으면 이전 객체를 그대로 돌려주어
     불필요한 리렌더(ItemRow 전체 재렌더)를 막는다 */
  const mergePrices = useCallback((incoming: 시세행[], skipSymbols?: Set<string>) => {
    setLivePrices((prev) => {
      let next: Record<string, 시세행> | null = null;
      for (const p of incoming) {
        /* p.error 를 함께 보고 있었는데, 시세 응답에는 error 칸이
           애초에 없다(서버 어디서도 안 넣는다). 늘 undefined 라 아무
           일도 안 하면서, 읽는 사람에게는 '서버가 실패를 이렇게
           알려준다' 고 잘못 말하고 있었다. 값이 없으면 값이 없는 것이다 */
        if (!p?.symbol || p.price == null) continue;
        const norm = normalizeSymbol(p.symbol);
        if (skipSymbols?.has(norm)) continue;
        const cur = prev[p.symbol];
        if (cur && cur.price === p.price && cur.change_rate === p.change_rate) continue;
        if (!next) next = { ...prev };
        // 서버 응답의 접미사(.KS/.KQ) 유무가 보유 심볼과 다를 수 있어 두 키로 모두 담는다
        next[p.symbol] = p;
        next[norm] = p;
      }
      return next ?? prev;
    });
  }, []);

  /* 첫 그림 — 목록에 딸려 온 '서버가 받아 둔 시세' 로 빈칸만 채운다.
     관심종목(hooks/useWatchlistItems)과 보유 목록(hooks/usePortfolioItems)이
     각자 실어 온 것이다. 이미 받은 값은 건드리지 않는다 — 낡았을 수 있다.
     곧이어 위의 시세 조회와 WebSocket 이 새 값으로 덮는다. */
  useEffect(() => {
    const 씨앗 = [
      ...((qc.getQueryData(관심씨앗시세열쇠) as 시세행[] | undefined) ?? []),
      ...((qc.getQueryData(시세열쇠(pfAllItems)) as 시세행[] | undefined) ?? []),
    ];
    if (!씨앗.length) return;
    setLivePrices((prev) => {
      let next: Record<string, 시세행> | null = null;
      for (const p of 씨앗) {
        if (!p?.symbol || p.price == null) continue;
        const norm = normalizeSymbol(p.symbol);
        if (prev[p.symbol] || prev[norm] || next?.[p.symbol]) continue;
        if (!next) next = { ...prev };
        next[p.symbol] = p;
        next[norm] = p;
      }
      return next ?? prev;
    });
  }, [allItems, pfAllItems, qc]);

  /* WebSocket이 담당 중인 종목은 REST 결과로 덮어쓰지 않는다 (이중 갱신 방지).
     단 서버는 최대 50종목만 스트리밍하므로, WS가 실제로 보내준 종목만 건너뛰고
     WS가 한동안 조용하면(연결 끊김 등) 다시 REST 값을 받아들인다. */
  const wsSymbolsRef   = useRef<Set<string>>(new Set());
  const wsLastMsgAtRef = useRef(0);
  const WS_FRESH_MS = 90_000;

  useEffect(() => {
    if (!restPrices?.length) return;
    const wsFresh = Date.now() - wsLastMsgAtRef.current < WS_FRESH_MS;
    mergePrices(restPrices, wsFresh ? wsSymbolsRef.current : undefined);
  }, [restPrices, mergePrices]);

  /* WebSocket — 실시간 시세 (주 경로).
     연결이 오래 끊기면 받아둔 값을 버린다 — 안 그러면 끊긴 시점의 가격이
     새로 받은 HTTP 시세를 계속 덮어써 화면이 과거에 멈춘다 */
  const live = useLivePrices(
    symbols, markets,
    useCallback((prices: 시세행[]) => {
      const delivered = new Set<string>();
      for (const p of prices) {
        if (p?.symbol && p.price != null) delivered.add(normalizeSymbol(p.symbol));
      }
      wsSymbolsRef.current   = delivered;
      wsLastMsgAtRef.current = Date.now();
      mergePrices(prices);
    }, [mergePrices]),
    useCallback(() => {
      wsSymbolsRef.current = new Set();
      wsLastMsgAtRef.current = 0;
      setLivePrices({});
    }, []),
  );

  return { livePrices, symbols, live };
}
