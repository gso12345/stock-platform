/** 뒤에서 도는 일과 데이터 수집 — 지금 도나, 마지막으로 언제 성공했나. */
import { AlertTriangle, CheckCircle2, PauseCircle, Layers } from "lucide-react";
import { TASK_LABEL, 초를사람말로 } from "./format";
import { Card } from "./parts";
import type { Runtime } from "./types";

export function 뒤에서도는일({ d }: { d: Runtime }) {
  return (
    <Card icon={Layers} title="백그라운드 작업">
      {d.tasks.map((t) => (
        <div key={t.name} className="flex items-center justify-between gap-2 py-1.5 border-b border-border/40 last:border-b-0">
          <span className="text-xs text-text-secondary break-keep">{TASK_LABEL[t.name] ?? t.name}</span>
          {t.running ? (
            <span className="flex items-center gap-1 text-2xs text-accent-green shrink-0">
              <CheckCircle2 size={11} />동작 중</span>
          ) : t.name === "startup-prefetch" ? (
            <span className="text-2xs text-text-dim shrink-0">완료</span>
          ) : (
            <span className="flex items-center gap-1 text-2xs text-accent-red shrink-0" title={t.error ?? ""}>
              <AlertTriangle size={11} />멈춤</span>
          )}
        </div>
      ))}
      {d.idle.paused && (
        <div className="flex items-center gap-1.5 text-2xs text-text-dim">
          <PauseCircle size={11} />
          <span className="break-keep">
            {Math.round(d.idle.seconds / 60)}분간 접속이 없어 주기 갱신을 쉬는 중 (접속하면 자동 재개)
          </span>
        </div>
      )}
    </Card>
  );
}

export function 데이터수집({ d }: { d: Runtime }) {
  return (
    <Card icon={CheckCircle2} title="데이터 수집 — 마지막으로 성공한 때">
      {d.health.filter((h) => !h.name.startsWith("뉴스:") && !h.name.startsWith("값:")).length === 0 ? (
        <p className="text-xs text-text-dim break-keep">
          아직 기록이 없습니다. 백그라운드 작업이 한 바퀴 돌면 표시됩니다(최대 5분).
        </p>
      ) : (
        <div className="flex flex-col gap-0.5">
          {d.health.filter((h) => !h.name.startsWith("뉴스:") && !h.name.startsWith("값:")).map((h) => {
            const pct = h.success_pct ?? 0;
            const c = pct >= 90 ? "text-accent-green" : pct >= 50 ? "text-accent-amber" : "text-accent-red";
            return (
              <div key={h.name} className="py-1.5 border-b border-border/40 last:border-b-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs text-text-secondary break-keep">{h.name}</span>
                  <span className={`text-2xs font-mono shrink-0 ${c}`}>
                    성공 {pct}%
                    <span className="text-text-dim"> ({h.ok}/{h.ok + h.fail})</span>
                  </span>
                </div>
                <div className="flex items-center gap-2 flex-wrap text-2xs text-text-dim mt-0.5">
                  <span>마지막 성공 {초를사람말로(h.last_ok_sec)}</span>
                  {h.detail && <span>· {h.detail}</span>}
                  {h.last_ms != null && <span>· {h.last_ms}ms</span>}
                  {h.fail > 0 && <span className="text-accent-red break-keep">· 마지막 실패 {초를사람말로(h.last_fail_sec)}: {h.last_error}</span>}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
