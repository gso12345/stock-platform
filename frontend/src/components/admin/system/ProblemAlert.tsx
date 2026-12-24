/** 문제가 있으면 맨 위에 크게 — 죽은 작업, 위험한 메모리, 이상한 값, 줄어든 종목 목록. */
import { AlertTriangle } from "lucide-react";
import { TASK_LABEL } from "./format";
import type { Runtime } from "./types";
import { 종목목록상태 } from "./status";

export function 문제알림({ d }: { d: Runtime }) {
  const { 종목, 종목축소, 종목저장실패, 미국종목, 미국축소 } = 종목목록상태(d);
  const 죽은작업 = d.tasks.filter((t) => !t.running && t.name !== "startup-prefetch");
  const 메모리위험 = (d.memory.percent ?? 0) >= 85;
  /* '지금 문제인 것' 도 누적치가 아니라 연속 실패로 본다.
     누적 성공률로만 보면, 며칠 잘 되다가 오늘 망가진 것은 성공률이
     아직 높아서 안 잡힌다 — 코스닥150 이 0 으로 떠 있는데도 경고가
     안 뜨던 이유다. streak 이 없으면(서버가 아직 옛 버전) 예전 규칙. */
  const 실패중 = d.health.filter((h) =>
    !h.name.startsWith("뉴스:") && !h.name.startsWith("값:") &&
    (h.streak != null ? h.streak >= 2
                      : (h.fail > 0 && (h.success_pct ?? 100) < 50)));

  /* 값이 이상한 것 — '못 가져왔다' 와는 다른 종류다.
     조회는 성공했는데 숫자가 틀린 경우다. 원/100엔이 1엔당 값으로 몇 달
     떠 있었고 코스닥150 은 0 이었는데, 둘 다 '성공' 으로 세어졌다.
     금융 화면에서 틀린 숫자는 없는 것보다 나쁘다 — 없으면 다른 데서
     찾아보지만 틀린 값은 그대로 믿는다. */
  const 이상값 = d.health
    .filter((h) => h.name.startsWith("값:") && (h.streak ?? 0) > 0)
    .sort((a, b) => (b.streak ?? 0) - (a.streak ?? 0));

  if (!(메모리위험 || 종목축소 || 미국축소 || 종목저장실패 || 죽은작업.length || 실패중.length || 이상값.length)) return null;

  return (
    <div role="alert"
         className="rounded-xl border border-accent-red/40 bg-accent-red/10 p-4 flex items-start gap-2.5">
      <AlertTriangle size={16} className="text-accent-red shrink-0 mt-0.5" />
      <div className="flex flex-col gap-1 text-xs text-accent-red break-keep leading-relaxed">
        {이상값.length > 0 && (
          /* 맨 위에 둔다. 값이 틀린 것은 '느리다' 나 '메모리' 보다
             먼저 알아야 한다 — 사용자가 그 숫자를 믿고 판단한다 */
          <div className="flex flex-col gap-0.5">
            <p><b>값이 이상한 지표 {이상값.length}개</b> — 조회는 됐는데 숫자가 맞지 않습니다.</p>
            {이상값.slice(0, 8).map((h) => (
              <p key={h.name} className="pl-2">
                · <b>{h.name.replace(/^값:[^:]*:/, "")}</b> {h.last_error}
              </p>
            ))}
          </div>
        )}
        {종목축소 && (
          <p>
            <b>국내 종목이 {종목!.count}개뿐입니다</b> (출처: {종목!.source}) — 외부 조회가 실패해
            내장 목록으로 동작 중입니다. 이 목록에 없는 종목은 검색·시세 조회가 되지 않습니다.
          </p>
        )}
        {미국축소 && (
          <p>
            <b>미국 종목이 {미국종목!.count}개뿐입니다</b> (출처: {미국종목!.source}) — 외부 조회가
            실패해 내장 목록으로 동작 중입니다. 이 목록에 없는 종목은 검색이 되지 않습니다.
          </p>
        )}
        {종목저장실패 && (
          <p>
            <b>종목 목록이 DB에 저장되지 않았습니다</b> — {종목!.db_error} · 재시작마다 외부에서
            다시 받아오게 되고, 그때마다 라이브러리가 메모리를 더 씁니다.
          </p>
        )}
        {메모리위험 && <p><b>메모리 {d.memory.percent}%</b> — 한도를 넘으면 서버가 강제 재시작됩니다.</p>}
        {죽은작업.map((t) => (
          <p key={t.name}><b>{TASK_LABEL[t.name] ?? t.name}</b>이(가) 멈췄습니다{t.error ? ` — ${t.error}` : ""}</p>
        ))}
        {실패중.map((h) => (
          <p key={h.name}><b>{h.name}</b> 실패율 {100 - (h.success_pct ?? 0)}% — {h.last_error}</p>
        ))}
      </div>
    </div>
  );
}
