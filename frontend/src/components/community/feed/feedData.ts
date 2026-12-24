/** 피드의 자료 — 글의 모양, 쪽 이어 받기, 받아 둔 목록에서 글 고치기·빼기. */
import { type InfiniteData } from "@tanstack/react-query";

/** 한 번에 받는 글 수 — 서버 기본값과 같다 */
export const PAGE_SIZE = 20;

interface PollData {
  question: string;
  options: string[];
  counts: number[];
  total: number;
  my_vote: number | null;
}

export interface FeedPost {
  id: number;
  symbol: string;
  market: string;
  /** 종목 이름 — 서버가 모르면 비어 온다(그러면 코드를 쓴다) */
  name?: string | null;
  user_id: number;
  username: string;
  avatar_color: number;
  avatar_url?: string | null;
  title: string;
  body: string;
  image: string;
  poll: PollData | null;
  tags: { symbol: string; market: string; name?: string }[];
  portfolio?: { symbol: string; market: string; name: string; shares: number; avg_price: number; currency?: string; input_exchange_rate?: number | null; current_price?: number | null }[] | null;
  like_count: number;
  comment_count: number;
  /** 목록 응답은 이미지를 빼고 '있다'는 표시만 보낸다 (피드가 가벼워진다) */
  has_image?: boolean;
  view_count?: number;
  liked: boolean;
  created_at: string;
  is_mine: boolean;
  is_following?: boolean;
}

export type 피드쪽 = { total: number; page: number; items: FeedPost[] };
export type 피드자료 = InfiniteData<피드쪽, number>;

/** 다음에 받을 쪽 — 받은 글이 전체보다 적으면 다음 쪽. 빈 쪽이 오면 멈춘다(지워진 글로 전체 수가
 *  어긋나도 끝없이 묻지 않게) */
export function 다음쪽(마지막: 피드쪽, 모두: 피드쪽[]): number | undefined {
  const 받은수 = 모두.reduce((n, p) => n + (p.items?.length ?? 0), 0);
  if (!마지막?.items?.length) return undefined;
  return 받은수 < (마지막.total ?? 0) ? 모두.length + 1 : undefined;
}

/** 받은 쪽들을 한 줄로 — 쪽 사이에 새 글이 끼면 같은 글이 두 쪽에 걸친다. 먼저 나온 것만 둔다 */
export function 한줄로(자료: 피드자료 | undefined): FeedPost[] {
  const 본것 = new Set<number>();
  const 줄: FeedPost[] = [];
  for (const 쪽 of 자료?.pages ?? []) {
    for (const p of 쪽.items ?? []) {
      if (본것.has(p.id)) continue;
      본것.add(p.id);
      줄.push(p);
    }
  }
  return 줄;
}

/** 받은 쪽들 안의 글 하나를 고친다 */
export function 글고치기(자료: 피드자료 | undefined, id: number, 고치기: (p: FeedPost) => FeedPost): 피드자료 | undefined {
  if (!자료?.pages) return 자료;
  return { ...자료, pages: 자료.pages.map((쪽) => ({ ...쪽, items: (쪽.items ?? []).map((p) => (p.id === id ? 고치기(p) : p)) })) };
}

/** 받은 쪽들에서 글 하나를 뺀다 */
export function 글빼기(자료: 피드자료 | undefined, id: number): 피드자료 | undefined {
  if (!자료?.pages) return 자료;
  return { ...자료, pages: 자료.pages.map((쪽) => ({ ...쪽, items: (쪽.items ?? []).filter((p) => p.id !== id) })) };
}
