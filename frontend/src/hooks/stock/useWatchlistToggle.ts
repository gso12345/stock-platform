/** 종목 상세의 관심종목 단추 — 이미 담았는지, 어느 폴더에 넣을지, 넣고 빼기. */
import { useState, useEffect, useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { watchlistApi, watchlistFolderApi } from "@/api/stocks";
import { use관심목록 } from "@/hooks/useWatchlistItems";
import { 읽을수있는오류 } from "@/utils/errors";
import { useNavigate } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import type { Market } from "@/types";

export function use관심담기(m: Market, sym: string, 종목이름: string | undefined) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { isLoggedIn } = useAuthStore();
  const [inWatchlist, setInWatchlist] = useState(false);
  const [watchlistItemId, setWatchlistItemId] = useState<number | null>(null);
  const [watchlistMsg, setWatchlistMsg] = useState("");

  // 이미 추가된 종목인지 확인 — Watchlist/Quant와 동일 캐시 공유
  const { data: watchlistItems } = use관심목록(isLoggedIn);
  useEffect(() => {
    if (!isLoggedIn) {
      setInWatchlist(false);
      setWatchlistItemId(null);
      return;
    }
    if (watchlistItems) {
      const found = (watchlistItems as any[]).find((i: any) => i.symbol === sym);
      setInWatchlist(!!found);
      setWatchlistItemId(found?.id ?? null);
    }
  }, [watchlistItems, sym, isLoggedIn]);

  const { data: watchlistFolders = [] } = useQuery({
    queryKey: ["watchlist-folders"],
    queryFn: () => watchlistFolderApi.getFolders(),
    enabled: isLoggedIn,
    staleTime: 600_000,
  });
  const [folderMenuOpen, setFolderMenuOpen] = useState(false);
  const folderMenuRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (folderMenuRef.current && !folderMenuRef.current.contains(e.target as Node)) {
        setFolderMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const addMutation = useMutation({
    mutationFn: (folderId?: number | null) => watchlistApi.addItem({
      symbol: sym,
      market: m,
      name: 종목이름 ?? sym,
      watchlist_id: 1,
      folder_id: folderId ?? null,
    }),
    /* 별을 누른 즉시 채운다. 예전에는 서버가 답할 때까지 빈 별이라 안 눌린 줄 알고 한 번 더 눌렀다 */
    onMutate: () => { setInWatchlist(true); setWatchlistMsg("관심종목에 추가됐어요"); },
    onSuccess: (data: any) => {
      setWatchlistItemId(data?.id ?? null);
      qc.invalidateQueries({ queryKey: ["watchlist-items"] });
      qc.invalidateQueries({ queryKey: ["watchlist-items-check"] });
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
    onError: (err: any) => {
      /* 낙관적으로 채워 둔 별을 되돌린다 */
      setInWatchlist(false);
      if (err?.response?.status === 401) {
        setWatchlistMsg("로그인이 필요해요");
        setTimeout(() => setWatchlistMsg(""), 2000);
        navigate("/login");
        return;
      }
      /* 서버 오류 본문은 문자열이 아닐 수 있다(422 는 객체 배열) — 사람이 읽을 한 줄로 */
      const msg = 읽을수있는오류(err?.response?.data?.detail);
      if (msg.includes("이미")) {
        setInWatchlist(true);
        setWatchlistMsg("이미 추가된 종목이에요");
      } else {
        setWatchlistMsg(msg);
      }
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
  });

  const removeMutation = useMutation({
    mutationFn: (id: number) => watchlistApi.removeItem(id),
    onMutate: () => { setInWatchlist(false); setWatchlistMsg("관심종목에서 제거됐어요"); },
    onSuccess: () => {
      setWatchlistItemId(null);
      qc.invalidateQueries({ queryKey: ["watchlist-items"] });
      qc.invalidateQueries({ queryKey: ["watchlist-items-check"] });
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
    onError: () => {
      setInWatchlist(true);                     // 되돌린다
      setWatchlistMsg("제거 중 오류가 발생했어요");
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
  });

  return {
    inWatchlist, watchlistItemId, watchlistMsg, watchlistFolders, folderMenuOpen, setFolderMenuOpen,
    folderMenuRef, addMutation, removeMutation,
  };
}
