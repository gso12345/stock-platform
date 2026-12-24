/** 불러오는 중 — 도는 동그라미와 줄 모양 자리표시. */
import { cn } from "./classNames";

export function LoadingSpinner({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const s = size === "sm" ? "w-5 h-5" : size === "lg" ? "w-12 h-12" : "w-8 h-8";
  return (
    <div className="flex items-center justify-center py-8">
      <div className={cn(s, "border-2 border-accent-blue border-t-transparent rounded-full animate-spin")} />
    </div>
  );
}

/* ── 인라인 스피너 ──
   여백 없이 버튼·입력창 옆에 바로 붙이는 용도 (LoadingSpinner는 py-8 여백을 가진다).
   같은 마크업이 화면마다 손으로 복사돼 있던 것을 하나로 모았다. */
export function InlineSpinner({ className }: { className?: string }) {
  return (
    <div className={cn(
      "border-2 border-accent-blue border-t-transparent rounded-full animate-spin flex-shrink-0",
      className ?? "w-4 h-4",
    )} />
  );
}

export function RowSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex items-center gap-3 p-3 rounded-xl bg-bg-secondary border border-border/40 animate-pulse">
          <div className="w-8 h-8 rounded-full bg-bg-elevated flex-shrink-0" />
          <div className="flex-1 flex flex-col gap-1.5">
            <div className="h-3 w-1/3 rounded bg-bg-elevated" />
            <div className="h-2.5 w-1/4 rounded bg-bg-elevated" />
          </div>
          <div className="h-3 w-14 rounded bg-bg-elevated" />
        </div>
      ))}
    </div>
  );
}
