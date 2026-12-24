/** 종목 상세의 탭 — 어떤 탭이 있고 어디에 서 있나. 공유받은 주소와 숫자키로도 옮기고, 누르는 순간 그 탭의 자료를 미리 받는다. */
import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { stocksApi, financialsApi } from "@/api/stocks";
import { TrendingUp, BarChart2, DollarSign, Newspaper, Users, List, MessageSquare, Gauge } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import type { Market } from "@/types";

export type 탭id = "chart" | "financial" | "quant" | "news" | "daily" | "analyst" | "supply" | "community" | "holdings";

export function use종목탭(m: Market, sym: string, 올바른종목: boolean, isETF: boolean) {
  const qc = useQueryClient();
  const isKR = m === "KR";
  const [mainTab, setMainTab] = useState<탭id>("chart");

  /* 탭별 데이터 선제 prefetch — 탭을 누르는 순간(그리기 전에) 받기 시작한다. 열쇠는 각 탭의 질의와 같아야 한다:
     예전엔 뉴스 열쇠에 정렬이 빠져 미리 받은 것을 아무도 안 읽었고, 일별은 '1mo' 를 받아 두고 탭은 다른 열쇠로
     다시 받았다(점검) */
  const prefetchSecondaryData = useCallback((tab: string) => {
    if (!올바른종목) return;
    if (tab === "financial") {
      qc.prefetchQuery({ queryKey: ["stock-financials",   m, sym], queryFn: () => financialsApi.get(m, sym),           staleTime: 900_000 });
      qc.prefetchQuery({ queryKey: ["stock-fundamentals", m, sym], queryFn: () => stocksApi.getFundamentals(m, sym),   staleTime: 900_000 });
      qc.prefetchQuery({ queryKey: ["metrics-history",    m, sym], queryFn: () => stocksApi.getMetricsHistory(m, sym), staleTime: 900_000 });
      /* 재무 표의 예상(…E) 열 — 이제 모든 항목이 쓴다(재무탭묶음 전망질의) */
      qc.prefetchQuery({ queryKey: ["forecasts",          m, sym], queryFn: () => stocksApi.getForecasts(m, sym),      staleTime: 900_000 });
    }
    if (tab === "analyst") {
      qc.prefetchQuery({ queryKey: ["analyst",   m, sym], queryFn: () => stocksApi.getAnalyst(m, sym),   staleTime: 900_000 });
      qc.prefetchQuery({ queryKey: ["forecasts", m, sym], queryFn: () => stocksApi.getForecasts(m, sym), staleTime: 900_000 });
    }
    if (tab === "news") {
      qc.prefetchQuery({ queryKey: ["stock-news", m, sym, "latest"], queryFn: () => stocksApi.getNews(m, sym, "latest"), staleTime: 300_000 });
    }
    if (tab === "daily") {
      /* 일별 탭의 첫 칸(3개월 일봉) — 흐름 차트 '3개월' 과 같은 열쇠라 대개 이미 있다 */
      qc.prefetchQuery({ queryKey: ["stock-ohlcv", m, sym, "1d", "3mo"], queryFn: () => stocksApi.getOHLCV(m, sym, "3mo", "1d"), staleTime: 300_000 });
    }
    if (tab === "quant") {
      qc.prefetchQuery({ queryKey: ["quant-score", m, sym, null, null], queryFn: () => stocksApi.getQuantScore(m, sym), staleTime: 60_000 });
    }
  }, [m, sym, qc, 올바른종목]);
  const isKRETF = isKR && isETF;

  /* 탭 목록은 한 곳에서만 만든다 — 그리는 곳과 숫자키 단축키가 같은 목록을 쓴다 */
  const 탭목록 = useMemo(() => [
    { id: "chart",     Icon: BarChart2,     label: "차트" },
    { id: "daily",     Icon: List,          label: "일별" },
    ...(!isETF ? [{ id: "financial", Icon: DollarSign, label: "재무제표" }] : []),
    /* ETF 는 퀀트 점수를 안 낸다 — 가치(PER·PBR)·성장·재무 품질이 회사의 것이라 ETF 에는 뜻이 없다(사용자: "ETF는
       퀀트점수 나오지 않도록 그냥 아예 없애줘") */
    ...(!isETF ? [{ id: "quant", Icon: Gauge, label: "퀀트점수" }] : []),
    ...(!isETF ? [{ id: "analyst", Icon: TrendingUp, label: "투자의견" }] : []),
    { id: "news",      Icon: Newspaper,     label: "뉴스/공시" },
    ...(isKR && !isKRETF ? [{ id: "supply", Icon: Users, label: "수급" }] : []),
    ...(isETF ? [{ id: "holdings", Icon: BarChart2, label: "보유비중" }] : []),
    { id: "community", Icon: MessageSquare, label: "커뮤니티" },
  ] as { id: 탭id; Icon: typeof BarChart2; label: string }[], [isETF, isKR, isKRETF]);

  /* 종목을 바꿔도 이 화면은 리마운트되지 않는다 — 없어진 탭에 서 있으면 차트로 되돌린다 */
  useEffect(() => {
    if (!탭목록.some((t) => t.id === mainTab)) setMainTab("chart");
  }, [탭목록, mainTab]);

  /* 공유받은 주소(?tab=financial)로 들어오면 그 탭을 연다 — 한 번만(그 뒤 사용자가 옮긴 탭을 주소가 되돌리면 안 된다) */
  const 주소탭적용됨 = useRef(false);
  useEffect(() => {
    if (주소탭적용됨.current || !탭목록.length) return;
    const 원하는탭 = new URLSearchParams(window.location.search).get("tab");
    if (원하는탭 && 탭목록.some((t) => t.id === 원하는탭)) {
      setMainTab(원하는탭 as 탭id);
      prefetchSecondaryData(원하는탭);
    }
    주소탭적용됨.current = true;
  }, [탭목록, prefetchSecondaryData]);

  /* 숫자키로 탭 이동 (1~9). 위에서 만든 목록을 그대로 쓴다. 창(전체화면·담기)이 떠 있으면 그 창의 것이다 */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) return;
      if ((e.target as HTMLElement | null)?.isContentEditable) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (document.querySelector('[role="dialog"]')) return;
      const 탭 = 탭목록[parseInt(e.key, 10) - 1];
      if (탭) setMainTab(탭.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [탭목록]);

  return { mainTab, setMainTab, prefetchSecondaryData, 탭목록 };
}
