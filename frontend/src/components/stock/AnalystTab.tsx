import React from "react";

/**
 * 종목 상세의 투자의견 탭.
 *
 * 한 파일이 3,173줄이었다. 이 탭 한 칸을 고치려 해도 그 전체를 건드려야
 * 했고, 차트만 보고 나가는 사람도 여덟 탭의 코드를 다 받았다.
 *
 * 필요한 값은 전부 인자로 받는다 — 하나라도 빠지면 빌드가 짚어 준다.
 *
 * 색 — 매수·매도는 사용자가 고른 오름·내림 색(초록/빨강 또는 빨강/파랑)을 따른다. 보유는 회색(가운데). 예전엔 늘
 * 초록=매수·빨강=매도·노랑=보유라, 빨강/파랑을 쓰는 사람에게 빨강 막대가 '매도' 인지 '오름' 인지 헷갈렸고, 가운데
 * 노랑은 경고처럼 읽혔다. 그래프는 재무 탭과 같은 모양(utils/chartTheme)이다.
 *
 * 값을 적는 규칙은 종목 상세 한 자리(utils/종목표기)를 따른다 — 가격은 '₩71,500'·'$245.50'(예전 목표가는 소수를
 * 버려 '$245' 였다), 등급은 한국어('Overweight' → '비중확대'), 합의는 글자와 색이 같은 경계.
 */
import type { 전망응답 } from "@/types";
import { Tabs, 못불러옴 } from "@/components/ui";
import { fmtKRW, fmtUSD } from "@/utils/formatters";
import { 가격글, 배수글, 등급한글, 등급쪽, 의견변화, 합의점수, 합의이름, 합의쪽 } from "@/utils/종목표기";
import { 격자, 축, 툴팁, 계열표, 막대, 막대묶음, 막대커서, 돈눈금, 기타색 } from "@/utils/chartTheme";
import { useSettingsStore } from "@/store/settingsStore";
import { 오름색, 내림색, usePnlColors } from "@/hooks/usePnlColors";
import 차트틀 from "@/components/chart/ChartFrame";
import 계열토글, { use숨긴계열, 보이는계열 } from "@/components/chart/계열토글";
import { 차트자리, 차트빈자리 } from "@/components/chart/차트상태";
import { StatCell } from "@/components/stock/DetailBits";


