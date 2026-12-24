/** 국내 탭 — 지수, 선물·환율·금리, 순위, 뉴스. */
import { useState, useCallback, useMemo, memo } from "react";
import { useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import { dashboardApi } from "@/api/stocks";
import { 빌때재촉 } from "@/utils/refetch";
import type { 뉴스항목, 지표카드 } from "@/types";
import { Card, SectionTitle, 못불러옴 } from "@/components/ui";
import { isUsdKrwRow } from "@/hooks/useExchangeRate";
import { use고른열 } from "@/hooks/useBalancedColumns";
import { Newspaper } from "lucide-react";
import {
  지수카드최소폭, 지표카드최소폭, 지수줄, 지표줄, IndexCard, ExtraCard, IndexCardSkeleton, ExtraCardSkeleton, 지수없음,
} from "./IndexCards";
import { NewsPanel } from "./NewsPanel";
import { RankingPanel } from "./RankingPanel";
import { 순위뉴스칸, 쓸모있는지수, 대시보드재촉중, 대시보드주기, 새로고침단추 } from "./refresh";

/* ── 국내 탭 ─────────────────────────────────────────────── */
export const KRTab = memo(function KRTab({ liveIndices, navigate }: { liveIndices: any; navigate: (p: string) => void }) {
  const qc = useQueryClient();
  const { data, refetch, isError: 못받음, error: 실패사유, isFetching: 지수받는중 } = useQuery({
    queryKey: ["dashboard-kr", "시가총액"],
    queryFn: () => dashboardApi.getKR(),
    staleTime: 60_000,
    refetchInterval: 대시보드주기,
    refetchIntervalInBackground: false,
  });

  // 환율: WebSocket 실시간 우선 → HTTP 폴백
  const { data: usRatesData } = useQuery({
    queryKey: ["dashboard-us-rates"],
    queryFn: () => dashboardApi.getUSRates(),
    staleTime: 300_000,
    refetchInterval: 빌때재촉<지표카드[]>(300_000),
  });
  const liveUsdkrw = liveIndices?.forex?.usdkrw ?? null;
  const usdkrwRate = useMemo(() => {
    if (liveUsdkrw) return liveUsdkrw;
    if (Array.isArray(usRatesData)) {
      return (usRatesData as any[]).find(isUsdKrwRow);
    }
    return null;
  }, [liveUsdkrw, usRatesData]);

  const prefetchIndex = useCallback((key: string) => {
    if (qc.getQueryData(["index-detail", key])) return;
    qc.prefetchQuery({ queryKey: ["index-detail", key], queryFn: () => dashboardApi.getIndexDetail(key), staleTime: 30_000 });
    // OHLCV는 실제 지수 상세 페이지 진입 시 로드 (대시보드 호버 프리페치 제거)
  }, [qc]);

  const [newsSort, setNewsSort] = useState<"latest" | "popular">("latest");
  const { data: newsData, isError: 뉴스못받음, error: 뉴스실패사유, refetch: 뉴스다시, isPending: 뉴스받는중 } = useQuery({
    queryKey: ["news", "kr", newsSort],
    queryFn: () => dashboardApi.getNews("kr", newsSort),
    // 정렬을 바꾸는 동안 앞 목록을 그대로 둔다 — 예전엔 인기순을 누르면 받는 동안 '표시할 뉴스가 없어요' 였다
    placeholderData: keepPreviousData,
    staleTime: 300_000,
    /* 기사가 없으면 몇 초 뒤 다시 물어본다.
       서버는 RSS 를 도는 데 시간이 걸리면 상한에서 끊고 배경에 넘긴다.
       5분 주기만 있으면 처음 연 사람은 "표시할 뉴스가 없어요" 를 보고
       **5분을 기다린다.** */
    refetchInterval: 빌때재촉<뉴스항목[]>(300_000),
    refetchIntervalInBackground: false,
  });

  /* 화면이 지수 목록을 들고 있지 않는다 — 서버가 준 것만 그린다.

     여기서 같은 일을 세 번 겪었다. 코스닥150 이 몇 달 동안 0 으로 떠
     있었고, 그걸 빼고 KRX 300 을 넣었더니 이번엔 KRX 300 이 안 나왔다.
     원인이 매번 달랐지만 되풀이되는 구조는 하나였다 —

       화면에 지수 이름을 적어 둔다 → 서버가 그 지수를 못 받는다
       → 화면은 적어 둔 이름대로 자리를 만든다 → 빈 카드/0 이 뜬다

     이름을 적어 두는 한 다음 후보에서 또 겪는다. 그래서 목록을
     서버 응답에서 만든다. 서버가 값을 못 받으면 응답에 안 실리고,
     그러면 화면에도 애초에 안 생긴다. 지수를 더 넣거나 뺄 때 화면을
     같이 고칠 일도 없어진다. */
  /* 지수 이름도 서버가 준 것을 쓴다 — 여기 따로 적어 둔 이름표는 카드에 넘기는 차례 탓에 한 번도 안 쓰였다(점검) */
  const 국내지수 = useMemo(() => {
    const 실시간 = new Map<string, any>();
    for (const r of liveIndices?.kr ?? []) if (쓸모있는지수(r)) 실시간.set(r.index, r);
    const 목록: any[] = [];
    const 본것 = new Set<string>();
    /* 순서는 서버가 준 차례를 따른다. 실시간 값이 있으면 그걸로 바꿔 끼운다 */
    for (const r of [...(data?.indices ?? []), ...(liveIndices?.kr ?? [])]) {
      const 쓸것 = 실시간.get(r?.index) ?? r;
      if (!쓸모있는지수(쓸것) || 본것.has(쓸것.index)) continue;
      본것.add(쓸것.index);
      목록.push(쓸것);
    }
    return 목록;
  }, [data?.indices, liveIndices?.kr]);

  const 지수칸 = use고른열(지수카드최소폭);
  const 지표칸 = use고른열(지표카드최소폭);

  return (
    <div className="flex flex-col gap-5">
      {/* 지수 */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <SectionTitle as="h2" className="mb-0">국내 지수</SectionTitle>
          <새로고침단추 시장="kr" 받는중={지수받는중} />
        </div>
        <div ref={지수칸.ref} style={지수칸.style} className={지수줄}>
          {못받음 && !data
            /* 실패하면 스켈레톤이 영원히 돌았다. 사용자에게는 '아직
               불러오는 중' 으로 보이는데 영영 안 온다 */
            ? <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            : !data
            ? [0, 1, 2, 3].map((i) => <div key={i} className="flex-shrink-0"><IndexCardSkeleton /></div>)
            : 국내지수.length === 0
            ? <지수없음 다시={() => refetch()} />
            : 국내지수.map((idx) => (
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

      {/* 환율 / 금리 / 변동성 */}
      <section>
        {/* VKOSPI 가 이 줄에 들어오면서 제목이 내용과 안 맞게 됐다.
            해외 탭이 VIX 를 같은 자리에 두고 있어 짝을 맞춘 것이다 */}
        <SectionTitle as="h2" className="mb-3">환율 · 금리 · 변동성</SectionTitle>
        <div ref={지표칸.ref} style={지표칸.style} className={지표줄}>
          {!data && 못받음 ? (
            /* 못 받았으면 뼈대를 돌리지 않는다(예전엔 지수 줄만 고쳐 이 줄은 영원히 돌았다). 실시간으로 받은
               원/달러는 그래도 보인다 */
            <>
              {usdkrwRate && <ExtraCard name="원/달러" value={usdkrwRate.value} change={usdkrwRate.change}
                                        change_rate={usdkrwRate.change_rate} unit="원" />}
              <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            </>
          ) : !data ? (
            /* 뼈대는 평소 오는 장 수만큼(원/달러·금리 다섯·원/유로·원/100엔·
               VKOSPI·선물 = 10). PC 에서는 이 줄이 여러 줄로 감싸여서, 넉 장만
               깔면 값이 올 때 줄이 하나 늘며 아래 순위·뉴스가 밀려 내려갔다 */
            Array.from({ length: 10 }, (_, i) => <ExtraCardSkeleton key={i} />)
          ) : (
            <>
              {(usdkrwRate ?? data?.exchange) && (
                <ExtraCard
                  name="원/달러"
                  value={usdkrwRate?.value ?? data?.exchange?.value ?? data?.exchange?.usdkrw ?? 0}
                  change={usdkrwRate?.change ?? data?.exchange?.change ?? 0}
                  change_rate={usdkrwRate?.change_rate ?? data?.exchange?.change_rate ?? 0}
                  unit="원"
                  _demo={usdkrwRate ? undefined : data?.exchange?._demo}
                />
              )}
              {/* 막 깬 서버는 금리를 뒤에서 받는다 — 곧 다시 물어 채우는 동안 그 자리(원/달러·선물 뺀 여덟 장)를 비워 둔다.
                  안 그러면 값이 올 때 아래 순위·뉴스가 밀려 내려간다 */}
              {!data.rates?.length && 대시보드재촉중(qc.getQueryState(["dashboard-kr", "시가총액"])!)
                ? Array.from({ length: 8 }, (_, i) => <ExtraCardSkeleton key={i} />)
                : (data.rates ?? []).map((r: any, i: number) => (
                    <ExtraCard key={`${r.name}-${i}`} {...r} />
                  ))}
              {/* 선물 — 백엔드가 응답에 담아 보내는데 화면에서 안 쓰고
                  버리고 있었다. 대시보드를 열 때마다 KIS 선물 API 를
                  부르고 결과를 버린 셈이다.
                  값 이름이 price 라 ExtraCard 가 쓰는 value 로 옮긴다. */}
              {(data?.futures ?? []).map((f: any, i: number) => (
                <ExtraCard
                  key={`fut-${f.symbol ?? f.name}-${i}`}
                  name={f.name}
                  value={f.price ?? f.value ?? 0}
                  change={f.change ?? 0}
                  change_rate={f.change_rate ?? 0}
                  unit={f.unit ?? "pt"}
                />
              ))}
            </>
          )}
        </div>
      </section>

      <div className={순위뉴스칸}>
      <RankingPanel market="kr" navigate={navigate} />

      {/* 뉴스 */}
      <Card className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 pt-4 pb-2 classic:py-3 classic:border-b classic:border-border">
          <Newspaper size={16} className="text-text-muted classic:w-[14px] classic:h-[14px]" />
          <h2 className="text-lg font-bold tracking-tight text-text-primary classic:text-sm classic:font-semibold classic:tracking-normal">국내 금융뉴스</h2>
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
