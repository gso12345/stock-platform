/** 종목 상세 커뮤니티의 글 카드. */
import { useState, memo } from "react";
import { Heart, Trash2, MessageSquare, ChevronDown, ChevronUp, Share2, Eye } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { useNavigate, Link } from "react-router-dom";
import { 갈수있는태그 } from "@/components/community/StockChips";
import PortfolioSnapshot from "@/components/portfolio/PortfolioSnapshot";
import AvatarComponent from "@/components/community/Avatar";
import { timeAgo } from "@/utils/formatters";

// ── 타입 ──────────────────────────────────────────────────────────
interface PollData {
  question: string;
  options: string[];
  counts: number[];
  total: number;
  my_vote: number | null;
}

export interface Post {
  id: number;
  user_id: number;
  username: string;
  avatar_color: number;
  avatar_url?: string | null;
  title: string;
  body: string;
  image: string;
  poll: PollData | null;
  tags: { symbol: string; market: string; name?: string }[];
  portfolio?: { symbol: string; market: string; name: string; shares: number; avg_price: number; currency?: string; input_exchange_rate?: number | null }[] | null;
  like_count: number;
  comment_count: number;
  view_count?: number;
  liked: boolean;
  created_at: string;
  is_mine: boolean;
  is_following?: boolean;
}

export interface StockTag {
  symbol: string;
  market: string;
  name?: string;
}

export function Avatar({
  username, colorIndex, avatarUrl, size = "sm", userId, isMine,
}: {
  username: string; colorIndex: number; avatarUrl?: string | null;
  size?: "sm" | "md"; userId?: number; isMine?: boolean;
}) {
  return <AvatarComponent username={username} colorIndex={colorIndex} avatarUrl={avatarUrl}
    size={size} userId={userId} isMine={isMine} />;
}

