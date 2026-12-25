/** 댓글을 쓰는 칸 — 새 댓글·답글·고치기, 글 화면과 댓글 창이 모두 이것을 쓴다. */
import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import { useNavigate } from "react-router-dom";
import { PenLine, Send } from "lucide-react";
import Avatar from "@/components/community/Avatar";
import { cn } from "@/components/ui";
import { COMMENT_MAX } from "@/constants/community";
import { useMyProfile } from "@/hooks/useMyProfile";
import { useAuthStore } from "@/store/authStore";
import { 요청실패말 } from "@/utils/errors";
import type { 댓글일 } from "./useComments";

/** 이만큼 남았을 때부터 글자 수를 보여 준다 */
const 알릴때 = 100;
/** 칸은 이 높이(px)까지 자라고, 더 길면 안에서 굴린다 */
const 가장높이 = 120;

/** 손가락으로 쓰는 기기에서는 엔터가 줄바꿈이다(메신저 앱과 같다) — 올리기는 단추로 */
const 손가락으로쓰나 = () => typeof window.matchMedia === "function" && !!window.matchMedia("(pointer: coarse)")?.matches;

export function 댓글쓰기칸({ 이름, 단추이름, 안내, 처음 = "", 보내기, 닫기, 칸, 바로쓰기 = false, 비우기 = true }: {
  이름: string;
  단추이름: string;
  안내: string;
  처음?: string;
  /** 실패하면 던진다 — 쓴 글을 되살리고 까닭을 보여 준다 */
  보내기: (글: string) => Promise<void>;
  /** 답글·고치기 — 취소하거나 다 보내면 부른다 */
  닫기?: () => void;
  /** 글 아래 '댓글' 단추가 여기로 초점을 옮긴다 */
  칸?: RefObject<HTMLTextAreaElement>;
  바로쓰기?: boolean;
  /** 보내는 동안 칸을 비운다(새 댓글은 목록에 바로 얹히니까). 고칠 때는 끈다 */
  비우기?: boolean;
}) {
  const 안칸 = useRef<HTMLTextAreaElement>(null);
  const 글칸 = 칸 ?? 안칸;
  const [글, set글] = useState(처음);
  const [보내는중, set보내는중] = useState(false);
  const [못보낸까닭, set못보낸까닭] = useState("");
  const 넘침 = 글.length > COMMENT_MAX;
  const 보낼수있나 = !보내는중 && !넘침 && !!글.trim();

  useLayoutEffect(() => {
    const el = 글칸.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 가장높이)}px`;
  }, [글, 글칸]);

  /* 답글·고치기 칸은 열자마자 쓴다. 커서는 적혀 있는 글 끝에 */
  useLayoutEffect(() => {
    const el = 글칸.current;
    if (!바로쓰기 || !el) return;
    el.focus();
    el.setSelectionRange(el.value.length, el.value.length);
  }, [바로쓰기, 글칸]);

  const 보낸다 = async () => {
    if (!보낼수있나) return;
    const 보낼글 = 글.trim();
    set보내는중(true);
    set못보낸까닭("");
    if (비우기) set글("");
    try {
      await 보내기(보낼글);
      닫기?.();
    } catch (e) {
      set글(보낼글);
      set못보낸까닭(요청실패말(e, "올리지 못했어요. 잠시 뒤 다시 해 주세요"));
    } finally {
      set보내는중(false);
    }
  };

  return (
    <div className="flex-1 min-w-0 flex flex-col gap-1">
      <div className={cn("flex items-end gap-2 bg-bg-elevated border rounded-[22px] px-3.5 py-2 transition-colors",
        넘침 ? "border-accent-red/60" : "border-border focus-within:border-accent-blue/50")}>
        <textarea ref={글칸} value={글} aria-label={이름} rows={1} placeholder={안내}
          onChange={(e) => { set글(e.target.value); set못보낸까닭(""); }}
          onKeyDown={(e) => {
            if (e.key === "Escape" && 닫기) { e.stopPropagation(); 닫기(); return; }
            // 한글을 짓는 중(isComposing)의 엔터는 글자를 끝맺는 것이다 — 보내면 마지막 글자가 두 번 들어간다
            if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
            if (!(e.ctrlKey || e.metaKey) && 손가락으로쓰나()) return;
            e.preventDefault();
            보낸다();
          }}
          className="flex-1 min-w-0 bg-transparent text-sm text-text-primary placeholder:text-text-dim focus:outline-none resize-none leading-relaxed min-h-[20px]" />
        <button type="button" onClick={보낸다} disabled={!보낼수있나} aria-label={단추이름}
          className="shrink-0 -my-1 -mr-2 p-2 rounded-full transition-all active:scale-90 disabled:opacity-40">
          <Send size={16} className={보낼수있나 ? "text-accent-blue" : "text-text-dim"} />
        </button>
      </div>
      {(닫기 || 못보낸까닭 || 글.length > COMMENT_MAX - 알릴때) && (
        <div className="flex items-start gap-2 px-3.5 text-2xs">
          {못보낸까닭 || 넘침 ? (
            <p role="alert" className="flex-1 min-w-0 text-accent-red">{못보낸까닭 || `댓글은 ${COMMENT_MAX}자까지 쓸 수 있어요`}</p>
          ) : <span className="flex-1" />}
          {글.length > COMMENT_MAX - 알릴때 && (
            <span className={cn("num", 넘침 ? "text-accent-red" : "text-text-dim")}>{글.length}/{COMMENT_MAX}</span>
          )}
          {닫기 && (
            <button type="button" onClick={닫기} className="-my-1 py-1 text-text-dim hover:text-text-primary transition-colors">취소</button>
          )}
        </div>
      )}
    </div>
  );
}

/** 새 댓글 한 줄 — 내 사진과 입력칸. 로그인 전이면 로그인하러 가는 단추 */
export function 새댓글칸({ 일, 칸 }: { 일: 댓글일; 칸: RefObject<HTMLTextAreaElement> }) {
  const navigate = useNavigate();
  const { isLoggedIn } = useAuthStore();
  const 나 = useMyProfile();
  if (!isLoggedIn) {
    return (
      <button type="button" onClick={() => navigate("/login")}
        className="w-full flex items-center gap-3 bg-bg-elevated border border-border rounded-[22px] px-4 py-2.5 hover:border-accent-blue/40 transition-colors">
        <PenLine size={13} className="text-text-dim shrink-0" />
        <span className="text-sm text-text-dim">로그인 후 댓글을 남겨보세요</span>
      </button>
    );
  }
  return (
    <div className="flex items-start gap-2.5">
      <div className="pt-0.5">
        <Avatar username={나.displayName} colorIndex={나.avatarColor} avatarUrl={나.avatarUrl} size="md" />
      </div>
      <댓글쓰기칸 이름="댓글 쓰기" 단추이름="댓글 올리기" 안내="댓글을 입력하세요" 보내기={일.쓰기} 칸={칸} />
    </div>
  );
}
