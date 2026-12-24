/** 글을 받는 동안의 자리표시. */

/* 글 상세가 뜰 자리 */
export function PostSkeleton() {
  return (
    <div className="max-w-2xl mx-auto py-4 flex flex-col gap-4 animate-pulse">
      <div className="flex items-center gap-2">
        <div className="w-9 h-9 rounded-full bg-bg-elevated" />
        <div className="flex flex-col gap-1.5">
          <div className="h-3 w-24 rounded bg-bg-elevated" />
          <div className="h-2.5 w-16 rounded bg-bg-elevated" />
        </div>
      </div>
      <div className="h-5 w-3/4 rounded bg-bg-elevated" />
      <div className="flex flex-col gap-2">
        <div className="h-3 w-full rounded bg-bg-elevated" />
        <div className="h-3 w-11/12 rounded bg-bg-elevated" />
        <div className="h-3 w-2/3 rounded bg-bg-elevated" />
      </div>
      <div className="h-px bg-border" />
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="flex gap-2">
          <div className="w-7 h-7 rounded-full bg-bg-elevated flex-shrink-0" />
          <div className="flex-1 flex flex-col gap-1.5">
            <div className="h-2.5 w-20 rounded bg-bg-elevated" />
            <div className="h-3 w-4/5 rounded bg-bg-elevated" />
          </div>
        </div>
      ))}
    </div>
  );
}
