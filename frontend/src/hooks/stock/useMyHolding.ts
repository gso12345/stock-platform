/** 내가 이 종목을 몇 주, 평단 얼마에 갖고 있나 — 여러 계좌에 나눠 담았으면 합친다. */
import { useMemo } from "react";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { useAuthStore } from "@/store/authStore";
import type { Market } from "@/types";

export function use내보유(m: Market, sym: string) {
  const { isLoggedIn } = useAuthStore();
  /* 내가 이 종목을 갖고 있나 — 내 자산·퀀트·글쓰기가 이미 같은 키로 받아 둔 것을 읽으므로 요청이 늘지 않는다 */
  const { data: 보유목록 } = use보유목록(isLoggedIn);
  const 내보유 = useMemo(() => {
    const 것들 = (보유목록 as any[] | undefined) ?? [];
    const 맞는것 = 것들.filter((x) => (x.symbol ?? "").toUpperCase() === sym && x.market === m);
    if (!맞는것.length) return null;
    const 수량 = 맞는것.reduce((a, x) => a + (Number(x.shares) || 0), 0);
    if (!(수량 > 0)) return null;
    /* 담을 때 고른 통화를 본다(해외 종목도 원화로 넣을 수 있다). 계좌마다 통화가 다르면 평단을 합칠 수 없다 */
    const 통화들 = new Set(맞는것.map((x) =>
      String(x.currency ?? (x.market === "KR" ? "KRW" : "USD")).toUpperCase()));
    if (통화들.size > 1) return { 수량, 평단: null, 통화: null, 계좌수: 맞는것.length };
    const 총액 = 맞는것.reduce((a, x) => a + (Number(x.shares) || 0) * (Number(x.avg_price ?? x.avgPrice) || 0), 0);
    return { 수량, 평단: 총액 / 수량, 통화: [...통화들][0], 계좌수: 맞는것.length };
  }, [보유목록, sym, m]);

  return 내보유;
}
