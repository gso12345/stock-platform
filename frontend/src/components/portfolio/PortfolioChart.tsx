import { useMemo, useState } from "react";
import 차트틀 from "@/components/chart/ChartFrame";
import { 차트빈자리 } from "@/components/chart/ChartState";
import { 툴팁, 원조각, 원조각접기, 원색, 조각색, 기타색 } from "@/utils/chartTheme";
import { fmtKRWCompact } from "@/utils/formatters";
import { Link } from "react-router-dom";
import { 종목주소 } from "@/utils/stockPath";

function autoClassifyAsset(market: string, name: string, symbol: string): string {
  const h = `${name} ${symbol}`.toUpperCase();
  const CC = ["커버드콜","COVERED CALL","COVEREDCALL","BUY WRITE","BUYWRITE","JEPI","JEPQ","QYLD","XYLD","RYLD","DIVO"];
  const BOND = ["채권","국고채","회사채","단기채","장기채","본드","TLT","BND","AGG","SHY","IEF","TIP","LQD","HYG","BNDX","TIGER 미국채","KODEX 국고채"];
  const GOLD = ["금현물","골드","GLD","IAU","GLDM","SGOL","KRX금"];
  if (CC.some(k => h.includes(k.toUpperCase()))) return "커버드콜";
  if (BOND.some(k => h.includes(k.toUpperCase()))) return "채권";
  if (GOLD.some(k => h.includes(k.toUpperCase()))) return "금";
  if (market === "KR") return "국내주식";
  if (market === "US") return "해외주식";
  const isKRListed = /^\d{6}/.test(symbol);
  if (!isKRListed) return "해외주식";
  const OV = ["미국","나스닥","S&P","SP500","차이나","중국","일본","글로벌","선진국","유로","베트남","인도","신흥국","해외"];
  if (OV.some(k => name.includes(k))) return "해외주식";
  return "국내주식";
}

export interface PfItemForChart {
  symbol: string;
  market: string;
  name: string;
  avgPrice: number;
  shares: number;
  currency?: string;
  inputExchangeRate?: number | null;
  currentValueKRW?: number;
  assetClass?: string | null;
}

export interface PfPortfolioForChart {
  id: number;
  name: string;
  items: PfItemForChart[];
}

type ChartMode = "stock" | "type" | "portfolio";

