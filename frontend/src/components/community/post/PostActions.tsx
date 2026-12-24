/** 글 아래 단추 줄 — 좋아요 · 댓글 · 공유 · 조회 수. 아이콘과 숫자만, 신고는 ⋯ 메뉴에 있다. */
import { Eye, Heart, MessageCircle, Share2 } from "lucide-react";
import type { 글자료 } from "../types";

export function 글단추줄({ 글, 좋아요, 댓글쓰러, 공유하기 }: {
  글: 글자료;
  좋아요: () => void;
  /** 댓글 입력칸으로 */
  댓글쓰러: () => void;
  공유하기: () => void;
}) {
  return (
    <div className="flex items-center gap-1 py-2 border-t border-border/50">
      <button onClick={좋아요} aria-pressed={글.liked}
        aria-label={글.like_count > 0 ? `좋아요 ${글.like_count}` : "좋아요"}
        className={`flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm font-medium transition-all active:scale-95 ${
          글.liked ? "text-accent-red bg-accent-red/10" : "text-text-dim hover:text-accent-red hover:bg-accent-red/5"
        }`}>
        <Heart size={17} className={글.liked ? "fill-accent-red" : ""} />
        {글.like_count > 0 && <span className="num">{글.like_count}</span>}
      </button>
      <button onClick={댓글쓰러}
        aria-label={(글.comment_count ?? 0) > 0 ? `댓글 ${글.comment_count}` : "댓글"}
        className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm font-medium text-text-dim hover:text-accent-blue hover:bg-accent-blue/5 transition-all">
        <MessageCircle size={17} />
        {(글.comment_count ?? 0) > 0 && <span className="num">{글.comment_count}</span>}
      </button>
      <button onClick={공유하기} aria-label="공유"
        className="flex items-center justify-center px-3 py-2 rounded-xl text-sm text-text-dim hover:text-text-primary hover:bg-bg-elevated transition-all">
        <Share2 size={17} />
      </button>
      {(글.view_count ?? 0) > 0 && (
        <span className="ml-auto flex items-center gap-1 pr-1 text-xs text-text-dim" aria-label={`조회 ${글.view_count}`}>
          <Eye size={14} />
          <span className="num">{글.view_count}</span>
        </span>
      )}
    </div>
  );
}
