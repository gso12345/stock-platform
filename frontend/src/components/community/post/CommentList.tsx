/** 댓글 목록 — 머리(수, 등록순·인기순)와 댓글·답글들. */
import { memo, useState } from "react";
import { Link } from "react-router-dom";
import { Flag, Heart, Pencil, Trash2 } from "lucide-react";
import Avatar from "@/components/community/Avatar";
import 글메뉴, { type 메뉴항목 } from "@/components/community/PostMenu";
import { cn, InlineSpinner, 못불러옴 } from "@/components/ui";
import { useAuthStore } from "@/store/authStore";
import { timeAgo } from "@/utils/formatters";
import type { 댓글자료 } from "../types";
import { 댓글쓰기칸 } from "./CommentInput";
import { 댓글수, type 댓글일, type use댓글 } from "./useComments";

export function 댓글목록({ 댓글: { 목록, 받는중, 못받음, 다시, 일 } }: { 댓글: ReturnType<typeof use댓글> }) {
  /* 인기순 — 고른 때의 차례를 들고 있는다. 좋아요를 누를 때마다 다시 줄 세우면 누르던 댓글이 손가락 밑에서 달아난다 */
  const [인기차례, set인기차례] = useState<number[] | null>(null);
  const 몇째 = (c: 댓글자료) => {
    const i = 인기차례?.indexOf(c.id) ?? -1;
    return i < 0 ? 목록.length : i;                 // 고른 뒤에 달린 댓글은 맨 끝에
  };
  const 보일것 = 인기차례 ? [...목록].sort((a, b) => 몇째(a) - 몇째(b)) : 목록;
  const 순서들 = [
    { 이름: "등록순", 켜짐: !인기차례, 고르기: () => set인기차례(null) },
    {
      이름: "인기순", 켜짐: !!인기차례,
      고르기: () => set인기차례([...목록].sort((a, b) => b.like_count - a.like_count).map((c) => c.id)),
    },
  ];
  const 수 = 댓글수(목록);

  return (
    <section aria-label="댓글" className="px-4 py-4 flex flex-col gap-4">
      <div className="flex items-center justify-between min-h-[26px]">
        <h2 className="text-sm font-semibold text-text-primary">댓글 {수 > 0 && <span className="num">{수}</span>}</h2>
        {목록.length > 1 && (
          <div role="group" aria-label="댓글 순서" className="flex items-center gap-0.5 bg-bg-elevated rounded-lg p-0.5">
            {순서들.map(({ 이름, 켜짐, 고르기 }) => (
              <button key={이름} type="button" onClick={고르기} aria-pressed={켜짐}
                className={cn("text-2xs px-2.5 py-1 rounded-lg transition-all font-medium",
                  켜짐 ? "bg-select-pill text-select-ink shadow-card classic:bg-bg-card" : "text-text-dim hover:text-text-secondary")}>
                {이름}
              </button>
            ))}
          </div>
        )}
      </div>

      {받는중 ? <div className="flex justify-center py-6"><InlineSpinner /></div>
        : 못받음 ? <못불러옴 사유={못받음} 다시={() => 다시()} compact />
          : 보일것.length > 0 ? 보일것.map((c) => <댓글줄 key={c.id} 댓글={c} 일={일} />)
            : <p className="text-sm text-text-dim text-center py-6">첫 댓글을 남겨보세요</p>}
    </section>
  );
}

/** 댓글 하나 — 답글도 같은 모양이고 사진만 작다 */
const 댓글줄 = memo(function 댓글줄({ 댓글: c, 일 }: { 댓글: 댓글자료; 일: 댓글일 }) {
  const { isLoggedIn } = useAuthStore();
  const [고치는중, set고치는중] = useState(false);
  const [답하는중, set답하는중] = useState(false);
  const 답글 = c.parent_id !== null;
  const 무엇 = 답글 ? "답글" : "댓글";
  /* 서버가 아직 받지 않은 내 댓글 — 고치거나 좋아요를 누를 번호가 없다 */
  const 보내는중 = c.id < 0;

  const 메뉴: 메뉴항목[] = c.is_mine
    ? [
      { 이름: "수정", 아이콘: Pencil, 누르면: () => set고치는중(true) },
      { 이름: "삭제", 아이콘: Trash2, 위험: true, 누르면: () => 일.지우기(c) },
    ]
    : isLoggedIn ? [{ 이름: "신고", 아이콘: Flag, 위험: true, 누르면: () => 일.신고(c) }] : [];

  return (
    <div data-comment-id={c.id} className={cn("flex gap-2.5", 보내는중 && "opacity-60")}>
      <Avatar username={c.username} colorIndex={c.avatar_color} avatarUrl={c.avatar_url}
        userId={c.user_id} isMine={c.is_mine} size={답글 ? "sm" : "md"} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5 min-w-0">
          <Link to={c.is_mine ? "/mypage" : `/profile/${c.user_id}`}
            className="text-sm font-semibold text-text-primary hover:text-accent-blue transition-colors truncate">
            {c.username}
          </Link>
          <span className="text-xs text-text-dim flex-shrink-0">· {timeAgo(c.created_at)}</span>
          {!고치는중 && !보내는중 && <span className="ml-auto"><글메뉴 이름={`${무엇} 메뉴`} 항목들={메뉴} /></span>}
        </div>

        {고치는중 ? (
          <div className="mt-1 flex">
            <댓글쓰기칸 이름={`${무엇} 고치기`} 단추이름="저장" 안내="내용" 처음={c.content} 바로쓰기 비우기={false}
              보내기={(글) => 일.고치기(c, 글)} 닫기={() => set고치는중(false)} />
          </div>
        ) : (
          <>
            <p className="text-sm text-text-secondary leading-relaxed whitespace-pre-wrap break-words">{c.content}</p>
            {!보내는중 && (
              <div className="flex items-center gap-1 -ml-1.5">
                <button type="button" onClick={() => 일.좋아요(c)} aria-pressed={c.liked}
                  aria-label={c.like_count > 0 ? `좋아요 ${c.like_count}` : "좋아요"}
                  className={cn("flex items-center gap-1 min-h-[32px] px-1.5 text-xs transition-all active:scale-90",
                    c.liked ? "text-accent-red" : "text-text-dim hover:text-accent-red")}>
                  <Heart size={13} className={cn(c.liked && "fill-accent-red")} />
                  {c.like_count > 0 && <span className="num font-medium">{c.like_count}</span>}
                </button>
                {isLoggedIn && (
                  <button type="button" onClick={() => set답하는중((v) => !v)} aria-expanded={답하는중}
                    className="min-h-[32px] px-1.5 text-xs text-text-dim hover:text-accent-blue transition-colors">답글</button>
                )}
              </div>
            )}
          </>
        )}

        {답하는중 && (
          /* 답글에 답하면 누구에게 하는 말인지 이름을 앞에 적어 둔다 — 서버가 그 사람에게 알린다 */
          <div className="mt-1 flex">
            <댓글쓰기칸 이름="답글 쓰기" 단추이름="답글 올리기" 안내="답글을 입력하세요" 처음={답글 ? `@${c.username} ` : ""}
              바로쓰기 보내기={(글) => 일.쓰기(글, c)} 닫기={() => set답하는중(false)} />
          </div>
        )}

        {c.replies.length > 0 && (
          <div className="mt-2 flex flex-col gap-3 pl-3 border-l-2 border-border/50">
            {c.replies.map((r) => <댓글줄 key={r.id} 댓글={r} 일={일} />)}
          </div>
        )}
      </div>
    </div>
  );
});
