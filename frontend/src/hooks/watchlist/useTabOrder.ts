/** 탭 줄의 차례 — 최근조회·폴더·계좌를 섞어 놓은 순서는 이 기기에, 폴더끼리의 순서는 서버에 남긴다. */
import { useState, useCallback, useMemo } from "react";
import { useMutation } from "@tanstack/react-query";
import { watchlistFolderApi } from "@/api/stocks";
import { PREVIEW_FOLDERS } from "@/components/watchlist/Preview";
import { 최근조회키, 폴더키, 계좌키, 탭순서읽기, 탭순서쓰기, 탭순서적용, 폴더순서반영 } from "@/utils/tabOrder";
import type { 관심폴더 } from "@/types";
import { use낙관 } from "@/hooks/useOptimistic";
import type { PortfolioMeta } from "@/types/portfolio";

/** 탭 줄 한 칸 — 최근조회·폴더·계좌 셋이 같은 줄에 섞여 있다.
 *
 *  '최근조회' 만 id 가 없다. 갈래를 나눠 적어 두면, 종류를 확인한
 *  뒤에는 id 가 있는지 다시 안 따져도 된다 — 예전에는 any 로 두고
 *  '폴더면 id 가 있다' 는 것을 사람만 알고 있었다. */
export type 탭칸 =
  | { key: string; 종류: "recent"; id: null; 이름: string }
  | { key: string; 종류: "folder" | "portfolio"; id: number; 이름: string };

export function use탭차례(isPreview: boolean, userId: number | null, folders: 관심폴더[], pfList: PortfolioMeta[]) {
  const { 미리, 되돌리기 } = use낙관();
  const [localFolderOrder, setLocalFolderOrder] = useState<관심폴더[] | null>(null);

  const reorderFoldersMutation = useMutation({
    mutationFn: (order: number[]) => watchlistFolderApi.reorderFolders(order),
    /* 끌어다 놓은 순서를 캐시에 바로 얹는다. 안 그러면 놓는 순간
       원래 자리로 튀었다가 서버가 답한 뒤에 다시 움직인다 — 한 번의
       동작이 화면에서 두 번 보인다 */
    onMutate: (order) => 미리<관심폴더[]>(["watchlist-folders"], (앞) => {
      if (!Array.isArray(앞)) return 앞;
      const 통 = new Map(앞.map((f) => [f.id, f]));
      const 옮긴것 = order.map((id) => 통.get(id)).filter(Boolean) as 관심폴더[];
      const 옮긴id = new Set(order);
      return [...옮긴것, ...앞.filter((f) => !옮긴id.has(f.id))];
    }),
    onError: (_e, _v, ctx) => { 되돌리기(ctx); setLocalFolderOrder(null); },
    onSettled: () => setLocalFolderOrder(null),
  });

  /* ── 탭 줄 한 벌 ────────────────────────────────────────────
     최근조회·폴더·내계좌는 성격이 달라 예전에는 따로 그렸고, 순서를 바꿀
     수 있는 것도 폴더끼리뿐이었다. 내계좌를 주로 보는 사람은 폴더를 전부
     지나쳐야 자기 계좌에 닿았다. 셋을 한 목록으로 놓고 통째로 옮긴다.
     ("전체"는 목록 그 자체라 맨 앞에 고정한다) */
  const 탭들 = useMemo<탭칸[]>(() => {
    /* 로그인 전에도 같은 목록을 만든다. 예전에는 미리보기용 탭 줄을 따로
       그렸는데, 그러면 탭 줄을 고칠 때마다 로그인한 화면만 좋아지고
       처음 들어온 사람이 보는 화면은 옛 모습으로 남는다 — 실제로 탭 순서
       변경을 넣었을 때 미리보기에는 반영되지 않았다. */
    const 폴더목록 = isPreview ? PREVIEW_FOLDERS : (localFolderOrder ?? folders);
    const 계좌목록 = isPreview ? [] : pfList;
    return [
      { key: 최근조회키, 종류: "recent" as const, id: null, 이름: "최근조회" },
      ...폴더목록.map((f) => ({ key: 폴더키(f.id), 종류: "folder" as const, id: f.id, 이름: f.name })),
      ...계좌목록.map((pf) => ({ key: 계좌키(pf.id), 종류: "portfolio" as const, id: pf.id, 이름: pf.name })),
    ];
  }, [isPreview, localFolderOrder, folders, pfList]);

  const [탭순서, set탭순서] = useState<string[]>(() => 탭순서읽기(userId));
  const 정렬된탭 = useMemo(() => 탭순서적용(탭순서, 탭들), [탭순서, 탭들]);

  /* 순서를 바꾸면 두 곳에 남긴다 — 섞인 순서는 이 기기에, 폴더끼리의
     순서는 서버에. 서버 쪽까지 안 보내면 다른 기기에서 폴더가 뒤섞인다 */
  const 탭순서바꾸기 = useCallback((키들: string[]) => {
    set탭순서(키들);
    탭순서쓰기(userId, 키들);
    /* 로그인 전에는 서버에 보낼 폴더가 없다. 그대로 보내면 401 이 나고
       인터셉터가 로그인 화면으로 튕긴다 — 예시를 만지다 쫓겨나는 셈이다 */
    if (isPreview) return;
    const 폴더순 = 키들
      .filter((k) => k.startsWith("folder:"))
      .map((k) => Number(k.slice("folder:".length)));
    if (폴더순.length > 1) reorderFoldersMutation.mutate(폴더순);
  }, [userId, isPreview, reorderFoldersMutation]);

  /* 폴더끼리만 옮긴 경우(본문 폴더 목록·폴더 관리 창). 서버에 보내고,
     저장된 탭 순서의 폴더 자리에도 새 순서를 입힌다 — 안 하면 서버는
     새 순서인데 탭 줄만 옛 순서로 남는다 */
  const 폴더순서바꾸기 = useCallback((폴더순: number[]) => {
    if (!isPreview) reorderFoldersMutation.mutate(폴더순);
    set탭순서((이전) => {
      const 다음 = 폴더순서반영(이전, 폴더순);
      탭순서쓰기(userId, 다음);
      return 다음;
    });
  }, [userId, isPreview, reorderFoldersMutation]);

  return { localFolderOrder, setLocalFolderOrder, 정렬된탭, 탭순서바꾸기, 폴더순서바꾸기 };
}

export type 탭차례 = ReturnType<typeof use탭차례>;
