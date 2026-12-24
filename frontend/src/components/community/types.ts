/** 글과 댓글의 모양 — 서버가 주는 그대로(backend/app/api/routes/community). 피드·글 상세·댓글 창·종목 토론이 같이 쓴다. */

export interface 투표결과 {
  question: string;
  options: string[];
  counts: number[];
  total: number;
  /** 내가 고른 것 — 아직이면 null */
  my_vote: number | null;
}

/** 글에 붙인 포트폴리오의 한 종목 — 글을 쓴 때의 값 */
export interface 붙인종목 {
  symbol: string;
  market: string;
  name: string;
  shares: number;
  avg_price: number;
  currency?: string;
  input_exchange_rate?: number | null;
  current_price?: number | null;
}

export interface 글자료 {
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
  /** 목록 응답은 이미지를 빼고 '있다'는 표시만 보낸다 (피드가 가벼워진다) */
  has_image?: boolean;
  poll: 투표결과 | null;
  tags: { symbol: string; market: string; name?: string }[];
  portfolio?: 붙인종목[] | null;
  like_count: number;
  comment_count: number;
  view_count?: number;
  liked: boolean;
  created_at: string;
  is_mine: boolean;
  is_following?: boolean;
}

export interface 댓글자료 {
  id: number;
  parent_id: number | null;
  user_id: number;
  username: string;
  avatar_color: number;
  avatar_url?: string | null;
  content: string;
  like_count: number;
  liked: boolean;
  created_at: string;
  is_mine: boolean;
  replies: 댓글자료[];
}
