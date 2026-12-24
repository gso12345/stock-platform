/** 관심종목 고치기 — 종목 담기·지우기·메모·차례, 폴더 만들기·이름·지우기, 그리고 그 창을 여닫는 것. */
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { watchlistApi, watchlistFolderApi } from "@/api/stocks";
import { 목록에서빼기, 목록에서고치기 } from "@/hooks/useOptimistic";
import { extractErrorMessage } from "@/utils/errors";
import type { WatchlistItem } from "@/types";
import { useQueryClient } from "@tanstack/react-query";
import { use낙관 } from "@/hooks/useOptimistic";
import type { 관심폴더 } from "@/types";

export function use관심고치기(folders: 관심폴더[]) {
  const qc = useQueryClient();
  /* 누른 즉시 화면을 고치고 서버는 뒤따라가게 하는 공용 도구 */
  const { 미리, 되돌리기 } = use낙관();
  const [showAdd, setShowAdd]           = useState(false);
  const [addFolderId, setAddFolderId]   = useState<number | null>(null); // 추가 모달에서 기본 선택될 폴더
  const [editingFolder, setEditingFolder] = useState<number | null>(null);
  const [editingItem, setEditingItem]   = useState<WatchlistItem | null>(null);
  /* 지울 폴더와 그 안의 종목 수.
     예전에는 폴더 객체에 _itemCount 를 몰래 붙여서 넘겼는데, 서버가
     주는 모양에 없는 칸이라 타입을 붙이는 순간 드러났다. 세어 본 값은
     세어 본 값대로 따로 들고 간다. */
  const [deletingFolder, setDeletingFolder] =
    useState<{ 폴더: { id: number; name: string }; 종목수: number } | null>(null);
  const [addToPortfolioItem, setAddToPortfolioItem] = useState<WatchlistItem | null>(null);
  const [addError, setAddError]     = useState("");

  const addMutation = useMutation({
    mutationFn: (req: { symbol: string; market: string; name: string;
                        folder_id?: number; memo?: string }) =>
      watchlistApi.addItem({ ...req, watchlist_id: 1 }),
    onSuccess: () => {
      setAddError("");
      qc.invalidateQueries({ queryKey: ["watchlist-items"] });
    },
    onError: (err) => setAddError(extractErrorMessage(err, "종목 추가에 실패했습니다")),
  });

  /* 지우기·고치기는 **누른 즉시** 화면에서 반영한다.
     예전에는 서버 왕복(1) 뒤에 목록을 통째로 다시 받았다(2). 한 칸이
     한국↔싱가포르라, 누르고 나서 한참 그 줄이 그대로 남아 있었고
     안 지워진 줄 알고 한 번 더 누르게 된다. 커뮤니티 댓글이 처음부터
     쓰던 방식으로 맞춘다(hooks/useOptimistic). */
  const removeMutation = useMutation({
    mutationFn: (id: number) => watchlistApi.removeItem(id),
    onMutate: (id) => 미리(["watchlist-items"], (앞) => 목록에서빼기(앞, id)),
    onError: (_e, _v, ctx) => 되돌리기(ctx),
  });

  const updateItemMutation = useMutation({
    mutationFn: ({ id, patch }: {
      id: number;
      /** 바꿀 수 있는 것은 이름·메모·폴더뿐이다 — 종목코드나 시세는 아니다 */
      patch: { name?: string; memo?: string; folder_id?: number };
    }) => watchlistApi.updateItem(id, patch),
    onMutate: ({ id, patch }) =>
      미리(["watchlist-items"], (앞) => 목록에서고치기<WatchlistItem>(앞, id, patch)),
    onError: (_e, _v, ctx) => 되돌리기(ctx),
  });


  /* 순서 저장 — 서버 응답을 기다리지 않고 캐시를 먼저 갱신한다.
     예전에는 드롭하는 순간 낙관적 순서를 버려 항목이 원래 자리로 튀었다가,
     저장 후 목록 전체를 다시 받아 60개를 통째로 다시 그렸다. 그 재조회가
     드롭 직후 100ms짜리 멈춤을 만들었고 순서도 두 번 움직여 보였다. */
  const reorderMutation = useMutation({
    mutationFn: (order: number[]) => watchlistApi.reorderItems(order),
    onMutate: async (order: number[]) => {
      await qc.cancelQueries({ queryKey: ["watchlist-items"] });
      const prev = qc.getQueryData(["watchlist-items"]);
      qc.setQueryData(["watchlist-items"], (old: WatchlistItem[] | undefined) => {
        if (!Array.isArray(old)) return old;
        const byId = new Map(old.map((i) => [i.id, i]));
        const moved = order.map((id) => byId.get(id)).filter(Boolean);
        const movedIds = new Set(order);
        return [...moved, ...old.filter((i) => !movedIds.has(i.id))];
      });
      return { prev };
    },
    // 실패하면 되돌린다. 성공 시에는 캐시가 이미 최신이라 재조회하지 않는다
    onError: (_err, _order, ctx) => {
      if (ctx?.prev) qc.setQueryData(["watchlist-items"], ctx.prev);
    },
  });

  const createFolderMutation = useMutation({
    mutationFn: () => watchlistFolderApi.createFolder("새 폴더"),
    onSuccess: (data) => { qc.invalidateQueries({ queryKey: ["watchlist-folders"] }); setEditingFolder(data.id); },
  });

  const updateFolderMutation = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => watchlistFolderApi.updateFolder(id, name),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["watchlist-folders"] }); setEditingFolder(null); },
  });

  const deleteFolderMutation = useMutation({
    mutationFn: (id: number) => watchlistFolderApi.deleteFolder(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist-folders"] }),
  });

  const createDefaultFolderMutation = useMutation({
    mutationFn: () => watchlistFolderApi.createFolder("기본 관심목록"),
  });

  // 종목은 항상 폴더에 담아야 하므로, 대상 폴더가 없으면 폴더를 먼저 만들고 그 폴더로 추가 모달을 연다
  const openAddModal = async (folderId: number | null) => {
    let fid = folderId;
    if (fid == null) {
      const list = folders;
      if (list.length > 0) fid = list[0].id;
      else {
        const created = await createDefaultFolderMutation.mutateAsync();
        qc.invalidateQueries({ queryKey: ["watchlist-folders"] });
        fid = created.id;
      }
    }
    setAddFolderId(fid);
    setShowAdd(true);
  };

  return {
    showAdd, setShowAdd, addFolderId, editingFolder, setEditingFolder, editingItem, setEditingItem,
    deletingFolder, setDeletingFolder, addToPortfolioItem, setAddToPortfolioItem, addError, setAddError,
    addMutation, removeMutation, updateItemMutation, reorderMutation, createFolderMutation, updateFolderMutation,
    deleteFolderMutation, openAddModal,
  };
}

export type 관심고치기 = ReturnType<typeof use관심고치기>;
