/** 해외 탭 — 지수, 환율·금리, 순위, 뉴스. */
import { useState, useCallback, useMemo, memo } from "react";
import { useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import { dashboardApi } from "@/api/stocks";
import { 빌때재촉 } from "@/utils/refetch";
import type { 뉴스항목, 지표카드 } from "@/types";
import { Card, SectionTitle, 못불러옴 } from "@/components/ui";
import { isUsdKrwRow } from "@/hooks/useExchangeRate";
import { use고른열 } from "@/hooks/useBalancedColumns";
import { Globe } from "lucide-react";
import {
  지수카드최소폭, 지표카드최소폭, 지수줄, 지표줄, IndexCard, ExtraCard, IndexCardSkeleton, ExtraCardSkeleton, 지수없음,
} from "./IndexCards";
import { NewsPanel } from "./NewsPanel";
import { RankingPanel } from "./RankingPanel";
import { 순위뉴스칸, 쓸모있는지수, 대시보드재촉중, 대시보드주기, 새로고침단추 } from "./refresh";

/* ── 해외 탭 ─────────────────────────────────────────────── */
export const USTab = memo(function USTab({ liveIndices, navigate }: { liveIndices: any; navigate: (p: string) => void }) {
  const qc = useQueryClient();
  const { data, refetch, isError: 못받음, error: 실패사유, isFetching: 지수받는중 } = useQuery({
    queryKey: ["dashboard-us", "시가총액"],
    queryFn: () => dashboardApi.getUS(),
    staleTime: 60_000,
    refetchInterval: 대시보드주기,
    refetchIntervalInBackground: false,
  });

  const { data: ratesData, isError: 금리못받음 } = useQuery({
    queryKey: ["dashboard-us-rates"],
    queryFn: () => dashboardApi.getUSRates(),
    staleTime: 300_000,
    refetchInterval: 빌때재촉<지표카드[]>(300_000),
  });

  const [newsSort, setNewsSort] = useState<"latest" | "popular">("latest");
  const { data: newsData, isError: 뉴스못받음, error: 뉴스실패사유, refetch: 뉴스다시, isPending: 뉴스받는중 } = useQuery({
    queryKey: ["news", "us", newsSort],
    queryFn: () => dashboardApi.getNews("us", newsSort),
    placeholderData: keepPreviousData,
    staleTime: 300_000,
    /* 기사가 없으면 몇 초 뒤 다시 물어본다.
       서버는 RSS 를 도는 데 시간이 걸리면 상한에서 끊고 배경에 넘긴다.
       5분 주기만 있으면 처음 연 사람은 "표시할 뉴스가 없어요" 를 보고
       **5분을 기다린다.** */
    refetchInterval: 빌때재촉<뉴스항목[]>(300_000),
    refetchIntervalInBackground: false,
  });

  const prefetchIndex = useCallback((key: string) => {
    if (qc.getQueryData(["index-detail", key])) return;
    qc.prefetchQuery({ queryKey: ["index-detail", key], queryFn: () => dashboardApi.getIndexDetail(key), staleTime: 30_000 });
  }, [qc]);

  /* 국내 탭과 같은 규칙 — 목록을 화면에 적어 두지 않고 서버가 준 것만 그린다 */
  const 해외지수 = useMemo(() => {
    const 실시간 = new Map<string, any>();
    for (const r of liveIndices?.us ?? []) if (쓸모있는지수(r)) 실시간.set(r.index, r);
    const 목록: any[] = [];
    const 본것 = new Set<string>();
    for (const r of [...(data?.indices ?? []), ...(liveIndices?.us ?? [])]) {
      const 쓸것 = 실시간.get(r?.index) ?? r;
      if (!쓸모있는지수(쓸것) || 본것.has(쓸것.index)) continue;
      본것.add(쓸것.index);
      목록.push(쓸것);
    }
    return 목록;
  }, [data?.indices, liveIndices?.us]);

  // rates: WebSocket 실시간 환율 반영 후 목록 구성
  const liveUsdkrwUS = liveIndices?.forex?.usdkrw ?? null;
  const rates: any[] = useMemo(() => {
    const base: any[] = ratesData?.length ? [...ratesData] : data?.rates?.length ? [...data.rates] :
      data?.exchange ? [{ name: "원/달러", value: data.exchange.value ?? data.exchange.usdkrw ?? 0, change: data.exchange.change ?? 0, change_rate: data.exchange.change_rate ?? 0, unit: "원" }] : [];
    // WebSocket으로 실시간 환율 덮어쓰기
    if (liveUsdkrwUS) {
      const idx = base.findIndex(isUsdKrwRow);
      // 실시간 값에는 단위가 없다 — 예전엔 해외 탭의 원/달러만 '원' 이 빠졌다(점검, 국내 탭·원/유로는 '원')
      const live = { unit: "원", ...liveUsdkrwUS, name: "원/달러" };
      if (idx >= 0) base[idx] = live; else base.unshift(live);
    }
    return base;
  }, [ratesData, data, liveUsdkrwUS]);

  const 지수칸 = use고른열(지수카드최소폭);
  const 지표칸 = use고른열(지표카드최소폭);

  return (
    <div className="flex flex-col gap-5">
      {/* 해외 지수 */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <SectionTitle as="h2" className="mb-0">해외 지수</SectionTitle>
          <새로고침단추 시장="us" 받는중={지수받는중} />
        </div>
        <div ref={지수칸.ref} style={지수칸.style} className={지수줄}>
          {못받음 && !data
            ? <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            : !data
            ? [0, 1, 2, 3, 4].map((i) => <div key={i} className="flex-shrink-0"><IndexCardSkeleton /></div>)
            : 해외지수.length === 0
            ? <지수없음 다시={() => refetch()} />
            : 해외지수.map((idx) => (
                <div key={idx.index} className="flex-shrink-0"
                  onMouseEnter={() => prefetchIndex(idx.index)}
                  onFocus={() => prefetchIndex(idx.index)}>
                  <IndexCard {...idx} name={idx.name ?? idx.index}
                    onClick={() => navigate(`/index/${idx.index}`)} />
                </div>
              ))
          }
        </div>
      </section>

      {/* 환율 · 금리 · 국채 · 변동성(VIX) — 국내 탭의 '· 변동성' 과 짝 */}
      <section>
        <SectionTitle as="h2" className="mb-3">환율 · 금리 · 국채 · 변동성</SectionTitle>
        <div ref={지표칸.ref} style={지표칸.style} className={지표줄}>
          {!ratesData && !data && 금리못받음 && 못받음 ? (
            /* 둘 다 못 받았으면 뼈대를 영원히 돌리지 않는다 */
            <>
              {rates.map((r: any, i: number) => <ExtraCard key={`${r.name}-${i}`} {...r} />)}
              <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            </>
          ) : !ratesData && !data ? (
            /* 국내 탭과 같은 까닭 — 평소 오는 여덟 장(환율 셋·미국 금리 넷·VIX)만큼 */
            Array.from({ length: 8 }, (_, i) => <ExtraCardSkeleton key={i} />)
          ) : (
            <>
              {rates.map((r: any, i: number) => <ExtraCard key={`${r.name}-${i}`} {...r} />)}
              {/* 국내 탭과 같은 까닭 — 원/달러만 온 동안 나머지 일곱 장 자리 */}
              {data && !ratesData?.length && !data.rates?.length && 대시보드재촉중(qc.getQueryState(["dashboard-us", "시가총액"])!)
                && Array.from({ length: 7 }, (_, i) => <ExtraCardSkeleton key={`뼈대-${i}`} />)}
            </>
          )}
        </div>
      </section>

      <div className={순위뉴스칸}>
      <RankingPanel market="us" navigate={navigate} />

      {/* 뉴스 */}
      <Card className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 pt-4 pb-2 classic:py-3 classic:border-b classic:border-border">
          <Globe size={14} className="text-text-muted" />
          <h2 className="text-lg font-bold tracking-tight text-text-primary classic:text-sm classic:font-semibold classic:tracking-normal">해외 금융뉴스</h2>
        </div>
        <div className="px-3 py-1">
          {뉴스못받음 && !newsData ? (
            /* 국내 언론사 49곳 중 상당수가 실패 중일 때가 있다.
               "기사가 없다" 와 "못 받았다" 는 사용자가 할 일이 다르다 */
            <못불러옴 compact 사유={뉴스실패사유} 다시={() => 뉴스다시()} />
          ) : (
            <NewsPanel news={newsData ?? []} sort={newsSort} onSortChange={setNewsSort} loading={뉴스받는중} />
          )}
        </div>
      </Card>
      </div>
    </div>
  );
});
