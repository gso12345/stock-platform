/** 포트폴리오 공유 — 고르는 칸과, 글 아래에 붙을 차트·자동 태그 미리보기. */
import PortfolioChart from "@/components/portfolio/PortfolioChart";
import { 태그이름 } from "@/components/community/StockChips";
import type { 공유포트폴리오 } from "@/hooks/community/useSharedPortfolio";

export function 포트폴리오고르기({ 공유 }: { 공유: 공유포트폴리오 }) {
  const { portfoliosData, loadingPf, selectedPfId, setSelectedPfId } = 공유;
  if (loadingPf) return <p className="text-xs text-text-dim">포트폴리오 불러오는 중</p>;
  if ((portfoliosData as any[]).length === 0) return <p className="text-xs text-text-dim">등록된 포트폴리오가 없습니다</p>;
  return (
    <select
      aria-label="포트폴리오"
      value={selectedPfId ?? ""}
      onChange={(e) => { const val = e.target.value; setSelectedPfId(val === "" ? null : Number(val)); }}
      className="self-start px-3 py-2 bg-bg-elevated border border-border rounded-full text-sm text-text-primary focus:outline-none focus:border-accent-blue/50"
    >
      <option value="">전체 포트폴리오</option>
      {(portfoliosData as any[]).map((pf: any) => (
        <option key={pf.id} value={pf.id}>{pf.name} ({pf.count}개 종목)</option>
      ))}
    </select>
  );
}

export function 포트폴리오미리보기({ 공유, 수량까지, 수량바꾸기 }: {
  공유: 공유포트폴리오;
  수량까지: boolean;
  수량바꾸기: (켜짐: boolean) => void;
}) {
  const { pfItems, pfForChart, liveExchangeRate } = 공유;
  if (pfItems.length === 0) return null;
  return (
    <>
      <PortfolioChart portfolios={pfForChart} exchangeRate={liveExchangeRate} 비중만={!수량까지} />

      <label className="self-start flex items-center gap-2 py-1 text-xs text-text-secondary cursor-pointer">
        <input type="checkbox" checked={수량까지} onChange={(e) => 수량바꾸기(e.target.checked)} className="accent-accent-blue w-4 h-4" />
        수량·평균단가도 보이기
      </label>

      {/* 자동으로 붙는 태그 */}
      <div className="flex flex-wrap gap-1 items-center">
        <span className="text-2xs text-text-dim shrink-0">자동 태그:</span>
        {pfItems.slice(0, 8).map((i: any) => (
          <span key={i.symbol} className="text-2xs px-1.5 py-0.5 rounded bg-accent-blue/10 text-accent-blue font-semibold">
            #{태그이름(i)}
          </span>
        ))}
        {pfItems.length > 8 && (
          <span className="text-2xs text-text-dim">외 {pfItems.length - 8}개</span>
        )}
      </div>
    </>
  );
}
