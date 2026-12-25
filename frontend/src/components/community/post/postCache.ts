/**
 * 받아 둔 글을 한곳에서 고친다.
 *
 * 같은 글이 여러 자리에 담겨 있다 — 피드(차례·시장마다), 종목 토론, 내 글 모아 보기, 글 하나. 한 자리만 고치면 화면을
 * 옮기는 순간 옛 하트와 옛 글이 다시 보인다. 좋아요·저장·투표·고치기·지우기와 댓글 수는 모두 여기를 거친다.
 */
import type { Query, QueryClient, QueryKey } from "@tanstack/react-query";
import { communityApi } from "@/api/stocks";
import type { 글자료 } from "../types";

/** 글 목록을 담는 이름표의 첫 칸 — 피드 · 종목 토론 · 내 글 모아 보기 */
const 글목록들 = ["feed", "community", "my-posts"];

/** 글 하나의 이름표. 주소에서 온 글자("6")와 목록의 숫자(6)가 서로 다른 칸에 담기지 않게 글자로 맞춘다 */
export const 글열쇠 = (id: number | string) => ["post", String(id)];
export const 종목글열쇠 = (market: string, symbol: string) => ["community", market, symbol];
export const 내글열쇠 = (종류?: string) => (종류 ? ["my-posts", 종류] : ["my-posts"]);

type 쪽 = { total?: number; items?: 글자료[] };
type 담긴것 = 쪽 & { pages?: 쪽[] };

const 쪽들 = (자료: unknown): 쪽[] => {
  const o = 자료 as 담긴것 | undefined;
  return Array.isArray(o?.pages) ? o.pages : o ? [o] : [];
};
const 찾기 = (자료: unknown, id: number): 글자료 | undefined => {
  for (const 한쪽 of 쪽들(자료)) {
    const 글 = 한쪽?.items?.find?.((p) => p.id === id);
    if (글) return 글;
  }
  return undefined;
};

/** 이 글을 담고 있는 목록들 — 새로 받은 것부터 */
function 담은목록들(qc: QueryClient, id: number): Query[] {
  return qc.getQueryCache()
    .findAll({ predicate: (q) => 글목록들.includes(String(q.queryKey[0])) && !!찾기(q.state.data, id) })
    .sort((a, b) => b.state.dataUpdatedAt - a.state.dataUpdatedAt);
}

/** 목록에 이미 받아 둔 글 — 글을 열 때 제목·본문을 곧바로 보여 준다(새 값은 뒤이어 받는다) */
export function 목록의글(qc: QueryClient, id: number): 글자료 | undefined {
  const 목록 = 담은목록들(qc, id)[0];
  return 목록 && 찾기(목록.state.data, id);
}

/** 지금 화면이 들고 있는 글 */
export function 받아둔글(qc: QueryClient, id: number): 글자료 | undefined {
  return qc.getQueryData<글자료>(글열쇠(id)) ?? 목록의글(qc, id);
}

/** 글 하나를 받아 둔 자리마다 고친다. 고치기가 null 을 주면 목록에서 뺀다. 되돌리는 함수를 돌려준다.
 *
 *  받은 때(updatedAt)는 그대로 둔다 — 고친 순간을 새로 받은 때로 치면, 오래된 목록이 하트 하나 때문에 새것 대접을 받아
 *  다시 받을 때를 놓친다. */
