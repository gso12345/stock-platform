/** 서버 자원 — 메모리를 무엇이 쓰나, CPU, 켜진 지 얼마나 됐나. */
import { Activity, Cpu, RefreshCw, Clock } from "lucide-react";
import { 기간, 추이막대높이, 추이_판단_최소_분 } from "./format";
import { Bar, Card } from "./parts";
import type { UseQueryResult } from "@tanstack/react-query";
import type { Runtime } from "./types";
import { 메모리나눔 } from "./status";

export function 서버자원({ rt, d }: { rt: UseQueryResult<Runtime>; d: Runtime }) {
  const { 라이브러리, 상주데이터, 라이브러리MB, 데이터MB, 나머지MB } = 메모리나눔(d);
  return (
    <Card icon={Activity} title="서버 자원" right={
      <button onClick={() => rt.refetch()} aria-label="새로고침"
        className="text-text-muted hover:text-text-primary p-1 rounded">
        <RefreshCw size={13} className={rt.isFetching ? "animate-spin" : ""} />
      </button>
    }>
      <Bar big label="메모리" used={d.memory.used_mb} limit={d.memory.limit_mb} />

      {/* 메모리가 무엇으로 채워졌는지 — 캐시만 보면 오해한다.
          자세한 내역은 아래 '메모리를 쓰는 것들' 카드에 있다 */}
      <div className="rounded-lg bg-bg-elevated p-2.5 flex flex-col gap-1">
        <p className="text-2xs font-semibold text-text-muted">메모리 구성</p>
        {[
          ["라이브러리", `${라이브러리MB}MB`, `${라이브러리?.items.length ?? 0}개 측정`],
          ["상주 데이터 (종목DB 등)", `${데이터MB}MB`, `${상주데이터.length}종`],
          ["응답 캐시", `${d.memory.cache_mb}MB`,
            d.memory.cache_stale_mb != null
              ? `신선 ${d.memory.cache_fresh_mb}MB + 만료보관 ${d.memory.cache_stale_mb}MB`
              : `한도 ${d.memory.cache_limit_mb}MB`],
          ["파이썬 자체·기타", `${나머지MB}MB`,
            라이브러리?.baseline_mb ? `인터프리터 ${라이브러리.baseline_mb}MB 포함` : ""],
        ].map(([k, v, sub]) => (
          <div key={k} className="flex items-baseline justify-between gap-2 text-2xs">
            <span className="text-text-dim break-keep">{k}</span>
            <span className="font-mono text-text-secondary shrink-0">
              {v}
              {sub && <span className="text-text-dim font-normal ml-1.5">({sub})</span>}
            </span>
          </div>
        ))}
        <p className="text-2xs text-text-dim break-keep mt-0.5">
          캐시를 0으로 만들어도 라이브러리는 줄지 않습니다 — 줄이려면 그 기능을 빼야 합니다
        </p>
      </div>

      {/* '파이썬 자체·기타'가 무엇인지 커널에게 직접 물어본 값.
          추정이 아니라 /proc/self/smaps_rollup 에 적힌 숫자다 */}
      {d.proc && (
        <div className="rounded-lg bg-bg-elevated p-2.5 flex flex-col gap-1">
          <p className="text-2xs font-semibold text-text-muted">실제 구성 (커널 보고)</p>
          {[
            ["라이브러리 코드 (공유)", `${d.proc.code_shared_mb}MB`,
             "디스크에서 매핑된 .so — 줄일 수 없고 다른 프로세스와 나눠 씁니다"],
            ["이 프로세스 전용 데이터", `${d.proc.private_dirty_mb}MB`,
             "파이썬 객체·힙 — 실제로 우리가 쓰는 부분입니다"],
            ["공정 분담분 (PSS)", `${d.proc.pss_mb}MB`,
             "공유분을 프로세스 수로 나눈 값 — 과금 기준에 가깝습니다"],
          ].map(([k, v, why]) => (
            <div key={k} className="flex flex-col">
              <div className="flex items-baseline justify-between gap-2 text-2xs">
                <span className="text-text-dim break-keep">{k}</span>
                <span className="font-mono text-text-secondary shrink-0">{v}</span>
              </div>
              <span className="text-2xs text-text-dim break-keep">{why}</span>
            </div>
          ))}
          {d.objects && (
            <p className="text-2xs text-text-dim break-keep mt-0.5 pt-1 border-t border-border/30">
              파이썬 객체 {d.objects.total.toLocaleString()}개 · 스레드 {d.objects.threads}개
              {d.objects.top.length > 0 && ` · 많은 순: ${d.objects.top.slice(0, 4).map((o) => `${o.name} ${o.count.toLocaleString()}`).join(", ")}`}
            </p>
          )}
        </div>
      )}

      {/* 늘고 있는지 평탄한지 — 순간값만으로는 구분할 수 없다 */}
      {d.mem_trend && d.mem_trend.samples >= 2 && (() => {
        const t = d.mem_trend;
        const rate = t.per_hour_mb ?? 0;
        const 판단가능 = (t.span_min ?? 0) >= 추이_판단_최소_분;
        return (
        <div className="rounded-lg bg-bg-elevated p-2.5 flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-2xs font-semibold text-text-muted">메모리 추이</span>
            <span className={`text-2xs font-mono ${
              !판단가능 ? "text-text-dim"
              : rate > 5 ? "text-accent-red"
              : rate > 1 ? "text-accent-amber" : "text-accent-green"}`}>
              {rate >= 0 ? "+" : ""}{rate}MB/시간
            </span>
          </div>
          <div className="flex items-end gap-[2px] h-8">
            {t.points.map((v, i) => (
              <div key={i} className="flex-1 bg-accent-blue/40 rounded-sm min-w-[2px]"
                   style={{ height: `${추이막대높이(v, t.min_mb ?? v, t.max_mb ?? v)}%` }}
                   title={`${v}MB`} />
            ))}
          </div>
          <p className="text-2xs text-text-dim break-keep">
            최근 {t.span_min}분 · {t.min_mb}~{t.max_mb}MB ·
            {!판단가능
              ? ` 아직 ${t.samples}개 표본뿐이라 판단하기 이릅니다 (30분 이상 모여야 기울기를 믿을 수 있습니다)`
              : rate > 5
              ? " 계속 오르고 있습니다 — 누수를 의심할 만합니다"
              : " 초반에 오른 뒤 평탄하면 정상입니다 (파이썬은 받은 메모리를 잘 돌려주지 않습니다)"}
          </p>
        </div>
        );
      })()}

      {/* 파이썬이 못 보는 영역 — C 라이브러리가 들고 있는 메모리.
          '객체는 줄었는데 메모리는 늘었다' 를 설명할 수 있는 유일한 곳이다. */}
      {d.native && (
        <div className="rounded-lg bg-bg-elevated p-2.5 flex flex-col gap-1">
          <p className="text-2xs font-semibold text-text-muted">
            파이썬 밖의 메모리 (C 라이브러리)
          </p>
          {[
            ["중간 크기 버퍼", `${d.native.in_use_mb}MB`,
             "HTTP 응답·압축·파싱 중간물. 야후 응답이 여기 쌓인다"],
            ["큰 배열", `${d.native.mmap_mb}MB`,
             "numpy·pandas 표 — 놓으면 바로 OS 로 돌아간다"],
            ["비었지만 붙들고 있음", `${d.native.freed_kept_mb}MB`,
             "해제했는데 아직 OS 에 안 돌려준 것. 크면 단편화다"],
          ].map(([k, v, why]) => (
            <div key={k} className="flex flex-col">
              <div className="flex items-baseline justify-between gap-2 text-2xs">
                <span className="text-text-dim break-keep">{k}</span>
                <span className="font-mono text-text-secondary shrink-0">{v}</span>
              </div>
              <span className="text-2xs text-text-dim break-keep">{why}</span>
            </div>
          ))}
          {/* 힙을 몇 개까지 나눠 쓰는지. 스레드마다 따로 만들면 빈 자리도
              따로 놀아서 '비었지만 붙들고 있음' 이 불어난다. 설정이 실제로
              걸렸는지 여기서 확인할 수 있어야 효과를 판단할 수 있다 */}
          <div className="flex flex-col pt-1 mt-0.5 border-t border-border/30">
            <div className="flex items-baseline justify-between gap-2 text-2xs">
              <span className="text-text-dim break-keep">힙 나눔 상한</span>
              <span className={`font-mono shrink-0 ${
                d.native.arena_max ? "text-accent-green" : "text-accent-amber"}`}>
                {d.native.arena_max ? `${d.native.arena_max}개` : "제한 없음"}
              </span>
            </div>
            <span className="text-2xs text-text-dim break-keep">
              {d.native.arena_max
                ? "스레드가 많아도 힙을 이만큼만 나눠 씁니다 — 빈 자리가 흩어지지 않습니다"
                : "스레드마다 힙이 따로 생길 수 있습니다. 빈 자리가 흩어져 위 '붙들고 있음' 이 커집니다"}
            </span>
          </div>
          {d.last_trim && (
            <p className="text-2xs text-text-dim break-keep mt-0.5 pt-1 border-t border-border/30">
              마지막 정리에서 {d.last_trim.freed_mb}MB 를 OS 에 돌려줬습니다
              ({d.last_trim.before_mb} → {d.last_trim.after_mb}MB).
              {d.last_trim.freed_mb < 1 && " 거의 0 이면 단편화가 원인이 아니라는 뜻입니다."}
            </p>
          )}
          {(
            <p className="text-2xs text-text-dim break-keep">
              파이썬 객체는 여기 안 잡힙니다 — 파이썬이 자체 할당기로 따로
              관리합니다. 그래서 이 칸은 '파이썬이 아닌 메모리'만 보여줍니다.
            </p>
          )}
        </div>
      )}

      {/* 무엇이 늘고 있는지 — MEM_TRACE=1 로 켰을 때만 */}
      {d.alloc_growth?.enabled && (
        <div className="rounded-lg bg-bg-elevated p-2.5 flex flex-col gap-1">
          <p className="text-2xs font-semibold text-text-muted">
            늘어난 곳 {d.alloc_growth.ready && `(최근 ${d.alloc_growth.span_min}분)`}
          </p>
          {!d.alloc_growth.ready ? (
            <p className="text-2xs text-text-dim break-keep">
              기준점을 잡는 중입니다 — 표본이 두 번 모이면(약 10분) 표시됩니다
            </p>
          ) : d.alloc_growth.items.length === 0 ? (
            <p className="text-2xs text-text-dim">늘어난 곳이 없습니다</p>
          ) : (
            <>
              {d.alloc_growth.items.map((it) => (
                <div key={it.where} className="flex items-baseline justify-between gap-2 text-2xs">
                  <span className="text-text-dim font-mono truncate">{it.where}</span>
                  <span className="font-mono text-text-secondary shrink-0">
                    +{(it.grew_kb / 1024).toFixed(1)}MB
                    <span className="text-text-dim font-normal ml-1">
                      ({it.count_diff.toLocaleString()}개)
                    </span>
                  </span>
                </div>
              ))}
              <p className="text-2xs text-text-dim break-keep mt-0.5">
                파이썬이 직접 기록한 값입니다. 원인을 찾은 뒤에는 MEM_TRACE 를 꺼
                두세요 — 켜 두면 메모리를 10~25% 더 씁니다.
              </p>
            </>
          )}
        </div>
      )}

      <div className="grid grid-cols-2 gap-2">
        {[
          { Icon: Cpu, v: `${d.cpu.quota}개`, l: "CPU 할당량",
            sub: d.cpu.reported !== Math.round(d.cpu.quota) ? `호스트 보고 ${d.cpu.reported}개` : "" },
          { Icon: Clock, v: 기간(d.uptime_sec), l: "가동 시간",
            sub: d.uptime_sec < 600 ? "최근 재시작됨" : "" },
        ].map((x) => (
          <div key={x.l} className="rounded-lg bg-bg-elevated p-2.5">
            <p className="text-sm font-bold text-text-primary font-mono">{x.v}</p>
            <p className="text-2xs text-text-dim flex items-center gap-1"><x.Icon size={11} />{x.l}</p>
            {x.sub && <p className="text-2xs text-accent-amber mt-0.5 break-keep">{x.sub}</p>}
          </div>
        ))}
      </div>
    </Card>
  );
}
