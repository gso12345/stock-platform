/** 대시보드의 순위 칸 — 시가총액·상승률·거래량 … */
import { useState, useCallback, useEffect, memo } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { dashboardApi } from "@/api/stocks";
import { 빌때재촉 } from "@/utils/refetch";
import type { 순위행 } from "@/types";
import { Card, ChangeBadge, ChipTabs, RowSkeleton, 못불러옴 } from "@/components/ui";
import { marketSession } from "@/hooks/useLivePrices";
import { Trophy } from "lucide-react";
import { fmtKRWFull, fmtUSDFull, fmtKRW, fmtUSD, fmtVolume } from "@/utils/formatters";
import { 한가할때, 아껴쓰는중 } from "@/utils/whenIdle";

/* ── 순위 ────────────────────────────────────────────────────
   서버는 원래부터 이 값을 응답에 실어 보냈지만 화면에 표시하지 않았다.
   요청마다 24KB 를 받아서 버렸고, 심지어 '비어 있으면 5초마다 다시 받기'의
   판정 기준으로만 쓰였다. 이제 실제로 보여준다. */
const RANK_CATEGORIES = [
  { id: "시가총액", label: "시가총액" },
  { id: "상승률",   label: "상승률"   },
  { id: "하락률",   label: "하락률"   },
  { id: "거래대금", label: "거래대금" },
  { id: "거래량",   label: "거래량"   },
] as const;

const RANK_SHOWN = 10;

/** 무엇으로 줄 세운 순위인가 — 그 값을 줄마다 적는다.
 *
 *  예전에는 어느 탭이든 가격·등락만 보여서, 거래대금 순위가 정말 거래대금
 *  순인지 눈으로 확인할 방법이 없었다(실제로 틀리게 매겨져 있었다).
 *  상승률·하락률은 등락 배지가 곧 그 값이라 따로 안 적는다. */
export function 순위기준값(category: string, r: 순위행, isKR: boolean): string {
  if (category === "시가총액" && r.market_cap) return `시총 ${isKR ? fmtKRW(r.market_cap) : fmtUSD(r.market_cap)}`;
  if (category === "거래대금" && r.amount) return `거래대금 ${isKR ? fmtKRW(r.amount) : fmtUSD(r.amount)}`;
  if (category === "거래량" && r.volume) return `거래량 ${fmtVolume(r.volume, isKR)}`;
  return "";
}

/** 순위 줄의 종목 코드 — 국내는 꼬리(.KS·.KQ)를 뗀 6자리. 스크리닝·관심종목이 쓰는 꼴과 같아야 종목 상세가
 *  같은 자료를 본다 — 꼬리가 붙은 주소로 열면 상세가 따로 받아 둔 지표(캐시)를 써서, 같은 회사인데 대시보드에서
 *  연 상세에만 지표가 비는 일이 있었다(사용자: "메뉴마다 연동좀해줘") */
export function 순위코드(symbol: string, isKR: boolean): string {
  return isKR ? symbol.replace(/\.(KS|KQ)$/, "") : symbol;
}

/** 순위 줄을 열 시장 — 미국 ETF(서버가 kind='ETF' 로 적는다)는 ETF 화면으로. 예전엔 QQQ·SPY 를 /stocks/US 로 열어
 *  종목 상세가 ETF 를 못 알아보고 재무제표·투자의견 탭을 그렸다(검색·스크리닝은 ETF 로 연다, 점검) */
export function 순위시장(r: { kind?: string }, isKR: boolean): string {
  return isKR ? "KR" : r.kind === "ETF" ? "ETF" : "US";
}

/** 언제의 순위인가 — 오늘이면 'HH:MM', 다른 날이면 'M/D HH:MM'(한국 시각).
 *  모르면 빈 문자열(그때는 아무것도 안 적는다).
 *
 *  순위는 기기에 저장해 두었다가 앱을 열자마자 먼저 보여 준다. 그게
 *  어제 것이어도 화면만 봐서는 알 수 없었다. 해외는 미국 정규장 마지막
 *  체결 시각이라, 한국 낮에 보면 새벽 5시(장 마감) 기준으로 나온다. */