export default function 투자의견탭({
  analystData, analystSubTab, consensusPeriod, exchangeRate, forecasts, loadingForecasts = false, isKR, isMobile, loadingAnalyst, setAnalystSubTab, setConsensusPeriod, setShowKRW, showKRW,
  의견오류, 의견다시, 전망오류, 전망다시,
}: {
  analystData: unknown;
  analystSubTab: "opinion" | "consensus";
  consensusPeriod: "annual" | "quarterly";
  exchangeRate: number;
  forecasts: 전망응답 | undefined;
  /** 컨센서스를 처음 받는 중 — '없다' 와 '아직' 을 가른다 */
  loadingForecasts?: boolean;
  isKR: boolean;
  isMobile: boolean;
  loadingAnalyst: boolean;
  setAnalystSubTab: (v: "opinion" | "consensus") => void;
  setConsensusPeriod: (v: "annual" | "quarterly") => void;
  /* 갱신 함수 형태로도 부른다 — setShowKRW(v => !v) */
  setShowKRW: React.Dispatch<React.SetStateAction<boolean>>;
  showKRW: boolean;
  /** 투자의견을 못 받았을 때의 error — 자료가 없으면 '없다' 대신 '못 불러왔다' 와 다시 시도 */
  의견오류?: unknown;
  의견다시?: () => void;
  /** 컨센서스(전망)를 못 받았을 때의 error */
  전망오류?: unknown;
  전망다시?: () => void;
}) {
    const 배색 = useSettingsStore((s) => s.colorScheme);
    /* 컨센서스 그래프의 매출·영업이익·순이익 — 아래 이름표로 빼고 넣는다(훅은 맨 위에서 — 그래프는 조건부로 그린다) */
    const [숨긴추정, 추정바꾸기] = use숨긴계열("컨센서스");
    const { gain: 오름글, loss: 내림글 } = usePnlColors(배색);
    const ad = analystData as any;
    const pt = ad?.price_targets;
    const cs = ad?.consensus;
    const nc = ad?.naver_consensus; // Naver 컨센서스 (국내 종목)
    const reports: any[] = ad?.reports ?? [];
    const history: any[] = ad?.consensus_history ?? [];

    /* 합의 등급 — 글자와 색이 **같은 경계**(종목표기의 합의이름·합의쪽). 매수 쪽은 오름 색, 매도 쪽은 내림 색,
       보유는 그냥 글자색(노랑은 경고처럼 읽혔다) */
    const { 점수: avgScore, 표수: totalVotes } = 합의점수(cs);
    const ratingLabel = 합의이름(avgScore) ?? "—";
    const 쪽색 = (쪽: 1 | 0 | -1 | null, 가운데: string, 모름: string) =>
      쪽 === 1 ? 오름글 : 쪽 === -1 ? 내림글 : 쪽 === 0 ? 가운데 : 모름;
    const ratingColor = 쪽색(합의쪽(avgScore), "text-text-primary", "text-text-muted");

    const upside = pt?.current && pt?.mean
      ? ((pt.mean - pt.current) / pt.current * 100)
      : null;

    /* 증권사 등급 색 — 매수 쪽 오름 색, 가운데 회색, 매도 쪽 내림 색(등급쪽). 예전엔 'add' 가 'Equal-weight' 안의
       글자로도 걸리는 식으로 낱말 조각을 찾아, 같은 등급이 화면마다 다른 색이었다 */
    const analystGradeColor = (g: string) => 쪽색(등급쪽(g), "text-text-secondary", "text-text-primary");

    /* 등급 글 — 한국어로, 바뀌었으면 '보유 → 매수' */
    const 등급글 = (from: string | null | undefined, to: string | null | undefined): string => {
      const 전 = 등급한글(from), 후 = 등급한글(to);
      if (!후) return 전 || "—";
      return 전 && 전 !== 후 ? `${전} → ${후}` : 후;
    };

    /* 액션 칸 — 등급 변화와 목표가 변화를 함께 읽는다(의견변화). 오르는 쪽은 오름 색, 내리는 쪽은 내림 색.
       '신규'는 오르지도 내리지도 않았다 — 예전 파랑 칩은 빨강=오름 설정에서 '내림' 으로 읽혔다. 그래서 테두리만 */
    const actionLabel = (a: string, pa: string) => {
      const { 글, 쪽 } = 의견변화(a, pa);
      const 신규 = (a ?? "").toLowerCase().trim() === "init";
      const color = 신규 ? "text-text-primary bg-bg-elevated ring-1 ring-inset ring-border"
        : 쪽 === 1 ? `${오름글} bg-bg-elevated`
        : 쪽 === -1 ? `${내림글} bg-bg-elevated`
        : "text-text-muted bg-bg-elevated";
      return { text: 글, color };
    };

    /* 가격 — 종목표기의 가격글 한 규칙(원화로 보기를 켜면 환율을 곱한 원). 목표가도 현재가와 같은 자릿수로 적는다 —
       예전 fmtPrice0 은 소수를 버려 '$245.50' 목표가가 '$245' 였다 */
    const 돈 = { isKR, 원화로: showKRW, 환율: exchangeRate };
    const fmtPrice = (v: number | null | undefined): string => 가격글(v, 돈) ?? "—";
    const fmtPrice0 = fmtPrice;
    const fmtAmtKRW = (v: number): string => {
      if (isKR) return fmtKRW(v);
      if (showKRW) return fmtKRW(v * exchangeRate);
      return fmtUSD(v);
    };

    /* 의견 분포 — 갈리는 눈금(가운데 회색). 강한 쪽은 진하게, 약한 쪽은 옅게 */
    const 분포 = [
      { label: "강력매수", key: "strong_buy",  색: 오름색(배색), 옅게: false },
      { label: "매수",     key: "buy",         색: 오름색(배색), 옅게: true },
      { label: "보유",     key: "hold",        색: 기타색,       옅게: false },
      { label: "매도",     key: "sell",        색: 내림색(배색), 옅게: true },
      { label: "강력매도", key: "strong_sell", 색: 내림색(배색), 옅게: false },
    ];

    return (
      <div className="flex flex-col gap-4">
        {/* 서브탭 + 원화 환산 토글 */}
        <div className="flex items-center justify-between flex-wrap gap-2">
          <Tabs
            fill={false} size="md" className="w-fit"
            ariaLabel="애널리스트 항목"
            tabs={[{ id: "opinion", label: "투자의견" }, { id: "consensus", label: "컨센서스" }]}
            active={analystSubTab}
            onChange={(id) => setAnalystSubTab(id as any)}
          />
          {!isKR && (
            <button
              aria-pressed={showKRW} onClick={() => setShowKRW(v => !v)}
              className={`flex items-center gap-1.5 px-3 py-1.5 text-sm font-semibold rounded-lg border transition-all ${
                showKRW
                  ? "bg-accent-blue/20 border-accent-blue/50 text-accent-blue"
                  : "border-border text-text-muted hover:text-text-primary hover:border-accent-blue/40"
              }`}
            >
              ₩ 원화
              {showKRW && <span className="text-2xs text-text-muted">(1USD≈{exchangeRate.toLocaleString("ko-KR")}₩)</span>}
            </button>
          )}
        </div>

        {analystSubTab==="opinion" && (loadingAnalyst ? (
          /* 받는 동안엔 카드 두 장 자리 — 예전엔 가운데 도는 원 하나라, 다 오면 화면이 한꺼번에 밀렸다 */
          <div role="status" aria-label="투자의견 불러오는 중" className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="h-48 rounded-xl bg-bg-elevated animate-pulse" />
            <div className="h-48 rounded-xl bg-bg-elevated animate-pulse" />
          </div>
        ) : !!의견오류 && !ad ? (
          /* 못 받았는데 '자료가 아직 없어요' 라고 하면 이 종목엔 의견이 없는 줄 안다 — 다시 누르면 되는 일이 대부분이다 */
          <div className="rounded-xl border border-border bg-bg-card">
            <못불러옴 사유={의견오류} 다시={의견다시} compact />
          </div>
        ) : !ad || (!pt && !cs && !nc && reports.length === 0) ? (
          <div className="rounded-xl border border-border bg-bg-card flex items-center justify-center py-16">
            <p className="text-text-secondary text-sm">투자의견 자료가 아직 없어요</p>
          </div>
        ) : (
          <>
            {/* ── 컨센서스 보조 정보 (국내: Naver, 해외: 펀더멘털 기반) ── */}
            {nc && (
              <div className="rounded-xl border border-border bg-bg-card p-4 grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="col-span-2 sm:col-span-4">
                  <span className="text-md font-bold text-text-primary classic:text-sm classic:text-text-muted classic:uppercase classic:tracking-widest">{isKR ? "Naver 컨센서스" : "컨센서스 정보"}</span>
                </div>
                {nc.cons_per != null && (
                  <StatCell label="컨센서스 PER" value={배수글(nc.cons_per)} />
                )}
                {nc.cons_eps != null && (
                  <StatCell label="컨센서스 EPS" value={fmtPrice(nc.cons_eps)} />
                )}
                {nc.recommendation && (
                  <StatCell label="투자의견" value={nc.recommendation} />
                )}
                {nc.analyst_count && (
                  <StatCell label="애널리스트 수" value={`${nc.analyst_count}명`} />
                )}
              </div>
            )}

            {/* ── 목표주가 & 합의 등급 ── */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {/* 목표주가 */}
              {pt && (
                <div className="rounded-xl border border-border bg-bg-card p-4 flex flex-col gap-3">
                  <div className="flex items-center justify-between">
                    <span className="text-md font-bold text-text-primary classic:text-sm classic:text-text-muted classic:uppercase classic:tracking-widest">목표주가</span>
                    {upside != null && (
                      <span className={`text-sm font-bold px-2 py-0.5 rounded-full bg-bg-elevated ${upside >= 0 ? 오름글 : 내림글}`}>
                        {upside >= 0 ? "+" : ""}{upside.toFixed(1)}% 상승여력
                      </span>
                    )}
                  </div>
                  {/* 목표가 띠 — 최저~최고 사이에서 지금 값(●)과 평균 목표가(▮)가 어디인지. 예전엔 빨강→노랑→초록
                      무지개 바탕이라 '어느 쪽이 좋은가' 를 색이 말하는 것처럼 읽혔다 */}
                  {pt.low != null && pt.high != null && pt.current != null && (
                    <div className="flex flex-col gap-1">
                      <div className="relative h-2 rounded-full bg-bg-elevated"
                        role="img"
                        aria-label={`목표가 범위 ${fmtPrice0(pt.low)} ~ ${fmtPrice0(pt.high)}, 현재가 ${fmtPrice0(pt.current)}, 평균 목표가 ${fmtPrice0(pt.mean)}`}>
                        {(() => {
                          const range = pt.high - pt.low;
                          const curPct = range > 0 ? Math.min(100, Math.max(0, ((pt.current - pt.low) / range) * 100)) : 50;
                          const meanPct = range > 0 ? Math.min(100, Math.max(0, ((pt.mean - pt.low) / range) * 100)) : 50;
                          return (
                            <>
                              <div className="absolute inset-y-0 rounded-full bg-accent-blue/20" style={{ left: 0, right: 0 }}/>
                              <div className="absolute top-1/2 -translate-y-1/2 w-1 h-4 rounded-sm bg-accent-blue"
                                style={{ left: `calc(${meanPct}% - 2px)` }} title="평균 목표가"/>
                              <div className="absolute top-1/2 -translate-y-1/2 w-3 h-3 rounded-full bg-bg-card border-2 border-text-primary z-10"
                                style={{ left: `calc(${curPct}% - 6px)` }} title="현재가"/>
                            </>
                          );
                        })()}
                      </div>
                      <div className="flex justify-between text-xs text-text-muted font-mono">
                        <span>저 {fmtPrice0(pt.low)}</span>
                        <span className="flex items-center gap-2 font-sans">
                          <span className="flex items-center gap-1"><span aria-hidden="true" className="inline-block w-2 h-2 rounded-full border-2 border-text-primary" />현재가</span>
                          <span className="flex items-center gap-1"><span aria-hidden="true" className="inline-block w-1 h-2.5 rounded-sm bg-accent-blue" />평균</span>
                        </span>
                        <span>고 {fmtPrice0(pt.high)}</span>
                      </div>
                    </div>
                  )}
                  <div className="grid grid-cols-3 gap-2 mt-1">
                    {[
                      { label:"평균", v: pt.mean },
                      { label:"최고", v: pt.high },
                      { label:"최저", v: pt.low },
                    ].map(item => (
                      <div key={item.label} className="flex flex-col gap-0.5 items-center p-2 rounded-lg bg-bg-elevated">
                        <span className="text-xs text-text-muted">{item.label}</span>
                        <span className="text-base font-mono font-bold text-text-primary">
                          {fmtPrice0(item.v)}
                        </span>
                      </div>
                    ))}
                  </div>
                  <div className="text-sm text-text-muted text-center">
                    현재가 {fmtPrice(pt.current ?? 0)} 기준 · {totalVotes}명 애널리스트
                  </div>
                </div>
              )}

              {/* 합의 등급 */}
              {cs && (
                <div className="rounded-xl border border-border bg-bg-card p-4 flex flex-col gap-3">
                  <span className="text-md font-bold text-text-primary classic:text-sm classic:text-text-muted classic:uppercase classic:tracking-widest">투자의견 합의</span>
                  <div className="flex items-center gap-3">
                    <span className={`text-2xl font-bold ${ratingColor}`}>{ratingLabel}</span>
                    {avgScore != null && <span className="text-base text-text-muted font-mono">{avgScore.toFixed(2)} / 5.0</span>}
                  </div>
                  {/* 분포 바 */}
                  <div className="flex flex-col gap-1.5">
                    {분포.map(({ label, key, 색, 옅게 }) => {
                      const cnt = cs[key] ?? 0;
                      const pct = totalVotes > 0 ? (cnt / totalVotes) * 100 : 0;
                      return (
                        <div key={key} className="flex items-center gap-2" data-testid={`의견-${key}`}>
                          <span className="text-xs text-text-muted w-14 flex-shrink-0">{label}</span>
                          <div className="flex-1 h-2 rounded-full bg-bg-elevated overflow-hidden">
                            <div className="h-full rounded-full" style={{ width: `${pct}%`, background: 색, opacity: 옅게 ? 0.55 : 1 }}/>
                          </div>
                          <span className="text-xs font-mono text-text-secondary w-6 text-right">{cnt}</span>
                        </div>
                      );
                    })}
                  </div>
                  {/* 최근 3개월 추이 */}
                  {history.length > 1 && (
                    <div className="border-t border-border pt-2">
                      <p className="text-xs text-text-muted mb-1.5">최근 추이 — 매수 의견 비율</p>
                      <div className="flex gap-2">
                        {history.slice(0, 4).map((h: any, i: number) => {
                          const tot = h.strong_buy + h.buy + h.hold + h.sell + h.strong_sell;
                          const bs = ((h.strong_buy + h.buy) / (tot || 1) * 100).toFixed(0);
                          const label = ["이번달","1개월전","2개월전","3개월전"][i] ?? h.period;
                          return (
                            <div key={i} className="flex-1 flex flex-col items-center gap-0.5 p-1.5 rounded-lg bg-bg-elevated">
                              <span className="text-xs text-text-muted">{label}</span>
                              <span className="text-sm font-bold font-mono text-text-primary">{bs}%</span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* ── 최근 애널리스트 리포트 ── */}
            {reports.length > 0 && (
              <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
                <div className="px-4 py-3 border-b border-border">
                  <span className="text-base font-semibold text-text-primary">최근 애널리스트 리포트</span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-border text-text-muted">
                        <th className="text-left px-4 py-2 font-medium">날짜</th>
                        <th className="text-left px-4 py-2 font-medium">증권사</th>
                        <th className="text-left px-4 py-2 font-medium">투자의견</th>
                        <th className="text-right px-4 py-2 font-medium">목표가</th>
                        <th className="text-center px-4 py-2 font-medium">액션</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reports.map((r: any, i: number) => {
                        const act = actionLabel(r.action, r.price_action);
                        return (
                          <tr key={i} className="border-b border-border/30 hover:bg-bg-hover transition-colors">
                            <td className="px-4 py-2.5 font-mono text-text-muted whitespace-nowrap">{r.date}</td>
                            <td className="px-4 py-2.5 font-semibold text-text-primary whitespace-nowrap">{r.firm || "—"}</td>
                            <td className={`px-4 py-2.5 font-semibold whitespace-nowrap ${analystGradeColor(r.to_grade)}`}>{등급글(r.from_grade, r.to_grade)}</td>
                            <td className="px-4 py-2.5 text-right font-mono text-text-primary whitespace-nowrap">
                              {fmtPrice0(r.target)}
                              {r.prior_target != null && r.target != null && r.prior_target !== r.target && (
                                <span className="text-text-muted ml-1 text-2xs">
                                  ({r.target > r.prior_target ? "↑" : "↓"}{fmtPrice0(r.prior_target)})
                                </span>
                              )}
                            </td>
                            <td className="px-4 py-2.5 text-center whitespace-nowrap">
                              <span className={`px-2 py-0.5 rounded-full text-2xs font-bold whitespace-nowrap ${act.color}`}>{act.text}</span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        ))}

        {analystSubTab==="consensus" && (() => {
          const fcstData = forecasts?.[consensusPeriod] ?? [];
          const chartHSm = isMobile ? 185 : 240;
          const 기간고르기 = (
            /* 연간/분기 토글 */
            <div className="flex gap-1 p-0.5 rounded-lg border border-border bg-bg-primary w-fit">
              {(["annual","quarterly"] as const).map(k => (
                <button key={k} onClick={() => setConsensusPeriod(k)} aria-pressed={consensusPeriod===k}
                  className={`px-3 py-1 text-sm font-semibold rounded-lg transition-all ${consensusPeriod===k?"bg-accent-blue text-white":"text-text-muted hover:text-text-primary"}`}>
                  {k==="annual" ? "연간" : "분기"}
                </button>
              ))}
            </div>
          );
          /* 컨센서스는 따로 받는다(forecasts). 아직 안 왔으면 자리를, 못 받았으면 '못 불러왔다' 와 다시 시도를, 왔는데
             비었으면 '없다' 를 — 예전엔 받는 동안에도, 못 받았을 때도 '컨센서스 데이터가 없습니다' 였다 */
          if (!fcstData.length) return (
            <div className="flex flex-col gap-3">
              {기간고르기}
              {loadingForecasts
                ? <차트자리 높이={chartHSm} />
                : !!전망오류 && !forecasts
                  ? <div className="rounded-xl border border-border bg-bg-card"><못불러옴 사유={전망오류} 다시={전망다시} compact /></div>
                  : <div className="rounded-xl border border-border bg-bg-card"><차트빈자리 높이={chartHSm} 글={`${consensusPeriod === "annual" ? "연간" : "분기"} 컨센서스 자료가 아직 없어요`} /></div>}
            </div>
          );

          // 기간 컬럼 생성
          const periods = fcstData.map((r: any) => r.period);
          const periodLabel = (p: string) => {
            if (consensusPeriod === "annual") return p;
            // 분기: "2026-Q1" → "2026 Q1"
            return p.replace("-", " ");
          };

          /* 표 — 숫자는 글자색, 그래프에 그린 줄에만 계열 색 네모(예전엔 줄마다 파랑·초록·보라 글씨였다) */
          const indicators = [
            { key: "revenue_est",    label: "매출 추정",        fmt: fmtAmtKRW },
            { key: "revenue_low",    label: "매출 최저",         fmt: fmtAmtKRW },
            { key: "revenue_high",   label: "매출 최고",         fmt: fmtAmtKRW },
            { key: "op_income_est",  label: "영업이익 추정",     fmt: fmtAmtKRW },
            { key: "net_income_est", label: "순이익 추정",       fmt: fmtAmtKRW },
            { key: "eps_est",        label: "EPS 추정",          fmt: fmtPrice },
            { key: "eps_low",        label: "EPS 최저",          fmt: fmtPrice },
            { key: "eps_high",       label: "EPS 최고",          fmt: fmtPrice },
            { key: "eps_analysts",   label: "EPS 애널리스트 수", fmt: (v: number) => `${Math.round(v)}명` },
            { key: "eps_current",    label: "EPS 현재 추정",     fmt: fmtPrice },
            { key: "eps_7d_ago",     label: "EPS 7일 전",        fmt: fmtPrice },
            { key: "eps_30d_ago",    label: "EPS 30일 전",       fmt: fmtPrice },
            { key: "eps_90d_ago",    label: "EPS 90일 전",       fmt: fmtPrice },
            { key: "growth_est",     label: "EPS 성장률 추정",   fmt: (v: number) => `${(v*100).toFixed(1)}%` },
          ].filter(ind => fcstData.some((r: any) => r[ind.key] != null));

          // 컨센서스 차트용 데이터/포맷 (showKRW 토글 시 차트 값도 원화로 환산)
          const inKRW = isKR || showKRW;
          const convFactor = (!isKR && showKRW) ? exchangeRate : 1;
          const chartData = fcstData.map((r: any) => {
            const conv: any = { ...r, periodLabel: periodLabel(r.period) };
            if (convFactor !== 1) {
              ["revenue_est","revenue_low","revenue_high","op_income_est","net_income_est","eps_est"].forEach(k => {
                if (conv[k] != null) conv[k] = conv[k] * convFactor;
              });
            }
            return conv;
          });
          const hasRevenueChart = fcstData.some((r: any) => r.revenue_est != null);
          const hasOpIncome  = fcstData.some((r: any) => r.op_income_est != null);
          const hasNetIncome = fcstData.some((r: any) => r.net_income_est != null);
          const hasEpsChart  = fcstData.some((r: any) => r.eps_est != null);
          /* margin 은 margin={...} 로 — 예전엔 {...cMargin} 으로 펼쳐 top·right 가 따로 들어가 여백이 한 번도 안 먹었다
             (재무 탭은 진작 고쳤는데 여기만 남아 있었다) */
          const cMargin  = { top: 8, right: 12, left: 4, bottom: 4 };
          const cYAxis   = { ...축, width: isMobile ? 46 : 58 } as any;
          const cTooltip = { ...툴팁, cursor: 막대커서 } as any;
          const fmtAmt = (v:number) => inKRW ? fmtKRW(v) : fmtUSD(v);
          /* 그래프 값은 위에서 이미 원화로 바꿔 두었다(convFactor) — 여기서는 어느 돈으로 적을지만 */
          const fmtEpsV = (v:number) => 가격글(v, { isKR: inKRW }) ?? "—";
          const 계열들 = hasRevenueChart
            ? [
                { 칸: "revenue_est", 이름: "매출", 색: 계열표.추정.revenue_est },
                ...(hasOpIncome ? [{ 칸: "op_income_est", 이름: "영업이익", 색: 계열표.추정.op_income_est }] : []),
                ...(hasNetIncome ? [{ 칸: "net_income_est", 이름: "순이익", 색: 계열표.추정.net_income_est }] : []),
              ]
            : [{ 칸: "eps_est", 이름: "EPS", 색: 계열표.추정.eps_est }];
          const 이름표: Record<string, string> = Object.fromEntries(계열들.map((g) => [g.칸, g.이름]));
          const 색표: Record<string, string> = Object.fromEntries(계열들.map((g) => [g.칸, g.색]));
          const { 보이는: 보이는추정, 숨김: 숨긴추정칸 } = 보이는계열(계열들, 숨긴추정);
          const 음수 = chartData.some((r: any) => 보이는추정.some((g) => typeof r[g.칸] === "number" && r[g.칸] < 0));

          return (
            <div className="flex flex-col gap-3">
              {/* 연간/분기 — 다른 그래프의 기간 칩과 같은 모양 */}
              {기간고르기}
              {/* 컨센서스 추정치 그래프 */}
              {(hasRevenueChart || hasEpsChart) && (
                <div className="rounded-xl overflow-hidden border border-border bg-bg-card p-4">
                  <차트틀 height={chartHSm}
                    설명={`${계열들.map((g) => g.이름).join("·")} 추정 막대 그래프, ${chartData.length}개 ${consensusPeriod === "annual" ? "연도" : "분기"}`}>
                    {(R) => (
                      <R.BarChart data={chartData} margin={cMargin} {...막대묶음}>
                        <R.CartesianGrid {...격자}/>
                        <R.XAxis dataKey="periodLabel" {...(축 as any)} tickFormatter={(v: string) => `${v}E`}/>
                        <R.YAxis {...cYAxis} tickFormatter={hasRevenueChart ? (v: number) => 돈눈금(v, inKRW) : (v: number) => fmtEpsV(v)}/>
                        <R.Tooltip {...cTooltip} labelFormatter={(v: string) => `${v}E`}
                          formatter={((v: unknown, n: string) => [v == null ? "—" : (hasRevenueChart ? fmtAmt(Number(v)) : fmtEpsV(Number(v))), `${이름표[n] ?? n} 추정`]) as any}/>
                        {음수 && <R.ReferenceLine y={0} stroke="var(--text-dim)" strokeWidth={1}/>}
                        {보이는추정.map((g) => <R.Bar key={g.칸} dataKey={g.칸} fill={g.색} {...막대}/>)}
                      </R.BarChart>
                    )}
                  </차트틀>
                  {계열들.length > 1 && (
                    <div className="pt-1.5">
                      <계열토글 계열들={계열들} 숨김={숨긴추정칸} 바꾸기={추정바꾸기} />
                    </div>
                  )}
                </div>
              )}
              {/* 테이블 */}
              <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
                <div className="px-4 py-3 border-b border-border">
                  <span className="text-base font-semibold text-text-primary">애널리스트 컨센서스 추정치</span>
                </div>
                <div className="overflow-x-auto p-4">
                  <table className="text-sm w-max min-w-full">
                    <thead>
                      <tr className="border-b border-border">
                        <th className="text-left pb-2 font-medium text-text-muted sticky left-0 bg-bg-card min-w-[120px] pr-4">지표</th>
                        {periods.map((p: string) => (
                          <th key={p} className="text-right pb-2 font-mono font-semibold text-accent-yellow/90 px-3 min-w-[90px] whitespace-nowrap">{periodLabel(p)}E</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {indicators.map(ind => (
                        <tr key={ind.key} className="border-b border-border/30 hover:bg-bg-hover">
                          <td className="py-2 pr-4 font-medium sticky left-0 bg-bg-card whitespace-nowrap text-text-secondary">
                            <span className="inline-flex items-center gap-1.5">
                              {색표[ind.key] && <span aria-hidden="true" data-testid="계열점" className="inline-block w-2 h-2 rounded-[2px]" style={{ background: 색표[ind.key] }} />}
                              {ind.label}
                            </span>
                          </td>
                          {fcstData.map((r: any, i: number) => (
                            <td key={i} className={`py-2 px-3 text-right font-mono ${r[ind.key] != null ? "text-text-primary" : "text-text-dim"}`}>
                              {r[ind.key] != null ? ind.fmt(r[ind.key]) : "—"}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          );
        })()}
      </div>
    );
}
