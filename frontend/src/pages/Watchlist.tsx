import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { watchlistFolderApi, portfolioApi } from "@/api/stocks";
import { RowSkeleton, ErrorToast, Tabs, UnderlineTabs, type TabItem, 못불러옴 } from "@/components/ui";
import { ASSET_PAGE_TABS } from "@/constants/tabs";
import { lookupPrice } from "@/utils/prices";
import {
  AddModal, EditItemModal, DeleteFolderModal, AddToPortfolioModal, FolderManagerModal,
} from "@/components/watchlist/WatchlistModals";
import { useAuthStore } from "@/store/authStore";
import type { PortfolioMeta } from "@/types/portfolio";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { use관심목록 } from "@/hooks/useWatchlistItems";
import { 시장글 } from "@/utils/etf";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { use최근조회 } from "@/hooks/watchlist/useRecentStocks";
import { use관심고치기 } from "@/hooks/watchlist/useWatchlistEdits";
import { use관심시세 } from "@/hooks/watchlist/useWatchlistPrices";
import { use예시관심 } from "@/hooks/watchlist/usePreviewWatchlist";
import { use탭차례 } from "@/hooks/watchlist/useTabOrder";
import { use관심지표 } from "@/hooks/watchlist/useWatchlistMetrics";
import { 예시알림, 관심머리 } from "@/components/watchlist/WatchlistHeader";
import { 폴더칩줄 } from "@/components/watchlist/WatchlistTabs";
import { 최근조회목록 } from "@/components/watchlist/RecentStocks";
import { 계좌종목목록 } from "@/components/watchlist/PortfolioStocks";
import { 예시목록 } from "@/components/watchlist/PreviewList";
import { 폴더묶음들 } from "@/components/watchlist/FolderGroups";
import { PREVIEW_WATCHLIST } from "@/components/watchlist/Preview";

const MARKET_TABS: TabItem[] = [
  { id: "전체", label: "전체" },
  { id: "KR",   label: "국내" },
  { id: "US",   label: "해외" },
  { id: "ETF",  label: "ETF"  },
];