export function 순위기준시각(rows: 순위행[], 지금: Date = new Date()): string {
  const t = rows.reduce((m, r) => Math.max(m, r.as_of ?? 0), 0);
  if (!t) return "";
  const 쪼개기 = (d: Date) => Object.fromEntries(
    new Intl.DateTimeFormat("ko-KR", {
      timeZone: "Asia/Seoul", month: "numeric", day: "numeric",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(d).map((p) => [p.type, p.value]),
  );
  const 그때 = 쪼개기(new Date(t * 1000));
  const 오늘 = 쪼개기(지금);
  const 시각 = `${그때.hour}:${그때.minute}`;
  return 그때.month === 오늘.month && 그때.day === 오늘.day ? 시각 : `${그때.month}/${그때.day} ${시각}`;
}

/** 순위를 다시 받는 간격 — 장이 열려 있을 때만(닫혀 있으면 종가라 안 바뀐다). 예전엔 받은 뒤로 다시 안 물어,
 *  09:05 의 상승률 순위가 오후까지 그대로였다(점검) */
const 순위갱신주기 = 120_000;

export const RankingPanel = memo(function RankingPanel({
  market, navigate,
}: { market: "kr" | "us"; navigate: (p: string) => void }) {
  const qc = useQueryClient();
  /* 고른 순위 기준은 주소에 둔다 — 순위에서 종목을 열었다 '뒤로' 오면 시가총액·10위로 돌아가 있었다(점검).
     주소로 남에게 보낼 수도 있다 */
  const [주소, set주소] = useSearchParams();
  const category = RANK_CATEGORIES.find((c) => c.id === 주소.get("rank"))?.id ?? "시가총액";
  const setCategory = useCallback((c: string) => {
    set주소((이전) => {
      const 새 = new URLSearchParams(이전);
      if (c === "시가총액") 새.delete("rank"); else 새.set("rank", c);
      return 새;
    }, { replace: true });
  }, [set주소]);
  const [expanded, setExpanded] = useState(false);
  const 장열림 = marketSession(market === "kr" ? "KR" : "US") !== "closed";
  const { data, isLoading, isError: 못받음, error: 실패사유, refetch: 다시받기 } = useQuery({
    queryKey: ["rankings", market, category],
    queryFn: () => dashboardApi.getRankings(market, category),
    staleTime: 60_000,
    /* 비어 있으면 몇 초 뒤 다시 물어본다.
       서버는 순위표가 모자라면 **배경에서 다시 만들고 이번 요청은
       있는 것으로 답한다**(0.15 CPU 서버에서 화면을 붙잡지 않으려는
       것이라 옳은 선택이다). 그런데 화면이 다시 와서 받아 가질
       않았다 — 처음 연 사람은 "아직 순위가 만들어지지 않았어요" 를
       보고, 60초 뒤에나 채워졌다. */
    refetchInterval: 빌때재촉<순위행[]>(장열림 ? 순위갱신주기 : false),
    refetchIntervalInBackground: false,
  });

  const rows: 순위행[] = Array.isArray(data) ? data : [];
  const shown = expanded ? rows.slice(0, 50) : rows.slice(0, RANK_SHOWN);
  const isKR = market === "kr";
  const 기준시각 = 순위기준시각(rows);

  /* 다른 탭도 한가할 때 미리 받아 둔다. 탭을 누를 때마다 그제야 물어서,
     누를 때마다 빈 뼈대를 보고 기다렸다. 서버는 다섯 순위를 한꺼번에
     만들어 두므로 묻는 비용은 응답 전달뿐이다(staleTime 안이면 안 묻는다) */
  const 받음 = rows.length > 0;
  useEffect(() => {
    if (!받음 || 아껴쓰는중()) return;
    return 한가할때(() => {
      for (const c of RANK_CATEGORIES) {
        qc.prefetchQuery({
          queryKey: ["rankings", market, c.id],
          queryFn: () => dashboardApi.getRankings(market, c.id),
          staleTime: 60_000,
        });
      }
    });
  }, [받음, market, qc]);

  return (
    <Card className="p-0 overflow-hidden">
      {/* 카드 머리도 h2 — 지수·환율 구역과 같은 높이다. 예전엔 h3 라, 화면 읽기에서는 '환율·금리' 아래 소제목으로
          들렸다(점검) */}
      <div className="flex items-center gap-2 px-4 pt-4 pb-2 classic:py-3 classic:border-b classic:border-border">
        <Trophy size={16} className="text-text-muted classic:w-[14px] classic:h-[14px]" />
        <h2 className="text-lg font-bold tracking-tight text-text-primary classic:text-sm classic:font-semibold classic:tracking-normal">{isKR ? "국내" : "해외"} 순위</h2>
        {기준시각 && (
          <span className="ml-auto text-2xs text-text-muted font-mono" title={isKR ? "국내 시장 마지막 체결 시각" : "미국 정규장 마지막 체결 시각"}>
            {기준시각} 기준
          </span>
        )}
      </div>
      <div className="px-3 pt-2">
        {/* 둘째 단 고르기는 칩 탭 — 퀀트·스크리닝과 같다. 바로 위 시장(국내·해외) 탭과 같은 알약이라 두 단이 한
            단처럼 보였고, 휴대폰에서 글자를 키우면 '거래량' 이 잘려 누를 수 없었다(점검 — 칩 탭은 옆으로 민다) */}
        <ChipTabs
          ariaLabel="순위 기준"
          tabs={RANK_CATEGORIES.map((c) => ({ id: c.id, label: c.label }))}
          active={category}
          onChange={setCategory}
        />
      </div>
      {isLoading ? (
        <div className="p-3"><RowSkeleton rows={5} /></div>
      ) : 못받음 ? (
        /* 예전에는 실패든 빈 목록이든 '순위를 불러오지 못했어요' 한 줄이었다.
           다시 눌러 볼 방법도 없었다 */
        <못불러옴 compact 사유={실패사유} 다시={() => 다시받기()} />
      ) : rows.length === 0 ? (
        <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
          <Trophy size={24} className="text-text-muted/40" />
          <p className="text-text-muted text-xs">아직 순위가 만들어지지 않았어요</p>
        </div>
      ) : (
        <div className="flex flex-col">
          {shown.map((r, i) => (
            <button
              key={r.symbol ?? i}
              onClick={() => navigate(`/stocks/${순위시장(r, isKR)}/${encodeURIComponent(순위코드(r.symbol, isKR))}`)}
              className="flex items-center gap-3 px-3 py-2.5 rounded-lg hover:bg-bg-hover transition-colors text-left classic:gap-2.5 classic:py-2 classic:rounded-none classic:border-b classic:border-border/30 classic:last:border-b-0"
            >
              {/* 새 디자인(A. 맑음) — 줄 사이 선 대신 넉넉한 줄 높이, 순위 숫자는 파랑 굵게 */}
              <span className="w-5 text-sm font-mono font-bold text-accent-blue flex-shrink-0 classic:text-2xs classic:font-normal classic:text-text-muted">{r.rank ?? i + 1}</span>
              <div className="flex-1 min-w-0">
                <div className="text-base font-semibold text-text-primary truncate classic:text-xs" title={r.name_ko ? r.name : undefined}>
                  {r.name_ko || r.name}
                </div>
                <div className="text-xs text-text-muted font-mono truncate">
                  {순위코드(r.symbol, isKR)}
                  {순위기준값(category, r, isKR) && <span className="text-text-secondary"> · {순위기준값(category, r, isKR)}</span>}
                </div>
              </div>
              <div className="text-right flex-shrink-0">
                <div className="text-base font-mono font-bold text-text-primary classic:text-xs classic:font-semibold">
                  {r.price ? (isKR ? fmtKRWFull(r.price) : fmtUSDFull(r.price)) : "—"}
                </div>
                <ChangeBadge value={r.change_rate ?? 0} className="text-xs classic:text-2xs" />
              </div>
            </button>
          ))}
          {rows.length > RANK_SHOWN && (
            <button onClick={() => setExpanded((v) => !v)}
              className="py-2 text-2xs text-accent-blue hover:underline transition-colors text-center">
              {expanded ? "접기 ▲" : `더보기 ${Math.min(rows.length, 50) - RANK_SHOWN}건 ▼`}
            </button>
          )}
        </div>
      )}
    </Card>
  );
});
