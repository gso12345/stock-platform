/** 비중 탭 — 원그래프와 지도. 종목별·자산유형별·포트폴리오별로 갈아 본다. */
import { useMemo, useEffect } from "react";
import { use저장된값 } from "@/hooks/useSaved";
import { Card } from "@/components/ui";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { PieChart as PieIcon, Grid2x2 } from "lucide-react";
import 차트틀 from "@/components/chart/ChartFrame";
import { 툴팁, 원조각, 원조각접기, 원색 } from "@/utils/chartTheme";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { resolveAssetClass } from "@/utils/assetClass";
import type { ChartMode, EnrichedItem } from "@/types/portfolio";
import 자산지도, { type 지도칸 } from "./AssetTreemap";
import 다른기준비중 from "./OtherWeights";
import { 구획고름, 구획안고름 } from "@/utils/designClasses";
import { useNavigate } from "react-router-dom";
import { use돈 } from "@/hooks/useMoney";
import { useSettingsStore } from "@/store/settingsStore";
import type { PortfolioMeta } from "@/types/portfolio";

export function 비중탭({ isLoggedIn, isAllView, portfolios, enriched, previewEnrichedLive, allDisplayEnriched }: {
  isLoggedIn: boolean;
  isAllView: boolean;
  portfolios: PortfolioMeta[];
  enriched: EnrichedItem[];
  previewEnrichedLive: EnrichedItem[];
  allDisplayEnriched: EnrichedItem[];
}) {
  const navigate = useNavigate();
  const 돈 = use돈();
  const { 금액가리기 } = useSettingsStore();
  /* 비중의 기준(종목별·자산유형별·포트폴리오별)과 모양(파이·지도)은 그 사람의 습관 — 이 기기에 기억한다 */
  const [chartMode,       setChartMode]       = use저장된값<ChartMode>("내자산비중기준", "stock",
    (v) => v === "stock" || v === "market" || v === "portfolio" ? v : undefined);
  /* 파이 ↔ 지도. 종목이 열 개를 넘으면 파이는 조각이 얇아져 못 읽는다 */
  const [구성모양,        set구성모양]        = use저장된값<"파이" | "지도">("내자산비중모양", "파이",
    (v) => v === "파이" || v === "지도" ? v : undefined);
  /* 원그래프 크기만 화면 폭을 따라간다(높이·반지름은 숫자로 넘겨야 해서
     CSS 로 못 바꾼다). 넓은 화면에서 180px 짜리 그래프는 옆의 목록에
     비해 너무 작아 무엇이 큰 조각인지 한눈에 안 들어왔다 */
  const 넓은화면 = use넓은화면();
  const [비중탭줄, 비중탭줄흐림] = use끝흐림<HTMLDivElement>();         // 비중 탭 머리

  /* ── 전체 보기 — 포트폴리오별 비중 ── */
  const portfolioBreakdown = useMemo(() => {
    if (!isAllView) return [];
    const map: Record<string, { id: number | null; name: string; value: number }> = {};
    enriched.forEach((e) => {
      const key = String(e.portfolioId ?? "unknown");
      if (!map[key]) map[key] = { id: e.portfolioId ?? null, name: e.portfolioName || "기타", value: 0 };
      map[key].value += e.currentValueKRW;
    });
    const total = Object.values(map).reduce((s, v) => s + v.value, 0);
    return Object.values(map)
      .map((v) => ({ ...v, weight: total > 0 ? (v.value / total) * 100 : 0 }))
      .sort((a, b) => b.value - a.value);
  }, [enriched, isAllView]);

  /* ── 차트 데이터 ── */
  const stockPieData = useMemo(() => {
    const merged: Record<string, { name: string; value: number }> = {};
    enriched.forEach((e) => {
      const name = (e.market === "US" || e.market === "ETF") ? e.symbol : (e.name || e.symbol);
      if (merged[e.symbol]) merged[e.symbol].value += e.currentValueKRW;
      else merged[e.symbol] = { name, value: e.currentValueKRW };
    });
    /* 다 넘긴다(큰 차례) — 원 그래프가 그릴 때 열 + 기타로 접는다(원조각접기). 예전엔 여기서 열 + 기타로 미리
       접어, 다른 기준 칸(다른기준비중)도 '기타' 를 종목 하나처럼 셌다 */
    return Object.values(merged).sort((a, b) => b.value - a.value)
      .map((e) => ({ name: e.name, value: Math.round(e.value) }));
  }, [enriched]);

  const marketPieData = useMemo(() => {
    const map: Record<string, number> = {};
    enriched.forEach((e) => {
      const cls = resolveAssetClass(e);
      map[cls] = (map[cls] ?? 0) + e.currentValueKRW;
    });
    return Object.entries(map).map(([name, value]) => ({ name, value: Math.round(value) }));
  }, [enriched]);

  const previewStockPie = useMemo(() => previewEnrichedLive.map((e) => ({
    name: e.market === "US" || e.market === "ETF" ? e.symbol : e.name,
    value: e.currentValueKRW,
  })), [previewEnrichedLive]);
  const previewMarketPie = useMemo(() => Object.entries(
    previewEnrichedLive.reduce((acc, e) => { const cls = resolveAssetClass(e); acc[cls] = (acc[cls] ?? 0) + e.currentValueKRW; return acc; }, {} as Record<string, number>)
  ).map(([name, value]) => ({ name, value })), [previewEnrichedLive]);

  const portfolioPieData = useMemo(
    () => portfolioBreakdown.map((p) => ({ name: p.name, value: Math.round(p.value) })),
    [portfolioBreakdown],
  );

  const activePieData = useMemo(
    () => (isLoggedIn
      ? (chartMode === "portfolio" ? portfolioPieData : chartMode === "stock" ? stockPieData : marketPieData)
      : (chartMode === "stock" ? previewStockPie : previewMarketPie)),
    [isLoggedIn, chartMode, portfolioPieData, stockPieData, marketPieData, previewStockPie, previewMarketPie],
  );

  /* 비중 탭의 다른 기준(아주 넓은 화면) — 고른 기준을 뺀 나머지. 포트폴리오별은 전체 보기에서 둘 이상일 때만
     (위 칩과 같은 조건, 로그인 전 예시에는 포트폴리오가 없다) */
  const 다른기준들 = useMemo(() => ([
    { id: "stock" as ChartMode, 제목: "종목별", 덩이들: isLoggedIn ? stockPieData : previewStockPie },
    { id: "market" as ChartMode, 제목: "자산유형별", 덩이들: isLoggedIn ? marketPieData : previewMarketPie },
    ...(isLoggedIn && isAllView && portfolios.length > 1
      ? [{ id: "portfolio" as ChartMode, 제목: "포트폴리오별", 덩이들: portfolioPieData }] : []),
  ]).filter((g) => g.id !== chartMode),
  [isLoggedIn, stockPieData, previewStockPie, marketPieData, previewMarketPie, isAllView, portfolios.length,
   portfolioPieData, chartMode]);

  /* 원 그래프와 그 옆 목록이 그리는 것 — 큰 차례로 일곱 + 기타(아홉 이상일 때). 원 조각과 목록 줄이 하나씩 맞고
     색도 같다(원색). 합계·비율은 매 렌더마다 reduce 를 다시 돌리지 않도록 미리 계산 */
  const pieLegend = useMemo(() => {
    const 접은것 = 원조각접기(activePieData);
    const total = 접은것.reduce((s, e) => s + e.value, 0);
    return 접은것.map((e, i) => ({
      ...e,
      색: 원색(e, i),
      pct: total > 0 ? (e.value / total) * 100 : 0,
    }));
  }, [activePieData]);

  /* ── 전체 보기를 벗어나면 포트폴리오별 비중 탭에 머물러 있지 않도록 ── */
  useEffect(() => {
    if (!isAllView && chartMode === "portfolio") setChartMode("stock");
  }, [isAllView, chartMode]); // eslint-disable-line react-hooks/exhaustive-deps

  /* ── 자산 지도(트리맵) 칸 ──
     파이와 같은 세 가지 갈래를 그대로 쓰되, 파이처럼 열한 번째부터
     '기타' 로 뭉치지 않는다 — 지도는 칸이 많아도 읽히는 것이 요점이다.

     색은 오늘 등락이다. 시세를 하나도 못 받은 묶음은 0% 가 아니라
     '모름'(null)이어야 한다. 0 으로 적으면 '안 움직였다' 는 거짓말이 된다. */
  const 지도칸들 = useMemo<지도칸[]>(() => {
    const 묶기 = (열쇠: (e: EnrichedItem) => string, 이름짓기: (e: EnrichedItem) => string) => {
      const 칸 = new Map<string, { name: string; 평가: number; 오늘: number; 안다: boolean }>();
      for (const e of allDisplayEnriched) {
        const k = 열쇠(e);
        const c = 칸.get(k) ?? { name: 이름짓기(e), 평가: 0, 오늘: 0, 안다: false };
        c.평가 += e.currentValueKRW;
        c.오늘 += e.dailyChangeKRW ?? 0;
        if (e.전일대비율 != null) c.안다 = true;
        칸.set(k, c);
      }
      const 총 = [...칸.values()].reduce((s, c) => s + c.평가, 0);
      return [...칸.entries()].map(([k, c]) => {
        const 어제 = c.평가 - c.오늘;
        return {
          key: k,
          name: c.name,
          value: Math.round(c.평가),
          등락률: c.안다 && 어제 !== 0 ? (c.오늘 / 어제) * 100 : null,
          비중: 총 > 0 ? (c.평가 / 총) * 100 : 0,
        };
      }).sort((a, b) => b.value - a.value);
    };
    if (chartMode === "portfolio") {
      return 묶기((e) => String(e.portfolioId ?? "기타"), (e) => e.portfolioName || "기타");
    }
    if (chartMode === "market") {
      return 묶기((e) => resolveAssetClass(e), (e) => resolveAssetClass(e));
    }
    return 묶기((e) => e.symbol,
      (e) => ((e.market === "US" || e.market === "ETF") ? e.symbol : (e.name || e.symbol)));
  }, [allDisplayEnriched, chartMode]);

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-center justify-between border-b border-border -mx-4 px-4 pb-0 gap-2">
        <div ref={비중탭줄} className={`flex overflow-x-auto scrollbar-hide ${비중탭줄흐림}`}>
          {([
            { id: "stock",  label: "종목별" },
            { id: "market", label: "자산유형별" },
            ...(isAllView && portfolios.length > 1 ? [{ id: "portfolio", label: "포트폴리오별" }] : []),
          ] as { id: ChartMode; label: string }[]).map(({ id, label }) => (
            <button key={id} onClick={() => setChartMode(id)}
              className={`px-4 py-2.5 text-xs font-semibold border-b-2 -mb-px transition-all whitespace-nowrap ${
                chartMode === id ? "border-accent-blue text-accent-blue" : "border-transparent text-text-muted hover:text-text-primary"
              }`}
            >{label}</button>
          ))}
        </div>
        {/* 파이 ↔ 지도.
            파이는 종목이 예닐곱 개를 넘으면 조각이 얇아져 못 읽는다.
            그래서 열한 번째부터 '기타' 로 뭉쳐 두고 있었는데, 스무
            종목을 가진 사람에게는 절반이 '기타' 인 그림이 된다. */}
        <div className="flex gap-0.5 p-0.5 mb-1.5 rounded-lg bg-bg-hover classic:border classic:border-border classic:bg-bg-primary shrink-0 self-center">
          {([
            { id: "파이", icon: PieIcon,  label: "원그래프로 보기" },
            { id: "지도", icon: Grid2x2,  label: "지도로 보기" },
          ] as const).map((v) => (
            <button key={v.id} onClick={() => set구성모양(v.id)}
              aria-pressed={구성모양 === v.id} aria-label={v.label} title={v.label}
              className={`p-1.5 rounded-lg transition-all ${
                구성모양 === v.id ? 구획고름 : 구획안고름
              }`}
            >
              <v.icon size={13} />
            </button>
          ))}
        </div>
      </div>
      {/* 아주 넓은 화면(xl)에서는 고른 기준 옆에 다른 기준(다른기준비중) — 칩을 갈아 끼우지 않고 한눈에 */}
      <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:gap-6">
      <div className="flex-1 min-w-0">
      {구성모양 === "지도" ? (
        <자산지도
          칸들={지도칸들}
          /* 넓은 화면에서는 높게 — 220px 에 종목이 스무 개쯤이면 칸이 작아져 이름이 빠진다 */
          height={넓은화면 ? 340 : 220}
          가림={금액가리기}
          onSelect={(이름) => {
            /* 지도 칸은 이름만 안다. 종목별일 때만 종목으로 보낸다 —
               '국내주식' 이나 '연금저축' 을 종목코드로 열 수는 없다 */
            if (chartMode !== "stock") return;
            const 것 = allDisplayEnriched.find((e) => (e.name || e.symbol) === 이름 || e.symbol === 이름);
            if (것) navigate(`/stocks/${것.market}/${encodeURIComponent(것.symbol)}`);
          }}
        />
      ) : activePieData.length > 0 ? (
        /* 목록 폭에 상한이 있어(아래) 아주 넓은 화면에서는 남는 자리가
           생긴다 — 왼쪽에 몰지 않고 그래프와 목록을 가운데로 모은다 */
        <div className="flex flex-col sm:flex-row gap-2 sm:gap-4 lg:gap-8 items-center sm:items-start lg:items-center lg:justify-center">
          {/* 파이 차트 — 넓은 화면에서는 크게(넓은화면 참고) */}
          <div className="flex-shrink-0 w-full sm:w-44 lg:w-64">
            <차트틀 height={넓은화면 ? 250 : 180}
              설명={`비중 원 그래프 — ${pieLegend.slice(0, 3).map((e) => `${e.name} ${e.pct.toFixed(1)}%`).join(", ")}${pieLegend.length > 3 ? ` 외 ${pieLegend.length - 3}` : ""}`}>
              {(R) => (
              <R.PieChart key={chartMode}>
                <R.Pie
                  data={pieLegend} dataKey="value" nameKey="name"
                  cx="50%" cy="50%" outerRadius={넓은화면 ? 108 : 72} innerRadius={넓은화면 ? 52 : 30}
                  {...원조각}
                >
                  {pieLegend.map((e) => (
                    <R.Cell key={e.name} fill={e.색} />
                  ))}
                </R.Pie>
                {/* 조각 이름·몫까지 — 예전엔 금액만 떠서 어느 조각인지 목록과 맞춰 봐야 했다 */}
                <R.Tooltip
                  {...툴팁}
                  itemStyle={{ color: "var(--text-primary)" }}
                  formatter={(v: number, n: string, item: any) =>
                    [`${돈.원줄임(Number(v))} · ${(item?.payload?.pct ?? 0).toFixed(1)}%`,
                     item?.payload?.묶음 ? `${n} (${item.payload.묶음}개)` : n]}
                />
              </R.PieChart>
              )}
            </차트틀>
          </div>
          {/* 우측 목록 — 넓은 화면에서는 두 줄로 나눈다. 한 줄로 두면 종목
              이름과 그 비중·금액이 1,000px 떨어져 눈으로 짝을 못 맞췄다 */}
          <div className="flex-1 min-w-0 w-full self-center flex flex-col gap-0.5 py-1 lg:grid lg:grid-cols-2 lg:grid-flow-col lg:gap-x-10 lg:gap-y-0.5 lg:max-w-[760px]"
            /* 왼쪽 줄을 위에서 아래로 다 채운 뒤 오른쪽으로 — 큰 순서가
               1·2·3… 으로 내려가며 읽힌다(가로로 채우면 1위 왼쪽, 2위 오른쪽) */
            style={{ gridTemplateRows: `repeat(${Math.ceil(pieLegend.length / 2)}, auto)` }}>
            {pieLegend.map((entry) => {
                const pct = entry.pct;
                return (
                  <div key={entry.name} className="flex items-center gap-2 py-1">
                    <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" data-testid="조각점"
                      style={{ background: entry.색 }} />
                    {/* 이름이 먼저다 — PC 의 두 줄 범례에서는 작은 막대(원그래프와 같은 말)를 빼고 그 자리를 이름에
                        준다. 예전엔 1024~1280px 에서 이름 칸이 50px 로 눌려 'TIG…' 처럼 안 보였다
                        (사용자: "내 자산 비중에 PC로하면 종목명이 안떠") */}
                    <span className="flex-1 text-xs text-text-secondary truncate min-w-[4.5rem]" title={entry.name}>
                      {entry.name}
                      {"묶음" in entry && entry.묶음 != null && <span className="text-text-dim"> {entry.묶음}개</span>}
                    </span>
                    <div className="flex-shrink-0 w-16 h-1.5 bg-bg-elevated rounded-full overflow-hidden hidden sm:block lg:hidden 2xl:block">
                      <div className="h-full rounded-full transition-all"
                        style={{ width: `${Math.min(100, pct)}%`, background: entry.색 }} />
                    </div>
                    <span className="text-xs font-mono font-semibold text-text-primary w-12 whitespace-nowrap text-right flex-shrink-0">
                      {pct.toFixed(1)}%
                    </span>
                    <span className="text-xs font-mono text-text-muted text-right flex-shrink-0 w-20 hidden sm:block">
                      {돈.원줄임(entry.value)}
                    </span>
                  </div>
                );
              })}
          </div>
        </div>
      ) : (
        <div className="h-[180px] flex items-center justify-center text-text-muted text-sm">데이터 없음</div>
      )}
      </div>
      {다른기준들.length > 0 && (
        <aside className="hidden xl:flex flex-col gap-3 w-64 shrink-0" aria-label="다른 기준으로 본 비중">
          {다른기준들.map((g) => (
            <다른기준비중 key={g.id} 제목={g.제목} 덩이들={g.덩이들}
              onSelect={() => setChartMode(g.id)} />
          ))}
        </aside>
      )}
      </div>
    </Card>
  );
}
