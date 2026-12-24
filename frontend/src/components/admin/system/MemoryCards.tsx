/** 메모리를 무엇이 쓰나 — 라이브러리마다, 올려 둔 데이터마다. */
import { CheckCircle2, Package, Boxes } from "lucide-react";
import { 초를사람말로 } from "./format";
import { Card } from "./parts";
import type { Runtime } from "./types";
import { 메모리나눔, 종목목록상태 } from "./status";

export function 라이브러리메모리({ d }: { d: Runtime }) {
  const { 라이브러리, 라이브러리MB, 최대라이브러리 } = 메모리나눔(d);
  return (
    <Card icon={Package} title="라이브러리별 메모리" right={
      <span className="text-2xs font-mono text-text-dim">
        합계 {라이브러리MB}MB
      </span>
    }>
      {!라이브러리 ? (
        <p className="text-xs text-text-dim break-keep">
          서버가 아직 이 정보를 보내지 않습니다. 백엔드 배포가 끝나면 표시됩니다.
        </p>
      ) : !라이브러리.tracked ? (
        <p className="text-xs text-text-dim break-keep">
          이 환경에서는 측정할 수 없습니다 (리눅스 컨테이너에서만 측정합니다).
        </p>
      ) : 라이브러리.items.length === 0 ? (
        <p className="text-xs text-text-dim break-keep">측정된 항목이 없습니다.</p>
      ) : (
        <div className="flex flex-col gap-1.5">
          {라이브러리.items.map((i) => (
            <div key={i.name} className="flex flex-col gap-0.5">
              <div className="flex items-center gap-2">
                <span className="text-2xs font-mono text-text-secondary w-28 truncate shrink-0"
                      title={i.name}>{i.name}</span>
                <div className="flex-1 h-1.5 bg-bg-elevated rounded-full overflow-hidden">
                  <div className="h-full bg-accent-blue/50 rounded-full"
                       style={{ width: `${(i.mb / 최대라이브러리) * 100}%` }} />
                </div>
                <span className="text-2xs font-mono text-text-secondary w-14 text-right shrink-0">
                  {i.mb}MB
                </span>
              </div>
              {i.purpose && (
                <p className="text-2xs text-text-dim break-keep pl-0 sm:pl-[7.5rem]">
                  {i.purpose}
                  {i.total_mb > i.mb * 1.5 && (
                    <span className="text-text-dim"> · 딸려오는 것 포함 {i.total_mb}MB</span>
                  )}
                </p>
              )}
            </div>
          ))}
          <p className="text-2xs text-text-dim break-keep mt-1 leading-relaxed">
            각 라이브러리가 처음 불러와질 때 실제로 늘어난 메모리입니다. 안에서
            끌어오는 것(pandas → numpy)은 각자의 줄에서 세므로 겹치지 않습니다.
            {라이브러리.other_count > 0 &&
              ` 0.5MB 미만 ${라이브러리.other_count}개(합계 ${라이브러리.other_mb}MB)는 목록에만 안 보일 뿐 위 합계에 들어 있습니다.`}
            {` 로드된 모듈 ${라이브러리.modules.toLocaleString()}개.`}
          </p>
          {라이브러리.preloaded.length > 0 && (
            <p className="text-2xs text-text-dim break-keep">
              측정 시작 전에 이미 올라와 있던 것(크기 미상):{" "}
              {라이브러리.preloaded.map((p) => p.name).join(", ")}
            </p>
          )}
          {(라이브러리.stubbed ?? []).map((x) => (
            <p key={x.name} className="text-2xs text-accent-green break-keep flex items-start gap-1">
              <CheckCircle2 size={11} className="shrink-0 mt-0.5" />
              <span><b>{x.name}</b> 미적재 — {x.note}</span>
            </p>
          ))}
        </div>
      )}
    </Card>
  );
}

