/** 재무제표 탭 — 사용자설정. 고른 지표들을 단위별 그래프와 표로 보여 준다. */
import type { Dispatch, SetStateAction } from "react";
import { Settings2, X } from "lucide-react";
import { PeriodToggle, TransTable } from "@/components/stock/DetailBits";
import MetricManagerModal from "@/components/stock/MetricManagerModal";
import { FIN_CUSTOM_OPTS } from "@/constants/finMetrics";
import { 계열 } from "@/utils/chartTheme";
import { 칩바탕 } from "@/utils/chipBackground";
import { 배수글 } from "@/utils/stockFormat";
import { 선행PER설명 } from "./ForwardPerNote";
import type { 재무보기 } from "./useFinancialView";

export default function 사용자설정({
  보기, customMetricKeys, updateCustomMetricKeys, showCustomSelector, setShowCustomSelector,
}: {
  보기: 재무보기;
  customMetricKeys: string[];
  updateCustomMetricKeys: (keys: string[]) => void;
  showCustomSelector: boolean;
  setShowCustomSelector: Dispatch<SetStateAction<boolean>>;
}) {
  const { finPeriod, setFinPeriod, 표, allYears, getVal, 원화표시, fmtFin, fmtEpsBps, 돈눈금, chartH, 막대그래프 } = 보기;
  const selectedOpts = customMetricKeys.map(k => FIN_CUSTOM_OPTS.find(o => o.key === k)).filter((o): o is typeof FIN_CUSTOM_OPTS[number] => !!o);
  /* 배수(fmt "x")는 밸류에이션 칸과 같은 '12.34배' — 예전엔 여기만 '12.30x' 라 같은 PER 이 둘로 읽혔다 */
  const fmtVal = (opt: typeof FIN_CUSTOM_OPTS[number], v: number) => {
    if (opt.fmt === "fin") return fmtFin(v);
    if (opt.fmt === "pct") return `${v.toFixed(1)}%`;
    if (opt.fmt === "ratio_pct") return `${(v * 100).toFixed(0)}%`;
    if (opt.fmt === "epsbps") return fmtEpsBps(v)!;
    return 배수글(v) ?? "—";
  };
  const UNIT_GROUPS = [
    { fmts: ["fin"], label: 원화표시 ? "금액 (조원 / 억원)" : "금액 (B / M)", yFmt: 돈눈금 },
    {
      fmts: ["epsbps"],
      label: 원화표시 ? "주당 (원)" : "주당 ($)",
      yFmt: (v: number) => fmtEpsBps(v)!,
    },
    { fmts: ["pct", "ratio_pct"], label: "비율 (%)", yFmt: (v: number) => `${Number(v.toFixed(1))}%` },
    { fmts: ["x"], label: "배수 (배)", yFmt: (v: number) => `${Number(v.toFixed(2))}배` },
  ];
  /* 색 — 같은 그래프(단위 묶음) 안에서 차례대로. 예전엔 고른 차례 전체로 열 가지 색을 돌려 써서, 한 그래프에
     비슷한 색이 둘 서거나 열한째부터 첫 색이 되풀이됐다. 아홉째부터는 회색(기타) */
  const 색표: Record<string, string> = {};
  for (const g of UNIT_GROUPS) {
    selectedOpts.filter((o) => g.fmts.includes(o.fmt)).forEach((o, i) => { 색표[o.key] = 계열(i); });
  }
  // 아래 표와 같은 값으로 — 단위(금액·주당·비율·배수)마다 그래프 하나씩
  const chartData = allYears.map((year: string) => {
    const row: any = { year };
    selectedOpts.forEach(opt => { row[opt.key] = getVal(opt.key, year); });
    return row;
  });

  return (
    <div className="flex flex-col gap-4">
      {/* 기간 토글 */}
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-text-muted">지표 선택 후 차트·표로 확인</span>
        <PeriodToggle finPeriod={finPeriod} setFinPeriod={setFinPeriod}/>
      </div>

      {/* 지표 관리 —
          관심종목 탭 관리·내 자산 계좌 관리와 같은 모양이다.
          예전에는 "지표 선택"(접이식 칩)과 "순서 조정"(◀▶ 버튼)이
          화면에 늘 펼쳐져 있어, 정작 보려던 차트가 저 아래로
          밀렸다. 순서 바꾸는 방식도 여기만 화살표였다. */}
      <div className="flex items-center gap-2 flex-wrap">
        <button
          onClick={() => setShowCustomSelector(true)}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border text-xs font-semibold text-text-muted hover:text-accent-blue hover:border-accent-blue/40 transition-all"
        >
          <Settings2 size={13} />
          지표 관리
          <span className="text-text-dim font-normal">{customMetricKeys.length}/20</span>
        </button>
        {/* 고른 것을 여기서도 보여준다 — 창을 열지 않고도 무엇을
            보고 있는지 알 수 있게. 누르면 바로 뺀다. 칩 색은 그래프의 그 막대 색을 어둡게 섞은 바탕(칩바탕) —
            흰 글자가 밝은 계열 색 위에서도 읽힌다 */}
        {selectedOpts.map((opt) => (
          <button
            key={opt.key}
            onClick={() => updateCustomMetricKeys(customMetricKeys.filter((k) => k !== opt.key))}
            aria-label={`${opt.label} 빼기`}
            title="눌러서 빼기"
            className="flex items-center gap-1 px-2 py-1 rounded-lg text-xs font-semibold text-white border border-transparent hover:opacity-80 transition-opacity"
            style={{ background: 칩바탕(색표[opt.key]), borderColor: 색표[opt.key] }}
          >
            {opt.label}
            <X size={11} className="opacity-70" />
          </button>
        ))}
      </div>

      {showCustomSelector && (
        <MetricManagerModal
          전체={FIN_CUSTOM_OPTS}
          선택된={customMetricKeys}
          onChange={updateCustomMetricKeys}
          onClose={() => setShowCustomSelector(false)}
          색들={색표}
        />
      )}

      {/* 선택된 지표 없을 때 */}
      {selectedOpts.length === 0 && (
        <div className="rounded-xl border border-border bg-bg-card flex items-center justify-center py-12">
          <p className="text-text-secondary text-sm">위 '지표 관리' 에서 볼 지표를 고르세요</p>
        </div>
      )}

      {/* 차트 — 단위별 분리 */}
      {selectedOpts.length > 0 && allYears.length > 0 && UNIT_GROUPS.map(group => {
        const groupOpts = selectedOpts.filter(opt => group.fmts.includes(opt.fmt));
        if (!groupOpts.length) return null;
        return (
          <div key={group.label} className="rounded-xl overflow-hidden border border-border bg-bg-card">
            <div className="px-4 py-3 border-b border-border">
              <h2 className="text-base font-semibold text-text-primary">추이 차트 — {group.label}</h2>
            </div>
            <div className="p-4">
              {막대그래프({
                열쇠: `사용자:${group.fmts.join(",")}`,
                자료: chartData, 높이: chartH, x: "year", 눈금: group.yFmt,
                값글: (v, 칸) => { const opt = FIN_CUSTOM_OPTS.find((o) => o.key === 칸); return opt ? fmtVal(opt, v) : String(v); },
                계열들: groupOpts.map((opt) => ({ 칸: opt.key, 이름: opt.label, 색: 색표[opt.key] })),
                설명: `${groupOpts.map((o) => o.label).join("·")} 막대 그래프`,
              })}
            </div>
          </div>
        );
      })}

      {/* 테이블 */}
      {selectedOpts.length > 0 && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">데이터 표</h2>
          </div>
          <div className="p-4">
            <TransTable
              rows={selectedOpts.map(opt => ({
                key: opt.key,
                label: opt.label,
                fmt: (v: number) => fmtVal(opt, v),
                색: 색표[opt.key],
              }))}
              {...표}
            />
            {finPeriod === "annual" && customMetricKeys.includes("forward_per") && <선행PER설명 붙임={false} />}
          </div>
        </div>
      )}
    </div>
  );
}
