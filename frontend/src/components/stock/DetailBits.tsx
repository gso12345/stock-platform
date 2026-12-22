/**
 * 종목 상세가 쓰는 작은 부품들.
 *
 * 종목 상세 한 파일이 3,173줄이라 탭을 떼어 내는 중인데, 이것들은 떼어 낸
 * 탭과 남은 본문이 함께 쓴다. 한쪽에 두면 다른 쪽이 그 파일을 통째로
 * 끌어오게 되므로 따로 뺀다.
 *
 * 여기 있는 것은 옮기기만 했고 안은 그대로다.
 */
import React from "react";
import { 용어힌트 } from "@/components/ui";

/* ── 지표 셀 ────────────────────────────────────────── */
export function StatCell({ label, value, color, sub }: { label: string; value: React.ReactNode; color?: string; sub?: string }) {
  return (
    <div className="flex flex-col gap-0.5 p-3 rounded-xl border border-border bg-bg-elevated">
      {/* 이 한 자리가 PER·PBR·ROE 등 스물다섯 가지 이름을 다 그린다.
          용어힌트는 사전에 없는 이름이면 물음표 없이 글자만 내보내므로,
          어떤 이름이 와도 그냥 통과한다 */}
      <span className="text-xs text-text-muted font-medium classic:uppercase classic:tracking-wide">
        <용어힌트 이름={label} />
      </span>
      <span className={`text-base font-mono font-semibold truncate ${color ?? "text-text-primary"}`}>{value ?? "—"}</span>
      {sub && <span className="text-xs text-text-muted font-mono">{sub}</span>}
    </div>
  );
}

/* 묶음 제목은 공용 부품으로 옮겼다 — 대시보드도 같은 모양을 쓴다. 여기서 들여오던 곳은 그대로 둔다 */
export { SectionTitle } from "@/components/ui";

/* ── 재무제표 탭 — 기간 토글 ─────────────────────────────── */
export function PeriodToggle({ finPeriod, setFinPeriod }: {
  finPeriod: "annual" | "quarterly";
  setFinPeriod: (v: "annual" | "quarterly") => void;
}) {
  return (
    <div className="flex gap-1 p-0.5 rounded-lg border border-border bg-bg-primary">
      {(["annual","quarterly"] as const).map(k=>(
        <button key={k} onClick={()=>setFinPeriod(k)} aria-pressed={finPeriod===k}
          className={`px-2.5 py-1 text-sm font-semibold rounded-lg transition-all ${finPeriod===k?"bg-accent-blue text-white":"text-text-muted"}`}>
          {k==="annual"?"연간":"분기"}
        </button>
      ))}
    </div>
  );
}

/* ── 원화환산 단추 ───────────────────────────────────────── */
/** 달러 ↔ 원화. 가격 머리·재무제표·투자의견이 같은 것을 쓴다. 눌러도 글과 크기가 그대로다 — 예전엔 켜면 단추 안에
 *  '(1USD≈1,400₩)' 이 붙어 길어졌고, 휴대폰에서 단추가 아랫줄로 떨어졌다(사용자: "원화환산 누르면 버튼이 종목 밑으로
 *  내려가는 거 별로야"). 환율은 머리의 단추 밑에 적혀 있고, 여기서는 title 로 본다 */
export function 원화단추({ showKRW, setShowKRW, exchangeRate, className = "" }: {
  showKRW: boolean;
  setShowKRW: React.Dispatch<React.SetStateAction<boolean>>;
  exchangeRate: number;
  className?: string;
}) {
  return (
    <button
      type="button"
      aria-pressed={showKRW} onClick={() => setShowKRW((v) => !v)}
      className={`flex-shrink-0 flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg border transition-all whitespace-nowrap ${
        showKRW
          ? "bg-accent-blue/20 border-accent-blue/50 text-accent-blue"
          : "border-border text-text-muted hover:text-text-primary hover:border-accent-blue/40"
      } ${className}`}
      title={`1USD≈${exchangeRate.toLocaleString("ko-KR")}₩`}
    >
      ₩ 원화환산
    </button>
  );
}

/** 표의 줄 하나. 색 은 위 그래프에서 이 줄이 그리는 계열 색 — 이름 앞 작은 네모로만 단다(숫자는 늘 글자색) */
export interface 표줄 {
  key: string;
  label: string;
  fmt: (v: number) => string;
  색?: string;
  boldLabel?: boolean;
}

/* ── 재무제표 탭 — 전치 테이블 ──────────────────────────── */
export function TransTable({ rows, allYears, getVal, finPeriod, 받는중 = false }: {
  rows: 표줄[];
  allYears: string[];
  getVal: (key: string, year: string) => number | null;
  finPeriod: "annual" | "quarterly";
  /** 자료를 받는 중 — 해가 하나도 없을 때 '없다' 와 '아직' 을 가른다 */
  받는중?: boolean;
}) {
  /* 예전엔 해가 없으면 늘 '연결 중...' 이었다 — 받는 중이든, 다 받았는데 자료가 없는 종목이든. 없는 종목에서
     끝없이 기다리라는 말만 남았다 */
  if (!allYears.length) {
    return 받는중
      ? <div role="status" aria-label="표 불러오는 중" className="flex flex-col gap-2 py-2">
          {[0, 1, 2].map((i) => <div key={i} className="h-5 rounded bg-bg-elevated animate-pulse" />)}
        </div>
      : <p className="text-text-secondary text-sm py-4 text-center">아직 재무 자료가 없어요</p>;
  }
  const filteredRows = rows.filter(r => r.key);
  return (
    <div className="overflow-x-auto scrollbar-thin">
      <table className="text-sm w-max min-w-full">
        <thead>
          <tr className="border-b border-border">
            <th className="text-left pb-2 font-medium text-text-muted sticky left-0 bg-bg-card w-28 min-w-[7rem] whitespace-nowrap">지표</th>
            {allYears.map(y=>(
              <th key={y} className={`text-right pb-2 font-mono font-medium min-w-[72px] px-2 whitespace-nowrap ${y.endsWith("E")?"text-accent-yellow/80":"text-text-muted"}`}>
                {y.endsWith("E") ? y : (finPeriod === "quarterly" ? y.replace(/(\d{4})-?Q(\d)/, "$1 Q$2") : y)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {filteredRows.map(({ key, label, fmt, 색, boldLabel })=>(
            <tr key={key} className="border-b border-border/30 hover:bg-bg-hover">
              <td className={`py-1.5 pr-3 text-text-muted sticky left-0 bg-bg-card whitespace-nowrap ${boldLabel?"font-semibold":""}`}>
                {/* 그래프의 어느 막대가 이 줄인지 — 색은 이 네모만 입는다. 예전엔 숫자를 계열 색(파랑·초록·보라)으로 칠해
                    밝은 화면에서 노랑·하늘색 숫자가 흐려 안 읽혔다 */}
                <span className="inline-flex items-center gap-1.5">
                  {색 && <span aria-hidden="true" data-testid="계열점" className="inline-block w-2 h-2 rounded-[2px] flex-shrink-0" style={{ background: 색 }} />}
                  {label}
                </span>
              </td>
              {allYears.map(y=>{
                const v = getVal(key, y);
                const isEst = y.endsWith("E");
                return (
                  <td key={y} className={`py-1.5 px-2 text-right font-mono ${v != null ? "text-text-primary" : "text-text-dim"} ${isEst?"opacity-70 italic":""}`}>
                    {v!=null ? fmt(v) : "—"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ── 사용자설정 재무지표 옵션 ───────────────────────────── */
