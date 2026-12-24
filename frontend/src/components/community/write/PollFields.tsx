/** 투표 칸 — 질문 하나와 선택지 둘에서 넷. */
import { X } from "lucide-react";
import { Button, cn } from "@/components/ui";
import { POLL_OPTION_MAX, POLL_OPTION_MAX_COUNT, POLL_OPTION_MIN_COUNT, POLL_QUESTION_MAX } from "@/constants/community";
import type { 투표상태 } from "@/hooks/community/usePoll";
import { 상자모양, 입력모양, type 바탕종류 } from "./fieldStyle";

export function 투표칸({ 투표, 바탕 = "흐린판" }: { 투표: 투표상태; 바탕?: 바탕종류 }) {
  const { 질문, set질문, 선택지, set선택지, set열림 } = 투표;
  const 입력 = 입력모양(바탕);
  return (
    <div className={상자모양(바탕)}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-text-primary">투표</span>
        <button onClick={() => set열림(false)} aria-label="투표 빼기" className="text-text-dim hover:text-accent-red transition-colors"><X size={13} /></button>
      </div>
      <input
        value={질문}
        onChange={(e) => set질문(e.target.value)}
        placeholder="투표 질문을 입력하세요"
        maxLength={POLL_QUESTION_MAX}
        className={cn("w-full", 입력)}
      />
      {선택지.map((opt, i) => (
        <div key={i} className="flex gap-1.5">
          <input
            value={opt}
            onChange={(e) => { const next = [...선택지]; next[i] = e.target.value; set선택지(next); }}
            placeholder={`선택지 ${i + 1}`}
            maxLength={POLL_OPTION_MAX}
            className={cn("flex-1", 입력)}
          />
          {선택지.length > POLL_OPTION_MIN_COUNT && (
            <button onClick={() => set선택지((prev) => prev.filter((_, j) => j !== i))} aria-label={`선택지 ${i + 1} 빼기`} className="text-text-dim hover:text-accent-red transition-colors">
              <X size={13} />
            </button>
          )}
        </div>
      ))}
      {선택지.length < POLL_OPTION_MAX_COUNT && (
        <Button onClick={() => set선택지((prev) => [...prev, ""])} variant="link" className="text-xs text-left">+ 옵션 추가</Button>
      )}
    </div>
  );
}
