/**
 * 글 하나 — 피드 · 글 상세 · 댓글 창 · 종목 토론 · 내 글 모아 보기가 모두 이 모양을 쓴다.
 *
 * 화면마다 따로 그릴 때는 같은 글이 곳마다 다르게 보였다. 목록에서는 본문을 석 줄로 접고 포트폴리오를 색 띠로 줄이며,
 * 글을 연 화면(통째)에서는 다 펼친다. 나머지는 똑같다.
 */
import { lazy, memo, Suspense, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, Eye, Flag, Heart, Link2, MessageCircle, Pencil, Share2, Trash2 } from "lucide-react";
import Avatar from "@/components/community/Avatar";
import 글메뉴, { type 메뉴항목 } from "@/components/community/PostMenu";
import 종목칩, { 갈수있는태그, 태그이름 } from "@/components/community/StockChips";
import 포트폴리오띠 from "@/components/community/PortfolioStrip";
import { cn } from "@/components/ui";
import { useAuthStore } from "@/store/authStore";
import { timeAgo } from "@/utils/formatters";
import type { 글자료 } from "../types";
import type { 글일 } from "./usePostActions";
import 글사진들 from "./PostPhotos";
import 글투표 from "./PostPoll";

/* 원 그래프와 담기 창은 포트폴리오 글을 열 때만 받는다 — 피드가 처음 받는 양에 넣지 않는다 */
const 글포트폴리오 = lazy(() => import("./PostPortfolio"));

/** 글들을 올리는 판 — 휴대폰은 화면 끝까지(바깥 여백만큼 당긴다), 넓은 화면은 테두리 두른 판.
 *  둥근 모서리 밖은 clip 으로 자른다 — hidden 이면 판 안에서 아래에 붙어 따라오는 댓글 칸(sticky)이 안 붙는다 */
export const 글판 =
  "-mx-4 classic:-mx-3 md:mx-0 classic:md:mx-0 bg-bg-card border-y md:border border-border md:rounded-2xl md:overflow-clip divide-y divide-border";

const 단추 = "flex items-center gap-1.5 min-h-[40px] min-w-[40px] px-2 rounded-full text-sm transition-colors";

