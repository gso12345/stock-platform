/** 댓글 입력칸 — 화면 아래에 붙는다. 휴대폰은 아래 탭 바로 위(자판이 올라오면 자판 바로 위), PC 는 본문 끝에. */
import { useCallback, useState, type RefObject } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { PenLine, Send } from "lucide-react";
import { communityApi } from "@/api/stocks";
import AvatarComponent from "@/components/community/Avatar";
import { cn } from "@/components/ui";
import { BODY_MAX } from "@/constants/community";
import { useMyProfile } from "@/hooks/useMyProfile";
import { use자판높이 } from "@/hooks/useSheet";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { useAuthStore } from "@/store/authStore";
import type { 글자료, 댓글자료 } from "../types";

export function 댓글입력칸({ 글, 입력칸, commentsKey, 댓글다시받기, 댓글수바꾸기 }: {
  글: 글자료;
  /** 글 아래 '댓글' 단추가 여기로 초점을 옮긴다 */
  입력칸: RefObject<HTMLTextAreaElement>;
  commentsKey: unknown[];
  댓글다시받기: () => void;
  댓글수바꾸기: (수: number) => void;
}) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { isLoggedIn, userId } = useAuthStore();
  const uid = userId ?? undefined;
  const 나 = useMyProfile();
  /* 댓글 입력칸 자리 — 휴대폰은 화면 아래(아래 탭 바로 위, 자판이 올라오면 자판 바로 위), PC 는 본문 끝에 붙어
     따라 내려온다(sticky) */
  const 넓음 = use넓은화면();
  const 자판 = use자판높이(!넓음);

  const [commentText, setCommentText] = useState("");
  const [submittingComment, setSubmittingComment] = useState(false);

  const autoResize = useCallback((el: HTMLTextAreaElement | null) => {
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 120) + "px";
  }, []);

  const 보내기 = async () => {
    const txt = commentText.trim();
    if (!txt || submittingComment) return;
    setSubmittingComment(true);
    setCommentText("");
    if (입력칸.current) { 입력칸.current.style.height = "auto"; }
    const tempId = -Date.now();
    qc.setQueryData<댓글자료[]>(commentsKey, (prev) => [
      ...(prev ?? []),
      { id: tempId, post_id: 글.id, parent_id: null, user_id: uid ?? 0,
        username: 나.displayName, avatar_color: 나.avatarColor, avatar_url: 나.avatarUrl, content: txt, like_count: 0,
        liked: false, is_mine: true, created_at: new Date().toISOString(), replies: [] },
    ]);
    댓글수바꾸기((글.comment_count ?? 0) + 1);
    try {
      await communityApi.createComment(글.id, txt);
      댓글다시받기();
    } catch {
      qc.setQueryData<댓글자료[]>(commentsKey, (prev) => (prev ?? []).filter(c => c.id !== tempId));
      setCommentText(txt);
      댓글수바꾸기(글.comment_count);
    } finally {
      setSubmittingComment(false);
    }
  };

  return (
    <>
      <div data-comment-bar=""
        className={cn("z-30 bg-bg-card/95 backdrop-blur-md border-t border-border",
          넓음 ? "sticky bottom-0" : "fixed inset-x-0")}
        style={넓음 ? undefined : { bottom: 자판 > 0 ? 자판 : "calc(3.5rem + env(safe-area-inset-bottom))" }}>
        <div className="max-w-2xl mx-auto px-3 sm:px-4 py-2.5">
          {isLoggedIn ? (
            <div className="flex items-end gap-2.5">
              <div className="pb-0.5">
                <AvatarComponent username={나.displayName} colorIndex={나.avatarColor} avatarUrl={나.avatarUrl} size="md" />
              </div>
              <div className="flex-1 flex items-end gap-2 bg-bg-elevated border border-border rounded-[22px] px-3.5 py-2 focus-within:border-accent-blue/50 transition-colors">
                <textarea ref={입력칸} value={commentText} aria-label="댓글 쓰기"
                  rows={1}
                  onChange={e => { setCommentText(e.target.value); autoResize(e.target); }}
                  onKeyDown={e => (e.ctrlKey || e.metaKey) && e.key === "Enter" && (e.preventDefault(), 보내기())}
                  placeholder="댓글을 입력하세요..."
                  maxLength={BODY_MAX}
                  className="flex-1 bg-transparent text-sm text-text-primary placeholder:text-text-dim focus:outline-none resize-none overflow-hidden leading-relaxed min-h-[20px]" />
                <button onClick={보내기} disabled={submittingComment || !commentText.trim()} aria-label="댓글 올리기"
                  className="shrink-0 mb-0.5 transition-all active:scale-90 disabled:opacity-40">
                  <Send size={16} className={commentText.trim() ? "text-accent-blue" : "text-text-dim"} />
                </button>
              </div>
            </div>
          ) : (
            <button onClick={() => navigate("/login")}
              className="w-full flex items-center gap-3 bg-bg-elevated border border-border rounded-[22px] px-4 py-2.5 hover:border-accent-blue/40 transition-colors">
              <PenLine size={13} className="text-text-dim shrink-0" />
              <span className="text-sm text-text-dim">로그인 후 댓글 작성</span>
            </button>
          )}
        </div>
      </div>
      {/* 휴대폰 — 입력칸(fixed)에 가리지 않게 마지막 댓글 아래를 그만큼 비운다 */}
      {!넓음 && <div aria-hidden className="h-16" />}
    </>
  );
}
