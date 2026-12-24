/** 데이터베이스 용량 — 무료 한도에 얼마나 찼나, 표마다 얼마나 쓰나. */
import { RefreshCw, Database } from "lucide-react";
import { Bar, Card } from "./parts";
import type { UseQueryResult } from "@tanstack/react-query";

export function 데이터베이스({ db }: { db: UseQueryResult<any> }) {
  const DB_LIMIT_MB = 500;
  const dbUsedMb = (db.data?.total_bytes ?? 0) / 1024 / 1024;

  return (
    <Card icon={Database} title="데이터베이스" right={
      <button onClick={() => db.refetch()} aria-label="새로고침"
        className="text-text-muted hover:text-text-primary p-1 rounded">
        <RefreshCw size={13} className={db.isFetching ? "animate-spin" : ""} />
      </button>
    }>
      {db.data ? (
        <>
          <Bar big label="사용량 (Supabase 무료)" used={Math.round(dbUsedMb * 10) / 10} limit={DB_LIMIT_MB} />
          <div className="flex flex-col gap-1">
            <p className="text-2xs font-semibold text-text-muted">테이블별 (상위 8개)</p>
            {(db.data.tables ?? []).slice(0, 8).map((t: any) => {
              const pct = db.data.total_bytes > 0 ? (t.bytes / db.data.total_bytes) * 100 : 0;
              return (
                <div key={t.name} className="flex items-center gap-2">
                  <span className="text-2xs text-text-muted font-mono w-32 truncate shrink-0">{t.name}</span>
                  <div className="flex-1 h-1.5 bg-bg-elevated rounded-full overflow-hidden">
                    <div className="h-full bg-accent-blue/50 rounded-full" style={{ width: `${pct}%` }} />
                  </div>
                  <span className="text-2xs font-mono text-text-secondary w-14 text-right shrink-0">{t.pretty}</span>
                </div>
              );
            })}
          </div>
        </>
      ) : <p className="text-xs text-text-dim">불러오는 중…</p>}
    </Card>
  );
}