export function 데이터메모리({ d }: { d: Runtime }) {
  const { 상주데이터, 데이터MB, 최대데이터 } = 메모리나눔(d);
  const { 종목, 종목축소, 종목저장실패, 미국종목, 미국축소 } = 종목목록상태(d);
  return (
    <Card icon={Boxes} title="메모리에 올려둔 데이터" right={
      <span className="text-2xs font-mono text-text-dim">합계 {데이터MB}MB</span>
    }>
      {상주데이터.length === 0 ? (
        <p className="text-xs text-text-dim break-keep">
          서버가 아직 이 정보를 보내지 않습니다.
        </p>
      ) : (
        <div className="flex flex-col gap-2">
          {상주데이터.map((s) => (
            <div key={s.name} className="flex flex-col gap-0.5">
              <div className="flex items-center gap-2">
                <span className="text-2xs text-text-secondary w-28 truncate shrink-0 break-keep"
                      title={s.name}>{s.name}</span>
                <div className="flex-1 h-1.5 bg-bg-elevated rounded-full overflow-hidden">
                  <div className={`h-full rounded-full ${s.movable ? "bg-accent-amber/60" : "bg-accent-blue/40"}`}
                       style={{ width: `${(s.mb / 최대데이터) * 100}%` }} />
                </div>
                <span className="text-2xs font-mono text-text-secondary w-24 text-right shrink-0">
                  {s.mb}MB · {s.items.toLocaleString()}건
                </span>
              </div>
              <p className="text-2xs text-text-dim break-keep pl-0 sm:pl-[7.5rem]">{s.what}</p>
            </div>
          ))}
          {종목 && (
            <div className={`rounded-lg p-2 flex flex-col gap-0.5 ${
              종목축소 ? "bg-accent-red/10 border border-accent-red/30" : "bg-bg-elevated"}`}>
              <div className="flex items-baseline justify-between gap-2 text-2xs">
                <span className="text-text-dim break-keep">국내 종목 목록 출처</span>
                <span className={`font-mono shrink-0 ${종목축소 ? "text-accent-red" : "text-accent-green"}`}>
                  {종목.source} · {종목.count.toLocaleString()}개
                </span>
              </div>
              <p className="text-2xs text-text-dim break-keep">
                {종목축소
                  ? `외부 조회가 실패해 내장 ${종목.builtin_count}개로 동작 중입니다. 이 목록에 없는 종목은 검색·시세 조회가 되지 않습니다.`
                  : `시세 ${종목.prices.toLocaleString()}개 포함${
                      종목.age_sec != null ? ` · ${초를사람말로(종목.age_sec)} 갱신` : ""
                    } · ${Math.round(종목.ttl_sec / 3600)}시간마다 새로 받습니다`}
              </p>
              {(종목.db_rows != null || 종목.db_error) && (
                <p className={`text-2xs break-keep ${
                  종목저장실패 ? "text-accent-red" : "text-text-dim"}`}>
                  {종목저장실패
                    ? `DB 저장 안 됨 — ${종목.db_error ?? "0건"}. 재시작마다 외부에서 다시 받아옵니다.`
                    : `DB에 ${종목.db_rows!.toLocaleString()}건 저장됨 — 다음 재시작은 외부 조회 없이 이 목록을 씁니다.`}
                </p>
              )}
            </div>
          )}
          {미국종목 && (
            <div className={`rounded-lg p-2 flex flex-col gap-0.5 ${
              미국축소 ? "bg-accent-red/10 border border-accent-red/30" : "bg-bg-elevated"}`}>
              <div className="flex items-baseline justify-between gap-2 text-2xs">
                <span className="text-text-dim break-keep">미국 종목 목록 출처</span>
                <span className={`font-mono shrink-0 ${미국축소 ? "text-accent-red" : "text-accent-green"}`}>
                  {미국종목.source} · {미국종목.count.toLocaleString()}개
                </span>
              </div>
              <p className="text-2xs text-text-dim break-keep">
                {미국축소
                  ? `외부 조회가 실패해 내장 ${미국종목.builtin_count}개로 동작 중입니다. 이 목록에 없는 종목은 검색이 되지 않습니다.`
                  : `ETF ${미국종목.etf_count.toLocaleString()}개 포함${
                      미국종목.age_sec != null ? ` · ${초를사람말로(미국종목.age_sec)} 갱신` : ""
                    } · ${Math.round(미국종목.ttl_sec / 3600)}시간마다 새로 받습니다`}
              </p>
              {(미국종목.db_rows != null || 미국종목.db_error) && (
                <p className={`text-2xs break-keep ${
                  미국종목.db_error ? "text-accent-red" : "text-text-dim"}`}>
                  {미국종목.db_error
                    ? `DB 저장 안 됨 — ${미국종목.db_error}. 재시작마다 외부에서 다시 받아옵니다.`
                    : `DB에 ${미국종목.db_rows!.toLocaleString()}건 저장됨 — 다음 재시작은 외부 조회 없이 이 목록을 씁니다.`}
                </p>
              )}
            </div>
          )}
          <p className="text-2xs text-text-dim break-keep leading-relaxed mt-1">
            노란 막대는 DB로 옮기거나 줄일 수 있는 항목입니다. 국내 종목 목록은
            PostgreSQL 에 저장돼 있어, 평소 재시작에는 DB만 읽고
            FinanceDataReader 를 아예 불러오지 않습니다.
          </p>
        </div>
      )}
    </Card>
  );
}
