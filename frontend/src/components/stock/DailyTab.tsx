/** 일별 시세 표 — 종목 상세의 '일별' 탭.
 *
 * 원래 StockDetail.tsx 본문 안에 있었다. 화면 본체가 2,082줄이라
 * 값 하나를 고치려고 열면 어디를 봐야 하는지부터 찾아야 했다.
 *
 * ── 받기도 여기서 ──
 * 예전엔 본체가 받아 표만 넘겼다. 그런데 '더보기(+1개월)' 를 누르면 개월 수를 1mo·3mo·6mo·1y 로 반올림해 물어서,
 * 여섯 번 중 세 번은 같은 기간을 다시 물어 아무 일도 없었다(점검). 이제 이 탭이 받을 기간(사다리)을 정하고, 받아 둔
 * 것을 화면에서 한 달씩 잘라 보인다 — 누를 때마다 정말 한 달씩 는다.
 */
import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { stocksApi } from "@/api/stocks";
import { fmtKRW, fmtUSD, fmtVolume } from "@/utils/formatters";
import { 못불러옴 } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors } from "@/hooks/usePnlColors";
import { 가격글, 전일대비색, 환산값, 원화인가, type 돈표기 } from "@/utils/stockFormat";
import type { OHLCV } from "@/types";

/** 받을 기간 사다리 — 보여 줄 개월 수를 덮는 가장 짧은 기간을 받는다. 첫 칸(3개월)은 흐름 차트·종목 상세 미리받기와
 *  같은 열쇠(["stock-ohlcv", 시장, 종목, "1d", "3mo"])라 처음 열 때는 새로 묻지 않는다 */
export const 일별사다리 = [
  { 개월: 3, 기간: "3mo" },
  { 개월: 6, 기간: "6mo" },
  { 개월: 12, 기간: "1y" },
  { 개월: 24, 기간: "2y" },
] as const;
export const 일별최대개월 = 24;

/** n 개월을 보려면 무엇을 받나 */
export function 받을기간(개월: number): (typeof 일별사다리)[number] {
  return 일별사다리.find((s) => s.개월 >= 개월) ?? 일별사다리[일별사다리.length - 1];
}

/** 'YYYY-MM-DD' 또는 'YYYYMMDD…' → 'YYYY-MM-DD' */
const 날짜만 = (d: string) => String(d ?? "").replace(/^(\d{4})(\d{2})(\d{2})/, "$1-$2-$3").slice(0, 10);

/** 마지막 날에서 n 개월(정수) 앞, 거기서 며칠 뒤 날짜 */
export function 몇달전(마지막: string, 개월: number, 더할날 = 0): string {
  const [y, m, d] = 마지막.split("-").map(Number);
  const t = new Date(Date.UTC(y, m - 1 - Math.round(개월), d + 더할날));
  return t.toISOString().slice(0, 10);
}

/**
 * 보여 줄 행과 '더 있나'.
 *
 * 더 있음 = 받아 둔 것 중 아직 안 보인 행이 있거나, 받은 것이 받으려던 기간을 다 채워서(상장한 지 오래) 더 긴 기간을
 * 받으면 더 나올 수 있을 때. 받은 것이 기간보다 짧으면 상장 이후 전부라 더 없다.
 */
export function 일별보기(행들: OHLCV[], 개월: number): { 보일: OHLCV[]; 더있음: boolean } {
  const 정렬 = [...행들].filter((r) => r?.date).sort((a, b) => 날짜만(a.date).localeCompare(날짜만(b.date)));
  if (!정렬.length) return { 보일: [], 더있음: false };
  const 마지막 = 날짜만(정렬[정렬.length - 1].date);
  const 기준 = 몇달전(마지막, 개월);
  const 보일 = 정렬.filter((r) => 날짜만(r.date) > 기준);
  const 받은기간 = 받을기간(개월).개월;
  /* 받은 첫날이 '받으려던 기간의 시작' 보다 2주 넘게 늦으면 그 앞은 없는 것이다(상장 전) */
  const 다받음 = 날짜만(정렬[0].date) > 몇달전(마지막, 받은기간, 14);
  const 안보인것 = 보일.length < 정렬.length;
  const 더있음 = 개월 < 일별최대개월 && (안보인것 || !다받음);
  return { 보일, 더있음 };
}

