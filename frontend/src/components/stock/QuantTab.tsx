/**
 * 퀀트점수 탭 — 받기·다시 묻기·기준 수정은 여기, 그리기는 QuantScoreView.
 *
 * 예전엔 이 상태와 질의가 StockDetail.tsx 본체에 있었다(그 파일은 이미 너무 길었다). 기준을 고칠 때마다 종목 상세
 * 전체가 다시 그려졌고, '모으는 중이면 몇 번 더 묻기' 가 셈을 잘못했다(아래 퀀트재촉).
 */
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient, type Query } from "@tanstack/react-query";
import { HelpCircle, Settings2 } from "lucide-react";
import { stocksApi } from "@/api/stocks";
import type { QuantScoreResult } from "@/api/quant";
import type { QuantEnabledMetrics, QuantWeights } from "@/api/stocks";
import { useQuantSettings, QUANT_DEFAULT_WEIGHTS } from "@/hooks/useQuantSettings";
import QuantSettingsPanel from "@/components/quant/QuantSettingsPanel";
import QuantScoreView from "@/components/stock/QuantScoreView";
import { GRADE_BANDS, gradeColor } from "@/utils/quant";

/** 모으는 중이면 몇 번까지, 얼마 간격으로 다시 묻나 */
export const 퀀트재촉횟수 = 4;
export const 퀀트재촉간격 = 3_000;

/** 아직 모으는 중인가 — 서버가 pending 을 주면 그것을, 예전 서버면 '빈 지표가 있나' 로 어림한다 */
export function 모으는중인가(점수: QuantScoreResult | undefined): boolean {
  if (!점수) return false;
  if (typeof 점수.pending === "boolean") return 점수.pending;
  return 점수.factors.some((f) => f.metrics.some((mt) => mt.value == null));
}

/**
 * react-query 의 refetchInterval — 모으는 중이면 몇 번만 다시 묻는다.
 *
 * 예전엔 함수 안에서 바깥 카운터(useRef)를 올렸다. 그런데 react-query 는 이 함수를 **그릴 때마다**(옵션을 맞출 때)
 * 부른다 — 실시간 시세가 들어와 화면이 다시 그려질 때마다 횟수가 줄어, '네 번 다시 묻기' 가 실제로는 한두 번에
 * 끝났다(점검). 질의가 스스로 센 '받은 횟수'(dataUpdateCount)만 본다. 실패하면 다시 묻지 않는다(화면의 '다시 시도').
 */
export function 퀀트재촉(q: Query<QuantScoreResult, Error, QuantScoreResult, readonly unknown[]>): number | false {
  if (q.state.status === "error") return false;
  if (!모으는중인가(q.state.data)) return false;
  return (q.state.dataUpdateCount ?? 0) <= 퀀트재촉횟수 ? 퀀트재촉간격 : false;
}

export default function QuantTab({ market, symbol, isLoggedIn }: {
  market: string;
  symbol: string;
  isLoggedIn: boolean;
}) {
  const qc = useQueryClient();
  const [showGradeHelp, setShowGradeHelp] = useState(false);
  /* 서버가 준 가중치로 편집 초안을 한 번만 맞춘다 — 그 뒤에는 사람이 고친 것이 이긴다 */
  const quantSynced = useRef(false);
  const [quantSyncSource, setQuantSyncSource] = useState<{ weights?: QuantWeights; enabled_metrics?: QuantEnabledMetrics }>({});
  const quantSettings = useQuantSettings(quantSyncSource.weights, quantSyncSource.enabled_metrics);
  const { weights: quantWeights, metrics: quantMetrics, showSettings: showQuantSettings, setShowSettings: setShowQuantSettings } = quantSettings;

  const 열쇠 = ["quant-score", market, symbol, quantWeights, quantMetrics] as readonly unknown[];
  const { data: quantScore, isLoading, error, refetch } = useQuery({
    queryKey: 열쇠,
    queryFn: () => stocksApi.getQuantScore(market, symbol, quantWeights ?? undefined, quantMetrics ?? undefined),
    enabled: !!symbol,
    retry: 1,
    staleTime: 60_000,
    refetchInterval: 퀀트재촉,
  });

  useEffect(() => {
    if (quantScore && !quantSynced.current) {
      quantSynced.current = true;
      setQuantSyncSource({ weights: quantScore.weights, enabled_metrics: quantScore.enabled_metrics });
    }
  }, [quantScore]);

  /* '점수가 바뀔 수 있어요' 는 실제로 다시 묻는 동안만 — 재촉을 다 쓰고 나면 더 안 바뀐다 */
  const 받은횟수 = qc.getQueryState(열쇠)?.dataUpdateCount ?? 0;
  const 모으는중 = 모으는중인가(quantScore) && 받은횟수 <= 퀀트재촉횟수;

  return (
    <QuantScoreView
      quantScore={quantScore}
      받는중={isLoading}
      모으는중={모으는중}
      오류={error && !quantScore ? error : undefined}
      다시={() => refetch()}
      설정버튼={
        <div className="flex items-center gap-1.5 shrink-0">
          {/* 등급 기준은 점수 옆에 있어야 한다 — 등급을 보고 '이게 몇 점부터인가' 가 바로 다음 물음이다 */}
          <div className="relative">
            <button
              onClick={() => setShowGradeHelp((v) => !v)}
              aria-expanded={showGradeHelp}
              className={`flex items-center justify-center w-11 h-11 rounded-lg border transition-colors ${
                showGradeHelp ? "border-accent-blue text-accent-blue bg-accent-blue/5"
                              : "border-border text-text-muted hover:text-text-primary hover:border-accent-blue/40"}`}
              title="등급 기준 보기" aria-label="등급 기준 보기"
            >
              <HelpCircle size={13}/>
            </button>
            {showGradeHelp && (
              <div className="absolute right-0 top-12 z-20 w-52 rounded-xl border border-border bg-bg-elevated shadow-float p-3 flex flex-col gap-1.5">
                <span className="text-xs font-semibold text-text-secondary pb-1">점수 → 등급</span>
                {GRADE_BANDS.map((b) => (
                  <div key={b.grade} className="flex items-center justify-between text-xs">
                    <span className={`font-bold ${gradeColor(b.grade)}`}>{b.grade}</span>
                    <span className="text-text-secondary font-mono">{b.range}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <button
            onClick={() => setShowQuantSettings((v) => !v)}
            aria-expanded={showQuantSettings}
            className={`flex items-center gap-1.5 px-2.5 h-11 rounded-lg text-xs font-semibold border transition-colors whitespace-nowrap ${
              showQuantSettings ? "border-accent-blue text-accent-blue bg-accent-blue/5"
                                : "border-border text-text-muted hover:text-text-primary hover:border-accent-blue/40"}`}
          >
            <Settings2 size={13}/>기준 수정
          </button>
        </div>
      }
      설정패널={showQuantSettings && (
        <QuantSettingsPanel
          weightsDraft={quantSettings.weightsDraft}
          metricsDraft={quantSettings.metricsDraft}
          onUpdateWeight={quantSettings.updateWeight}
          onToggleMetric={quantSettings.toggleMetric}
          onReset={quantSettings.resetToDefault}
          onSave={() => quantSettings.save.mutate({ weights: quantSettings.weightsDraft ?? QUANT_DEFAULT_WEIGHTS, metrics: quantSettings.metricsDraft ?? {} })}
          onClose={() => setShowQuantSettings(false)}
          isSaving={quantSettings.save.isPending}
          isLoggedIn={isLoggedIn}
          saveMsg={quantSettings.saveMsg}
        />
      )}
    />
  );
}
