/** 보유 종목 — 자산유형으로 거르고, 표나 카드로 보고, 줄을 눌러 상세로 간다. */
import { useMemo, useCallback } from "react";
import { stocksApi } from "@/api/stocks";
import LiveBadge from "@/components/ui/LiveBadge";
import { RowSkeleton, Tabs, 못불러옴 } from "@/components/ui";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { Plus, Wallet, ChevronUp, ChevronDown, ChevronsUpDown, LayoutGrid, Table2, DollarSign } from "lucide-react";
import { usePnlColors } from "@/hooks/usePnlColors";
import { 배당키 } from "@/components/portfolio/dividend/amounts";
import type { Market, PortfolioItem, EnrichedItem } from "@/types/portfolio";
import { SortHead, HoldingCard, HoldingTableRow, type SortField } from "./HoldingRow";
import { 구획고름, 구획안고름 } from "@/utils/designClasses";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { use돈 } from "@/hooks/useMoney";
import { useSettingsStore } from "@/store/settingsStore";
import type { 보유현황 } from "@/hooks/portfolio/useHoldingValues";
import type { 보유고치기 } from "@/hooks/portfolio/useHoldingEdits";
import type { 보유합계 } from "./holdingsSummary";
import type { 배당몫 } from "./HoldingRow";
import type { AssetClass } from "@/utils/assetClass";

/* ── 자산유형 — 분류 규칙은 @/utils/assetClass 에 공용으로 둔다 (관심종목과 동일 기준) ── */
const ASSET_FILTER_TABS: { id: AssetClass | "전체"; label: string }[] = [
  { id: "전체",     label: "전체" },
  { id: "국내주식", label: "국내주식" },
  { id: "해외주식", label: "해외주식" },
  { id: "채권",     label: "채권" },
  { id: "금",       label: "금" },
  { id: "커버드콜", label: "커버드콜" },
  { id: "현금",     label: "현금" },
];

