import { useState, useEffect, useMemo } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { dashboardApi } from "@/api/stocks";
import { 빌때재촉 } from "@/utils/refetch";
import type { OHLCV } from "@/types";
import { Card, ChangeBadge, 못불러옴} from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { ArrowLeft, TrendingUp, TrendingDown, RefreshCw, ChevronDown } from "lucide-react";
import { 캔들카드, 지수봉묶음 } from "@/components/stock/ChartTab";
import PriceTrend, { 지수기간표, type 흐름원천 } from "@/components/stock/PriceTrend";
import { use저장된값 } from "@/hooks/useSaved";
import { use차트높이 } from "@/hooks/useChartHeight";
import { use문서제목 } from "@/hooks/useDocumentTitle";

const INDEX_INFO: Record<string, { region: string; desc: string; isKR: boolean }> = {
  KOSPI:     { region:"국내", desc:"한국 유가증권시장 전체 시가총액 기준 지수",     isKR:true  },
  KOSDAQ:    { region:"국내", desc:"한국 코스닥시장 전체 종목 지수",               isKR:true  },
  KOSPI200:  { region:"국내", desc:"코스피 대표 200개 종목 지수",                  isKR:true  },
  KOSPI100:  { region:"국내", desc:"코스피 대표 100개 종목 지수",                  isKR:true  },
  SP500:     { region:"해외", desc:"미국 대형주 500개 기업 지수 (S&P 500)",        isKR:false },
  NASDAQ:    { region:"해외", desc:"미국 나스닥 시장 전체 종합 지수",               isKR:false },
  DOW:       { region:"해외", desc:"미국 우량 대형주 30개 기업 다우산업 평균",      isKR:false },
  SOX:       { region:"해외", desc:"필라델피아 반도체 지수 — 글로벌 반도체 30개",  isKR:false },
  RUSSELL:   { region:"해외", desc:"미국 소형주 2000개 기업 러셀 2000 지수",       isKR:false },
};

// 개월 수 → yfinance period 매핑 (지원되는 최소 period 선택)
function monthsToPeriod(months: number): string {
  if (months <= 1)  return "1mo";
  if (months <= 3)  return "3mo";
  if (months <= 6)  return "6mo";
  if (months <= 12) return "1y";
  if (months <= 24) return "2y";
  if (months <= 60) return "5y";
  return "max";
}

const ROWS_PER_MONTH = 22; // 한 달 평균 거래일 수

