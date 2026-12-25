/**
 * 댓글 창 — 목록에서 댓글 단추를 누르면 그 자리에서 글과 댓글을 본다. 휴대폰은 아래에서 올라온다.
 *
 * 새 화면으로 넘어가지 않는다. 피드를 훑다가 댓글만 확인하고 돌아오는 일이 대부분인데, 화면을 갈아타면 흐름이 끊긴다.
 * 글에 하는 일(일)은 목록의 것을 그대로 받아 쓴다 — 여기서 누른 좋아요가 뒤의 목록에도 있다.
 */
import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import type { 글자료 } from "../types";
import { 새댓글칸 } from "./CommentInput";
import { 댓글목록 } from "./CommentList";
import 글줄 from "./PostRow";
import { use댓글 } from "./useComments";
import type { 글일 } from "./usePostActions";

export default function 댓글창({ 글, 일, 위에창, 닫기 }: {
  글: 글자료;
  일: 글일;
  /** 확인·신고·사진·고치기 창이 이 위에 떠 있나 — 그때 Esc 는 그 창의 것이다 */
  위에창: boolean;
  닫기: () => void;
}) {
  const 댓글 = use댓글(글.id);
  const 칸 = useRef<HTMLTextAreaElement>(null);
  const 막음 = 위에창 || 댓글.창열림;

  useEffect(() => {
    const 원래 = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = 원래; };
  }, []);
  useEffect(() => {
    const 키 = (e: KeyboardEvent) => { if (e.key === "Escape" && !막음) 닫기(); };
    window.addEventListener("keydown", 키);
    return () => window.removeEventListener("keydown", 키);
  }, [닫기, 막음]);

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center sm:p-4">
        <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={닫기} />
        <div role="dialog" aria-modal="true" aria-label="댓글"
          className="relative z-10 w-full sm:max-w-2xl max-h-[92dvh] sm:max-h-[85dvh] bg-bg-card border border-border rounded-t-3xl sm:rounded-3xl flex flex-col shadow-modal animate-in slide-in-from-bottom-4 sm:zoom-in-95 duration-200">
          <div className="shrink-0 flex items-center justify-between pl-4 pr-2 h-12 border-b border-border">
            <h2 className="text-sm font-bold text-text-primary">댓글</h2>
            <button type="button" onClick={닫기} aria-label="닫기"
              className="p-2 rounded-full text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
              <X size={18} />
            </button>
          </div>
          <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain divide-y divide-border">
            <글줄 post={글} 일={일} onComments={() => 칸.current?.focus()} 통째 />
            <댓글목록 댓글={댓글} />
          </div>
          <div className="shrink-0 px-4 py-3 border-t border-border pb-[calc(0.75rem+env(safe-area-inset-bottom))]">
            <새댓글칸 일={댓글.일} 칸={칸} />
          </div>
        </div>
      </div>
      {댓글.창들}
    </>
  );
}
