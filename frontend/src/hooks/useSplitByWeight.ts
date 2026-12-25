/** 비중만 아는 포트폴리오를 담을 때 — 통화와 넣을 돈을 받아 오늘 시세로 종목마다 몇 주인지(utils/splitByWeight). */
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { watchlistApi } from "@/api/stocks";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { fmtUSDFull } from "@/utils/formatters";
import { 금액나누기, 원글, type 담을통화, type 비중종목 } from "@/utils/splitByWeight";

/** 넣을 돈의 처음 값 — 원화 1,000만 원, 달러 1만 달러 */
export const 처음금액 = 10_000_000;
export const 처음달러 = 10_000;

/** @param 켜짐 내 포트폴리오에 담는 창일 때만 시세를 받는다 */
export function use비중나누기(후보: 비중종목[], 고른것: 비중종목[], 켜짐: boolean) {
  const 환율 = useExchangeRate();
  /* 넣을 돈은 통화마다 따로 둔다 — 오갈 때 환율로 바꾸면 반올림이 쌓여 1,000만 원이 10,000,200원으로 돌아온다 */
  const [통화, set통화] = useState<담을통화>("KRW");
  const [금액들, set금액들] = useState<Record<담을통화, number>>({ KRW: 처음금액, USD: 처음달러 });
  const 금액 = 금액들[통화];
  const set금액 = (v: number) => set금액들((앞) => ({ ...앞, [통화]: v }));
  const 달러 = 통화 === "USD" ? 금액 : 환율 > 0 ? 금액 / 환율 : 0;

  const 시세질의 = useQuery({
    queryKey: ["add-by-weight-prices", 후보.map((x) => x.symbol).join(",")],
    queryFn: ({ signal }) => watchlistApi.getPrices(후보.map((x) => x.symbol), 후보.map((x) => x.market), signal),
    enabled: 켜짐 && 후보.length > 0,
    staleTime: 60_000,
  });
  const 시세 = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of 시세질의.data ?? []) if (r?.symbol && typeof r.price === "number") m.set(r.symbol, r.price);
    return m;
  }, [시세질의.data]);
  const 나눔 = useMemo(() => 금액나누기(고른것, 시세, 달러, 환율), [고른것, 시세, 달러, 환율]);
  const 나눈것 = useMemo(() => new Map(나눔.줄.map((r) => [r.symbol, r])), [나눔]);

  /** 담을 통화로 적은 돈 */
  const 돈글 = (달러값: number) => (통화 === "KRW" ? 원글(달러값 * 환율) : fmtUSDFull(달러값));

  return { 환율, 통화, set통화, 금액, set금액, 달러, 나눔, 나눈것, 돈글, 시세받는중: 시세질의.isLoading, 시세못받음: 시세질의.isError };
}
export type 비중나누기 = ReturnType<typeof use비중나누기>;
