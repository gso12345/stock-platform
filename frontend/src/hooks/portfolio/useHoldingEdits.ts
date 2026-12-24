/** 보유 종목 담기·고치기·지우기 — 창을 여닫는 것과 서버에 보내는 것. */
import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { 목록에서빼기 } from "@/hooks/useOptimistic";
import { portfolioApi } from "@/api/stocks";
import { extractErrorMessage } from "@/utils/errors";
import type { PortfolioItem } from "@/types/portfolio";
import { useQueryClient } from "@tanstack/react-query";
import { use낙관 } from "@/hooks/useOptimistic";

export function use보유고치기(담을곳: number | undefined) {
  const queryClient = useQueryClient();
  const { 미리, 되돌리기 } = use낙관();
  const [modalOpen,       setModalOpen]       = useState(false);
  const [editItem,        setEditItem]        = useState<PortfolioItem | undefined>(undefined);
  const [deleteTarget,    setDeleteTarget]    = useState<PortfolioItem | null>(null);
  const [modalError,      setModalError]      = useState<string | null>(null);

  const addMutation = useMutation({
    mutationFn: (data: Omit<PortfolioItem, "id">) =>
      portfolioApi.addItem({
        portfolio_id: 담을곳,
        symbol: data.symbol, market: data.market, name: data.name,
        shares: data.shares, avg_price: data.avgPrice, currency: data.currency,
        input_exchange_rate: data.inputExchangeRate ?? null,
        purchase_date: data.purchaseDate ?? null,
        note: data.note ?? null,
        asset_class: data.assetClass ?? null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["portfolio-items-all"] });
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      setModalError(null);
    },
    onError: (err) => setModalError(extractErrorMessage(err)),
  });

  const editMutation = useMutation({
    mutationFn: ({ id, data }: { id: number; data: Omit<PortfolioItem, "id"> }) =>
      portfolioApi.updateItem(id, {
        symbol: data.symbol, market: data.market, name: data.name,
        shares: data.shares, avg_price: data.avgPrice, currency: data.currency,
        input_exchange_rate: data.inputExchangeRate ?? null,
        purchase_date: data.purchaseDate ?? null,
        note: data.note ?? null,
        asset_class: data.assetClass ?? null,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["portfolio-items-all"] });
      setModalError(null);
    },
    onError: (err) => setModalError(extractErrorMessage(err)),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => portfolioApi.deleteItem(id),
    onMutate: (id) => {
      setDeleteTarget(null);
      return 미리(["portfolio-items-all"], (앞) => 목록에서빼기<PortfolioItem>(앞, id));
    },
    onError: (_e, _v, ctx) => 되돌리기(ctx),
    /* 포트폴리오 카드의 종목 수가 줄어든다 — 그건 따로 받는다 */
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["portfolios"] }),
  });





  /* ── CRUD ── */
  const handleAdd = (data: Omit<PortfolioItem, "id">) => {
    setModalError(null);
    addMutation.mutate(data, { onSuccess: () => { setModalOpen(false); setModalError(null); } });
  };
  const handleEdit = (data: Omit<PortfolioItem, "id">) => {
    if (!editItem) return;
    setModalError(null);
    editMutation.mutate({ id: editItem.id, data }, { onSuccess: () => { setEditItem(undefined); setModalError(null); } });
  };
  const handleConfirmDelete = () => {
    if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
  };

  return {
    modalOpen, setModalOpen, editItem, setEditItem, deleteTarget, setDeleteTarget, modalError, setModalError,
    addMutation, editMutation, deleteMutation, handleAdd, handleEdit, handleConfirmDelete,
  };
}

export type 보유고치기 = ReturnType<typeof use보유고치기>;
