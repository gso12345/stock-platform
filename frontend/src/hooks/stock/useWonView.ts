/** 해외 종목의 값을 원화로 바꿔 보기 — 켜짐과 환율. */
import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

export function use원화보기(isKR: boolean) {
  const [showKRW, setShowKRW] = useState(false);

  const { data: exchangeRateData } = useQuery({
    queryKey: ["exchange-rate"],
    queryFn: () => api.get("/dashboard/exchange").then((r) => r.data),
    enabled: !isKR,
    staleTime: 300_000,
  });
  /** 원/달러. **0 을 걸러야 한다** — 서버는 환율을 못 받았을 때 `{value: 0}` 을 준다. 그대로 쓰면 '원화로 보기' 를
   *  켠 미국 종목의 모든 값이 ₩0 이 된다(값이 안 나오는 것보다 틀린 값이 더 나쁘다) */
  const 받은환율 = Number((exchangeRateData as { value?: number } | undefined)?.value);
  const exchangeRate: number = Number.isFinite(받은환율) && 받은환율 > 0 ? 받은환율 : 1350;
  const 돈 = useMemo(() => ({ isKR, 원화로: showKRW, 환율: exchangeRate }), [isKR, showKRW, exchangeRate]);

  return { showKRW, setShowKRW, exchangeRate, 돈 };
}
