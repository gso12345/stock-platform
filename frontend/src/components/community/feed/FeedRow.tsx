/** 피드의 글 한 줄과 자리표시. */
import { useState, memo } from "react";
import { useNavigate, Link } from "react-router-dom";
import { Heart, MessageCircle, Share2, Trash2, Eye, Link2, Flag } from "lucide-react";
import { useAuthStore } from "@/store/authStore";
import { API_BASE } from "@/api/client";
import Avatar from "@/components/community/Avatar";
import { cn } from "@/components/ui";
import 글메뉴, { type 메뉴항목 } from "@/components/community/PostMenu";
import 종목칩, { 갈수있는태그 } from "@/components/community/StockChips";
import 포트폴리오띠 from "@/components/community/PortfolioStrip";
import { timeAgo } from "@/utils/formatters";
import type { FeedPost } from "./feedData";

/** 확인창에 보여 줄 한 줄. 제목이 없으면 본문 앞머리를 쓴다 */
export function 글요약(p: { title?: string; body?: string }): string {
  const t = (p.title || p.body || "").trim();
  return t.length > 40 ? t.slice(0, 40) + "…" : (t || "(내용 없음)");
}

export const FeedRow = memo(function FeedRow({
  post, onLike, onVote, onOpen, onComments, onDelete, onReport, onShare, onCopy, onImage,
}: {
  post: FeedPost;
  onLike: (id: number) => void;
  onVote: (postId: number, optionIndex: number) => void;
  onOpen: (post: FeedPost) => void;
  /* 댓글은 새 화면으로 넘어가지 않고 아래에서 올라오게 한다.
     보던 자리를 잃지 않고, 닫으면 그대로 돌아온다 — 알림창과 같은 방식. */
  onComments: (post: FeedPost) => void;
  onDelete: (post: FeedPost) => void;
  onReport: (post: FeedPost) => void;
  onShare: (post: FeedPost) => void;
  onCopy: (post: FeedPost) => void;
  onImage: (주소: string) => void;
}) {
  const { isLoggedIn } = useAuthStore();
  const navigate = useNavigate();
  const [showFull, setShowFull] = useState(false);
  /* 누를 때마다 하트가 톡 튀게 — 같은 글자(class)를 다시 붙이려면 key 를 바꿔야 애니메이션이 다시 돈다 */
  const [튐, set튐] = useState(0);
  const 포트폴리오글 = !!(post.portfolio && post.portfolio.length > 0);
  const 사진주소 = post.image || (post.has_image ? `${API_BASE}/community/posts/${post.id}/image` : "");
  const 조회수 = post.view_count ?? 0;
  const 태그들 = 갈수있는태그(post.tags);

  const 메뉴: 메뉴항목[] = [
    { 이름: "링크 복사", 아이콘: Link2, 누르면: () => onCopy(post) },
    ...(post.is_mine
      ? [{ 이름: "삭제", 아이콘: Trash2, 위험: true, 누르면: () => onDelete(post) }]
      : isLoggedIn ? [{ 이름: "신고", 아이콘: Flag, 위험: true, 누르면: () => onReport(post) }] : []),
  ];

  const 좋아요 = () => {
    if (!isLoggedIn) { navigate("/login"); return; }
    if (!post.liked) set튐((n) => n + 1);
    onLike(post.id);
  };

  return (
    <article
      className="px-4 py-3.5 cursor-pointer transition-colors hover:bg-bg-elevated/40 active:bg-bg-elevated/60"
      onClick={(e) => {
        if ((e.target as HTMLElement).closest("button, a, input, textarea")) return;
        onOpen(post);
      }}
    >
      <div className="flex gap-3">
        <Avatar username={post.username} colorIndex={post.avatar_color} avatarUrl={post.avatar_url}
                userId={post.user_id} isMine={post.is_mine} size="lg" />

        <div className="flex-1 min-w-0 flex flex-col gap-1.5">
          {/* 머리: 이름 · 시간 ······ 종목 ⋯ */}
          <div className="flex items-center gap-1.5 min-w-0">
            <Link to={post.is_mine ? "/mypage" : `/profile/${post.user_id}`}
              className="text-sm font-semibold text-text-primary hover:text-accent-blue transition-colors truncate">
              {post.username}
            </Link>
            <span className="text-xs text-text-dim flex-shrink-0">· {timeAgo(post.created_at)}</span>
            <span className="ml-auto flex items-center gap-2 flex-shrink-0 pl-1">
              {/* 포트폴리오 글이 걸린 종목은 담긴 것 중 하나일 뿐이라(첫 종목) 그 이름을 내세우지 않는다 */}
              {포트폴리오글
                ? <span className="px-2 py-0.5 rounded-lg text-xs font-semibold bg-bg-elevated text-text-secondary">포트폴리오</span>
                : <종목칩 symbol={post.symbol} market={post.market} name={post.name} />}
              <글메뉴 항목들={메뉴} 이름="글 메뉴" />
            </span>
          </div>

          {post.title && <p className="text-sm font-semibold text-text-primary">{post.title}</p>}

          {post.body && (
            <div>
              {/* 접어 둘 때는 줄바꿈을 살리지 않는다 — 빈 줄이 석 줄 안에 들면 '…' 만 덩그러니 한 줄을 차지했다.
                  펼치면 글쓴이가 나눈 문단 그대로 */}
              <p className={cn("text-sm text-text-secondary leading-relaxed break-words", showFull ? "whitespace-pre-line" : "line-clamp-3")}>
                {post.body}
              </p>
              {post.body.length > 120 && (
                <button onClick={() => setShowFull((v) => !v)}
                  className="text-xs font-semibold text-text-muted hover:text-text-primary mt-0.5">
                  {showFull ? "접기" : "더 보기"}
                </button>
              )}
            </div>
          )}

          {/* 첨부 사진. 목록 응답에는 사진이 없다(피드 20개에 사진 20장이 딸려 오면 수 MB 다) — 화면에 들어올 때
              따로 받는다. 누르면 크게 본다 */}
          {사진주소 && (
            <button type="button" aria-label="사진 크게 보기" onClick={() => onImage(사진주소)}
              className="block w-full overflow-hidden rounded-xl border border-border/60 bg-bg-elevated">
              <img src={사진주소} alt="첨부 사진" loading="lazy" decoding="async"
                className="w-full max-h-80 object-cover"
                onError={(e) => { (e.currentTarget.parentElement as HTMLElement).style.display = "none"; }} />
            </button>
          )}

          {post.poll && (
            <div className="p-3 bg-bg-elevated rounded-xl flex flex-col gap-2">
              <p className="text-xs font-semibold text-text-primary">{post.poll.question}</p>
              {post.poll.options.map((opt, i) => {
                const voted = post.poll!.my_vote !== null;
                const pct = post.poll!.total > 0 ? Math.round((post.poll!.counts[i] / post.poll!.total) * 100) : 0;
                const isChosen = post.poll!.my_vote === i;
                return (
                  <button key={i}
                    onClick={() => (isLoggedIn ? !voted && onVote(post.id, i) : navigate("/login"))}
                    disabled={voted}
                    className={cn("relative w-full text-left px-3 py-2 rounded-lg border text-xs overflow-hidden transition-colors",
                      isChosen ? "border-accent-blue/50" : "border-border hover:border-accent-blue/30")}
                  >
                    {voted && (
                      <div className={cn("absolute inset-0 rounded-lg", isChosen ? "bg-accent-blue/25" : "bg-accent-blue/10")}
                           style={{ width: `${pct}%` }} />
                    )}
                    <span className="relative z-10 flex justify-between">
                      <span className={isChosen ? "font-semibold text-accent-blue" : "text-text-secondary"}>{opt}</span>
                      {voted && <span className={isChosen ? "text-accent-blue font-semibold" : "text-text-dim"}>{pct}%</span>}
                    </span>
                  </button>
                );
              })}
              <p className="text-2xs text-text-dim text-right">{post.poll.total}명 투표</p>
            </div>
          )}

          {포트폴리오글 && <포트폴리오띠 items={post.portfolio!} />}

          {/* 종목 태그 — 갈 수 있는 것만 링크로(종목주소). 태그는 글쓴이가 적은 글자라, 손으로 주소를 이으면 '/'·'?'
              가 섞인 태그가 엉뚱한 화면을 열었다 */}
          {태그들.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {태그들.map((t) => (
                <Link key={`${t.symbol}-${t.market}`} to={t.주소}
                  className="text-xs font-semibold text-accent-blue hover:underline">
                  {/* 해외 태그의 이름은 영어 회사명이라 길다 — 심볼이 낫다 */}
                  #{t.market === "KR" && t.name ? t.name : t.symbol}
                </Link>
              ))}
            </div>
          )}

          {/* 아래 단추 — 아이콘과 숫자만. 누르는 자리는 손가락 크기(40px) */}
          <div className="flex items-center -ml-2 -mb-1.5">
            <button onClick={좋아요} aria-pressed={post.liked}
              aria-label={post.like_count > 0 ? `좋아요 ${post.like_count}` : "좋아요"}
              className={cn("flex items-center gap-1.5 min-h-[40px] min-w-[40px] px-2 rounded-full text-sm transition-colors",
                post.liked ? "text-accent-red" : "text-text-muted hover:text-accent-red")}>
              <Heart key={튐} size={17} className={cn(post.liked && "fill-accent-red", 튐 > 0 && "heart-pop")} />
              {post.like_count > 0 && <span className="num font-medium">{post.like_count}</span>}
            </button>
            <button onClick={() => onComments(post)}
              aria-label={post.comment_count > 0 ? `댓글 ${post.comment_count}` : "댓글"}
              className="flex items-center gap-1.5 min-h-[40px] min-w-[40px] px-2 rounded-full text-sm text-text-muted hover:text-accent-blue transition-colors">
              <MessageCircle size={17} />
              {post.comment_count > 0 && <span className="num font-medium">{post.comment_count}</span>}
            </button>
            <button onClick={() => onShare(post)} aria-label="공유"
              className="flex items-center justify-center min-h-[40px] min-w-[40px] px-2 rounded-full text-text-muted hover:text-text-primary transition-colors">
              <Share2 size={17} />
            </button>
            {/* 조회수는 있을 때만 — '0' 은 읽을 거리가 아니다 */}
            {조회수 > 0 && (
              <span className="ml-auto flex items-center gap-1 pr-0.5 text-xs text-text-dim" aria-label={`조회 ${조회수}`}>
                <Eye size={13} />
                <span className="num">{조회수}</span>
              </span>
            )}
          </div>
        </div>
      </div>
    </article>
  );
});

/** 글이 뜰 자리 — 목록과 같은 모양으로 잡아 두어 글이 들어올 때 덜컹이지 않는다 */
export function 목록뼈대() {
  return (
    <div aria-hidden className="-mx-3 md:mx-0 bg-bg-card border-y md:border border-border md:rounded-2xl divide-y divide-border">
      {[1, 2, 3, 4].map((i) => (
        <div key={i} className="px-4 py-4 flex gap-3 animate-pulse">
          <div className="w-10 h-10 rounded-full bg-bg-elevated flex-shrink-0" />
          <div className="flex-1 flex flex-col gap-2 pt-1">
            <div className="h-3 bg-bg-elevated rounded w-32" />
            <div className="h-2.5 bg-bg-elevated rounded w-full" />
            <div className="h-2.5 bg-bg-elevated rounded w-2/3" />
          </div>
        </div>
      ))}
    </div>
  );
}