/* ── 메인 ────────────────────────────────────────────────── */
export default function Watchlist() {
  use문서제목("관심종목");
  const navigate = useNavigate();
  const { isLoggedIn, userId } = useAuthStore();
  const isPreview = !isLoggedIn;
  const [marketTab, setMarketTab]   = useState("전체");
  const [folderTab, setFolderTab]   = useState<number | "all" | "recent">("all"); // 관심종목 폴더 탭
  const [portfolioTab, setPortfolioTab] = useState<number | null>(null); // 포트폴리오 탭 (폴더 탭과 상호배타)
  const [showFolderManager, setShowFolderManager] = useState(false);

  const { recentStocks, recentPriceMap } = use최근조회(folderTab === "recent");

  // 포트폴리오 목록 (탭 표시용)
  const { data: pfList = [], isLoading: 계좌받는중 } = useQuery<PortfolioMeta[]>({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.getPortfolios,
    enabled: isLoggedIn,
    staleTime: 300_000,
  });

  /* 보유종목 전체를 미리 받아둔다.

     예전에는 포트폴리오 탭을 누른 뒤에야 목록과 시세를 받아왔다. 그래서
     탭을 누를 때마다 '조회 중'을 봐야 했고, 받아온 시세는 갱신되지 않아
     (refetchInterval 없음, WebSocket 없음) 그 화면만 과거에 멈춰 있었다.

     지금은 관심종목과 같은 시세 경로에 합친다 — 탭을 누르는 순간 이미
     값이 있고, 실시간으로 함께 갱신된다. 같은 종목을 두 번 조회하지도
     않는다. 목록 요청은 로그인 시 한 번뿐이다. */
  const { data: pfAllItems = [], isLoading: pfAllLoading } = use보유목록(isLoggedIn);
  const pfTabDeduped = useMemo(
    () => pfAllItems.filter(
      // 서버는 portfolioId(카멜케이스)로 준다 — portfolio_id 로 보면 전부 걸러진다
      (i) => portfolioTab == null || (i.portfolioId ?? null) === portfolioTab,
    ),
    [pfAllItems, portfolioTab],
  );
  const [collapsed, setCollapsed]   = useState<Set<string>>(new Set());

  const { data: folders = [], isLoading: 폴더받는중 } = useQuery({
    queryKey: ["watchlist-folders"],
    queryFn: watchlistFolderApi.getFolders,
    // 폴더 구조는 자주 바뀌지 않으므로 5분 캐시 — mutation onSuccess에서 invalidate함
    staleTime: 300_000,
  });

  /* 목록 구성은 사용자가 추가·삭제할 때만 바뀐다. 각 mutation의 onSuccess에서
     invalidate하므로 주기 폴링은 없다 (가격은 별도 쿼리가 갱신).
     정의는 한 벌만 — hooks/useWatchlistItems */
  const { data: allItems = [], isLoading, isError: 못받음, error: 실패사유, refetch: 다시받기 } = use관심목록(true);

  // 탭 전환 시 API 재호출 없이 클라이언트 필터링.
  // 국내 ETF 는 시장이 'KR' 로 담겨 있어(값·차트를 국내에서 받으므로) 시장만 보면 '국내' 탭에 섞였다.
  // 배지와 같은 기준(시장글)으로 갈라 'ETF' 탭에 넣는다 (사용자: "관심종목에서 분류할 때 아직도 ETF 국내표시로 처리되고 있어")
  const items = useMemo(() => {
    if (marketTab === "전체") return allItems;
    return allItems.filter((i) => 시장글(i.market, i.name) === marketTab);
  }, [allItems, marketTab]);

  const { livePrices, symbols, live } = use관심시세(allItems, pfAllItems, isLoading || pfAllLoading);

  const { previewWatchlistLive } = use예시관심(isPreview);

  const 고치기 = use관심고치기(folders);
  const {
    showAdd, setShowAdd, addFolderId, editingItem, setEditingItem, deletingFolder, setDeletingFolder,
    addToPortfolioItem, setAddToPortfolioItem, addError, setAddError, openAddModal,
    addMutation, updateItemMutation, createFolderMutation, updateFolderMutation, deleteFolderMutation,
  } = 고치기;

  const toggleCollapse = (key: string) =>
    setCollapsed((prev) => { const n = new Set(prev); n.has(key) ? n.delete(key) : n.add(key); return n; });

  const 지표볼것 = useMemo(
    () => [...(isPreview ? PREVIEW_WATCHLIST : items), ...recentStocks, ...pfTabDeduped],
    [isPreview, items, recentStocks, pfTabDeduped],
  );
  const 지표들 = use관심지표(지표볼것);

  const 차례 = use탭차례(isPreview, userId, folders, pfList);
  const { 정렬된탭, 탭순서바꾸기 } = 차례;

  return (
    <div className="flex flex-col gap-5 pb-20">
      {/* 추가 오류 토스트 */}
      <ErrorToast message={addError} onClose={() => setAddError("")} />

      {/* 페이지 탭 */}
      <UnderlineTabs
        ariaLabel="자산 화면"
        tabs={ASSET_PAGE_TABS}
        active="watchlist"
        onChange={(id) => { if (id === "portfolio") navigate("/portfolio"); }}
      />

      {/* 로그인 배너 */}
      {!isLoggedIn && (
        <예시알림 />
      )}

      {/* 헤더 — 큰 제목은 두지 않는다. 바로 위 탭이 이미 '관심종목' 이라, 같은 말이 아래 탭·위 탭·제목으로 세 번
          나왔다(내 자산과 같게). 개수·시세 상태와 단추만 한 줄에 */}
      <관심머리
        isLoggedIn={isLoggedIn} 종목수={items.length} 시세있음={symbols.length > 0} live={live}
        담기={() => openAddModal(typeof folderTab === "number" ? folderTab : null)} />

      {/* 시장 탭 — 미리보기·로그인 모두 동작 */}
      <Tabs
        ariaLabel="시장"
        fill={false}
        className="w-fit"
        tabs={MARKET_TABS}
        active={marketTab}
        onChange={(id) => { setMarketTab(id); setFolderTab("all"); }}
      />

      {/* 폴더 탭 — 로그인 여부와 상관없이 한 벌로 그린다. 칩 모양이라 위의 시장 탭·화면 탭과 겹쳐 보이지
          않는다(공모주 증권사 칩과 같은 모양). 많으면 옆으로 넘기고 더 있는 쪽 끝을 흐린다 */}
      <폴더칩줄
        isLoggedIn={isLoggedIn} items={items} 차례={차례} folderTab={folderTab} setFolderTab={setFolderTab}
        portfolioTab={portfolioTab} setPortfolioTab={setPortfolioTab} 이름받는중={폴더받는중 || 계좌받는중}
        관리열기={() => setShowFolderManager(true)} />

      {/* 본문 */}
      {folderTab === "recent" && portfolioTab === null ? (
        <최근조회목록 recentStocks={recentStocks} recentPriceMap={recentPriceMap} 지표들={지표들} />
      ) : portfolioTab !== null ? (
        <계좌종목목록
          이름={pfList.find((p) => p.id === portfolioTab)?.name} 받는중={pfAllLoading} 종목들={pfTabDeduped}
          marketTab={marketTab} livePrices={livePrices} live={live} 지표들={지표들} />
      ) : isPreview ? (
        <예시목록
          종목들={previewWatchlistLive} 정렬된탭={정렬된탭} marketTab={marketTab} folderTab={folderTab} 지표들={지표들} />
      ) : isLoading ? <RowSkeleton rows={5} />
        /* 시세가 안 뜨는 이유를 알 수 없던 자리. 빈 목록과 갈라야 한다 */
        : 못받음 ? <못불러옴 사유={실패사유} 다시={() => 다시받기()} /> : (
        <폴더묶음들
          items={items} folders={folders} 차례={차례} 고치기={고치기} marketTab={marketTab} folderTab={folderTab}
          collapsed={collapsed} toggleCollapse={toggleCollapse} livePrices={livePrices} 지표들={지표들} />
      )}

      {isLoggedIn && showAdd && addFolderId != null && (
        <AddModal
          folders={folders}
          defaultFolderId={addFolderId}
          onClose={() => setShowAdd(false)}
          onAdd={(req) => addMutation.mutate(req)}
        />
      )}

      {editingItem && (
        <EditItemModal
          item={editingItem}
          folders={folders}
          onClose={() => setEditingItem(null)}
          onSave={(patch) => updateItemMutation.mutate({ id: editingItem.id, patch })}
        />
      )}

      {deletingFolder && (
        <DeleteFolderModal
          folder={deletingFolder.폴더}
          itemCount={deletingFolder.종목수}
          onClose={() => setDeletingFolder(null)}
          onConfirm={() => deleteFolderMutation.mutate(deletingFolder.폴더.id)}
        />
      )}

      {addToPortfolioItem && (
        <AddToPortfolioModal
          item={addToPortfolioItem}
          currentPrice={lookupPrice(livePrices, addToPortfolioItem.symbol)?.price ?? null}
          onClose={() => setAddToPortfolioItem(null)}
        />
      )}

      {showFolderManager && (
        <FolderManagerModal
          탭들={정렬된탭}
          onClose={() => setShowFolderManager(false)}
          onCreate={() => { createFolderMutation.mutate(); setShowFolderManager(false); }}
          onRename={(id, name) => updateFolderMutation.mutate({ id, name })}
          onDelete={(folder) => {
            const count = items.filter((i) => i.folder_id === folder.id).length;
            setDeletingFolder({ 폴더: folder, 종목수: count });
            setShowFolderManager(false);
          }}
          onReorder={탭순서바꾸기}
        />
      )}
    </div>
  );
}
