/** 피드의 자료 — 무엇을 볼지(고른피드)로 받을 것을 정하고, 쪽을 이어 한 줄로 만든다. */
import { communityApi } from "@/api/stocks";
import type { 글자료 } from "../types";

/** 한 번에 받는 글 수 — 서버 기본값과 같다 */
export const PAGE_SIZE = 20;

export type 피드쪽 = { total: number; page: number; items: 글자료[] };

/** 지금 고른 것 — 탭 · 차례 · 시장 · 검색어 */
export interface 고른피드 {
  보기: "all" | "hot" | "following";
  차례: "latest" | "likes";
  시장: "ALL" | "KR" | "US" | "ETF";
  검색어: string;
}
export const 첫피드: 고른피드 = { 보기: "all", 차례: "latest", 시장: "ALL", 검색어: "" };

/** 받을 것 — 화면과 미리 받기(손을 대는 순간·한가할 때)가 같은 이름표를 쓰게 한곳에 둔다.
 *  오늘 인기는 그것이 곧 차례라(좋아요·댓글 많은 글부터) 최신순·좋아요순을 따르지 않는다 */
export function 피드받기({ 보기, 차례, 시장, 검색어 }: 고른피드) {
  const 순서 = 보기 === "hot" ? "hot" : 차례;
  return {
    queryKey: ["feed", 순서, 시장, 보기 === "following" ? "following" : "all", 검색어],
    queryFn: ({ pageParam }: { pageParam: number }): Promise<피드쪽> =>
      communityApi.getFeed(pageParam, 순서, 시장 === "ALL" ? undefined : 시장, 보기 === "following", 검색어 || undefined),
    initialPageParam: 1,
  };
}

/** 다음에 받을 쪽 — 받은 글이 전체보다 적으면 다음 쪽. 빈 쪽이 오면 멈춘다(지워진 글로 전체 수가
 *  어긋나도 끝없이 묻지 않게) */
export function 다음쪽(마지막: 피드쪽, 모두: 피드쪽[]): number | undefined {
  const 받은수 = 모두.reduce((n, p) => n + (p.items?.length ?? 0), 0);
  if (!마지막?.items?.length) return undefined;
  return 받은수 < (마지막.total ?? 0) ? 모두.length + 1 : undefined;
}

/** 받은 쪽들을 한 줄로 — 쪽 사이에 새 글이 끼면 같은 글이 두 쪽에 걸친다. 먼저 나온 것만 둔다 */
export function 한줄로(자료: { pages: 피드쪽[] } | undefined): 글자료[] {
  const 본것 = new Set<number>();
  const 줄: 글자료[] = [];
  for (const 쪽 of 자료?.pages ?? []) {
    for (const p of 쪽.items ?? []) {
      if (본것.has(p.id)) continue;
      본것.add(p.id);
      줄.push(p);
    }
  }
  return 줄;
}
