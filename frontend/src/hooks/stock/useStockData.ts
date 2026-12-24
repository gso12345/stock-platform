/** 종목 상세의 큰 자료 — 시세·지표(detail), 대체거래소 시세, 머리에 쓸 투자의견 요약. 장이 열려 있는지에 따라 얼마나 자주 물을지 정한다. */
import { useState, useEffect, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { stocksApi } from "@/api/stocks";
import { marketSession } from "@/hooks/useLivePrices";
import type { StockDetail as 종목상세, Market } from "@/types";
import { isETFStock } from "@/utils/etf";
import { 받는중이면재촉 } from "@/utils/refetch";

export function use종목자료(m: Market, sym: string, 올바른종목: boolean, 분봉보는중: boolean, 실시간연결: boolean) {
  const isKR = m === "KR";
  /* 얼마나 자주 다시 물어볼지는 장이 열려 있느냐에 달렸다 — 관심종목·내 자산과 같은 장 세션 판단(marketSession).
     시계는 늘 1분에 한 번 본다. 예전엔 휴장일 때만 봐서, 장이 열려 있다가 닫히는 순간을 못 알아채고 장 마감 뒤에도
     밤새 15초마다 물었다(점검) */
  const [세션틱, set세션틱] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const 장세션 = useMemo(() => marketSession(m), [m, 세션틱]);
  useEffect(() => {
    const t = setInterval(() => set세션틱((v) => v + 1), 60_000);
    return () => clearInterval(t);
  }, []);

  const 시세주기: number | false =
    장세션 === "closed" ? false                     // 휴장·주말: 아예 안 묻는다
    : 장세션 === "regular" ? 15_000
    : 60_000;                                       // 장전·장마감 후엔 느슨하게

  /* detail 은 시세·지표를 통째로 다시 받는 무거운 요청이다. 가격·등락은 실시간 시세(WebSocket)가 1초 안에 실어
     오므로, 연결돼 있으면 1분에 한 번만 — 예전엔 연결돼 있어도 15초마다 통째로 다시 받았다(점검: 요청 −75%).
     분봉 캔들을 보는 동안은 그 질의가 시세를 실어 오므로 쉰다 */
  const detail주기 = 분봉보는중 || 시세주기 === false ? false : 실시간연결 ? 60_000 : 시세주기;
  const { data: detail, isLoading: loadingDetail, error: detailError, refetch: refetchDetail, dataUpdatedAt } = useQuery({
    queryKey: ["stock-detail", m, sym],
    queryFn: () => stocksApi.getDetail(m, sym),
    enabled: 올바른종목, retry: 1, retryDelay: 3000,
    staleTime: 15_000,
    refetchInterval: detail주기,
  });
  const d: 종목상세 | undefined = detail;

  // 대체거래소(NXT/넥스트레이드) 시세 — KR 종목만 조회
  const { data: nxtData } = useQuery({
    queryKey: ["stock-nxt", m, sym],
    queryFn: () => stocksApi.getNXT(m, sym),
    enabled: 올바른종목 && m === "KR",
    retry: 1,
    staleTime: 15_000,
    /* NXT 는 취급 종목이 한정돼 있다. 한 번 아니라고(available=false) 하면 그만 묻는다 */
    refetchInterval: (query) => (query.state.data && query.state.data.available === false ? false : 시세주기),
  });

  /* 국내 ETF 감지 — 이름에 'ETF' 가 안 들어간다(KODEX 200). utils/etf 참고 */
  // 해외 종목 이름은 한글이다(서버가 바꿔 준다) — 영문 이름(name_en)에 'ETF' 가 적힌 미국 ETF 도 놓치지 않게 둘 다 본다
  const isETF = isETFStock(m, d?.name) || isETFStock(m, d?.name_en);

  /* 미국 종목 머리의 투자의견 요약 — 투자의견 탭과 같은 열쇠라 한쪽에서 받은 것을 같이 쓴다. 상세가 온 뒤에(ETF 가
     아니라는 것을 안 뒤에) 묻는다 */
  const { data: analystData } = useQuery({
    queryKey: ["analyst", m, sym],
    queryFn: () => stocksApi.getAnalyst(m, sym),
    enabled: 올바른종목 && !isKR && !!detail && !isETF,
    retry: 1, staleTime: 900_000, refetchInterval: 받는중이면재촉,
  });

  return {
    장세션, 시세주기, detail, loadingDetail, detailError, refetchDetail, dataUpdatedAt, d, nxtData, isETF, analystData,
  };
}