// ── 게시글 카드 ───────────────────────────────────────────────────
export const PostCard = memo(function PostCard({
  post,
  isLoggedIn,
  onDelete,
  onLike,
  onVote,
  onOpen,
}: {
  post: Post;
  uid?: number;
  isLoggedIn: boolean;
  market: string;
  symbol: string;
  onDelete: (id: number) => void;
  onLike: (id: number) => void;
  onVote: (postId: number, optionIndex: number) => void;
  onOpen: (post: Post) => void;
}) {
  const navigate = useNavigate();
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);
  const [following, setFollowing] = useState(post.is_following ?? false);
  const [followPending, setFollowPending] = useState(false);

  const handleShare = async () => {
    const url = `${window.location.origin}/post/${post.id}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* ignore */
    }
  };

  const handleFollow = async () => {
    if (!isLoggedIn) { navigate("/login"); return; }
    if (followPending) return;
    setFollowPending(true);
    try {
      const result = await communityApi.toggleFollow(post.user_id);
      setFollowing(result.followed);
    } catch {
      /* ignore */
    } finally {
      setFollowPending(false);
    }
  };

  const bodyLines = post.body.split("\n");
  const isLong = bodyLines.length > 4 || post.body.length > 200;
  const truncated = isLong && !expanded;

  return (
    <div
      className="bg-bg-card border border-border rounded-2xl p-4 hover:border-accent-blue/30 transition-colors cursor-pointer"
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("button, a, input, textarea")) return;
        onOpen(post);
      }}
    >
      <div className="flex gap-3">
        <Avatar
          username={post.username}
          colorIndex={post.avatar_color}
          avatarUrl={post.avatar_url}
          userId={post.user_id}
          isMine={post.is_mine}
        />
        <div className="flex-1 min-w-0">
          {/* 헤더 */}
          <div className="flex items-center justify-between mb-1.5">
            <div className="flex items-center gap-1.5">
              <Link
                to={post.is_mine ? "/mypage" : `/profile/${post.user_id}`}
                className="text-xs font-semibold text-text-primary hover:text-accent-blue transition-colors"
              >
                {post.username}
              </Link>
              <span className="text-2xs text-text-dim">·</span>
              <span className="text-2xs text-text-dim">{timeAgo(post.created_at)}</span>
            </div>
            <div className="flex items-center gap-1.5">
              {!post.is_mine && (
                <button
                  onClick={handleFollow}
                  disabled={followPending}
                  className={`text-2xs px-2 py-0.5 rounded-lg border transition-all disabled:opacity-50 ${
                    following
                      ? "border-border text-text-dim"
                      : "bg-accent-blue/10 border-accent-blue/30 text-accent-blue hover:bg-accent-blue hover:text-white"
                  }`}
                >
                  {following ? "팔로잉" : "팔로우"}
                </button>
              )}
              {post.is_mine && (
                <button
                  aria-label="글 삭제"
                  onClick={() => onDelete(post.id)}
                  className="p-1 rounded-lg text-text-dim hover:text-accent-red hover:bg-accent-red/10 transition-all"
                  title="삭제"
                >
                  <Trash2 size={11} />
                </button>
              )}
            </div>
          </div>

          {/* 제목 */}
          {post.title && (
            <p className="text-sm font-semibold text-text-primary mb-1">{post.title}</p>
          )}

          {/* 본문 */}
          <div className="mb-2">
            <p
              className={`text-sm text-text-secondary leading-relaxed whitespace-pre-wrap break-words ${
                truncated ? "line-clamp-4" : ""
              }`}
            >
              {post.body}
            </p>
            {isLong && (
              <button
                onClick={() => setExpanded((v) => !v)}
                className="mt-0.5 flex items-center gap-0.5 text-xs text-accent-blue hover:underline"
              >
                {expanded ? (
                  <><ChevronUp size={11} /> 접기</>
                ) : (
                  <><ChevronDown size={11} /> 더 보기</>
                )}
              </button>
            )}
          </div>

          {/* 첨부 이미지 */}
          {post.image && (
            <img
              src={post.image}
              alt="첨부 이미지"
              loading="lazy"
              className="w-full max-h-64 object-cover rounded-xl mb-2"
            />
          )}

          {/* 투표 */}
          {post.poll && (
            <div className="mb-2 p-3 bg-bg-elevated rounded-xl space-y-2">
              <p className="text-xs font-semibold text-text-primary">{post.poll.question}</p>
              {post.poll.options.map((opt, i) => {
                const voted = post.poll!.my_vote !== null;
                const pct =
                  post.poll!.total > 0
                    ? Math.round((post.poll!.counts[i] / post.poll!.total) * 100)
                    : 0;
                const isChosen = post.poll!.my_vote === i;
                return (
                  <button
                    key={i}
                    onClick={() => !voted && onVote(post.id, i)}
                    disabled={voted}
                    className={`relative w-full text-left px-3 py-1.5 rounded-lg border text-xs overflow-hidden transition-all ${
                      isChosen
                        ? "border-accent-blue/50"
                        : "border-border hover:border-accent-blue/30"
                    }`}
                  >
                    {voted && (
                      <div
                        className={`absolute inset-0 rounded-lg transition-all ${
                          isChosen ? "bg-accent-blue/25" : "bg-accent-blue/10"
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    )}
                    <span className="relative z-10 flex justify-between">
                      <span className={isChosen ? "font-semibold text-accent-blue" : "text-text-secondary"}>
                        {opt}
                      </span>
                      {voted && (
                        <span className={isChosen ? "text-accent-blue font-semibold" : "text-text-dim"}>
                          {pct}%
                        </span>
                      )}
                    </span>
                  </button>
                );
              })}
              <p className="text-2xs text-text-dim text-right">총 {post.poll.total}표</p>
            </div>
          )}

          {/* 종목 태그 */}
          {/* 종목 태그 — 갈 수 있는 것만 링크로(종목주소). 태그는 글쓴이가 적은 글자다 */}
          {갈수있는태그(post.tags).length > 0 && (
            <div className="flex flex-wrap gap-1 mb-2">
              {갈수있는태그(post.tags).map((t) => (
                <Link
                  key={t.symbol}
                  to={t.주소}
                  className="text-2xs font-semibold px-1.5 py-0.5 rounded bg-accent-blue/10 text-accent-blue hover:bg-accent-blue/20 transition-colors"
                >
                  #{t.market === "KR" && t.name ? t.name : t.symbol}
                </Link>
              ))}
            </div>
          )}

          {/* 포트폴리오 차트 */}
          {post.portfolio && post.portfolio.length > 0 && (
            <div className="mb-2" onClick={(e) => e.stopPropagation()}>
              <PortfolioSnapshot items={post.portfolio} />
            </div>
          )}

          {/* 액션 버튼 */}
          <div className="flex items-center gap-3">
            <button
              onClick={() => (isLoggedIn ? onLike(post.id) : navigate("/login"))}
              className={`flex items-center gap-1.5 text-xs transition-all active:scale-90 ${
                post.liked ? "text-accent-red" : "text-text-dim hover:text-accent-red"
              }`}
            >
              <Heart size={13} className={post.liked ? "fill-accent-red" : ""} />
              {post.like_count > 0 ? (
                <span className={post.liked ? "font-semibold" : ""}>{post.like_count}</span>
              ) : (
                <span className="opacity-60">좋아요</span>
              )}
            </button>

            <button
              onClick={() => onOpen(post)}
              className="flex items-center gap-1.5 text-xs text-text-dim hover:text-accent-blue transition-all"
            >
              <MessageSquare size={13} />
              {post.comment_count > 0 ? (
                <span>{post.comment_count}</span>
              ) : (
                <span className="opacity-60">댓글</span>
              )}
            </button>

            <button
              onClick={handleShare}
              className="flex items-center gap-1.5 text-xs text-text-dim hover:text-text-primary transition-colors"
            >
              <Share2 size={13} />
              <span className="opacity-60">{copied ? "복사됨!" : "공유"}</span>
            </button>

            <span className="flex items-center gap-1 text-xs text-text-dim">
              <Eye size={11} />
              <span>{post.view_count ?? 0}</span>
            </span>
          </div>

        </div>
      </div>
    </div>
  );
});
