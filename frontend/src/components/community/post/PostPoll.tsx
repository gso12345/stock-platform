/** 글에 붙은 투표 — 고르기 전에는 보기만, 고른 뒤에는 몫까지. */
import { cn } from "@/components/ui";
import type { 투표결과 } from "../types";

export default function 글투표({ poll, 고르기 }: { poll: 투표결과; 고르기: (몇번째: number) => void }) {
  const 골랐다 = poll.my_vote !== null;
  return (
    <div className="p-3 bg-bg-elevated rounded-xl flex flex-col gap-2">
      <p className="text-xs font-semibold text-text-primary break-words">{poll.question}</p>
      {poll.options.map((보기, i) => {
        const 몫 = poll.total > 0 ? Math.round(((poll.counts[i] ?? 0) / poll.total) * 100) : 0;
        const 내것 = poll.my_vote === i;
        return (
          <button key={i} type="button" onClick={() => 고르기(i)} disabled={골랐다}
            className={cn("relative w-full text-left px-3 py-2 rounded-lg border text-xs overflow-hidden transition-colors",
              내것 ? "border-accent-blue/50" : "border-border", !골랐다 && "hover:border-accent-blue/30")}>
            {골랐다 && (
              <span aria-hidden className={cn("absolute inset-y-0 left-0 rounded-lg", 내것 ? "bg-accent-blue/25" : "bg-accent-blue/10")}
                style={{ width: `${몫}%` }} />
            )}
            <span className="relative z-10 flex justify-between gap-2">
              <span className={cn("min-w-0 break-words", 내것 ? "font-semibold text-accent-blue" : "text-text-secondary")}>{보기}</span>
              {골랐다 && <span className={내것 ? "text-accent-blue font-semibold" : "text-text-dim"}>{몫}%</span>}
            </span>
          </button>
        );
      })}
      <p className="text-2xs text-text-dim text-right">{poll.total}명 투표</p>
    </div>
  );
}
