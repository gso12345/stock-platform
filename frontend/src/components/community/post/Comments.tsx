/** 글 화면의 댓글과 답글 한 줄. */
import { useState } from "react";
import { Link } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Heart, Send, Trash2, PenLine, Pencil, Flag } from "lucide-react";
import { communityApi } from "@/api/stocks";
import AvatarComponent from "@/components/community/Avatar";
import 글메뉴, { type 메뉴항목 } from "@/components/community/PostMenu";
import 신고창, { 신고보내기 } from "@/components/community/ReportModal";
import { COMMENT_MAX } from "@/constants/community";
import { use확인, use알림 } from "@/hooks/useDialogs";
import { timeAgo } from "@/utils/formatters";
import { use좋아요 } from "@/hooks/useLike";

export interface Comment {
  id: number; parent_id: number | null; user_id: number; username: string;
  avatar_color: number; avatar_url?: string | null; content: string;
  like_count: number; liked: boolean; created_at: string; is_mine: boolean; replies: Comment[];
}

/** 서버가 답하기 전에 얹어 두는 내 댓글의 모습 — 닉네임·색·사진으로(로그인 아이디가 아니라) */
type 내모습 = { displayName: string; avatarColor: number; avatarUrl: string | null };

/** 댓글·답글 하나의 ⋯ 메뉴 — 내 것이면 수정·삭제, 남의 것이면(로그인했을 때) 신고 */
function 댓글메뉴항목(내것: boolean, 로그인: boolean, 고치기: () => void, 지우기: () => void, 신고: () => void): 메뉴항목[] {
  if (내것) return [
    { 이름: "수정", 아이콘: Pencil, 누르면: 고치기 },
    { 이름: "삭제", 아이콘: Trash2, 위험: true, 누르면: 지우기 },
  ];
  return 로그인 ? [{ 이름: "신고", 아이콘: Flag, 위험: true, 누르면: 신고 }] : [];
}

function ReplyItem({ reply, uid, isLoggedIn, queryKey }: {
  reply: Comment; postId: number; uid?: number; isLoggedIn: boolean; queryKey: any[];
}) {
  const { 묻기, 화면: 확인화면 } = use확인();
  const { 보이기, 화면: 알림화면 } = use알림();
  const qc = useQueryClient();
  const { 눌림: liked, 수: likeCount, 누르기: handleLike } = use좋아요(
    reply.liked, reply.like_count, () => communityApi.toggleCommentLike(reply.id));
  const [isEditing, setIsEditing] = useState(false);
  const [editText, setEditText] = useState("");
  const [saving, setSaving] = useState(false);
  const [신고중, set신고중] = useState(false);

  const handleDelete = () => 묻기({
    title: "답글을 삭제할까요?",
    message: "지운 답글은 되돌릴 수 없습니다.",
    대상: reply.content?.slice(0, 40),
    onConfirm: async () => {
      try {
        await communityApi.deleteComment(reply.id);
        qc.invalidateQueries({ queryKey });
      } catch { 보이기("삭제하지 못했습니다", "error"); }
    },
  });

  const startEdit = () => { setEditText(reply.content); setIsEditing(true); };

  const saveEdit = async () => {
    const txt = editText.trim();
    if (!txt || saving) return;
    setSaving(true);
    try {
      await communityApi.updateComment(reply.id, txt);
      qc.setQueryData<Comment[]>(queryKey, (prev) =>
        (prev ?? []).map(c => ({
          ...c,
          replies: c.replies.map(r => r.id === reply.id ? { ...r, content: txt } : r),
        }))
      );
      setIsEditing(false);
    } catch {} finally { setSaving(false); }
  };

  const 내것 = uid != null && reply.user_id === uid;
  return (
    <>
    <div className="flex gap-2">
      <AvatarComponent username={reply.username} colorIndex={reply.avatar_color} avatarUrl={reply.avatar_url}
        userId={reply.user_id} isMine={내것} size="sm" />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5 mb-0.5 min-w-0">
          <Link to={내것 ? "/mypage" : `/profile/${reply.user_id}`}
            className="text-xs font-semibold text-text-primary hover:text-accent-blue transition-colors truncate">
            {reply.username}
          </Link>
          <span className="text-2xs text-text-dim flex-shrink-0">· {timeAgo(reply.created_at)}</span>
          {!isEditing && (
            <span className="ml-auto">
              <글메뉴 이름="답글 메뉴" 크기={14}
                항목들={댓글메뉴항목(reply.is_mine, isLoggedIn, startEdit, handleDelete, () => set신고중(true))} />
            </span>
          )}
        </div>
        {isEditing ? (
          <div className="flex flex-col gap-1.5 mt-1">
            <textarea autoFocus value={editText} rows={2} aria-label="답글 고치기"
              onChange={e => setEditText(e.target.value)}
              className="w-full bg-bg-elevated border border-accent-blue/50 rounded-xl px-3 py-2 text-sm text-text-secondary focus:outline-none resize-none" />
            <div className="flex gap-2">
              <button onClick={saveEdit} disabled={saving}
                className="text-xs px-2.5 py-1 bg-accent-blue text-white rounded-lg disabled:opacity-50">{saving ? "저장 중" : "저장"}</button>
              <button onClick={() => setIsEditing(false)} className="text-xs px-2.5 py-1 text-text-dim hover:text-text-primary border border-border rounded-lg">취소</button>
            </div>
          </div>
        ) : (
          <p className="text-sm text-text-secondary leading-relaxed whitespace-pre-wrap break-words">{reply.content}</p>
        )}
        {!isEditing && (
          <div className="flex items-center gap-3 mt-1.5">
            <button onClick={handleLike} aria-pressed={liked} aria-label={likeCount > 0 ? `좋아요 ${likeCount}` : "좋아요"}
              className={`flex items-center gap-1 text-xs transition-all active:scale-90 ${liked ? "text-accent-red" : "text-text-dim hover:text-accent-red"}`}>
              <Heart size={11} className={liked ? "fill-accent-red" : ""} />
              {likeCount > 0 && <span className={liked ? "font-semibold" : ""}>{likeCount}</span>}
            </button>
          </div>
        )}
      </div>
    </div>
    {신고중 && (
      <신고창 무엇="댓글" 대상={reply.content?.slice(0, 60)} 닫기={() => set신고중(false)}
        보내기={(사유) => 신고보내기(() => communityApi.reportComment(reply.id, 사유), "댓글", 보이기)} />
    )}
    {확인화면}
    {알림화면}
    </>
  );
}

