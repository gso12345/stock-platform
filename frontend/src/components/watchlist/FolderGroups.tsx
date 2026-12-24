/** 로그인한 사람의 목록 — 폴더마다 한 묶음, 종목과 폴더를 끌어 차례를 바꾼다. */
import { useCallback, useMemo } from "react";
import { stocksApi } from "@/api/stocks";
import { Card } from "@/components/ui";
import { lookupPrice } from "@/utils/prices";
import { ItemRow, 관심표머리 } from "./ItemRow";
import { FolderNameEdit } from "./WatchlistModals";
import { useDragReorder } from "@/hooks/useDragReorder";
import { Plus, Pencil, Trash2, Star, ChevronDown, ChevronRight } from "lucide-react";
import type { Market, WatchlistItem } from "@/types";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { use폴더끌기 } from "@/hooks/watchlist/useFolderDrag";
import type { 탭차례 } from "@/hooks/watchlist/useTabOrder";
import type { 관심고치기 } from "@/hooks/watchlist/useWatchlistEdits";
import type { 지표묶음 } from "@/hooks/watchlist/useWatchlistMetrics";
import type { 관심폴더, 시세행 } from "@/types";

export function 폴더묶음들({ items, folders, 차례, 고치기, marketTab, folderTab, collapsed, toggleCollapse, livePrices, 지표들 }: {
  items: WatchlistItem[];
  folders: 관심폴더[];
  차례: 탭차례;
  고치기: 관심고치기;
  marketTab: string;
  folderTab: number | "all" | "recent";
  collapsed: Set<string>;
  toggleCollapse: (key: string) => void;
  livePrices: Record<string, 시세행>;
  지표들: 지표묶음;
}) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { localFolderOrder } = 차례;
  const { reorderMutation, removeMutation, updateFolderMutation, openAddModal, setEditingItem, setAddToPortfolioItem,
          editingFolder, setEditingFolder, setDeletingFolder } = 고치기;
  const { dragFolderId, dropFolderId, handleFolderDragStart, handleFolderDragOver, handleFolderTouchMove, handleFolderDrop } =
    use폴더끌기(folders, 차례);
  /* 종목 드래그 재정렬 — 공용 훅 (ref 기준으로 순서를 계산해 연속 이벤트에서도 밀리지 않는다) */
  const itemDrag = useDragReorder<WatchlistItem>({
    items: items,
    onCommit: (order) => reorderMutation.mutate(order),
  });
  const { dragId, dropId, localOrder } = itemDrag;
  const handleDragStart      = itemDrag.start;
  const handleDragOver       = itemDrag.onDragOver;
  const handleDrop           = itemDrag.drop;
  const handleItemTouchMove  = (clientX: number, clientY: number) =>
    itemDrag.moveToPoint(clientX, clientY, "data-item-id");

  // 드래그 중에는 낙관적으로 정렬된 순서 사용 (탭 필터 적용된 items 기준)
  const baseList = localOrder ?? items;

  // 폴더 탭 필터 적용 — 실시간 시세 갱신마다 재계산되지 않도록 메모이제이션
  const displayList = useMemo(
    () => (folderTab === "all" || folderTab === "recent")
      ? baseList
      : baseList.filter((i) => i.folder_id === folderTab),
    [baseList, folderTab]
  );

  // 폴더별로 한 번에 그룹화 — byFolder를 폴더 개수만큼 반복 필터링하던 것을 단일 패스로 변경
  const itemsByFolder = useMemo(() => {
    /* 열쇠가 number 만은 아니다 — 폴더에 안 들어간 종목은 folder_id 가
       비어 있다. 그 줄들은 어느 폴더 아래에도 안 나오는데, 예전부터
       그랬고 여기서 바꿀 일은 아니다. 타입만 있는 그대로 적는다. */
    const map = new Map<WatchlistItem["folder_id"], WatchlistItem[]>();
    for (const item of displayList) {
      const arr = map.get(item.folder_id);
      if (arr) arr.push(item); else map.set(item.folder_id, [item]);
    }
    return map;
  }, [displayList]);
  const byFolder = (fid: number) => itemsByFolder.get(fid) ?? [];

  const goToStock = (item: { market: string; symbol: string }) => {
    // 가격 조회 중이라면 취소하고 종목 상세로 이동 (상세 페이지 로딩 우선)
    qc.cancelQueries({ queryKey: ["watchlist-prices"] });
    navigate(`/stocks/${item.market}/${encodeURIComponent(item.symbol)}`);
  };

  /* 종목을 누를 낌새가 보이면(마우스를 올리거나 손가락을 대면) 그 종목 상세를
     미리 받는다.

     예전에는 화면에 보이는 줄을 **전부** 600ms 마다 세 개씩 미리 받았다. 그게
     관심종목 시세를 받는 바로 그 순간에 시작돼서, 0.15 CPU 서버에 상세 요청이
     몰려드는 동안 정작 화면이 기다리는 시세가 뒤로 밀렸다. 대부분은 누르지도
     않는 종목이다. 누르려는 그 종목만 받는다 — 손가락을 대고 떼기까지
     0.1~0.3초라 왕복 한 번의 상당 부분을 미리 당긴다. */
  const prefetchStock = useCallback((item: { market: string; symbol: string }) => {
    const mkt = item.market as Market;
    const sym = item.symbol;
    if (qc.getQueryData(["stock-detail", mkt, sym])) return;
    qc.prefetchQuery({ queryKey: ["stock-detail", mkt, sym], queryFn: () => stocksApi.getDetail(mkt, sym), staleTime: 60_000 });
  }, [qc]);

  /* 줄 사이 선은 윗줄의 아래가 아니라 **아랫줄의 위**에 긋는다. 줄마다 따로 그려지는 층이라(들어오는 움직임·화면 밖 건너뛰기)
     줄 높이가 소수(59.63px)면 아랫줄의 흰 바탕이 1px 올라와 윗줄 맨 아래의 선을 덮었다 — 세 줄에 하나꼴로 선이 없었다 */
  const renderItems = (list: WatchlistItem[]) =>
    list.map((item) => (
      <div key={item.id} className="list-item-in list-row-lite [&+&]:border-t [&+&]:border-border/30" data-item-id={item.id}>
        <ItemRow
          item={item}
          livePrice={lookupPrice(livePrices, item.symbol)}
          지표={지표들?.[`${item.market}:${item.symbol}`]}
          onRemove={() => removeMutation.mutate(item.id)}
          onNavigate={() => goToStock(item)}
          onEdit={() => setEditingItem(item)}
          onPrefetch={() => prefetchStock(item)}
          onAddToPortfolio={() => setAddToPortfolioItem(item)}
          isDragging={dragId === item.id}
          isDragOver={dropId === item.id}
          onDragStart={() => handleDragStart(item)}
          onDragOver={(e) => handleDragOver(e, item.id)}
          onDrop={handleDrop}
          onTouchDragStart={() => handleDragStart(item)}
          onTouchDragMove={handleItemTouchMove}
          onTouchDragEnd={handleDrop}
        />
      </div>
    ));

  return (
    <div key={`${marketTab}-${folderTab}`} className="flex flex-col gap-3 tab-fade">
      {/* 폴더 그룹 — 폴더 탭이 "전체"이거나 해당 폴더가 선택된 경우에만 표시 */}
      {(localFolderOrder ?? folders)
        .filter((folder) => folderTab === "all" || folderTab === folder.id)
        .map((folder) => {
        const folderItems = byFolder(folder.id);
        const isCollapsed = collapsed.has(`f-${folder.id}`);
        return (
          <Card key={folder.id} className="p-0 overflow-hidden">
            <div
              className={`flex items-center gap-2 px-4 py-3 border-b border-border group ${dropFolderId === folder.id ? "bg-accent-blue/5" : "bg-bg-card"} ${dragFolderId === folder.id ? "opacity-40" : ""}`}
              data-folder-id={folder.id}
              onDragOver={(e) => handleFolderDragOver(e, folder.id)}
              onDrop={handleFolderDrop}
            >
              {folders.length > 1 && (
                <div
                  draggable
                  onDragStart={() => handleFolderDragStart(folder)}
                  onTouchStart={() => handleFolderDragStart(folder)}
                  onTouchMove={(e) => handleFolderTouchMove(e.touches[0].clientX, e.touches[0].clientY)}
                  onTouchEnd={handleFolderDrop}
                  className="cursor-grab active:cursor-grabbing text-text-dim hover:text-text-muted touch-none flex-shrink-0 px-1 py-1"
                  title="드래그하여 폴더 순서 변경" aria-label="드래그하여 폴더 순서 변경"
                >
                  <svg width="10" height="14" viewBox="0 0 10 14" fill="currentColor">
                    <circle cx="3" cy="2.5" r="1.3"/><circle cx="7" cy="2.5" r="1.3"/>
                    <circle cx="3" cy="7"   r="1.3"/><circle cx="7" cy="7"   r="1.3"/>
                    <circle cx="3" cy="11.5" r="1.3"/><circle cx="7" cy="11.5" r="1.3"/>
                  </svg>
                </div>
              )}
              <button onClick={() => toggleCollapse(`f-${folder.id}`)} className="text-text-muted">
                {isCollapsed ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
              </button>
              {editingFolder === folder.id ? (
                <FolderNameEdit
                  folder={folder}
                  onSave={(name) => updateFolderMutation.mutate({ id: folder.id, name })}
                  onCancel={() => setEditingFolder(null)}
                />
              ) : (
                <>
                  <span className="flex-1 text-sm font-semibold text-text-primary">{folder.name}</span>
                  <span className="text-xs text-text-muted bg-bg-secondary px-2 py-0.5 rounded-full">{folderItems.length}</span>
                  <button onClick={() => openAddModal(folder.id)} className="text-text-muted hover:text-accent-blue p-1.5 rounded-lg hover:bg-accent-blue/10 transition-colors" title="이 폴더에 종목 추가">
                    <Plus size={13} />
                  </button>
                  <div className="flex gap-1">
                    <button aria-label="수정" onClick={() => setEditingFolder(folder.id)} className="text-text-muted hover:text-accent-blue p-1"><Pencil size={13} /></button>
                    <button aria-label="삭제" onClick={() => setDeletingFolder({ 폴더: folder, 종목수: folderItems.length })} className="text-text-muted hover:text-accent-red p-1"><Trash2 size={13} /></button>
                  </div>
                </>
              )}
            </div>
            {!isCollapsed && (
              folderItems.length === 0
                ? (
                  <div className="flex flex-col items-center justify-center gap-2 px-4 py-6">
                    <p className="text-text-muted text-xs">이 폴더에 종목이 없습니다</p>
                    <button
                      onClick={() => openAddModal(folder.id)}
                      className="flex items-center gap-1 px-3 py-1.5 rounded-lg border border-border text-text-muted text-xs hover:border-accent-blue hover:text-accent-blue transition-colors"
                    >
                      <Plus size={13} /> 종목 추가
                    </button>
                  </div>
                )
                : <><관심표머리 />{renderItems(folderItems)}</>
            )}
          </Card>
        );
      })}

      {/* 비어있음 */}
      {items.length === 0 && (
        <Card>
          <div className="flex flex-col items-center justify-center py-12 gap-3">
            <Star size={32} className="text-text-muted/40" />
            <p className="text-base font-semibold text-text-primary classic:text-[1em] classic:leading-[1.5] classic:font-medium classic:text-text-secondary">관심종목이 없어요</p>
            <p className="text-text-muted text-xs">종목명이나 티커를 검색해서 추가하세요</p>
            <button
              onClick={() => openAddModal(null)}
              className="mt-2 flex items-center gap-1.5 px-4 py-2 bg-accent-blue text-white text-sm font-semibold rounded-xl"
            >
              <Plus size={14} />종목 추가
            </button>
          </div>
        </Card>
      )}
    </div>
  );
}
