/** 대화방 입력칸 — 화면 아래(휴대폰은 아래 탭 자리, 자판이 올라오면 자판 위). 그 위에 '새 메시지 ↓' 와 '맨 아래로' 를 띄운다 */
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowDown, Send } from "lucide-react";
import { cn } from "@/components/ui";
import { DM_MAX } from "@/constants/community";
import { 초안읽기, 초안쓰기 } from "@/utils/chatDraft";

export function 대화입력칸({ 방번호, 넓음, 자판, 막힘글, 차단함, 차단풀기, 보내기, 새것있음, 멀리, 바닥으로 }: {
  방번호: number;
  넓음: boolean;
  자판: number;
  /** 보낼 수 없으면 그 까닭 — 입력칸 대신 적는다 */
  막힘글: string | null;
  /** 내가 차단한 상대인가 — '차단 풀기' 를 붙인다 */
  차단함?: boolean;
  차단풀기: () => Promise<void>;
  보내기: (글: string) => Promise<void>;
  새것있음: boolean;
  /** 바닥에서 한 화면 넘게 올라가 있다 */
  멀리: boolean;
  바닥으로: (부드럽게?: boolean) => void;
}) {
  /** 쓰던 글 — 이 방에 남겨 둔 것으로 시작한다 */
  const [입력, set입력] = useState(() => 초안읽기(방번호));
  const 입력칸 = useRef<HTMLTextAreaElement>(null);

  const 크기맞추기 = (el: HTMLTextAreaElement | null) => {
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 120) + "px";
  };

  /* 입력이 바뀌면 높이를 맞춘다 — 보내서 비면 한 줄로(여러 줄을 쓰다 보내면 큰 칸이 그대로 남았다), 남겨 둔
     여러 줄 글로 열면 그만큼. 입력칸이 새로 생길 때도(차단을 풀었다 등) */
  useLayoutEffect(() => { 크기맞추기(입력칸.current); }, [입력, 막힘글]);

  /* 쓰던 글을 방마다 남긴다 — 보내서 비거나 다 지우면 지운다(utils/chatDraft) */
  useEffect(() => { 초안쓰기(방번호, 입력); }, [방번호, 입력]);

  const 입력보내기 = () => {
    if (!입력.trim()) return;
    const 글 = 입력;
    set입력("");
    void 보내기(글);
    입력칸.current?.focus();
  };

  const 키 = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // 한글을 조합하는 중의 Enter 는 글자를 끝내는 것 — 보내면 마지막 글자가 한 번 더 간다
    if (e.key !== "Enter" || e.nativeEvent.isComposing || e.keyCode === 229) return;
    if (e.ctrlKey || e.metaKey || (넓음 && !e.shiftKey)) {
      e.preventDefault();
      입력보내기();
    }
  };

  return (
    <div data-dm-composer=""
      className={cn("z-30 bg-bg-card/95 backdrop-blur-md border-t border-border", 넓음 ? "sticky bottom-0" : "fixed inset-x-0")}
      style={넓음 ? undefined : {
        bottom: 자판 > 0 ? 자판 : 0,
        paddingBottom: 자판 > 0 ? undefined : "env(safe-area-inset-bottom)",
      }}>
      <div className="relative max-w-2xl mx-auto px-3 sm:px-4 py-2.5">
        {새것있음 ? (
          <button type="button" onClick={() => 바닥으로(true)}
            className="absolute -top-11 left-1/2 -translate-x-1/2 flex items-center gap-1 px-3 py-1.5 rounded-full bg-accent-blue text-white text-xs font-semibold shadow-float">
            새 메시지 <ArrowDown size={13} />
          </button>
        ) : 멀리 && (
          /* 한 화면 넘게 올라가 있으면 — 엄지로 한 번에 바닥까지(새 것이 오면 위의 '새 메시지' 가 대신한다) */
          <button type="button" aria-label="맨 아래로" onClick={() => 바닥으로(true)}
            className="absolute -top-12 right-3 sm:right-4 w-9 h-9 flex items-center justify-center rounded-full bg-bg-card border border-border text-text-secondary shadow-float hover:text-accent-blue transition-colors">
            <ArrowDown size={16} />
          </button>
        )}
        {막힘글 ? (
          <div role="status" className="flex items-center gap-3 px-1 py-1.5">
            <p className="flex-1 text-xs text-text-muted break-keep">{막힘글}</p>
            {차단함 && (
              <button type="button" onClick={() => void 차단풀기()}
                className="shrink-0 px-3 py-1.5 rounded-lg border border-border text-xs font-semibold text-text-secondary hover:border-accent-blue/50 hover:text-accent-blue transition-colors">
                차단 풀기
              </button>
            )}
          </div>
        ) : (
          <div className="flex items-end gap-2 bg-bg-elevated border border-border rounded-[22px] px-3.5 py-2 focus-within:border-accent-blue/50 transition-colors">
            <textarea ref={입력칸} value={입력} rows={1} aria-label="메시지 쓰기"
              placeholder="메시지 보내기" maxLength={DM_MAX}
              enterKeyHint={넓음 ? "send" : "enter"}
              onChange={(e) => set입력(e.target.value)}
              onKeyDown={키}
              className="flex-1 bg-transparent text-sm text-text-primary placeholder:text-text-dim focus:outline-none resize-none overflow-hidden leading-relaxed min-h-[20px]" />
            {/* 누를 때 입력칸에서 초점을 빼앗지 않는다 — 휴대폰 자판이 닫혔다 열리며 화면이 튄다 */}
            <button type="button" aria-label="보내기" onMouseDown={(e) => e.preventDefault()}
              onClick={입력보내기} disabled={!입력.trim()}
              className="shrink-0 mb-0.5 transition-all active:scale-90 disabled:opacity-40">
              <Send size={16} className={입력.trim() ? "text-accent-blue" : "text-text-dim"} />
            </button>
          </div>
        )}
        {!막힘글 && 입력.length > DM_MAX - 100 && (
          <p className={cn("mt-1 px-2 text-right text-2xs", 입력.length >= DM_MAX ? "text-accent-red" : "text-text-dim")}>
            {입력.length.toLocaleString()}/{DM_MAX.toLocaleString()}
          </p>
        )}
      </div>
    </div>
  );
}