export function CommentItem({ comment, postId, uid, isLoggedIn, queryKey, 나 }: {
  comment: Comment; postId: number; uid?: number; isLoggedIn: boolean; queryKey: any[]; 나: 내모습;
}) {
  const { 묻기, 화면: 확인화면 } = use확인();
  const { 보이기, 화면: 알림화면 } = use알림();
  const qc = useQueryClient();
  const { 눌림: liked, 수: likeCount, 누르기: handleLike } = use좋아요(
    comment.liked, comment.like_count, () => communityApi.toggleCommentLike(comment.id));
  const [showReply, setShowReply] = useState(false);
  const [replyText, setReplyText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [editText, setEditText] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [신고중, set신고중] = useState(false);

  const handleDelete = () => 묻기({
    title: "댓글을 삭제할까요?",
    message: "지운 댓글은 되돌릴 수 없습니다. 달린 답글도 함께 사라집니다.",
    대상: comment.content?.slice(0, 40),
    onConfirm: async () => {
      try {
        await communityApi.deleteComment(comment.id);
        qc.invalidateQueries({ queryKey });
      } catch { 보이기("삭제하지 못했습니다", "error"); }
    },
  });

  const startEdit = () => { setEditText(comment.content); setIsEditing(true); };

  const saveEdit = async () => {
    const txt = editText.trim();
    if (!txt || savingEdit) return;
    setSavingEdit(true);
    try {
      await communityApi.updateComment(comment.id, txt);
      qc.setQueryData<Comment[]>(queryKey, (prev) =>
        (prev ?? []).map(c => c.id === comment.id ? { ...c, content: txt } : c)
      );
      setIsEditing(false);
    } catch {} finally { setSavingEdit(false); }
  };

  const submitReply = async () => {
    const txt = replyText.trim();
    if (!txt || submitting) return;
    setSubmitting(true);
    setReplyText("");
    setShowReply(false);
    const tempId = -Date.now();
    qc.setQueryData<Comment[]>(queryKey, (prev) =>
      (prev ?? []).map(c => c.id === comment.id
        ? { ...c, replies: [...c.replies, {
            id: tempId, post_id: postId, parent_id: comment.id,
            user_id: uid ?? 0, username: 나.displayName, avatar_color: 나.avatarColor, avatar_url: 나.avatarUrl,
            content: txt, like_count: 0, liked: false, is_mine: true,
            created_at: new Date().toISOString(), replies: [],
          }] }
        : c
      )
    );
    try {
      await communityApi.createComment(postId, txt, comment.id);
      qc.invalidateQueries({ queryKey });
    } catch {
      qc.setQueryData<Comment[]>(queryKey, (prev) =>
        (prev ?? []).map(c => c.id === comment.id
          ? { ...c, replies: c.replies.filter(r => r.id !== tempId) }
          : c
        )
      );
      setReplyText(txt);
      setShowReply(true);
    } finally {
      setSubmitting(false);
    }
  };

  const 내것 = uid != null && comment.user_id === uid;
  return (
    <>
    <div className="flex gap-3">
      <AvatarComponent username={comment.username} colorIndex={comment.avatar_color} avatarUrl={comment.avatar_url}
        userId={comment.user_id} isMine={내것} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5 mb-0.5 min-w-0">
          <Link to={내것 ? "/mypage" : `/profile/${comment.user_id}`}
            className="text-sm font-semibold text-text-primary hover:text-accent-blue transition-colors truncate">
            {comment.username}
          </Link>
          <span className="text-2xs text-text-dim flex-shrink-0">· {timeAgo(comment.created_at)}</span>
          {!isEditing && (
            <span className="ml-auto">
              <글메뉴 이름="댓글 메뉴" 크기={16}
                항목들={댓글메뉴항목(comment.is_mine, isLoggedIn, startEdit, handleDelete, () => set신고중(true))} />
            </span>
          )}
        </div>
        {isEditing ? (
          <div className="flex flex-col gap-1.5 mt-1 mb-2">
            <textarea autoFocus value={editText} rows={3} aria-label="댓글 고치기"
              onChange={e => setEditText(e.target.value)}
              className="w-full bg-bg-elevated border border-accent-blue/50 rounded-xl px-3 py-2 text-sm text-text-secondary focus:outline-none resize-none" />
            <div className="flex gap-2">
              <button onClick={saveEdit} disabled={savingEdit}
                className="text-xs px-2.5 py-1 bg-accent-blue text-white rounded-lg disabled:opacity-50">{savingEdit ? "저장 중" : "저장"}</button>
              <button onClick={() => setIsEditing(false)} className="text-xs px-2.5 py-1 text-text-dim hover:text-text-primary border border-border rounded-lg">취소</button>
            </div>
          </div>
        ) : (
          <p className="text-sm text-text-secondary leading-relaxed whitespace-pre-wrap break-words mb-1.5">{comment.content}</p>
        )}
        {!isEditing && (
          <div className="flex items-center gap-4">
            <button onClick={handleLike} aria-pressed={liked} aria-label={likeCount > 0 ? `좋아요 ${likeCount}` : "좋아요"}
              className={`flex items-center gap-1 text-xs transition-all active:scale-90 ${liked ? "text-accent-red" : "text-text-dim hover:text-accent-red"}`}>
              <Heart size={11} className={liked ? "fill-accent-red" : ""} />
              {likeCount > 0 && <span className={liked ? "font-semibold" : ""}>{likeCount}</span>}
            </button>
            {isLoggedIn && (
              <button onClick={() => setShowReply(v => !v)}
                className="text-xs text-text-dim hover:text-accent-blue transition-colors">답글</button>
            )}
          </div>
        )}
        {showReply && (
          <div className="mt-2 flex items-end gap-2">
            <div className="flex-1 flex items-end gap-2 bg-bg-elevated border border-border rounded-[22px] px-3.5 py-2 focus-within:border-accent-blue/50 transition-colors">
              <textarea autoFocus value={replyText} rows={1} aria-label="답글 쓰기"
                onChange={e => {
                  setReplyText(e.target.value);
                  e.target.style.height = "auto";
                  e.target.style.height = Math.min(e.target.scrollHeight, 80) + "px";
                }}
                onKeyDown={e => e.key === "Enter" && !e.shiftKey && (e.preventDefault(), submitReply())}
                placeholder="답글을 입력하세요..." maxLength={COMMENT_MAX}
                className="flex-1 bg-transparent text-sm text-text-primary placeholder:text-text-dim focus:outline-none resize-none overflow-hidden leading-relaxed min-h-[20px]" />
              <button onClick={submitReply} disabled={submitting} aria-label="답글 올리기"
                className="shrink-0 mb-0.5 transition-all active:scale-90">
                {replyText.trim()
                  ? <Send size={14} className={`text-accent-blue ${submitting ? "opacity-40" : ""}`} />
                  : <PenLine size={14} className="text-text-dim" />}
              </button>
            </div>
          </div>
        )}
        {comment.replies.length > 0 && (
          <div className="mt-3 flex flex-col gap-3 pl-3 border-l-2 border-border/50">
            {comment.replies.map(r => (
              <ReplyItem key={r.id} reply={r} postId={postId} uid={uid}
                isLoggedIn={isLoggedIn} queryKey={queryKey} />
            ))}
          </div>
        )}
      </div>
    </div>
    {신고중 && (
      <신고창 무엇="댓글" 대상={comment.content?.slice(0, 60)} 닫기={() => set신고중(false)}
        보내기={(사유) => 신고보내기(() => communityApi.reportComment(comment.id, 사유), "댓글", 보이기)} />
    )}
    {확인화면}
    {알림화면}
    </>
  );
}