export default function PortfolioChart({
  portfolios,
  exchangeRate,
  title,
  비중만 = false,
}: {
  portfolios: PfPortfolioForChart[];
  exchangeRate: number;
  title?: string;
  /** 금액을 숨기고 몫만 — 비중만 공유한 포트폴리오(피드 글) */
  비중만?: boolean;
}) {
  /* 종목별/자산유형별/포트폴리오별. 기억하지 않는다 — 이 그래프는 남의 포트폴리오(피드 글·프로필)에도 쓰여, 내가
     고른 보기가 남의 글까지 바꾸면 피드의 색 띠(종목별)와 열어 본 원이 서로 다른 그림이 된다 */
  const [고른보기, setMode] = useState<ChartMode>("stock");
  const showPortfolioTab = portfolios.length > 1;
  /* 포트폴리오가 하나로 줄면 '포트폴리오별' 칩이 사라진다 — 기억한 보기가 그것이면 종목별로 */
  const mode: ChartMode = 고른보기 === "portfolio" && !showPortfolioTab ? "stock" : 고른보기;

  const allEnriched = useMemo(() => {
    const map: Record<string, { symbol: string; name: string; market: string; assetType: string; value: number }> = {};
    portfolios.forEach(pf => {
      pf.items.forEach(item => {
        if (!item.symbol) return;
        let value: number;
        if (item.currentValueKRW != null) {
          value = item.currentValueKRW;
        } else {
          const isUSDStock = item.market === "US" || item.market === "ETF";
          // 매입가 환산: currency 우선(사용자가 명시적으로 지정한 통화), 미설정이면 market 기준
          // inputExchangeRate: 매수 당시 환율(항상 실수), exchangeRate: 실시간(0이면 미로드)
          const fx = item.currency === "USD"
            ? (item.inputExchangeRate ?? (exchangeRate > 0 ? exchangeRate : 1))
            : isUSDStock ? (exchangeRate > 0 ? exchangeRate : 1) : 1;
          value = (item.avgPrice ?? 0) * fx * (item.shares ?? 0);
        }
        if (map[item.symbol]) map[item.symbol].value += value;
        else map[item.symbol] = {
          symbol: item.symbol,
          name: item.name || item.symbol,
          market: item.market,
          assetType: item.assetClass ?? autoClassifyAsset(item.market, item.name || "", item.symbol),
          value,
        };
      });
    });
    return Object.values(map).sort((a, b) => b.value - a.value);
  }, [portfolios, exchangeRate]);

  const stockPieData = useMemo(() =>
    allEnriched.filter(e => e.value > 0).map(e => ({ name: e.name, symbol: e.symbol, market: e.market, value: Math.round(e.value) })),
    [allEnriched]
  );

  const typePieData = useMemo(() => {
    const map: Record<string, number> = {};
    allEnriched.filter(e => e.value > 0).forEach(e => { map[e.assetType] = (map[e.assetType] ?? 0) + e.value; });
    return Object.entries(map).sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ name, value: Math.round(value) }));
  }, [allEnriched]);

  const portfolioPieData = useMemo(() =>
    portfolios.map(pf => ({
      name: pf.name,
      value: Math.round(pf.items.reduce((s, item) => {
        if (item.currentValueKRW != null) return s + item.currentValueKRW;
        const isUSDStock = item.market === "US" || item.market === "ETF";
        const fx = item.currency === "USD"
          ? (item.inputExchangeRate ?? (exchangeRate > 0 ? exchangeRate : 1))
          : isUSDStock ? (exchangeRate > 0 ? exchangeRate : 1) : 1;
        return s + (item.avgPrice ?? 0) * fx * item.shares;
      }, 0)),
    })).filter(d => d.value > 0),
    [portfolios, exchangeRate]
  );

  /* 큰 차례로 — 원 조각과 목록이 같은 차례·같은 색이어야 어느 조각이 무엇인지 읽힌다 */
  const activePieData = [...(mode === "stock" ? stockPieData : mode === "type" ? typePieData : portfolioPieData)]
    .sort((a, b) => b.value - a.value);
  const legendData = mode === "stock" ? allEnriched : activePieData.map(e => ({ ...e, symbol: (e as any).symbol, market: (e as any).market }));
  /* 원은 일곱 + 기타로 접는다(아홉 이상일 때) — 작은 조각 열 개가 색을 돌려 쓰며 같은 색으로 붙어 있던 것 */
  const 원자료 = 원조각접기(activePieData);
  const total = activePieData.reduce((s, e) => s + e.value, 0);

  const TABS: { id: ChartMode; label: string }[] = [
    { id: "stock", label: "종목별" },
    { id: "type", label: "자산유형별" },
    ...(showPortfolioTab ? [{ id: "portfolio" as ChartMode, label: "포트폴리오별" }] : []),
  ];
  const 보기이름 = TABS.find((t) => t.id === mode)?.label ?? "";
  const 설명 = `${보기이름} 비중 원 그래프 — ` + 원자료.slice(0, 3)
    .map((d) => `${d.name} ${total > 0 ? ((d.value / total) * 100).toFixed(1) : 0}%`).join(", ")
    + (원자료.length > 3 ? ` 외 ${원자료.length - 3}` : "");

  return (
    <div className="bg-bg-card border border-border rounded-2xl overflow-hidden">
      <div className="flex items-center justify-between border-b border-border px-4 pt-3 pb-0">
        <div className="flex">
          {TABS.map(({ id, label }) => (
            <button key={id} onClick={() => setMode(id)} aria-pressed={mode === id}
              className={`px-3 py-2.5 text-xs font-semibold border-b-2 -mb-px transition-all ${
                mode === id ? "border-accent-blue text-accent-blue" : "border-transparent text-text-muted hover:text-text-primary"
              }`}
            >{label}</button>
          ))}
        </div>
        {title && <span className="text-xs font-semibold text-text-muted pb-2">{title}</span>}
      </div>

      <div className="p-4">
        {legendData.length === 0 ? (
          <차트빈자리 높이={160} 글="아직 담은 종목이 없어요" />
        ) : (
          <div className="flex flex-col sm:flex-row gap-3 sm:gap-4 items-center sm:items-start">
            <div className="flex-shrink-0 w-full sm:w-44">
              <차트틀 height={180} 설명={설명}>
                {(R) => (
                  <R.PieChart key={mode}>
                    <R.Pie
                      data={원자료} dataKey="value" nameKey="name"
                      cx="50%" cy="50%" outerRadius={72} innerRadius={30}
                      {...원조각}
                    >
                      {원자료.map((d, i) => <R.Cell key={d.name} fill={원색(d, i)} />)}
                    </R.Pie>
                    {/* 다른 그래프와 같은 상자 — 예전엔 어두운 색을 박아 두어 밝은 화면에서도 검은 상자가 떴다.
                        조각 이름과 몫까지 — 예전엔 금액만 떠서 어느 조각인지 목록과 맞춰 봐야 했다 */}
                    <R.Tooltip
                      {...툴팁}
                      itemStyle={{ color: "var(--text-primary)" }}
                      formatter={(v: any, n: any, item: any) => {
                        const 몫 = total > 0 ? `${((Number(v) / total) * 100).toFixed(1)}%` : "";
                        const 묶음 = item?.payload?.묶음 ? ` (${item.payload.묶음}개)` : "";
                        const 값들 = [비중만 ? "" : fmtKRWCompact(Number(v)), 몫].filter(Boolean);
                        return [값들.join(" · "), `${n}${묶음}`];
                      }}
                    />
                  </R.PieChart>
                )}
              </차트틀>
            </div>
            <div className="flex-1 min-w-0 w-full self-center flex flex-col gap-0.5 py-1">
              {(() => {
                return legendData.map((entry) => {
                  const pct = total > 0 ? (entry.value / total) * 100 : 0;
                  const e = entry as any;
                  /* 원에 없는 줄(매입가가 없어 0원)은 회색 — 조각이 없는데 색이 있으면 어느 조각인지 찾게 된다 */
                  const 자리 = activePieData.findIndex(d => d.name === entry.name);
                  const color = 자리 >= 0 ? 조각색(자리, activePieData.length) : 기타색;
                  return (
                    <div key={entry.name} className="flex items-center gap-2 py-1">
                      <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: color }} data-testid="조각점" />
                      {mode === "stock" && e.symbol && e.market ? (
                        /* 주소는 종목주소 한 규칙으로 — 보유 종목은 늘 눌러 갈 수 있어야 해 꼴이 어긋나도 인코딩해 잇는다 */
                        <Link to={종목주소(e.market, e.symbol) ?? `/stocks/${e.market}/${encodeURIComponent(e.symbol)}`} className="flex-1 text-xs text-text-secondary hover:text-accent-blue truncate min-w-0 transition-colors">
                          {entry.name}
                        </Link>
                      ) : (
                        <span className="flex-1 text-xs text-text-secondary truncate min-w-0">{entry.name}</span>
                      )}
                      <div className="flex-shrink-0 w-16 h-1.5 bg-bg-elevated rounded-full overflow-hidden hidden sm:block">
                        <div className="h-full rounded-full transition-all" style={{ width: `${Math.min(100, pct)}%`, background: color }} />
                      </div>
                      <span className="text-xs font-mono font-semibold text-text-primary w-12 whitespace-nowrap text-right flex-shrink-0">
                        {entry.value > 0 ? `${pct.toFixed(1)}%` : "—"}
                      </span>
                      {!비중만 && (
                        <span className="text-xs font-mono text-text-muted text-right flex-shrink-0 w-20 hidden sm:block">
                          {entry.value > 0 ? fmtKRWCompact(entry.value) : "매입가 미설정"}
                        </span>
                      )}
                    </div>
                  );
                });
              })()}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
