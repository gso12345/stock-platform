/** 시스템 탭의 막대와 숫자 카드. */
import { level } from "./format";

export function Bar({ label, used, limit, unit = "MB", hint, big }: {
  label: string; used: number | null; limit: number; unit?: string; hint?: string; big?: boolean;
}) {
  const pct = used == null ? 0 : Math.min(100, (used / limit) * 100);
  const c = level(pct);
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-xs text-text-muted break-keep">{label}</span>
        <span className={`font-mono font-bold ${big ? "text-lg" : "text-xs"} ${c.text}`}>
          {used == null ? "—" : used.toLocaleString()}
          <span className="text-text-dim font-normal text-xs"> / {limit.toLocaleString()}{unit}</span>
          <span className="text-text-dim font-normal text-2xs ml-1.5">({pct.toFixed(0)}%)</span>
        </span>
      </div>
      <div className={`${big ? "h-2.5" : "h-1.5"} rounded-full bg-bg-elevated overflow-hidden`}>
        <div className={`h-full rounded-full transition-all ${c.bar}`} style={{ width: `${pct}%` }} />
      </div>
      {hint && <span className="text-2xs text-text-dim break-keep">{hint}</span>}
    </div>
  );
}

export function Card({ icon: Icon, title, right, children }: {
  icon: any; title: string; right?: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-border bg-bg-card p-4 flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold text-text-primary flex items-center gap-1.5">
          <Icon size={14} className="text-accent-blue" />{title}
        </span>
        {right}
      </div>
      {children}
    </div>
  );
}
