/** 실시간 시세와 응답 캐시. */
import { HardDrive, Radio, Wifi } from "lucide-react";
import { PREFIX_LABEL } from "./format";
import { Bar, Card } from "./parts";
import type { Runtime } from "./types";

export function 실시간과캐시({ d }: { d: Runtime }) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">

      {/* ── 실시간 시세 ── */}
      <Card icon={Radio} title="실시간 시세">
        <div className="grid grid-cols-3 gap-2 text-center">
          {[
            { v: `${d.watched.symbols}`, l: "갱신 중 종목" },
            { v: `${d.watched.connections}`, l: "보는 화면" },
            { v: `${d.market.price_interval_sec}초`, l: "갱신 주기" },
          ].map((x) => (
            <div key={x.l} className="rounded-lg bg-bg-elevated py-2.5">
              <p className="text-base font-bold text-text-primary font-mono">{x.v}</p>
              <p className="text-2xs text-text-dim break-keep">{x.l}</p>
            </div>
          ))}
        </div>
        <div className="flex items-center justify-between text-2xs text-text-dim">
          <span>국내 {d.market.kr_label} · 미국 {d.market.us_label}</span>
          <span className="flex items-center gap-1"><Wifi size={11} />연결 {d.websocket.connections}개</span>
        </div>
        <p className="text-2xs text-text-dim break-keep">
          보는 사람이 없으면 갱신하지 않습니다. '갱신 중 종목 0'은 지금 아무도
          내 자산·관심종목 화면을 보고 있지 않다는 뜻입니다.
        </p>
      </Card>

      {/* ── 캐시 ── */}
      <Card icon={HardDrive} title="캐시 구성">
        <Bar label="전체" used={d.memory.cache_mb} limit={d.memory.cache_limit_mb}
             hint={`${d.memory.cache_items.toLocaleString()}건 · 압축 보관 ${d.memory.cache_packed}건`} />
        {d.cache_breakdown.length === 0 ? (
          <p className="text-2xs text-text-dim">아직 비어 있습니다</p>
        ) : (
          <div className="flex flex-col gap-1">
            {d.cache_breakdown.map((b) => (
              <div key={b.prefix} className="flex items-center gap-2">
                <span className="text-2xs text-text-muted w-24 truncate shrink-0 break-keep">
                  {PREFIX_LABEL[b.prefix] ?? b.prefix}
                </span>
                <div className="flex-1 h-1.5 bg-bg-elevated rounded-full overflow-hidden">
                  <div className="h-full bg-accent-blue/50 rounded-full"
                       style={{ width: `${d.memory.cache_mb > 0 ? (b.mb / d.memory.cache_mb) * 100 : 0}%` }} />
                </div>
                <span className="text-2xs font-mono text-text-secondary w-20 text-right shrink-0">
                  {b.mb}MB · {b.items}건
                </span>
              </div>
            ))}
          </div>
        )}
        {!d.heavy_prefetch && (
          <p className="text-2xs text-text-dim break-keep">
            차트 선제 캐싱 꺼짐 (메모리 절약). 큰 인스턴스에서는 ENABLE_HEAVY_PREFETCH=1
          </p>
        )}
      </Card>
    </div>
  );
}
