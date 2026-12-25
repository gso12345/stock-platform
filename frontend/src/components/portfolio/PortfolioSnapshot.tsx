/** 글에 붙은 포트폴리오의 원 그래프 — 비중만. 금액은 보이지 않는다. */
import { lazy, Suspense } from "react";
import { 종목별비중, type 공유종목 } from "@/utils/sharedPortfolioWeights";
import type { PfPortfolioForChart } from "./PortfolioChart";

/* 차트 묶음(recharts, gzip 110KB)은 포트폴리오를 공유한 글을 열 때만 받는다. 글 화면에 함께 묶으면 그런 글이 아니어도
   다 받은 뒤에야 첫 요청이 나간다 */
const PortfolioChart = lazy(() => import("./PortfolioChart"));

/** 그래프는 원 단위로 반올림해 그린다 — 0~1 인 몫을 그대로 주면 모두 0 이나 1 이 된다 */
const 전체 = 1_000_000;

export default function PortfolioSnapshot({ items }: { items: (공유종목 & { asset_class?: string | null })[] }) {
  const 비중들 = 종목별비중(items);
  if (비중들.length === 0) return null;
  const 자산유형 = new Map(items.map((x) => [x.symbol, x.asset_class]));
  const 그릴것: PfPortfolioForChart[] = [{
    id: 0,
    name: "포트폴리오",
    items: 비중들.map(({ symbol, market, name, 비중 }) => ({
      symbol, market, name, avgPrice: 0, shares: 0, currentValueKRW: 비중 * 전체, assetClass: 자산유형.get(symbol),
    })),
  }];
  return (
    /* 자리를 미리 잡아 둔다. 안 그러면 차트가 늦게 끼어들며 아래 글이 밀린다 */
    <Suspense fallback={<div className="h-[180px] rounded-xl bg-bg-elevated/40 animate-pulse" />}>
      <PortfolioChart portfolios={그릴것} exchangeRate={1} 비중만 />
    </Suspense>
  );
}