export function 보유종목({
  isLoggedIn, isAllView, 현황, 고치기, setTradeTarget, displayEnriched, displaySummary, 배당정보, previewLoaded,
  exchangeRate, assetFilterTab, setAssetFilterTab, viewMode, setViewMode, currencyMode, setCurrencyMode,
  sortField, sortDir, toggleSort,
}: {
  isLoggedIn: boolean;
  isAllView: boolean;
  현황: 보유현황;
  고치기: 보유고치기;
  setTradeTarget: (item: EnrichedItem) => void;
  displayEnriched: EnrichedItem[];
  displaySummary: 보유합계;
  배당정보: Record<string, 배당몫>;
  previewLoaded: boolean;
  exchangeRate: number;
  assetFilterTab: AssetClass | "전체";
  setAssetFilterTab: (id: AssetClass | "전체") => void;
  viewMode: "table" | "card";
  setViewMode: (v: "table" | "card") => void;
  currencyMode: "krw" | "native";
  setCurrencyMode: (v: "krw" | "native") => void;
  sortField: SortField | null;
  sortDir: "asc" | "desc";
  toggleSort: (field: SortField) => void;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const 돈 = use돈();
  const { colorScheme } = useSettingsStore();
  const { items, isLoading, itemsLoading, pricesLoading, 못받음, 실패사유, 다시받기, priceSymbols, priceMap, live } = 현황;
  const { setModalOpen, setEditItem, setDeleteTarget } = 고치기;
  // 행에 마우스를 올리면 상세 페이지 데이터 선제 prefetch (클릭 시 즉시 표시)
  const prefetchStock = useCallback((item: any) => {
    const mkt = item.market as Market;
    const sym = item.symbol;
    if (queryClient.getQueryData(["stock-detail", mkt, sym])) return;
    queryClient.prefetchQuery({ queryKey: ["stock-detail", mkt, sym], queryFn: () => stocksApi.getDetail(mkt, sym), staleTime: 60_000 });
  }, [queryClient]);
  const { pnlColor } = usePnlColors(colorScheme);
  const [유형줄, 유형줄흐림] = use끝흐림<HTMLDivElement>();             // 자산유형 칩 줄
  /* 현금도 같은 창에서 고친다. 예전에는 현금이면 다른 창을 띄웠다 —
     쓰는 사람에게는 둘 다 '담아 둔 것을 고치는' 같은 일이다 */
  const openEditModal = useCallback((item: PortfolioItem) => setEditItem(item), [setEditItem]);

  /* 행 컴포넌트에 넘길 핸들러 — 렌더마다 새로 만들어지면 memo가 무력화되므로 고정한다 */
  const handleRowNavigate = useCallback((item: EnrichedItem) => {
    navigate(`/stocks/${item.market}/${encodeURIComponent(item.symbol)}`);
  }, [navigate]);
  const handleRowEdit   = useCallback((item: EnrichedItem) => openEditModal(item), [openEditModal]);
  const handleRowDelete = useCallback((item: EnrichedItem) => setDeleteTarget(item), [setDeleteTarget]);
  const handleRowTrade  = useCallback((item: EnrichedItem) => setTradeTarget(item), [setTradeTarget]);
  const hasForexHoldings = useMemo(
    () => displayEnriched.some((e) => e.market === "US" || e.market === "ETF"),
    [displayEnriched],
  );

  return (
    <div className="rounded-xl border border-border bg-bg-card overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-4 py-3 border-b border-border flex-wrap">
        <div className="flex items-center gap-2 flex-shrink-0">
          <span className="text-sm font-semibold text-text-primary whitespace-nowrap">보유 종목</span>
          <span className="text-xs px-2 py-0.5 rounded-full bg-bg-secondary text-text-muted font-semibold whitespace-nowrap">
            {isLoggedIn ? items.length : "예시"}
          </span>
          {isLoggedIn && isLoading && <div className="w-3.5 h-3.5 border-2 border-accent-blue border-t-transparent rounded-full animate-spin flex-shrink-0" />}
          {isLoggedIn && priceSymbols.length > 0 && (
            <LiveBadge status={live.status} updatedAt={live.updatedAt}
                       session={live.session} sessionLabel={live.sessionLabel} />
          )}
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {/* 원화/외화 표시 모드 토글 (해외 보유종목이 있을 때만) — 둘 중 하나만 표시 */}
          {hasForexHoldings && (
            <div className="flex gap-0.5 p-0.5 rounded-lg bg-bg-hover classic:border classic:border-border classic:bg-bg-primary flex-shrink-0" title="해외 보유종목의 가격 표시 기준 통화" aria-label="해외 보유종목의 가격 표시 기준 통화">
              <button
                onClick={() => setCurrencyMode("krw")}
                className={`flex items-center gap-1 px-2 py-1 rounded-lg text-2xs font-semibold transition-all whitespace-nowrap ${
                  currencyMode === "krw" ? 구획고름 : 구획안고름
                }`}
              >
                <DollarSign size={11} className="flex-shrink-0" />원화
              </button>
              <button
                onClick={() => setCurrencyMode("native")}
                className={`flex items-center gap-1 px-2 py-1 rounded-lg text-2xs font-semibold transition-all whitespace-nowrap ${
                  currencyMode === "native" ? 구획고름 : 구획안고름
                }`}
              >
                <DollarSign size={11} className="flex-shrink-0" />외화
              </button>
            </div>
          )}
          {/* 표/카드 보기 토글 */}
          <div className="flex gap-0.5 p-0.5 rounded-lg bg-bg-hover classic:border classic:border-border classic:bg-bg-primary flex-shrink-0">
            <button
              onClick={() => setViewMode("table")}
              className={`p-1.5 rounded-lg transition-all ${viewMode === "table" ? 구획고름 : 구획안고름}`}
              title="표로 보기"
            >
              <Table2 size={13} />
            </button>
            <button
              onClick={() => setViewMode("card")}
              className={`p-1.5 rounded-lg transition-all ${viewMode === "card" ? 구획고름 : 구획안고름}`}
              title="카드로 보기"
            >
              <LayoutGrid size={13} />
            </button>
          </div>
          {isLoggedIn ? (
            !isAllView && (
              <>
                {/* 버튼이 '현금' 과 '추가' 둘이었다. 담는 사람에게는
                    같은 일이라 하나로 합쳤다 — 창 안에서 종류를 고른다 */}
                <button
                  onClick={() => { setEditItem(undefined); setModalOpen(true); }}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue transition-colors whitespace-nowrap flex-shrink-0"
                >
                  <Plus size={13} /> 추가
                </button>
              </>
            )
          ) : (
            <span className="px-2.5 py-1 rounded-lg bg-bg-elevated border border-border text-xs text-text-muted font-semibold whitespace-nowrap flex-shrink-0">
              예시 데이터
            </span>
          )}
        </div>
      </div>

      {/* ── 자산유형 필터 탭 ── */}
      {((isLoggedIn && items.length > 0) || !isLoggedIn) && (
        <div ref={유형줄} className={`px-3 pt-2.5 pb-1 overflow-x-auto scrollbar-hide ${유형줄흐림}`}>
          <Tabs
            ariaLabel="자산유형 필터"
            fill={false}
            size="xs"
            className="w-fit"
            tabs={ASSET_FILTER_TABS}
            active={assetFilterTab}
            onChange={(id) => setAssetFilterTab(id as any)}
          />
        </div>
      )}

      {/* 로그인 상태에서 보유종목 불러오는 중 — 빈 상태로 단정하지 않고 스켈레톤만 표시 */}
      {isLoggedIn && itemsLoading ? (
        <div className="p-3"><RowSkeleton rows={3} /></div>
      ) : isLoggedIn && 못받음 ? (
        /* 돈이 걸린 화면이라 특히 갈라야 한다. 손익이 0 으로 보이는 것이
           진짜 0 인지 못 받은 건지 알 수 없으면 화면을 믿을 수 없다 */
        <못불러옴 사유={실패사유} 다시={() => 다시받기()} />
      ) : isLoggedIn && items.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-16 gap-4">
          <div className="w-14 h-14 rounded-2xl bg-bg-elevated border border-border flex items-center justify-center">
            <Wallet size={24} className="text-text-muted" />
          </div>
          <div className="text-center">
            <p className="text-text-primary font-semibold text-sm">보유 종목 없음</p>
            <p className="text-text-muted text-xs mt-1">
              {isAllView
                ? "위에서 포트폴리오를 선택하면 종목을 추가할 수 있어요"
                : "+ 추가 버튼으로 종목을 등록하세요"}
            </p>
          </div>
          {/* "전체"는 담을 포트폴리오가 정해지지 않아 추가 버튼을 두지 않는다.
             대신 위 안내로 어디로 가야 하는지 알려준다 */}
          {!isAllView && (
            <div className="flex items-center gap-2">
              <button
                onClick={() => { setEditItem(undefined); setModalOpen(true); }}
                className="flex items-center gap-2 px-4 py-2 rounded-lg bg-accent-blue text-white text-sm font-semibold hover:bg-accent-blue transition-colors"
              >
                <Plus size={14} /> 첫 자산 담기
              </button>
            </div>
          )}
        </div>
      ) : viewMode === "card" ? (
        <>
          {/* 카드 정렬 */}
          {isLoggedIn && (
            <div className="flex items-center gap-1.5 px-3 py-2 border-b border-border overflow-x-auto scrollbar-hide">
              <span className="text-xs text-text-dim flex-shrink-0">정렬</span>
              {([
                { field: "name",    label: "이름" },
                { field: "shares",  label: "수량" },
                { field: "value",   label: "평가금액" },
                { field: "pnl",     label: "손익" },
                { field: "pnlRate", label: "수익률" },
                { field: "weight",  label: "비중" },
              ] as { field: SortField; label: string }[]).map(({ field, label }) => {
                const active = sortField === field;
                return (
                  <button
                    key={field}
                    onClick={() => toggleSort(field)}
                    className={`flex items-center gap-0.5 px-2 py-1 rounded-lg text-xs font-semibold whitespace-nowrap flex-shrink-0 transition-colors ${
                      active ? "bg-accent-blue/15 text-accent-blue" : "text-text-muted hover:text-text-primary hover:bg-bg-elevated"
                    }`}
                  >
                    {label}
                    {active
                      ? (sortDir === "desc" ? <ChevronDown size={11} /> : <ChevronUp size={11} />)
                      : <ChevronsUpDown size={11} className="opacity-30" />}
                  </button>
                );
              })}
            </div>
          )}
          {/* 카드형 리스트 — 넓은 화면에서는 두세 줄로 나란히 */}
          <div className="flex flex-col gap-2.5 p-3 lg:grid lg:grid-cols-2 2xl:grid-cols-3">
            {displayEnriched.map((item) => (
              <HoldingCard
                key={item.id}
                item={item}
                hasPrice={item.assetClass === "현금" ? true : (isLoggedIn ? priceMap[item.id] != null : previewLoaded)}
                pnlClass={pnlColor(item.pnlKRW)}
                showAsNative={item.isForexItem && currencyMode === "native"}
                exchangeRate={exchangeRate}
                isAllView={isAllView}
                isLoggedIn={isLoggedIn}
                배당={배당정보[배당키(item.market, item.symbol)]}
                onNavigate={handleRowNavigate}
                onEdit={handleRowEdit}
                onDelete={handleRowDelete}
                onTrade={item.assetClass === "현금" ? undefined : handleRowTrade}
                onPrefetch={prefetchStock}
              />
            ))}
          </div>
        </>
      ) : (
        <div className="relative overflow-x-auto scrollbar-thin">
          <table className="w-full text-xs min-w-[820px]">
            <thead>
              <tr className="border-b border-border text-text-muted">
                <SortHead field="name"    label="종목명"      sortField={sortField} sortDir={sortDir} onClick={toggleSort} align="left" />
                {isAllView && <th className="px-3 py-2.5 font-medium text-text-muted whitespace-nowrap text-left text-xs">포트폴리오</th>}
                <th className="px-3 py-2.5 font-medium text-text-muted whitespace-nowrap text-right text-xs">시장</th>
                <SortHead field="shares"  label="보유수량"    sortField={sortField} sortDir={sortDir} onClick={toggleSort} />
                <th className="px-3 py-2.5 font-semibold text-text-muted whitespace-nowrap text-right">평단가</th>
                <th className="px-3 py-2.5 font-semibold text-text-muted whitespace-nowrap text-right">현재가</th>
                <SortHead field="value"   label="평가금액(₩)" sortField={sortField} sortDir={sortDir} onClick={toggleSort} />
                <SortHead field="pnl"     label="평가손익(₩)" sortField={sortField} sortDir={sortDir} onClick={toggleSort} />
                <SortHead field="pnlRate" label="수익률"      sortField={sortField} sortDir={sortDir} onClick={toggleSort} />
                <SortHead field="weight"  label="비중"        sortField={sortField} sortDir={sortDir} onClick={toggleSort} />
                <th className="px-3 py-2.5 font-semibold text-text-muted whitespace-nowrap text-right">액션</th>
              </tr>
            </thead>
            <tbody>
              {displayEnriched.map((item) => (
                <HoldingTableRow
                  key={item.id}
                  item={item}
                  hasPrice={item.assetClass === "현금" ? true : (isLoggedIn ? priceMap[item.id] != null : previewLoaded)}
                  pnlClass={pnlColor(item.pnlKRW)}
                  showAsNative={item.isForexItem && currencyMode === "native"}
                  exchangeRate={exchangeRate}
                  isAllView={isAllView}
                  isLoggedIn={isLoggedIn}
                  배당={배당정보[배당키(item.market, item.symbol)]}
                  onNavigate={handleRowNavigate}
                  onEdit={handleRowEdit}
                  onDelete={handleRowDelete}
                  onTrade={item.assetClass === "현금" ? undefined : handleRowTrade}
                  onPrefetch={prefetchStock}
                />
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-border">
                <td className="px-3 py-2.5 font-semibold text-text-muted text-xs" colSpan={isAllView ? 5 : 4}>합계</td>
                <td />
                {(isLoggedIn ? pricesLoading : !previewLoaded) ? (
                  <>
                    <td className="px-3 py-2.5 text-right font-mono font-bold text-text-muted whitespace-nowrap">—</td>
                    <td className="px-3 py-2.5 text-right font-mono font-bold text-text-muted whitespace-nowrap">—</td>
                    <td className="px-3 py-2.5 text-right font-mono font-bold text-text-muted whitespace-nowrap">—</td>
                  </>
                ) : (
                  <>
                    <td className="px-3 py-2.5 text-right font-mono font-bold text-text-primary whitespace-nowrap">{돈.원(displaySummary.totalValue)}</td>
                    <td className={`px-3 py-2.5 text-right font-mono font-bold whitespace-nowrap ${pnlColor(displaySummary.totalPnl)}`}>{돈.원부호(displaySummary.totalPnl)}</td>
                    <td className={`px-3 py-2.5 text-right font-mono font-bold whitespace-nowrap ${pnlColor(displaySummary.totalRate)}`}>
                      {displaySummary.totalRate >= 0 ? "+" : ""}{displaySummary.totalRate.toFixed(2)}%
                    </td>
                  </>
                )}
                <td className="px-3 py-2.5 text-right font-mono text-text-muted whitespace-nowrap">100%</td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </div>
  );
}
