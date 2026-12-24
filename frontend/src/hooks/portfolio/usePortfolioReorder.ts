/** 포트폴리오 칩을 끌어 차례 바꾸기 — 마우스는 끌기, 손가락은 길게 눌러 끌기. */
import { useState, useRef } from "react";
import { useMutation } from "@tanstack/react-query";
import { portfolioApi } from "@/api/stocks";
import type { PortfolioMeta } from "@/types/portfolio";
import { use낙관 } from "@/hooks/useOptimistic";

export function use포트폴리오순서(portfolios: PortfolioMeta[], 고르기: (id: number) => void) {
  const { 미리, 되돌리기 } = use낙관();
  /* ── 포트폴리오 탭 길게 눌러 드래그 정렬 (관심종목 폴더탭과 동일 패턴) ── */
  const [dragPortfolioId,  setDragPortfolioId]  = useState<number | null>(null);
  const [dropPortfolioId,  setDropPortfolioId]  = useState<number | null>(null);
  const [localPortfolioOrder, setLocalPortfolioOrder] = useState<PortfolioMeta[] | null>(null);
  const dragPortfolioIdRef       = useRef<number | null>(null); // onDragOver 즉시 접근용
  const localPortfolioOrderRef   = useRef<PortfolioMeta[] | null>(null);
  const portfolioLongPressTimer  = useRef<number | null>(null);
  const portfolioTouchStartPos   = useRef<{ x: number; y: number } | null>(null);
  const portfolioJustDragged     = useRef(false);

  const reorderPortfoliosMutation = useMutation({
    mutationFn: (order: number[]) => portfolioApi.reorderPortfolios(order),
    /* 끌어다 놓은 순서를 캐시에 바로 얹는다. 안 그러면 놓는 순간
       원래 자리로 튀었다가 서버가 답한 뒤에 다시 움직인다 */
    onMutate: (order) => 미리<PortfolioMeta[]>(["portfolios"], (앞) => {
      if (!Array.isArray(앞)) return 앞;
      const 통 = new Map(앞.map((p) => [p.id, p]));
      const 옮긴것 = order.map((id) => 통.get(id)).filter(Boolean) as PortfolioMeta[];
      const 옮긴id = new Set(order);
      return [...옮긴것, ...앞.filter((p) => !옮긴id.has(p.id))];
    }),
    onError: (_e, _v, ctx) => { 되돌리기(ctx); setLocalPortfolioOrder(null); },
    onSettled: () => setLocalPortfolioOrder(null),
  });

  const handlePortfolioDragStart = (pf: PortfolioMeta) => {
    dragPortfolioIdRef.current = pf.id;
    localPortfolioOrderRef.current = portfolios;
    setDragPortfolioId(pf.id);
    setLocalPortfolioOrder(portfolios);
  };

  const movePortfolioTo = (targetId: number) => {
    const fromId = dragPortfolioIdRef.current;
    if (fromId === null || fromId === targetId) return;
    setDropPortfolioId(targetId);
    const base = localPortfolioOrderRef.current ?? portfolios;
    const from = base.findIndex((p) => p.id === fromId);
    const to   = base.findIndex((p) => p.id === targetId);
    if (from === -1 || to === -1) return;
    const next = [...base];
    const [moved] = next.splice(from, 1);
    next.splice(to, 0, moved);
    localPortfolioOrderRef.current = next;
    setLocalPortfolioOrder(next);
  };

  const handlePortfolioDragOver = (e: React.DragEvent, targetId: number) => {
    e.preventDefault();
    movePortfolioTo(targetId);
  };

  const handlePortfolioDrop = () => {
    const order = localPortfolioOrderRef.current;
    if (dragPortfolioIdRef.current !== null && order) {
      reorderPortfoliosMutation.mutate(order.map((p) => p.id));
    }
    dragPortfolioIdRef.current = null;
    localPortfolioOrderRef.current = null;
    setDragPortfolioId(null); setDropPortfolioId(null); setLocalPortfolioOrder(null);
  };

  const PORTFOLIO_LONG_PRESS_MS = 350;
  const PORTFOLIO_LONG_PRESS_MOVE_TOLERANCE = 8;

  const clearPortfolioLongPressTimer = () => {
    if (portfolioLongPressTimer.current !== null) {
      window.clearTimeout(portfolioLongPressTimer.current);
      portfolioLongPressTimer.current = null;
    }
  };

  const handlePortfolioTouchStart = (pf: PortfolioMeta, e: React.TouchEvent) => {
    const t = e.touches[0];
    portfolioTouchStartPos.current = { x: t.clientX, y: t.clientY };
    clearPortfolioLongPressTimer();
    portfolioLongPressTimer.current = window.setTimeout(() => {
      handlePortfolioDragStart(pf);
    }, PORTFOLIO_LONG_PRESS_MS);
  };

  const handlePortfolioTouchMoveGated = (e: React.TouchEvent) => {
    const t = e.touches[0];
    if (dragPortfolioIdRef.current !== null) {
      e.preventDefault();
      const el = (document.elementFromPoint(t.clientX, t.clientY) as HTMLElement | null)?.closest("[data-portfolio-id]") as HTMLElement | null;
      if (el) {
        const targetId = Number(el.dataset.portfolioId);
        if (targetId) movePortfolioTo(targetId);
      }
      return;
    }
    const start = portfolioTouchStartPos.current;
    if (start) {
      const dx = Math.abs(t.clientX - start.x);
      const dy = Math.abs(t.clientY - start.y);
      if (dx > PORTFOLIO_LONG_PRESS_MOVE_TOLERANCE || dy > PORTFOLIO_LONG_PRESS_MOVE_TOLERANCE) {
        clearPortfolioLongPressTimer();
      }
    }
  };

  const handlePortfolioTouchEnd = () => {
    clearPortfolioLongPressTimer();
    if (dragPortfolioIdRef.current !== null) {
      portfolioJustDragged.current = true;
      handlePortfolioDrop();
    }
    portfolioTouchStartPos.current = null;
  };

  const handlePortfolioTabClick = (pf: PortfolioMeta) => {
    if (portfolioJustDragged.current) {
      portfolioJustDragged.current = false;
      return;
    }
    고르기(pf.id);
  };

  return {
    dragPortfolioId, dropPortfolioId, localPortfolioOrder, reorderPortfoliosMutation, handlePortfolioDragStart,
    handlePortfolioDragOver, handlePortfolioDrop, handlePortfolioTouchStart, handlePortfolioTouchMoveGated,
    handlePortfolioTouchEnd, handlePortfolioTabClick,
  };
}

export type 포트폴리오순서 = ReturnType<typeof use포트폴리오순서>;