export default memo(function 글줄({ post, 일, onOpen, onComments, 통째 = false, 사진펼침 = false, 종목숨김 = false }: {
  post: 글자료;
  일: 글일;
  /** 글을 연다 — 이미 연 화면(통째)에서는 안 준다 */
  onOpen?: (글: 글자료) => void;
  /** 댓글 단추 — 목록에서는 댓글 창, 글을 연 화면에서는 입력칸으로 */
  onComments: (글: 글자료) => void;
  통째?: boolean;
  /** 여러 장인 사진을 자르지 않고 차례로 — 글 화면만. 댓글 창에서는 댓글이 멀리 밀린다 */
  사진펼침?: boolean;
  /** 그 종목의 화면에서는 종목 이름을 되풀이하지 않는다 */
  종목숨김?: boolean;
}) {
  const { isLoggedIn } = useAuthStore();
  /* 누를 때마다 하트가 톡 튀게 — 같은 글자(class)를 다시 붙이려면 key 를 바꿔야 애니메이션이 다시 돈다 */
  const [튐, set튐] = useState(0);
  const 포트폴리오글 = !!post.portfolio?.length;
  const 태그들 = 갈수있는태그(post.tags);
  const 조회수 = post.view_count ?? 0;

  const 메뉴: 메뉴항목[] = [
    ...(post.is_mine ? [{ 이름: "수정", 아이콘: Pencil, 누르면: () => 일.고치기(post) }] : []),
    { 이름: "링크 복사", 아이콘: Link2, 누르면: () => 일.복사(post) },
    ...(post.is_mine
      ? [{ 이름: "삭제", 아이콘: Trash2, 위험: true, 누르면: () => 일.지우기(post) }]
      : isLoggedIn ? [{ 이름: "신고", 아이콘: Flag, 위험: true, 누르면: () => 일.신고(post) }] : []),
  ];

  return (
    <article data-post-id={post.id}
      className={cn("px-4 py-3.5", onOpen && "cursor-pointer transition-colors hover:bg-bg-elevated/40 active:bg-bg-elevated/60")}
      onClick={onOpen && ((e) => {
        if ((e.target as HTMLElement).closest("button, a, input, textarea")) return;
        onOpen(post);
      })}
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
            {통째 && isLoggedIn && !post.is_mine && post.is_following !== undefined && (
              <button type="button" onClick={() => 일.팔로우(post)} aria-pressed={post.is_following}
                className={cn("flex-shrink-0 px-1 text-xs font-semibold transition-colors",
                  post.is_following ? "text-text-muted hover:text-accent-red" : "text-accent-blue hover:underline")}>
                {post.is_following ? "팔로잉" : "팔로우"}
              </button>
            )}
            <span className="ml-auto flex items-center gap-2 flex-shrink-0 pl-1">
              {/* 포트폴리오 글이 걸린 종목은 담긴 것 중 하나일 뿐이라(첫 종목) 그 이름을 내세우지 않는다 */}
              {포트폴리오글
                ? <span className="px-2 py-0.5 rounded-lg text-xs font-semibold bg-bg-elevated text-text-secondary">포트폴리오</span>
                : !종목숨김 && <종목칩 symbol={post.symbol} market={post.market} name={post.name} />}
              <글메뉴 항목들={메뉴} 이름="글 메뉴" />
            </span>
          </div>

          {post.title && (통째
            ? <h2 className="text-base font-bold text-text-primary leading-snug break-words">{post.title}</h2>
            : <p className="text-sm font-semibold text-text-primary break-words">{post.title}</p>)}

          {post.body && <본문 글={post.body} 통째={통째} />}

          {/* 넓은 화면(PC 의 종목 토론)에서 옆으로 늘어나지 않게 피드의 폭까지만 */}
          <div className="flex flex-col gap-1.5 max-w-2xl empty:hidden">
            <글사진들 주소들={post.images} 크게={일.사진} 통째={통째} 펼침={사진펼침} />

            {post.poll && <글투표 poll={post.poll} 고르기={(i) => 일.투표(post, i)} />}

            {포트폴리오글 && (통째
              ? (
                <Suspense fallback={<div className="h-[180px] rounded-xl bg-bg-elevated/40 animate-pulse" />}>
                  <글포트폴리오 items={post.portfolio!} 작성자={post.username} 수량공개={!!post.portfolio_amounts} />
                </Suspense>
              )
              : <포트폴리오띠 items={post.portfolio!} />)}
          </div>

          {/* 종목 태그 — 갈 수 있는 것만 링크로(종목주소). 태그는 글쓴이가 적은 글자라, 손으로 주소를 이으면 '/'·'?'
              가 섞인 태그가 엉뚱한 화면을 열었다 */}
          {태그들.length > 0 && (
            <div className="flex flex-wrap gap-x-1.5 gap-y-1">
              {태그들.map((t) => (
                <Link key={`${t.symbol}-${t.market}`} to={t.주소}
                  className="text-xs font-semibold text-accent-blue hover:underline">
                  #{태그이름(t)}
                </Link>
              ))}
            </div>
          )}

          {/* 아래 단추 — 아이콘과 숫자만. 누르는 자리는 손가락 크기(40px) */}
          <div className="flex items-center -ml-2 -mb-1.5">
            <button type="button" onClick={() => { if (isLoggedIn && !post.liked) set튐((n) => n + 1); 일.좋아요(post); }}
              aria-pressed={post.liked} aria-label={post.like_count > 0 ? `좋아요 ${post.like_count}` : "좋아요"}
              className={cn(단추, post.liked ? "text-accent-red" : "text-text-muted hover:text-accent-red")}>
              <Heart key={튐} size={17} className={cn(post.liked && "fill-accent-red", 튐 > 0 && "heart-pop")} />
              {post.like_count > 0 && <span className="num font-medium">{post.like_count}</span>}
            </button>
            <button type="button" onClick={() => onComments(post)}
              aria-label={post.comment_count > 0 ? `댓글 ${post.comment_count}` : "댓글"}
              className={cn(단추, "text-text-muted hover:text-accent-blue")}>
              <MessageCircle size={17} />
              {post.comment_count > 0 && <span className="num font-medium">{post.comment_count}</span>}
            </button>
            <button type="button" onClick={() => 일.저장(post)} aria-pressed={!!post.saved} aria-label="저장"
              className={cn(단추, "justify-center", post.saved ? "text-accent-blue" : "text-text-muted hover:text-accent-blue")}>
              <Bookmark size={17} className={cn(post.saved && "fill-accent-blue")} />
            </button>
            <button type="button" onClick={() => 일.공유(post)} aria-label="공유"
              className={cn(단추, "justify-center text-text-muted hover:text-text-primary")}>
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

/** 본문 — 목록에서는 석 줄까지. 접어 둘 때는 줄바꿈을 살리지 않는다(빈 줄이 석 줄 안에 들면 '…' 만 덩그러니 한 줄을
 *  차지했다). 펼치면 글쓴이가 나눈 문단 그대로 */
function 본문({ 글, 통째 }: { 글: string; 통째: boolean }) {
  const 칸 = useRef<HTMLParagraphElement>(null);
  const [펼침, set펼침] = useState(false);
  const [넘침, set넘침] = useState(글.length > 120);
  /* 정말로 잘렸는지는 그려 봐야 안다 — 글자 수로만 보면 좁은 화면에서 석 줄을 넘긴 글에 '더 보기' 가 없었다 */
  useLayoutEffect(() => {
    const el = 칸.current;
    if (!통째 && !펼침 && el?.clientHeight) set넘침(el.scrollHeight > el.clientHeight + 1);
  }, [글, 통째, 펼침]);
  return (
    <div>
      <p ref={칸} className={cn("text-sm text-text-secondary leading-relaxed break-words",
        통째 || 펼침 ? "whitespace-pre-line" : "line-clamp-3")}>
        {글}
      </p>
      {!통째 && (넘침 || 펼침) && (
        <button type="button" onClick={() => set펼침((v) => !v)}
          className="text-xs font-semibold text-text-muted hover:text-text-primary mt-0.5">
          {펼침 ? "접기" : "더 보기"}
        </button>
      )}
    </div>
  );
}

/** 글이 뜰 자리 — 목록과 같은 모양으로 잡아 두어 글이 들어올 때 덜컹이지 않는다 */
export function 목록뼈대({ 줄 = 4 }: { 줄?: number }) {
  return (
    <div aria-hidden className={글판}>
      {Array.from({ length: 줄 }, (_, i) => (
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
