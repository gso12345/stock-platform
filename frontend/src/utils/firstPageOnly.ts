/** 끝없이 붙는 목록(useInfiniteQuery)을 첫 쪽만 남긴다. */
import type { QueryClient, QueryFilters } from "@tanstack/react-query";

/** 받아 둔 값에서 첫 쪽만 — 쪽이 하나이거나 이어 받는 목록이 아니면 그대로 */
export function 첫쪽만(data: unknown): unknown {
  const d = data as { pages?: unknown[]; pageParams?: unknown[] } | null;
  if (!d || typeof d !== "object" || !Array.isArray(d.pages) || d.pages.length <= 1) return data;
  return { ...d, pages: d.pages.slice(0, 1), pageParams: (d.pageParams ?? []).slice(0, 1) };
}

/** 맨 위에서 새로 볼 때 먼저 부른다. 이어 받은 목록은 받아 둔 쪽을 **모두** 차례로 다시 받은 뒤에야 화면이 바뀐다 —
 *  다섯 쪽을 내려 본 사람은 새 글을 보려고 다섯 번을 기다렸다. 아래 쪽은 다시 내려가며 받는다.
 *  받은 때는 그대로 둔다(자른 순간을 새로 받은 때로 치지 않게) */
export function 첫쪽만남기기(qc: QueryClient, 고르기: QueryFilters): void {
  for (const q of qc.getQueryCache().findAll(고르기)) {
    const 자른것 = 첫쪽만(q.state.data);
    if (자른것 !== q.state.data) qc.setQueryData(q.queryKey, 자른것, { updatedAt: q.state.dataUpdatedAt });
  }
}
