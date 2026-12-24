/** 댓글 목록 — 머리(개수, 최신순·인기순)와 댓글들. */
import { useMyProfile } from "@/hooks/useMyProfile";
import { useAuthStore } from "@/store/authStore";
import type { 글자료, 댓글자료 } from "../types";
import { CommentItem } from "./Comments";

export type 댓글순서 = "latest" | "popular";

export function 댓글목록({ 글, comments, 받는중, 순서, 순서바꾸기, commentsKey }: {
  글: 글자료;
  comments: 댓글자료[];
  받는중: boolean;
  순서: 댓글순서;
  순서바꾸기: (순서: 댓글순서) => void;
  commentsKey: unknown[];
}) {
  const { isLoggedIn, userId } = useAuthStore();
  const uid = userId ?? undefined;
  const 나 = useMyProfile();
  return (
    <div className="flex flex-col gap-5 border-t border-border/50 pt-4">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold text-text-primary">
          댓글 {(글.comment_count ?? 0) > 0 ? 글.comment_count : ""}
        </p>
        <div className="flex items-center gap-0.5 bg-bg-elevated rounded-lg p-0.5">
          {(["latest", "popular"] as const).map(s => (
            <button key={s} onClick={() => 순서바꾸기(s)} aria-pressed={순서 === s}
              className={`text-2xs px-2.5 py-1 rounded-lg transition-all font-medium ${
                순서 === s ? "bg-select-pill text-select-ink shadow-card classic:bg-bg-card" : "text-text-dim hover:text-text-secondary"
              }`}>
              {s === "latest" ? "최신순" : "인기순"}
            </button>
          ))}
        </div>
      </div>

      {받는중 ? (
        <div className="flex justify-center py-6">
          <div className="w-5 h-5 rounded-full border-2 border-accent-blue border-t-transparent animate-spin" />
        </div>
      ) : comments.length > 0 ? (
        comments.map(c => (
          <CommentItem key={c.id} comment={c} postId={글.id} uid={uid}
            isLoggedIn={isLoggedIn} queryKey={commentsKey} 나={나} />
        ))
      ) : (
        <p className="text-sm text-text-dim text-center py-6">첫 댓글을 남겨보세요</p>
      )}
    </div>
  );
}
