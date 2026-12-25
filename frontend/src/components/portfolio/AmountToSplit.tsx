/** 넣을 돈 칸 — 통화와 금액. 고른 종목의 비중대로 나눠 담는 창(투자 대가·공유 포트폴리오)이 같이 쓴다. */
import type { 비중나누기 } from "@/hooks/useSplitByWeight";
import { fmtUSDFull } from "@/utils/formatters";
import { 원글, type 담을통화 } from "@/utils/splitByWeight";

const 금액최대: Record<담을통화, number> = { KRW: 100_000_000_000, USD: 100_000_000 };

export function 넣을돈칸({ 나누기: { 통화, set통화, 금액, set금액 } }: { 나누기: 비중나누기 }) {
  const 원화 = 통화 === "KRW";
  return (
    <>
      {/* 내 자산 종목 추가 창의 '입력 통화'와 같은 단추 */}
      <div className="flex items-center gap-2 text-xs text-text-secondary" role="group" aria-label="담을 통화">
        <span className="shrink-0">통화</span>
        {(["KRW", "USD"] as const).map((c) => (
          <button key={c} type="button" aria-pressed={통화 === c} onClick={() => set통화(c)}
            className={`flex-1 py-1.5 text-xs font-bold rounded-lg border transition-all ${
              통화 === c
                ? c === "USD"
                  ? "bg-accent-green/15 border-accent-green/30 text-accent-green"
                  : "bg-accent-blue/15 border-accent-blue/30 text-accent-blue"
                : "border-border text-text-muted hover:text-text-primary"
            }`}>
            {c === "USD" ? "달러 ($)" : "원화 (₩)"}
          </button>
        ))}
      </div>
      <label className="flex items-center gap-2 text-xs text-text-secondary">
        <span className="shrink-0">넣을 돈</span>
        <input inputMode="numeric" value={금액 ? 금액.toLocaleString("ko-KR") : ""}
          aria-label={원화 ? "넣을 돈(원)" : "넣을 돈(달러)"}
          onChange={(e) => set금액(Math.min(금액최대[통화], Number(e.target.value.replace(/[^\d]/g, "")) || 0))}
          className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary text-right font-mono" />
        <span className="shrink-0">{원화 ? "원" : "달러"}</span>
      </label>
    </>
  );
}

export function 넣을돈설명({ 나누기: { 환율, 통화, 금액, 달러, 시세못받음 } }: { 나누기: 비중나누기 }) {
  const 원화 = 통화 === "KRW";
  const 환율글 = Math.round(환율).toLocaleString("ko-KR");
  return (
    <>
      <p className="text-2xs text-text-dim break-keep">
        넣을 돈{금액 > 0 && 환율 > 0 ? `(약 ${원화 ? fmtUSDFull(달러) : 원글(금액 * 환율)})` : ""}을 고른 종목의 비중대로 나눠 오늘 시세로 담아요(소수점 주식).
        {원화
          ? ` 평단은 원화로 적어요 — 오늘 환율 ${환율글}원으로 바꾼 값.`
          : ` 평단은 달러로, 매수 환율은 오늘 환율 ${환율글}원으로 적어요.`}
        {" "}이미 있는 종목은 건너뛰고, 담은 뒤 내 자산에서 고칠 수 있어요
      </p>
      {시세못받음 && <p className="text-2xs text-accent-red" role="alert">시세를 받지 못했어요. 잠시 뒤 다시 열어 주세요</p>}
    </>
  );
}
