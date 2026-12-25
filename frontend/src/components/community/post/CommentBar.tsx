/** 글 화면의 댓글 입력줄 — 화면 아래에 붙는다. 휴대폰은 아래 탭 바로 위(자판이 올라오면 자판 바로 위), PC 는 본문 끝에. */
import type { RefObject } from "react";
import { cn } from "@/components/ui";
import { use자판높이 } from "@/hooks/useSheet";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 새댓글칸 } from "./CommentInput";
import type { 댓글일 } from "./useComments";

export function 댓글입력줄({ 일, 칸 }: { 일: 댓글일; 칸: RefObject<HTMLTextAreaElement> }) {
  const 넓음 = use넓은화면();
  const 자판 = use자판높이(!넓음);
  return (
    <>
      <div data-comment-bar=""
        className={cn("z-30 bg-bg-card/95 backdrop-blur-md border-t border-border",
          넓음 ? "sticky bottom-0 md:border-x md:rounded-t-2xl" : "fixed inset-x-0")}
        style={넓음 ? undefined : { bottom: 자판 > 0 ? 자판 : "calc(3.5rem + env(safe-area-inset-bottom))" }}>
        <div className="max-w-2xl mx-auto px-3 sm:px-4 py-2.5">
          <새댓글칸 일={일} 칸={칸} />
        </div>
      </div>
      {/* 휴대폰 — 입력줄(fixed)에 가리지 않게 마지막 댓글 아래를 그만큼 비운다 */}
      {!넓음 && <div aria-hidden className="h-16" />}
    </>
  );
}
