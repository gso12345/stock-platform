/** 업데이트 내역 탭 — 언제 무엇이 바뀌었는지.
 *
 *  관리 기록이 '관리자가 한 일' 이라면 이것은 '사이트가 바뀐 일' 이다.
 *  자료는 constants/updateLog.ts 에 있고 배포와 함께 올라간다 — 서버에
 *  묻지 않으므로 실패할 일도, 기다릴 일도 없다.
 */
import { useMemo, useState } from "react";
import { ChevronDown } from "lucide-react";
import { Tabs } from "@/components/ui";
import {
  업데이트내역, 업데이트종류들, type 업데이트, type 업데이트종류,
} from "@/constants/updateLog";

/** 종류마다 점 색 하나 — 같은 종류는 어느 날짜에서나 같은 색.
 *  글자는 글자색으로 두고 색은 점에만 — 하늘색·주황 글자를 밝은 화면의 옅은 바탕에 얹으면 대비가 2:1 남짓이라
 *  읽기 어렵다(기준 4.5:1) */
const 종류점: Record<업데이트종류, string> = {
  "새 기능": "bg-accent-blue",
  "개선":   "bg-accent-cyan",
  "고침":   "bg-accent-orange",
  "디자인": "bg-accent-purple",
  "성능":   "bg-accent-green",
  "보안":   "bg-accent-red",
};

/** 처음에는 최근 몇 번만 — 두 달 치를 한꺼번에 펼치면 맨 위 소식이 묻힌다 */
export const 처음보일수 = 15;

/** "2026-12-10" → "2026.12.10 (목)" */
export function 날짜글(날짜: string): string {
  const [y, m, d] = 날짜.split("-").map(Number);
  if (!y || !m || !d) return 날짜;
  const 요일 = "일월화수목금토"[new Date(y, m - 1, d).getDay()];
  return `${y}.${String(m).padStart(2, "0")}.${String(d).padStart(2, "0")} (${요일})`;
}

export function UpdateLogTab({ 내역 = 업데이트내역 }: { 내역?: 업데이트[] }) {
  const [필터, set필터] = useState<"" | 업데이트종류>("");
  const [다보기, set다보기] = useState(false);
  /** 펼친 배포(날짜) — 게시판처럼 제목만 보이다가 누르면 그 배포의 바뀐 것들이 나온다 */
  const [펼친것, set펼친것] = useState<Set<string>>(() => new Set());
  const 펼치기 = (날짜: string) => set펼친것((앞) => {
    const 새것 = new Set(앞);
    if (새것.has(날짜)) 새것.delete(날짜); else 새것.add(날짜);
    return 새것;
  });

  /** 종류별 개수 — "" 는 전체 */
  const 개수 = useMemo(() => {
    const n: Record<string, number> = { "": 0 };
    for (const u of 내역) {
      for (const h of u.항목) {
        n[""] += 1;
        n[h.종류] = (n[h.종류] ?? 0) + 1;
      }
    }
    return n;
  }, [내역]);

  /** 고른 종류만 남기고, 남은 것이 없는 날은 뺀다 */
  const 걸러진 = useMemo(
    () => 내역
      .map((u) => ({ ...u, 항목: 필터 ? u.항목.filter((h) => h.종류 === 필터) : u.항목 }))
      .filter((u) => u.항목.length > 0),
    [내역, 필터],
  );
  const 보일것 = 다보기 ? 걸러진 : 걸러진.slice(0, 처음보일수);
  const 남은수 = 걸러진.length - 보일것.length;
  const 최신 = 내역[0]?.날짜;

  if (!내역.length) {
    return (
      <div className="rounded-xl border border-border bg-bg-card py-16 text-center">
        <p className="text-text-muted text-sm">아직 업데이트 내역이 없습니다</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-text-muted">
        배포 <b className="text-text-primary tabular-nums">{내역.length}</b>번 ·
        바뀐 것 <b className="text-text-primary tabular-nums">{개수[""]}</b>가지 ·
        마지막 업데이트 <b className="text-text-primary tabular-nums whitespace-nowrap">{최신 ? 날짜글(최신) : "-"}</b>
      </p>

      {/* 종류가 여섯이라 휴대폰에서는 옆으로 밀어 본다 */}
      <div className="overflow-x-auto scrollbar-hide">
        <Tabs
          ariaLabel="업데이트 종류" tone="subtle" fill={false} className="w-fit"
          tabs={[
            { id: "", label: "전체", count: 개수[""] },
            ...업데이트종류들
              .filter((k) => 개수[k])
              .map((k) => ({ id: k, label: k, count: 개수[k] })),
          ]}
          active={필터}
          onChange={(id) => { set필터(id as "" | 업데이트종류); set다보기(false); }}
        />
      </div>

      {/* 게시판처럼 — 날짜·제목만 한 줄씩, 누르면 그 배포의 바뀐 것들이 펼쳐진다. 제목 줄 어디를 눌러도 되게
          단추의 ::after 를 줄 전체에 편다(제목만 heading 으로 남아 화면 읽기 프로그램이 제목 목록으로 훑는다) */}
      <ol className="flex flex-col gap-2" aria-label="업데이트 내역">
        {보일것.map((u) => {
          const 열림 = 펼친것.has(u.날짜);
          const 내용id = `업데이트-${u.날짜}`;
          return (
            <li key={u.날짜} className="rounded-xl border border-border bg-bg-card overflow-hidden">
              <div className={`relative px-4 py-3 flex items-center gap-3 hover:bg-bg-elevated transition-colors ${열림 ? "border-b border-border" : ""}`}>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <time dateTime={u.날짜} className="text-xs font-bold text-text-muted tabular-nums">
                      {날짜글(u.날짜)}
                    </time>
                    {u.날짜 === 최신 && (
                      <span className="text-2xs px-1.5 py-0.5 rounded font-bold bg-accent-blue text-white">최신</span>
                    )}
                    <span className="text-2xs text-text-muted tabular-nums">{u.항목.length}가지</span>
                  </div>
                  <h3 className="text-sm font-semibold text-text-primary mt-1 break-keep">
                    <button
                      type="button"
                      aria-expanded={열림}
                      aria-controls={내용id}
                      onClick={() => 펼치기(u.날짜)}
                      className="text-left after:absolute after:inset-0 after:content-[''] focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-accent-blue/60"
                    >
                      {u.제목}
                    </button>
                  </h3>
                </div>
                <ChevronDown size={16} aria-hidden
                  className={`shrink-0 text-text-muted transition-transform ${열림 ? "rotate-180" : ""}`} />
              </div>
              {열림 && (
                <ul id={내용id} className="divide-y divide-border">
                  {u.항목.map((h, j) => (
                    <li key={j} className="px-4 py-2.5 flex items-start gap-3">
                      <span className="inline-flex items-center gap-1 text-2xs px-1.5 py-0.5 rounded font-bold shrink-0 whitespace-nowrap min-w-[3.75rem] bg-bg-elevated text-text-secondary">
                        <span aria-hidden className={`w-1.5 h-1.5 rounded-full shrink-0 ${종류점[h.종류]}`} />
                        {h.종류}
                      </span>
                      <p className="text-sm text-text-secondary leading-relaxed min-w-0 break-keep">{h.글}</p>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ol>

      {남은수 > 0 && (
        <button
          onClick={() => set다보기(true)}
          className="self-center px-4 py-2 rounded-lg border border-border bg-bg-card text-xs font-semibold text-text-muted hover:text-text-primary transition-colors"
        >
          이전 내역 {남은수}번 더 보기
        </button>
      )}
    </div>
  );
}

export default UpdateLogTab;