export default function IndexDetail() {
  const { name }  = useParams<{ name: string }>();
  const navigate  = useNavigate();
  const qc        = useQueryClient();
  /* 봉은 종목 상세처럼 이 기기에 기억한다 — 지수는 일·주·월·연봉만 있어 칸을 따로 쓴다(지수봉묶음) */
  const [candleType, setCandleType] = use저장된값<string>("지수차트봉", "1d",
    (v) => 지수봉묶음.some((g) => g.options.some((o) => o.value === v)) ? (v as string) : undefined);
  const [mainTab, setMainTab] = useState<"chart" | "daily">("chart");
  const [dailyMonths, setDailyMonths] = useState(1);
  /* 기본은 간단한 흐름 차트, '자세히' 를 누르면 캔들 — 종목 상세와 같은 규칙·같은 저장 칸(사용자: "대시보드 지수도
     간단한 차트가 가능하도록 만들어줘"). 예전엔 캔들만 있어 '얼마나 올랐나' 를 첫 봉과 끝 봉으로 암산해야 했다 */
  const [자세한차트, set자세한차트] = use저장된값<boolean>("자세한차트", false);
  /* 차트 높이 — 종목 상세와 같은 규칙(창 높이를 따르되 폰은 주소창이 숨고 나와도 그대로). 예전엔 400 으로 못 박혀
     폰에서는 화면을 거의 다 먹었다 */
  const 차트높이 = use차트높이();

  const indexName = name?.toUpperCase() ?? "";
  const meta      = INDEX_INFO[indexName] ?? { region:"—", desc:"", isKR:false };
  /** 흐름 차트가 받을 곳 — 캔들 차트와 같은 열쇠 모양(지수·기간·간격)이라 같은 봉은 한 번만 묻는다 */
  const 지수원천 = useMemo<흐름원천>(() => ({
    열쇠: (기간, 간격) => ["index-ohlcv", indexName, 기간, 간격],
    받기: (기간, 간격) => dashboardApi.getIndexOHLCV(indexName, 기간, 간격),
  }), [indexName]);

  // 지수 변경 시 일별 개월 초기화
  useEffect(() => { setDailyMonths(1); }, [indexName]);

  // 현재 dailyMonths에 필요한 yfinance period
  const dailyPeriod = useMemo(() => monthsToPeriod(dailyMonths), [dailyMonths]);

  const { data: info, refetch: refetchInfo } = useQuery({
    queryKey: ["index-detail", indexName],
    queryFn: () => dashboardApi.getIndexDetail(indexName),
    enabled: !!indexName,
    staleTime: 30_000,
    refetchInterval: 30_000,
    placeholderData: () => {
      // 대시보드 캐시에서 지수 기본 정보 즉시 활용
      const kr = qc.getQueryData<any>(["dashboard-kr", "시가총액"]);
      const idx = kr?.indices?.find((r: any) => r.index === indexName);
      if (idx) return idx;
      const us = qc.getQueryData<any>(["dashboard-us", "시가총액"]);
      return us?.indices?.find((r: any) => r.index === indexName);
    },
  });
  use문서제목(info?.display_name ?? (indexName || null));

  // 캔들 전용: max 기간, 차트 탭에서 '자세히' 를 골랐을 때만 받는다 — 흐름 차트는 기간마다 제 것을 받는다(PriceTrend)
  const { data: ohlcv, isFetching: 차트받는중, error: 차트실패사유, refetch: refetchChart } = useQuery({
    queryKey: ["index-ohlcv", indexName, "max", candleType],
    queryFn: () => dashboardApi.getIndexOHLCV(indexName, "max", candleType),
    enabled: !!indexName && mainTab === "chart" && 자세한차트,
    staleTime: 300_000,
    /* 빈 채로 오면 몇 번만 재촉하고 멈춘다 — 실패하는 동안은 1분마다. 예전엔 빈 동안(실패해도) 4초마다 끝없이
       물어, 원천이 없는 지수(코스피100)의 상세를 열어 두면 화면 하나가 분당 15번 서버를 두드렸다(점검) */
    refetchInterval: 빌때재촉<OHLCV[]>(false),
  });

  // 일별 전용: 개월 수에 따라 점진적으로 fetch (탭 전환 시에만 fetch)
  const { data: dailyRaw, isLoading: loadingDaily, error: 일별실패사유, refetch: refetchDaily } = useQuery({
    queryKey: ["index-daily", indexName, dailyPeriod],
    queryFn: () => dashboardApi.getIndexOHLCV(indexName, dailyPeriod, "1d"),
    enabled: !!indexName && mainTab === "daily",
    staleTime: 300_000,
    placeholderData: (prev) => prev,
    refetchInterval: 빌때재촉<OHLCV[]>(false),
  });

  // 최신순으로 뒤집어 dailyMonths * 22행만 표시
  const dailyRows = useMemo(() => {
    if (!dailyRaw?.length) return [];
    return [...dailyRaw].reverse().slice(0, dailyMonths * ROWS_PER_MONTH);
  }, [dailyRaw, dailyMonths]);

  // 더보기 가능 여부: 표시 중인 행이 가져온 데이터보다 적거나, 아직 전체 기간이 아닌 경우
  const canLoadMore = !!dailyRaw && (dailyRows.length < dailyRaw.length || dailyPeriod !== "max");

  const isUp = (info?.change_rate ?? 0) >= 0;
  const { colorScheme } = useSettingsStore();
  const upColor   = colorScheme === "red-blue" ? "text-accent-red"  : "text-accent-green";
  const downColor = colorScheme === "red-blue" ? "text-accent-blue" : "text-accent-red";

  const fmt = (v: number | null | undefined) => {
    if (v == null) return "—";
    return meta.isKR
      ? v.toLocaleString("ko-KR", { maximumFractionDigits: 2 })
      : v.toLocaleString("en-US", { maximumFractionDigits: 2 });
  };

  return (
    <div className="flex flex-col gap-5">
      {/* 헤더 */}
      <div className="flex items-center gap-3">
        <button aria-label="뒤로" onClick={()=>navigate(-1)} className="p-1.5 rounded-lg hover:bg-bg-elevated text-text-muted hover:text-text-primary transition-colors">
          <ArrowLeft size={16}/>
        </button>
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold font-mono text-text-primary">{info?.display_name ?? indexName}</h1>
            <span className={`text-2xs px-2 py-0.5 rounded border font-semibold ${
              meta.region==="국내"?"border-accent-blue/30 text-accent-blue bg-accent-blue/15":"border-accent-green/30 text-accent-green bg-accent-green/15"
            }`}>{meta.region}</span>
          </div>
          {meta.desc && <p className="text-text-muted text-xs mt-0.5">{meta.desc}</p>}
        </div>
      </div>

      {/* 현재값 */}
      {info && (
        <Card className="flex items-center gap-6 flex-wrap">
          <div>
            <div className="text-hero font-mono font-bold text-text-primary num">{fmt(info.value)}</div>
            <div className="flex items-center gap-2 mt-1.5">
              {isUp?<TrendingUp size={14} className={upColor}/>:<TrendingDown size={14} className={downColor}/>}
              <ChangeBadge value={info.change ?? 0} suffix="" />
              <ChangeBadge value={info.change_rate ?? 0} />
              {(info as any)._demo && <span className="text-2xs px-1 py-0.5 rounded bg-accent-yellow/10 text-accent-yellow border border-accent-yellow/20">DEMO</span>}
            </div>
          </div>
          <button aria-label="새로고침" onClick={()=>{
              refetchInfo();
              /* 흐름 차트일 때 캔들(max 전체)을 새로 받지 않는다 — refetch 는 enabled 를 안 본다. 흐름 차트의 지금 칸만
                 다시 받는다(보고 있는 것만 — 꺼진 캔들 질의는 그대로) */
              if (mainTab==="chart") {
                if (자세한차트) refetchChart();
                else qc.invalidateQueries({ queryKey: ["index-ohlcv", indexName], refetchType: "active" });
              }
            }} className="ml-auto p-2 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
            <RefreshCw size={14}/>
          </button>
        </Card>
      )}

      {/* 탭 네비게이션 */}
      <div className="flex border-b border-border bg-bg-card rounded-t-xl overflow-x-auto scrollbar-hide">
        {[
          { id:"chart", label:"차트" },
          { id:"daily", label:"일별" },
        ].map(({ id, label }) => (
          <button key={id}
            onClick={() => setMainTab(id as any)}
            className={`flex items-center gap-1.5 px-4 py-3 text-xs font-semibold transition-all border-b-2 -mb-px whitespace-nowrap flex-shrink-0 ${
              mainTab === id
                ? "border-accent-blue text-accent-blue bg-accent-blue/5"
                : "border-transparent text-text-muted hover:text-text-primary hover:bg-bg-elevated"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* 차트 탭 — 기본은 흐름(얼마나 움직였나), '자세히' 를 누르면 캔들 */}
      {mainTab==="chart" && !자세한차트 && (
        <PriceTrend 원천={지수원천} 기간들={지수기간표} 통화="PT" height={차트높이}
                    기억열쇠="흐름기간:지수" 이름={info?.display_name ?? indexName}
                    자세히={() => set자세한차트(true)} />
      )}
      {/* 캔들 — 종목 상세와 같은 카드(머리줄·모양·LOG·전체화면·높이). 봉만 지수 것(일·주·월·연봉) */}
      {mainTab==="chart" && 자세한차트 && (
        <캔들카드 이름={info?.display_name ?? indexName} 봉={candleType} set봉={setCandleType} 묶음={지수봉묶음}
                  ohlcv={ohlcv} fetchingChart={차트받는중} error={차트실패사유} refetchChart={refetchChart}
                  isKR={meta.isKR} 포인트 차트높이={차트높이} 보기열쇠={`${indexName}:${candleType}`}
                  간단히={() => set자세한차트(false)} />
      )}

      {/* 일별 탭 */}
      {mainTab==="daily" && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="px-4 py-3 border-b border-border flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-text-primary">일별 시세</span>
              {dailyRows.length > 0 && (
                <span className="text-2xs text-text-muted bg-bg-elevated px-1.5 py-0.5 rounded">
                  최근 {dailyMonths}개월
                </span>
              )}
            </div>
            {loadingDaily && <div className="w-4 h-4 border-2 border-accent-blue border-t-transparent rounded-full animate-spin"/>}
          </div>

          {loadingDaily && !dailyRaw ? (
            /* 초기 로딩 스켈레톤 */
            <div className="animate-pulse">
              {Array.from({ length: 10 }, (_, i) => (
                <div key={i} className="flex gap-4 px-4 py-2.5 border-b border-border/30">
                  <div className="h-3 bg-bg-elevated rounded w-20" />
                  <div className="h-3 bg-bg-elevated rounded w-24 ml-auto" />
                  <div className="h-3 bg-bg-elevated rounded w-14" />
                  <div className="h-3 bg-bg-elevated rounded w-14" />
                  <div className="h-3 bg-bg-elevated rounded w-14" />
                </div>
              ))}
            </div>
          ) : !dailyRows.length && 일별실패사유 ? (
            /* 못 받았는데 '데이터 없음' 이라고 하면 원래 없는 줄 안다 — 까닭과 다시 물을 길을 준다 */
            <못불러옴 compact 사유={일별실패사유} 다시={() => refetchDaily()} />
          ) : !dailyRows.length ? (
            <div className="py-12 text-center text-text-muted text-sm">데이터 없음</div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-text-muted border-b border-border bg-bg-secondary">
                      <th className="text-left px-4 py-2.5 font-medium whitespace-nowrap sticky left-0 bg-bg-secondary">날짜</th>
                      <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">종가(포인트)</th>
                      <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">등락률</th>
                      <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">고가</th>
                      <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap pr-4">저가</th>
                      <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap pr-4">거래량</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dailyRows.map((bar: any, i: number) => {
                      const prevClose = dailyRows[i + 1]?.close;
                      const chgRate = prevClose ? ((bar.close - prevClose) / prevClose * 100) : 0;
                      const isPos = chgRate >= 0;
                      const fmtPt = (v: number | null | undefined) =>
                        v == null ? "—" : v.toLocaleString(meta.isKR ? "ko-KR" : "en-US", { maximumFractionDigits: 2 });
                      return (
                        <tr key={bar.date} className="border-b border-border/30 hover:bg-bg-hover">
                          <td className="px-4 py-2.5 font-mono text-text-muted whitespace-nowrap sticky left-0 bg-bg-card">{bar.date?.slice(0,10)}</td>
                          <td className="px-3 py-2.5 text-right font-mono font-semibold text-text-primary whitespace-nowrap">
                            {fmtPt(bar.close)}
                          </td>
                          <td className={`px-3 py-2.5 text-right font-mono whitespace-nowrap ${prevClose ? (isPos ? upColor : downColor) : "text-text-muted"}`}>
                            {prevClose ? `${isPos?"+":""}${chgRate.toFixed(2)}%` : "—"}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-accent-red/80 whitespace-nowrap">
                            {fmtPt(bar.high)}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-accent-blue/80 whitespace-nowrap pr-4">
                            {fmtPt(bar.low)}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-text-muted whitespace-nowrap pr-4">
                            {bar.volume ? (bar.volume >= 1e8 ? `${(bar.volume/1e8).toFixed(1)}억` : bar.volume >= 1e4 ? `${(bar.volume/1e4).toFixed(1)}만` : bar.volume.toLocaleString()) : "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* 더보기 / 로딩 버튼 */}
              {canLoadMore ? (
                <button
                  onClick={() => setDailyMonths(prev => prev + 1)}
                  disabled={loadingDaily}
                  className="w-full py-3 flex items-center justify-center gap-1.5 text-xs font-semibold text-text-muted hover:text-accent-blue hover:bg-bg-elevated transition-all border-t border-border disabled:opacity-50"
                >
                  {loadingDaily
                    ? <><div className="w-3.5 h-3.5 border-2 border-accent-blue border-t-transparent rounded-full animate-spin" /><span>불러오는 중</span></>
                    : <><ChevronDown size={13} /><span>1개월 더 보기</span></>
                  }
                </button>
              ) : (
                <div className="py-2.5 text-center text-2xs text-text-dim border-t border-border">
                  전체 {dailyRows.length}일 표시 중
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* 기간 요약 */}
      {/* ohlcv?.length > 1 로 두면 undefined 와 비교하는 꼴이라 아래에서
          ohlcv 가 좁혀지지 않는다. 값은 같지만 타입이 못 따라온다 */}
      {/* 캔들(max 전체)의 요약이다 — 흐름 차트는 제 칩 기간의 수익·최고·최저를 이미 적는다 */}
      {mainTab==="chart" && 자세한차트 && ohlcv && ohlcv.length > 1 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { label:"기간 시작", value: ohlcv[0]?.close },
            { label:"현재",     value: ohlcv[ohlcv.length-1]?.close },
            { label:"기간 최고", value: ohlcv.reduce((acc: number, d: any) => Math.max(acc, d.high), -Infinity) },
            { label:"기간 최저", value: ohlcv.reduce((acc: number, d: any) => Math.min(acc, d.low), Infinity) },
          ].map(item=>{
            const pct = item.label==="현재"&&ohlcv[0]?.close
              ? ((item.value-ohlcv[0].close)/ohlcv[0].close*100) : null;
            return (
              <Card key={item.label} className="text-center py-3">
                <div className="text-2xs text-text-muted mb-1">{item.label}</div>
                <div className="text-lg font-mono font-bold text-text-primary num">{fmt(item.value)}</div>
                {pct!=null && <ChangeBadge value={pct} className="text-sm mt-0.5"/>}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