export default function DailyTab({ market, symbol, isKR, 돈 }: {
  market: string;
  symbol: string;
  isKR: boolean;
  /** 값 적기 — 해외 종목을 원화로 보면 원화로(화면 본체의 '원화환산' 과 같은 것) */
  돈: 돈표기;
}) {
  const [개월, set개월] = useState(1);
  /* 종목 상세는 주소만 바뀌고 화면은 남는다 — 앞 종목에서 늘린 개월이 따라오면 처음부터 2년치를 받는다 */
  useEffect(() => { set개월(1); }, [market, symbol]);
  const 단계 = 받을기간(개월);

  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ["stock-ohlcv", market, symbol, "1d", 단계.기간],
    queryFn: () => stocksApi.getOHLCV(market, symbol, 단계.기간, "1d"),
    enabled: !!symbol,
    staleTime: 300_000,
    retry: 1,
    /* 더 긴 기간을 받는 동안 보던 표를 그대로 둔다 — 비었다가 다시 차면 보던 자리를 잃는다 */
    placeholderData: (prev) => prev,
  });

  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { gain: 오름, loss: 내림 } = usePnlColors(배색);
  const { 보일, 더있음 } = useMemo(() => 일별보기((data ?? []) as OHLCV[], 개월), [data, 개월]);
  const 최신먼저 = useMemo(() => [...보일].reverse(), [보일]);

  /** 한 주 값 — 종목 상세 어디서나 같은 모양('₩71,500' · '$123.45') */
  const 숫자 = (v: number | null | undefined) => 가격글(v, 돈) ?? "—";
  /** 큰 금액(거래대금) — 원화로 보면 원화 */
  const 금액 = (v: number) => (원화인가(돈) ? fmtKRW(환산값(v, 돈)) : fmtUSD(v));

  return (
    <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
      <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2">
          <h2 className="text-base font-semibold text-text-primary">일별 시세</h2>
          {isFetching && 보일.length > 0 && (
            <span role="status" aria-label="일별 시세 받는 중"
                  className="w-4 h-4 border-2 border-accent-blue border-t-transparent rounded-full animate-spin"/>
          )}
        </div>
        {보일.length ? <span className="text-sm text-text-muted">{보일.length}일</span> : null}
      </div>
      {error && !보일.length ? (
        /* 예전엔 실패해도 '데이터 없음' 이라 원래 없는 종목처럼 보였다 */
        <못불러옴 사유={error} 다시={() => refetch()} compact />
      ) : isLoading && !보일.length ? (
        <div className="flex flex-col gap-2 p-4" role="status" aria-label="일별 시세 불러오는 중">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="h-7 rounded bg-bg-elevated animate-pulse" />
          ))}
        </div>
      ) : !보일.length ? (
        <div className="py-12 text-center text-text-muted text-base">이 종목의 일별 시세가 아직 없어요</div>
      ) : (
        <>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-text-muted border-b border-border bg-bg-secondary">
                <th className="text-left px-4 py-2.5 font-medium whitespace-nowrap sticky left-0 bg-bg-secondary">날짜</th>
                <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">종가</th>
                <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">등락률</th>
                <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">거래량</th>
                <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">거래대금</th>
                <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">시가</th>
                <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap">고가</th>
                <th className="text-right px-3 py-2.5 font-medium whitespace-nowrap pr-4">저가</th>
              </tr>
            </thead>
            <tbody>
              {최신먼저.map((bar, i, arr) => {
                /* 전일 종가 — 보이는 마지막 줄은 받아 둔 것 중 그 앞날에서 찾는다 */
                const 앞날 = arr[i + 1]?.close ?? (() => {
                  const 전체 = (data ?? []) as OHLCV[];
                  const k = 전체.findIndex((r) => 날짜만(r.date) === 날짜만(bar.date));
                  return k > 0 ? 전체[k - 1]?.close : undefined;
                })();
                const 등락 = 앞날 ? ((bar.close - 앞날) / 앞날) * 100 : null;
                /* 거래대금은 원천에 따라 안 올 수 있다. 그때는 종가×거래량으로 어림한다 */
                const 대금 = bar.amount && bar.amount > 0 ? bar.amount : bar.close * (bar.volume || 0);
                /* 고가·저가는 전일 종가와 견준 색 — 예전엔 고가는 늘 빨강, 저가는 늘 파랑이라 설정(초록=오름)을 안 따랐다 */
                const 고색 = 전일대비색(bar.high, 앞날, { 오름, 내림 }) ?? "text-text-secondary";
                const 저색 = 전일대비색(bar.low, 앞날, { 오름, 내림 }) ?? "text-text-secondary";
                return (
                  <tr key={bar.date} className="border-b border-border/30 hover:bg-bg-hover">
                    <td className="px-4 py-2.5 font-mono text-text-muted whitespace-nowrap sticky left-0 bg-bg-card">{날짜만(bar.date)}</td>
                    <td className="px-3 py-2.5 text-right font-mono font-semibold text-text-primary whitespace-nowrap">{숫자(bar.close)}</td>
                    <td className={`px-3 py-2.5 text-right font-mono whitespace-nowrap ${
                      등락 == null || Number(등락.toFixed(2)) === 0 ? "text-text-muted" : 등락 > 0 ? 오름 : 내림}`}>
                      {등락 == null ? "—" : `${Number(등락.toFixed(2)) > 0 ? "+" : ""}${등락.toFixed(2)}%`}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-text-muted whitespace-nowrap">
                      {bar.volume ? fmtVolume(bar.volume, isKR) : "—"}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-text-muted whitespace-nowrap">
                      {대금 > 0 ? 금액(대금) : "—"}
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-text-muted whitespace-nowrap">{숫자(bar.open)}</td>
                    <td className={`px-3 py-2.5 text-right font-mono whitespace-nowrap ${고색}`}>{숫자(bar.high)}</td>
                    <td className={`px-3 py-2.5 text-right font-mono whitespace-nowrap pr-4 ${저색}`}>{숫자(bar.low)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {/* 더보기 — 한 번에 꼭 한 달씩 */}
        {더있음 && (
          <button
            onClick={() => set개월((v) => Math.min(일별최대개월, v + 1))}
            disabled={isFetching}
            className="w-full py-3 text-sm font-semibold text-text-muted hover:text-accent-blue hover:bg-bg-elevated transition-all border-t border-border disabled:opacity-60"
          >
            {isFetching ? "불러오는 중" : `더보기 (+1개월) ▼`}
          </button>
        )}
        </>
      )}
    </div>
  );
}
