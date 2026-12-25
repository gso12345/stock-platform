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
  /** 전체에서 차지하는 몫(0~1) */
  weight?: number | null;
  /** 수량·평균단가 — 글쓴이가 함께 보이기로 한 글에만 있다. 나머지 글은 0 */
  shares?: number;
  avg_price?: number;
  currency?: string | null;
  input_exchange_rate?: number | null;
  current_price?: number | null;
  asset_class?: string | null;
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
  /** 사진 주소들 — 보일 차례대로. 사진 자체는 화면에 들어올 때 브라우저가 따로 받는다(components/community/PostPhotos) */
  images?: string[];
  poll: 투표결과 | null;
  tags: { symbol: string; market: string; name?: string | null }[];
  portfolio?: 붙인종목[] | null;
  /** 수량·평균단가까지 보이는 글인가 — 아니면 비중만 */
  portfolio_amounts?: boolean;
  like_count: number;
  comment_count: number;
  view_count?: number;
  liked: boolean;
  /** 내가 저장한 글인가 */
  saved?: boolean;
  created_at: string;
  is_mine: boolean;
  /** 글쓴이를 팔로우하는가 — 글 하나를 받을 때만 온다. 목록에는 없다 */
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
