/**
 * 투자의견 탭 묶음 — 받기(애널리스트·컨센서스)와 고른 것(서브탭·연간/분기)을 여기 둔다. 그리기는 AnalystTab.
 *
 * 예전엔 질의가 StockDetail.tsx 본체에 있었고 실패(isError)를 넘기지 않아, 받다 실패하면 '데이터 없음' 처럼 보였다
 * (점검). 실패와 다시 묻기를 그리기 쪽에 넘긴다. 이 묶음은 필요할 때 받는다(StockDetail 의 lazy).
 */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { stocksApi } from "@/api/stocks";
import AnalystTab from "@/components/stock/AnalystTab";

export default function 투자의견탭묶음({ market, symbol, isKR, isMobile, showKRW, setShowKRW, exchangeRate }: {
  market: string;
  symbol: string;
  isKR: boolean;
  isMobile: boolean;
  showKRW: boolean;
  setShowKRW: React.Dispatch<React.SetStateAction<boolean>>;
  exchangeRate: number;
}) {
  const [analystSubTab, setAnalystSubTab] = useState<"opinion" | "consensus">("opinion");
  const [consensusPeriod, setConsensusPeriod] = useState<"annual" | "quarterly">("annual");

  /* 열쇠는 머리(미국 종목 투자의견 요약)·재무 탭과 같다 — 한쪽에서 받은 것을 같이 쓴다 */
  const 의견 = useQuery({
    queryKey: ["analyst", market, symbol],
    queryFn: () => stocksApi.getAnalyst(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000,
  });
  const 전망 = useQuery({
    queryKey: ["forecasts", market, symbol],
    queryFn: () => stocksApi.getForecasts(market, symbol),
    enabled: !!symbol, retry: 1, staleTime: 900_000,
  });

  return (
    <AnalystTab
      analystData={의견.data}
      analystSubTab={analystSubTab}
      consensusPeriod={consensusPeriod}
      exchangeRate={exchangeRate}
      forecasts={전망.data}
      loadingForecasts={전망.isLoading}
      isKR={isKR}
      isMobile={isMobile}
      loadingAnalyst={의견.isLoading}
      setAnalystSubTab={setAnalystSubTab}
      setConsensusPeriod={setConsensusPeriod}
      setShowKRW={setShowKRW}
      showKRW={showKRW}
      의견오류={의견.isError && !의견.data ? 의견.error : undefined}
      의견다시={() => 의견.refetch()}
      전망오류={전망.isError && !전망.data ? 전망.error : undefined}
      전망다시={() => 전망.refetch()}
    />
  );
}