export function 글모두고치기(qc: QueryClient, id: number, 고치기: (글: 글자료) => 글자료 | null): () => void {
  const 앞: { 열쇠: QueryKey; 자료: unknown; 때: number }[] = [];
  const 바꾸기 = (q: Query, 새자료: unknown) => {
    앞.push({ 열쇠: q.queryKey, 자료: q.state.data, 때: q.state.dataUpdatedAt });
    qc.setQueryData(q.queryKey, 새자료, { updatedAt: q.state.dataUpdatedAt });
  };

  for (const q of 담은목록들(qc, id)) {
    const 있던글 = 찾기(q.state.data, id)!;
    const 새글 = 고치기(있던글);
    if (새글 === 있던글) continue;
    const 쪽고치기 = (한쪽: 쪽): 쪽 => {
      if (새글) return { ...한쪽, items: (한쪽.items ?? []).map((p) => (p.id === id ? 새글 : p)) };
      return {
        ...한쪽,
        items: (한쪽.items ?? []).filter((p) => p.id !== id),
        // 전체 수도 하나 준다 — 그대로 두면 끝까지 내려가도 '모두 봤어요' 가 안 뜨고 빈 쪽을 한 번 더 묻는다
        total: typeof 한쪽.total === "number" ? Math.max(0, 한쪽.total - 1) : 한쪽.total,
      };
    };
    const 자료 = q.state.data as 담긴것;
    바꾸기(q, Array.isArray(자료.pages) ? { ...자료, pages: 자료.pages.map(쪽고치기) } : 쪽고치기(자료));
  }

  const 하나 = qc.getQueryCache().find({ queryKey: 글열쇠(id), exact: true });
  const 글 = 하나?.state.data as 글자료 | undefined;
  if (하나 && 글) {
    const 새글 = 고치기(글);
    if (새글 && 새글 !== 글) 바꾸기(하나, 새글);
  }

  return () => 앞.forEach(({ 열쇠, 자료, 때 }) => qc.setQueryData(열쇠, 자료, { updatedAt: 때 }));
}

/** 이 글을 담은 자리 가운데 지금 새로 받는 중인 것을 멈춘다 — 뒤늦게 온 옛 답이 방금 고친 화면을 덮지 않게.
 *  일이 끝나면 돌려준 함수를 불러 멈춘 것을 다시 받는다 */
export async function 받던것멈추기(qc: QueryClient, id: number): Promise<() => void> {
  const 하나 = qc.getQueryCache().find({ queryKey: 글열쇠(id), exact: true });
  const 받는중 = [...담은목록들(qc, id), ...(하나?.state.data ? [하나] : [])]
    .filter((q) => q.state.fetchStatus === "fetching")
    // 다음 쪽을 이어 받던 것은 멈추면 목록 끝에서 저절로 다시 받는다 — 모든 쪽을 새로 받을 일이 아니다
    .map((q) => ({ 열쇠: q.queryKey, 이어받기: !!(q.state.fetchMeta as { fetchMore?: unknown } | null)?.fetchMore }));
  await Promise.all(받는중.map(({ 열쇠 }) => qc.cancelQueries({ queryKey: 열쇠, exact: true })));
  return () => 받는중.forEach(({ 열쇠, 이어받기 }) => {
    if (!이어받기) qc.invalidateQueries({ queryKey: 열쇠, exact: true });
  });
}

/** 누를 낌새가 보이는 글을 미리 받는다(프로필의 최근 활동). 이미 받아 둔 글은 다시 받지 않는다 */
export function 글미리받기(qc: QueryClient, id: number): void {
  if (qc.getQueryData(글열쇠(id))) return;
  qc.prefetchQuery({ queryKey: 글열쇠(id), queryFn: () => communityApi.getPost(id), staleTime: 120_000 });
}

/** 새 글을 올린 뒤 — 글 목록들을 다시 받게 한다 */
export function 글목록다시(qc: QueryClient): void {
  for (const 첫칸 of 글목록들) qc.invalidateQueries({ queryKey: [첫칸] });
}

/** 보이는 글이 통째로 달라지는 일(차단·차단 풀기) 뒤 — 받아 둔 목록과 글·댓글을 다시 받게 한다 */
export function 글모두다시(qc: QueryClient): void {
  글목록다시(qc);
  for (const 첫칸 of ["post", "post-comments"]) qc.invalidateQueries({ queryKey: [첫칸] });
}
