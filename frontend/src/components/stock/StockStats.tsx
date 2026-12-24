/** 차트 아래 '통계' — 52주 자리와 시가·거래량·시가총액·PER·이동평균 칸. */
import { useCallback, useMemo } from "react";
import { useSettingsStore } from "@/store/settingsStore";
import { fmtKRW, fmtUSD, fmtVolume } from "@/utils/formatters";
import RangeBar from "./RangeBar";
import { usePnlColors } from "@/hooks/usePnlColors";
import { 가격글, 배수글, 전일대비색, 원화인가, 환산값 } from "@/utils/stockFormat";
import type { StockDetail as 종목상세 } from "@/types";
import type { 기본지표값 } from "@/utils/basicMetrics";
import type { 돈표기 } from "@/utils/stockFormat";

/** 기본정보(통계)의 한 칸.
 *
 *  `받는중` 은 '값이 없다' 와 '아직 오는 중이다' 를 가른다. 예전에는
 *  둘 다 '—' 였다 — 기다리면 나오는 것과 기다려도 안 나오는 것은
 *  완전히 다른 이야기인데 화면이 같은 말을 했다. */
type 지표칸 = { label: string; v: string | null; color?: string; 받는중?: boolean };

/** 값 대신 자리만 잡아 두는 띠 — 아직 오는 중이라는 뜻 */
function 오는중띠() {
  return (
    <span className="inline-block h-4 w-16 rounded bg-bg-elevated animate-pulse"
          role="status" aria-label="불러오는 중" />
  );
}

export function 통계기다리기() {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2 px-1">
        <h2 className="text-base font-bold text-text-primary">통계</h2>
        <span className="w-3 h-3 border-2 border-accent-blue border-t-transparent rounded-full animate-spin"/>
        <span className="text-2xs text-text-dim">불러오는 중</span>
      </div>
      <div className="px-1 grid grid-cols-3 lg:grid-cols-6 gap-x-3 gap-y-3.5">
        {Array.from({ length: 12 }).map((_, i) => (
          <div key={i} className="flex flex-col gap-1 min-w-0">
            <span className="h-2.5 w-10 rounded bg-bg-elevated animate-pulse" />
            <span className="h-4 w-16 rounded bg-bg-elevated animate-pulse" />
          </div>
        ))}
      </div>
    </div>
  );
}

export function 종목통계({ d, 기본, 지표오는중, isKR, 돈 }: { d: 종목상세; 기본: 기본지표값; 지표오는중: boolean; isKR: boolean; 돈: 돈표기 }) {
  const { per: 기본PER, eps: 기본EPS } = 기본;
  /** 큰 금액(시가총액·거래대금) — 원화로 보면 원화 */
  const fmt = useCallback((v: number | null | undefined) =>
    v == null ? "—" : 원화인가(돈) ? fmtKRW(환산값(v, 돈)) : fmtUSD(v), [돈]);

  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { gain: upColor, loss: downColor } = usePnlColors(배색);

  const priceItems = useMemo(() => {
    if (!d) return [] as 지표칸[];
    const 값 = (v: number | null | undefined) => 가격글(v, 돈);
    /* 시가·고가·저가는 전일 종가와 견준 색 — 예전엔 고가는 늘 빨강, 저가는 늘 파랑이라 설정(초록=오름)을 안 따랐고,
       전일 종가보다 낮은 고가도 빨강이었다(점검) */
    const 견준색 = (v: number | null | undefined) => 전일대비색(v, d.prev_close, { 오름: upColor, 내림: downColor });
    return [
      { label: "시가",     v: 값(d.open), color: 견준색(d.open) },
      { label: "고가",     v: 값(d.high), color: 견준색(d.high) },
      { label: "저가",     v: 값(d.low),  color: 견준색(d.low) },
      { label: "전일종가", v: 값(d.prev_close) },
      { label: "거래량",   v: d.volume ? fmtVolume(d.volume, isKR) : null },
      /* 네이버의 실제 누적 거래대금(amount). 해외 종목에는 없어 그때만 종가×거래량으로 어림한다 */
      { label: "거래대금", v: fmt(d.amount ?? (d.price && d.volume ? d.price * d.volume : null)) },
      { label: "시가총액", v: fmt(기본.market_cap) },
      { label: "52주 고가", v: 값(기본.week52_high) },
      { label: "52주 저가", v: 값(기본.week52_low) },
      /* 배당수익률은 좋고 나쁨이 아니다 — 초록(=오름 색)으로 칠하면 '올랐다' 로 읽혔다 */
      { label: "배당수익률", v: 기본.dividend_yield != null ? `${기본.dividend_yield.toFixed(2)}%` : null },
      /* PER·EPS — 재무제표 탭과 같은 값(기본지표채우기). EPS 는 주당 금액이라 원화 환산을 따른다 */
      { label: "PER",      v: 배수글(기본PER),
                           받는중: 기본PER == null && 지표오는중 },
      { label: "EPS",      v: 값(기본EPS),
                           받는중: 기본EPS == null && 지표오는중 },
      ...(d.shares_outstanding != null
        ? [{ label: "상장주식수", v: fmtVolume(d.shares_outstanding, isKR) }] : []),
      ...(d.float_shares != null && d.shares_outstanding
        ? [{ label: "유통비율", v: `${((d.float_shares / d.shares_outstanding) * 100).toFixed(1)}%` }] : []),
      // 이동평균 — 지금 값이 추세 위인지 아래인지 바로 읽힌다
      ...(d.ma50 != null  ? [{ label: "50일선",  v: 값(d.ma50) }] : []),
      ...(d.ma200 != null ? [{ label: "200일선", v: 값(d.ma200) }] : []),
    ] as 지표칸[];
  }, [d, 기본, 기본PER, 기본EPS, 지표오는중, isKR, 돈, fmt, upColor, downColor]);

  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-base font-bold text-text-primary px-1">통계</h2>
      {/* 52주 밴드에서 지금이 어디쯤인가 — 숫자 두 개로만 놓여 있어 위치를 알려면 암산해야 했다 */}
      {기본.week52_low != null && 기본.week52_high != null && d.price != null && (
        <div className="px-1 pb-1">
          <RangeBar
            low={기본.week52_low} high={기본.week52_high} current={d.price}
            lowLabel={`52주 최저 ${가격글(기본.week52_low, 돈) ?? "—"}`}
            highLabel={`52주 최고 ${가격글(기본.week52_high, 돈) ?? "—"}`}
            fmt={(v) => 가격글(v, 돈) ?? "—"}
          />
        </div>
      )}
      {/* 넓은 화면에서는 여섯 칸 — 세 칸이면 한 화면에 칸이 너무 성겨 표가 길게 늘어졌다 */}
      <div className="px-1 grid grid-cols-3 lg:grid-cols-6 gap-x-3 gap-y-3.5">
        {priceItems.map((item) => (
          <div key={item.label} className="flex flex-col gap-0.5 min-w-0">
            <span className="text-xs text-text-dim whitespace-nowrap">{item.label}</span>
            {item.받는중 ? <오는중띠 /> : (
              <span className={`text-base font-mono font-semibold num truncate ${item.color ?? "text-text-primary"}`}>
                {item.v ?? "—"}
              </span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
