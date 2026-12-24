/** 포트폴리오 목록 — 받기, 고르기(이 기기에 기억), 전체 보기에서 빼기, 만들기·이름 바꾸기·지우기. */
import { useState, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { 하루수명 } from "@/constants/portfolioQuery";
import { 목록에서빼기, 목록에서고치기 } from "@/hooks/useOptimistic";
import { use저장된값, use저장된Set } from "@/hooks/useSaved";
import { portfolioApi } from "@/api/stocks";
import type { SelectedPortfolio, PortfolioMeta } from "@/types/portfolio";
import { useQueryClient } from "@tanstack/react-query";
import { use낙관 } from "@/hooks/useOptimistic";

export function use포트폴리오들(isLoggedIn: boolean) {
  const queryClient = useQueryClient();
  /* 누른 즉시 화면을 고치고 서버는 뒤따라가게 하는 공용 도구.
     예전에는 왕복 둘(고치기 + 목록 다시 받기)을 기다렸다 */
  const { 미리, 되돌리기 } = use낙관();
  /* ── 포트폴리오 목록 ──
     고른 것은 **이 기기에 담는다.** 그냥 useState 였을 때는 새로고침
     하거나 다른 화면에 갔다 오면 매번 처음 상태로 돌아갔다 — 사용자
     에게는 '저장이 안 된다' 로 보인다. 맞는 말이다. */
  const [selectedPortfolioId, setSelectedPortfolioId] =
    use저장된값<SelectedPortfolio | null>("고른포트폴리오", null,
      /* 지운 포트폴리오 id 가 담겨 있을 수 있다. 모양만 걸러 두고,
         정말 있는 포트폴리오인지는 아래 useEffect 가 목록을 받은 뒤에
         본다 — 여기서는 아직 목록을 모른다 */
      (담긴것) =>
        담긴것 === "all" || typeof 담긴것 === "number"
          ? (담긴것 as SelectedPortfolio)
          : undefined);
  /* 전체 보기(포트폴리오 모아보기)에서 제외할 포트폴리오 — 비어있으면 전부 포함 */
  const [excludedPortfolioIds, setExcludedPortfolioIds] =
    use저장된Set<number>("전체보기제외");
  const toggleExcludedPortfolio = (id: number) => {
    setExcludedPortfolioIds((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const { data: portfolios = [], isLoading: 포트폴리오받는중 } = useQuery<PortfolioMeta[]>({
    queryKey: ["portfolios"],
    queryFn:  portfolioApi.getPortfolios,
    enabled:  isLoggedIn,
    // 포트폴리오 메타(이름·개수)는 mutation onSuccess에서 invalidate되므로 5분 캐시
    staleTime: 하루수명,
  });

  useEffect(() => {
    if (!isLoggedIn || portfolios.length === 0) return;
    if (selectedPortfolioId == null) { setSelectedPortfolioId("all"); return; }
    if (selectedPortfolioId !== "all" && !portfolios.some((p) => p.id === selectedPortfolioId)) {
      setSelectedPortfolioId("all");
    }
  }, [isLoggedIn, portfolios, selectedPortfolioId]); // eslint-disable-line react-hooks/exhaustive-deps

  const isAllView = selectedPortfolioId === "all";
  /** 하나를 골라 보는 중이면 그 번호, 전체 보기면 없다 */
  const 고른하나 = isAllView ? undefined : (selectedPortfolioId ?? undefined);
  /* count 가 하나라도 비면 합계 전체가 NaN 이 되어 탭에 '전체 (NaN)' 이
     찍힌다. 숫자 하나가 없는 것과 화면에 NaN 이 뜨는 것은 다른 일이다 */
  /* '전체' 칩의 개수 — 관리에서 뺀 포트폴리오는 셈하지 않는다. 예전에는 빼도 모두 센 수가 남아, 칩은 9인데
     목록은 7개였다. 뺀 것이 있으면 칩이 그렇다고 알린다(예전에는 '포트폴리오 선택(3/4)' 단추가 따로 알렸다) */
  const 넣은포트폴리오 = portfolios.filter((p) => !excludedPortfolioIds.has(p.id));
  const totalItemCount = 넣은포트폴리오.reduce((s, p) => s + (p.count ?? 0), 0);
  const 뺀수 = portfolios.length - 넣은포트폴리오.length;

  const createPortfolioMutation = useMutation({
    mutationFn: (name: string) => portfolioApi.createPortfolio(name),
    onSuccess: (pf) => {
      queryClient.invalidateQueries({ queryKey: ["portfolios"] });
      setSelectedPortfolioId(pf.id);
    },
  });

  const renamePortfolioMutation = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => portfolioApi.renamePortfolio(id, name),
    onMutate: ({ id, name }) =>
      미리(["portfolios"], (앞) => 목록에서고치기<PortfolioMeta>(앞, id, { name })),
    onError: (_e, _v, ctx) => 되돌리기(ctx),
  });

  const [deletePortfolioTarget, setDeletePortfolioTarget] = useState<PortfolioMeta | null>(null);
  const deletePortfolioMutation = useMutation({
    mutationFn: (id: number) => portfolioApi.deletePortfolio(id),
    onMutate: (id) => {
      /* 화면에서 먼저 뺀다. 지운 포트폴리오를 보고 있었으면 전체로
         옮겨 준다 — 안 옮기면 없는 것을 고르고 있는 상태가 된다 */
      if (selectedPortfolioId === id) setSelectedPortfolioId(null);
      setDeletePortfolioTarget(null);
      return 미리(["portfolios"], (앞) => 목록에서빼기<PortfolioMeta>(앞, id));
    },
    onError: (_e, _v, ctx) => 되돌리기(ctx),
    /* 종목도 같이 지워졌다 — 그건 서버만 아는 일이라 다시 받는다 */
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["portfolio-items-all"] }),
  });
  const handleConfirmDeletePortfolio = () => {
    if (deletePortfolioTarget) deletePortfolioMutation.mutate(deletePortfolioTarget.id);
  };

  return {
    고른하나,
    selectedPortfolioId, setSelectedPortfolioId, excludedPortfolioIds, toggleExcludedPortfolio, portfolios,
    포트폴리오받는중, isAllView, 넣은포트폴리오, totalItemCount, 뺀수, createPortfolioMutation, renamePortfolioMutation,
    deletePortfolioTarget, setDeletePortfolioTarget, deletePortfolioMutation, handleConfirmDeletePortfolio,
  };
}

/** use포트폴리오들 이 돌려주는 것 — 칩 줄처럼 여럿을 쓰는 부품에는 통째로 넘긴다 */
export type 포트폴리오묶음 = ReturnType<typeof use포트폴리오들>;
