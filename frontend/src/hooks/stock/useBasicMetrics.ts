/** 종목 상세 '통계' 의 기본 지표 — 앞 출처가 못 준 값만 다음 출처에서 메운다. */
import { useMemo } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { stocksApi } from "@/api/stocks";
import { 유효, 기본지표채우기, 더찾을까 } from "@/utils/basicMetrics";
import { 받는중이면재촉, 더올까 } from "@/utils/refetch";
import type { Market, StockDetail as 종목상세 } from "@/types";

export function use기본지표(m: Market, sym: string, 올바른종목: boolean, detail: 종목상세 | undefined, isETF: boolean) {
  const qc = useQueryClient();
  /* ── 기본정보(통계)의 PER·EPS — detail → fundamentals → metrics-history 를 차례로 메운다 ──
     앞 칸이 못 준 종목에서만 다음 칸을 부른다(0.15 CPU 서버). ETF 는 PER·EPS 가 원래 없고, 적자 기업은 PER 이 원래
     없다 — 그 둘은 더 찾지 않는다(utils/basicMetrics 더찾을까). 0 도 '없음' 이다(유효) */
  const 기본지표가_비었나 = !!detail && 더찾을까({ eps: 유효(detail.eps), per: 유효(detail.per) }, isETF);
  const { data: fundamentalsData, isFetching: 보완받는중, dataUpdatedAt: 보완받은때 } = useQuery({
    queryKey: ["stock-fundamentals", m, sym],
    queryFn: () => stocksApi.getFundamentals(m, sym),
    enabled: 올바른종목 && 기본지표가_비었나,
    retry: 1, staleTime: 900_000, refetchInterval: 받는중이면재촉,
  });
  /* 서버가 아직 받는 중이라고 했다 — 곧 다시 물어 마저 받는다. 그 전에는 다음 칸(제일 비싼 요청)을 열지 않는다 */
  const 보완오는중 = 보완받은때 > 0 && 더올까(qc.getQueryState(["stock-fundamentals", m, sym]));
  /* 세 번째이자 마지막 출처 — 야후 재무제표를 여러 개 부르는 제일 비싼 요청(서버에 분당 제한)이라, 앞의 두 칸이
     모두 값을 못 준 것을 확인한 뒤에만 연다 */
  const 지표보완도_비었나 = 기본지표가_비었나 && !!fundamentalsData && !보완오는중 && 더찾을까({
    eps: 유효(detail?.eps) ?? 유효(fundamentalsData.eps),
    per: 유효(detail?.per) ?? 유효(fundamentalsData.per),
  }, isETF);
  const { data: metricsHistory, isFetching: 지표받는중 } = useQuery({
    queryKey: ["metrics-history", m, sym],
    queryFn: () => stocksApi.getMetricsHistory(m, sym),
    enabled: 올바른종목 && 지표보완도_비었나,
    retry: 1, staleTime: 900_000,
  });

  /* 기본정보에 쓸 PER·EPS — 재무제표 탭과 **같은 함수**로 셈한다(utils/basicMetrics). 한 화면에서 두 숫자가 다르면 어느
     쪽을 믿어야 할지 알 수 없다 */
  const 기본 = useMemo(() => 기본지표채우기(detail, fundamentalsData, metricsHistory as any), [detail, fundamentalsData, metricsHistory]);
  const 기본PER: number | null = 기본.per ?? null;
  const 기본EPS: number | null = 기본.eps ?? null;

  /** PER·EPS 는 아직 오는 중인가 — 앞 칸이 비면 다음 칸을 부르는 구조라 늦게 채워지는 것이 정상이다. 그동안 '—'
   *  만 있으면 '이 종목은 PER 이 없다' 와 구분이 안 된다 */
  const 지표오는중 = (보완받는중 || 보완오는중 || 지표받는중) && (기본PER == null || 기본EPS == null);

  return { 기본, 지표오는중 };
}
