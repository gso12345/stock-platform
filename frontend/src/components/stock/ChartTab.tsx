/**
 * 종목 상세의 차트 탭 — 기본은 '흐름'(PriceTrend), '자세히' 를 누르면 캔들(StockChart). 고른 것은 기억한다.
 *
 * 예전엔 이 상태(봉·모양·LOG·전체화면·전체화면 높이 재기)와 캔들 질의가 모두 StockDetail.tsx 본체에 있었다. 실시간
 * 시세가 들어와 본체가 다시 그려질 때마다 이 탭도 다시 그려졌고, 봉 고르는 줄이 일반·전체화면에 두 벌이라 한쪽만
 * 고쳐지곤 했다(점검). 이제 한 부품(봉고르기·모양고르기)을 두 곳이 같이 쓴다.
 *
 * 캔들은 '자세히' 일 때만 받고(일봉 전체는 1MB 남짓), 일봉은 처음 2년만 받는다 — 왼쪽 끝까지 밀어 보면 그때 전체를
 * 받는다(StockChart 의 더받기).
 */
import { lazy, memo, Suspense, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AreaChart, CandlestickChart, LineChart, Maximize2, RefreshCw, X } from "lucide-react";
import { stocksApi } from "@/api/stocks";
import { CANDLE_GROUPS, CANDLE_MAX_PERIOD, type ChartType } from "@/components/chart/candles";
import { 차트자리, 차트빈자리 } from "@/components/chart/ChartState";
import { use저장된값 } from "@/hooks/useSaved";
import { 못불러옴 } from "@/components/ui";
import { 빌때재촉 } from "@/utils/refetch";
import PriceTrend from "@/components/stock/PriceTrend";
import type { OHLCV } from "@/types";

/* 캔들 차트(lightweight-charts, 50KB gz 남짓)는 '자세히' 를 눌러야 그린다 — 그릴 때 받는다 */
const StockChart = lazy(() => import("@/components/chart/StockChart"));

const 분봉들 = ["1m", "2m", "5m", "15m", "30m", "60m", "90m"];

/** 캔들을 어느 기간으로 받나. 일봉은 처음엔 2년만 — 일봉 전체(period=max)는 미국 대형주면 1만 줄(1MB 남짓)인데 처음
 *  화면에 보이는 것은 몇 달이다. 왼쪽 끝까지 밀면(더받기) 전체. 나머지 봉은 예전 그대로(CANDLE_MAX_PERIOD) */
export function 캔들기간(봉: string, 다받기: boolean): string {
  if (봉 === "1d" && !다받기) return "2y";
  return CANDLE_MAX_PERIOD[봉] ?? "max";
}

/* ── 봉 고르기 — 일반 화면과 전체화면이 같은 것을 쓴다 ───────────────── */
/** 봉 묶음 하나 — 분·일·주·월·년. 지수 상세는 이 중 일부만 쓴다(지수봉묶음) */
type 봉묶음 = {
  readonly label: string; readonly key: string;
  readonly options: readonly { readonly label: string; readonly value: string }[];
};
const 봉묶음들: readonly 봉묶음[] = CANDLE_GROUPS;

/** 지수 상세가 고를 수 있는 봉 — 서버(지수 봉)는 일·주·월·연봉만 준다. 같은 봉고르기를 쓰되 묶음만 줄인다 */
const 지수봉들 = ["1d", "1wk", "1mo", "1y"];
export const 지수봉묶음: readonly 봉묶음[] = 봉묶음들
  .map((g) => ({ ...g, options: g.options.filter((o) => 지수봉들.includes(o.value)) }))
  .filter((g) => g.options.length > 0);

export function 봉고르기({ 봉, 고르기, 묶음 = 봉묶음들 }: {
  봉: string; 고르기: (v: string) => void;
  /** 고를 수 있는 묶음 — 기본은 종목의 것 전부 */
  묶음?: readonly 봉묶음[];
}) {
  /* 펼친 묶음과 바깥 누르기 감지는 이 부품이 각자 갖는다. 예전엔 ref 하나를 두 곳에 달아, 전체화면을 닫은 뒤로는
     바깥을 눌러도 목록이 안 닫혔다(새로고침해야 돌아왔다) */
  const [열린묶음, set열린묶음] = useState<string | null>(null);
  const 칸 = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const 바깥 = (e: MouseEvent) => { if (!칸.current?.contains(e.target as Node)) set열린묶음(null); };
    document.addEventListener("mousedown", 바깥);
    return () => document.removeEventListener("mousedown", 바깥);
  }, []);
  const 고른묶음 = 묶음.find((g) => g.options.some((o) => o.value === 봉))?.key ?? "day";

  return (
    <div ref={칸} role="group" aria-label="봉" className="flex gap-0.5 p-0.5 rounded-lg border border-border bg-bg-primary relative">
      {묶음.map((group) => {
        const 고름 = group.key === 고른묶음;
        const 지금 = group.options.find((o) => o.value === 봉);
        return (
          <div key={group.key} className="relative">
            <button
              aria-pressed={고름}
              aria-expanded={group.options.length > 1 ? 열린묶음 === group.key : undefined}
              onClick={() => {
                /* 다른 묶음을 누르면 그 묶음의 첫 봉, 고른 묶음을 다시 누르면 그 묶음의 목록(봉이 하나뿐이면 열 목록이 없다) */
                if (고름) { if (group.options.length > 1) set열린묶음((앞) => (앞 === group.key ? null : group.key)); }
                else { 고르기(group.options[0].value); set열린묶음(null); }
              }}
              className={`tap-y px-2 sm:px-2.5 py-1 text-sm rounded-lg font-semibold whitespace-nowrap transition-all ${고름 ? "bg-accent-blue text-white" : "text-text-muted hover:text-text-primary"}`}
            >
              {고름 ? (지금?.label ?? group.label) : group.label}
            </button>
            {열린묶음 === group.key && (
              <div className="absolute top-full left-0 mt-1 z-50 flex flex-col gap-0.5 p-1 rounded-lg border border-border bg-bg-card shadow-float min-w-[64px]">
                {group.options.map((opt) => (
                  <button key={opt.value} aria-pressed={봉 === opt.value}
                    onClick={() => { 고르기(opt.value); set열린묶음(null); }}
                    className={`px-3 py-1.5 text-sm rounded-lg font-semibold whitespace-nowrap transition-all ${봉 === opt.value ? "bg-accent-blue text-white" : "text-text-muted hover:text-text-primary hover:bg-bg-elevated"}`}
                  >{opt.label}</button>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

/* ── 모양(캔들·라인·영역)·LOG — 일반 화면(펼쳤을 때)과 전체화면이 같은 것을 쓴다 ───────── */
export function 모양고르기({ 모양, set모양, 로그, set로그 }: {
  모양: ChartType; set모양: (v: ChartType) => void; 로그: boolean; set로그: (v: boolean) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div className="flex gap-0.5 p-0.5 rounded-lg border border-border bg-bg-primary">
        {([
          { value: "candle", label: "캔들", Icon: CandlestickChart },
          { value: "line",   label: "라인", Icon: LineChart },
          { value: "area",   label: "영역", Icon: AreaChart },
        ] as const).map(({ value, label, Icon }) => (
          <button key={value} aria-pressed={모양 === value} onClick={() => set모양(value)}
            className={`tap-y flex items-center gap-1 px-2.5 py-1 text-sm rounded-lg font-semibold transition-all ${모양 === value ? "bg-accent-blue text-white" : "text-text-muted hover:text-text-primary"}`}
          >
            <Icon size={11}/>{label}
          </button>
        ))}
      </div>
      <button aria-pressed={로그} onClick={() => set로그(!로그)}
        className={`tap-y px-2.5 py-1 text-sm rounded-lg border font-semibold transition-all ${로그 ? "bg-accent-blue/20 border-accent-blue/50 text-accent-blue" : "border-border text-text-muted hover:text-text-primary"}`}
      >
        LOG
      </button>
    </div>
  );
}

/* ── 전체화면 — 창(dialog)으로 ─────────────────────────────── */
/**
 * 예전엔 dialog 역할도, 초점 옮기기도, 뒤 화면 스크롤 잠금도 없었다. 휴대폰에는 Esc 키가 없는데 닫기 단추는 30px
 * 남짓이었다(점검). 열면 닫기 단추로 초점을 옮기고, 탭 키는 창 안에서만 돌고, 닫으면 연 단추로 돌아간다.
 */
function 전체화면({ 이름, 닫기, 머리, children, 칸 }: {
  이름: string; 닫기: () => void; 머리: React.ReactNode; children: React.ReactNode;
  칸: React.RefObject<HTMLDivElement>;
}) {
  const 창 = useRef<HTMLDivElement>(null);
  const 닫기단추 = useRef<HTMLButtonElement>(null);
  /* 닫기는 그릴 때마다 새 함수다 — 아래 준비(초점·스크롤 잠금)는 열 때 한 번만 해야 하므로 참조로 부른다 */
  const 닫기참조 = useRef(닫기);
  닫기참조.current = 닫기;
  useEffect(() => {
    const 전초점 = document.activeElement as HTMLElement | null;
    const 전스크롤 = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    닫기단추.current?.focus();
    const 키 = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); 닫기참조.current(); return; }
      if (e.key !== "Tab" || !창.current) return;
      const 갈곳 = [...창.current.querySelectorAll<HTMLElement>(
        'button:not([disabled]), [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')];
      if (!갈곳.length) return;
      const 처음 = 갈곳[0], 끝 = 갈곳[갈곳.length - 1];
      if (e.shiftKey && document.activeElement === 처음) { e.preventDefault(); 끝.focus(); }
      else if (!e.shiftKey && document.activeElement === 끝) { e.preventDefault(); 처음.focus(); }
    };
    document.addEventListener("keydown", 키);
    return () => {
      document.removeEventListener("keydown", 키);
      document.body.style.overflow = 전스크롤;
      전초점?.focus?.();
    };
  }, []);

  return (
    <div ref={창} role="dialog" aria-modal="true" aria-label={`${이름} 차트 전체화면`}
      className="fixed inset-0 z-50 bg-bg-base flex flex-col modal-backdrop"
      style={{ paddingTop: "env(safe-area-inset-top)", paddingBottom: "env(safe-area-inset-bottom)" }}>
      <div className="flex items-center justify-between gap-2 px-4 py-2 border-b border-border bg-bg-card flex-shrink-0">
        <div className="flex items-center gap-3 flex-wrap min-w-0">
          <span className="font-bold text-text-primary truncate">{이름}</span>
          {머리}
        </div>
        <button ref={닫기단추} aria-label="전체화면 끄기" onClick={닫기}
          className="w-11 h-11 flex-shrink-0 flex items-center justify-center rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
          <X size={17}/>
        </button>
      </div>
      {/* 전체 차트 — 남은 공간을 실제로 재서 그만큼 준다(보조지표를 켜면 아래로 밀려 스크롤).
          overflow-x-hidden — 가로 스크롤바가 생기면 clientHeight 가 흔들리고 그것이 다시 차트 높이를 바꾸는
          되먹임 고리가 된다 */}
      <div ref={칸} className="flex-1 overflow-y-auto overflow-x-hidden">
        {children}
      </div>
    </div>
  );
}

/* ── 캔들 카드 — 종목 상세와 지수 상세가 같은 것을 쓴다 ───────────────────────
   머리줄(봉·모양·새로고침·전체보기·간단히)·모양 펼침·차트·받는 중/못 받음/빈 자리·전체화면 창이 한 벌이다. 예전엔 지수
   상세가 제 머리줄과 제 전체화면을 따로 가져 모양(캔들·라인·영역)·LOG 가 없고 높이도 400 으로 못 박혀 있었다(사용자:
   "지수차트랑 종목차트 통일해줘"). 무엇을 어디서 받을지는 쓰는 쪽(ChartTab·IndexDetail)이 정한다 */
export function 캔들카드({ 이름, 봉, set봉, 묶음, ohlcv, fetchingChart, error, refetchChart, isKR, 포인트, 차트높이,
  더받기, 보기열쇠, 간단히 }: {
  이름: string;
  봉: string;
  set봉: (v: string) => void;
  /** 고를 수 있는 봉 — 지수는 일·주·월·연봉만(지수봉묶음) */
  묶음?: readonly 봉묶음[];
  ohlcv?: OHLCV[];
  fetchingChart: boolean;
  error: unknown;
  refetchChart: () => unknown;
  isKR: boolean;
  /** 지수 — 값이 포인트라 ₩·$ 를 안 붙인다 */
  포인트?: boolean;
  차트높이: number;
  /** 왼쪽 끝까지 밀면 옛 봉을 더 받는다 — 없으면 안 받는다 */
  더받기?: () => void;
  /** 바뀌면 차트를 새로 만든다(종목·봉이 바뀌었다) */
  보기열쇠: string;
  /** 흐름(간단한 차트)으로 돌아가기 */
  간단히: () => void;
}) {
  /* 모양·LOG 는 한 번 정하면 그 사람의 습관이다 — 이 기기에 기억하고, 종목·지수가 같은 칸을 쓴다 */
  const [chartType, setChartType] = use저장된값<ChartType>("차트모양", "candle",
    (v) => v === "candle" || v === "line" || v === "area" ? v : undefined);
  const [logScale, setLogScale] = use저장된값<boolean>("차트로그", false,
    (v) => typeof v === "boolean" ? v : undefined);
  /* 캔들/라인/영역·LOG 는 한 번 정해두면 잘 안 바꾼다. 늘 펼쳐 두면 차트가 보이기도 전에 컨트롤이 세 줄이 된다.
     예전엔 단추를 누르면 머리 아래에 줄이 하나 끼어 차트가 밀려 내려갔다 — 이제 단추 밑에 작은 창(팝업)으로 뜨고,
     바깥을 누르거나 Esc 로 닫힌다(사용자: "차트설정 팝업으로 나타나도록 해줘") */
  const [차트설정열림, set차트설정열림] = useState(false);
  const 모양칸 = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!차트설정열림) return;
    const 바깥 = (e: Event) => {
      if (모양칸.current && !모양칸.current.contains(e.target as Node)) set차트설정열림(false);
    };
    const 키 = (e: KeyboardEvent) => { if (e.key === "Escape") set차트설정열림(false); };
    document.addEventListener("mousedown", 바깥);
    document.addEventListener("touchstart", 바깥, { passive: true });
    document.addEventListener("keydown", 키);
    return () => {
      document.removeEventListener("mousedown", 바깥);
      document.removeEventListener("touchstart", 바깥);
      document.removeEventListener("keydown", 키);
    };
  }, [차트설정열림]);
  const [fullscreen, setFullscreen] = useState(false);

  /* 전체화면 차트가 쓸 수 있는 높이 — 창 크기·회전에 따라 달라지므로 잰다.
     useLayoutEffect: StockChart 는 height 가 처음과 다르면 크기만 바꾸지만, 첫 그림이 최소값으로 그려진 뒤 커지면
     화면이 흔들린다. 칠하기 전에 재서 처음부터 제 높이로 그린다 */
  const 전체차트칸 = useRef<HTMLDivElement>(null);
  const [전체차트높이, set전체차트높이] = useState(0);
  useLayoutEffect(() => {
    if (!fullscreen) { set전체차트높이(0); return; }
    const 재기 = () => {
      /* 소수점이 붙으면 콘텐츠가 컨테이너보다 미세하게 커져 스크롤바가 생겼다 사라지기를 반복한다. 내림해서 잰다 */
      const h = Math.floor(전체차트칸.current?.getBoundingClientRect().height ?? 0);
      if (h > 0) set전체차트높이(h);
    };
    재기();
    // 화면을 돌리면 높이가 바뀐다. ResizeObserver 가 없는 환경도 있어 창 크기 변화도 같이 듣는다
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(재기) : null;
    if (ro && 전체차트칸.current) ro.observe(전체차트칸.current);
    window.addEventListener("resize", 재기);
    window.addEventListener("orientationchange", 재기);
    return () => {
      ro?.disconnect();
      window.removeEventListener("resize", 재기);
      window.removeEventListener("orientationchange", 재기);
    };
  }, [fullscreen]);

  return (
    <>
      <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
        {/* 폰에서도 한 줄 — 예전엔 봉 줄과 단추 줄이 두 줄로 갈려 단추 줄 왼쪽이 통째로 비었다(사용자 사진) */}
        <div className="px-2 sm:px-4 py-1.5 sm:py-2 border-b border-border flex flex-wrap items-center gap-1 sm:gap-2">
          <봉고르기 봉={봉} 고르기={set봉} 묶음={묶음} />
          <div className="ml-auto flex items-center sm:gap-1">
            {/* 모양(캔들·라인·영역)·LOG — 톱니가 아니라 캔들 그림으로. 차트 안의 '지표 설정' 톱니와 같은 그림이 둘이라
                무엇이 무엇인지 몰랐다(점검) */}
            <div ref={모양칸} className="relative">
              <button onClick={() => set차트설정열림((v) => !v)}
                aria-expanded={차트설정열림} aria-haspopup="dialog" aria-label="차트 모양·LOG" title="차트 모양·LOG"
                className={`tap-y w-8 h-8 sm:w-9 sm:h-9 flex items-center justify-center rounded-lg transition-colors ${
                  차트설정열림 ? "bg-accent-blue/15 text-accent-blue"
                              : "text-text-muted hover:text-text-primary hover:bg-bg-elevated"}`}>
                <CandlestickChart size={14}/>
              </button>
              {차트설정열림 && (
                <div role="dialog" aria-label="차트 모양" data-testid="모양창"
                  className="absolute right-0 top-full mt-1.5 z-30 w-max max-w-[calc(100vw-2rem)] rounded-xl border border-border
                             bg-bg-card shadow-float p-2.5 modal-pop">
                  <모양고르기 모양={chartType} set모양={setChartType} 로그={logScale} set로그={setLogScale} />
                </div>
              )}
            </div>
            <button aria-label="차트 새로고침" title="새로고침" onClick={() => refetchChart()} className="tap-y w-8 h-8 sm:w-9 sm:h-9 flex items-center justify-center rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
              <RefreshCw size={13}/>
            </button>
            <button aria-label="차트 전체보기" onClick={() => setFullscreen(true)} disabled={!ohlcv?.length}
              className="tap-y w-8 h-8 sm:w-9 sm:h-9 flex items-center justify-center rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors disabled:opacity-40" title="전체보기">
              <Maximize2 size={13}/>
            </button>
            {/* 들어온 길로 되돌아갈 수 있어야 한다 — 흐름(PriceTrend)의 '자세히' 와 같은 자리 */}
            <button onClick={간단히}
              className="tap-y ml-0.5 px-2 sm:px-2.5 py-1 rounded-lg border border-border text-2xs font-semibold
                         text-text-muted hover:text-accent-blue hover:border-accent-blue/40 transition-colors whitespace-nowrap">
              간단히
            </button>
          </div>
        </div>
        {ohlcv?.length ? (
          /* touch-manipulation — 폰에서 차트를 빨리 두 번 눌러도 브라우저가 화면을 확대하지 않는다(손가락 끌기·
             벌리기는 차트가 그대로 받는다) */
          <div className="relative touch-manipulation">
            {fetchingChart && (
              <span role="status" aria-label="차트 다시 받는 중" className="absolute top-2 right-2 z-10 w-4 h-4 border-2 border-accent-blue border-t-transparent rounded-full animate-spin"/>
            )}
            <Suspense fallback={<차트자리 높이={차트높이} />}>
              <StockChart key={보기열쇠} data={ohlcv} height={차트높이} isKR={isKR} 포인트={포인트}
                          chartType={chartType} logScale={logScale} 더받기={더받기}/>
            </Suspense>
          </div>
        ) : error ? (
          <못불러옴 사유={error} 다시={() => refetchChart()} compact />
        ) : fetchingChart ? (
          /* 자리 높이 = 그릴 차트 높이 — 예전엔 300/500/420px 고정이라 실제 차트(280~640px)가 뜰 때 화면이 튀었다 */
          <div className="p-4"><차트자리 높이={차트높이} /></div>
        ) : (
          <div className="p-4"><차트빈자리 높이={차트높이} 글="차트 자료가 아직 없어요" /></div>
        )}
      </div>

      {fullscreen && ohlcv?.length ? (
        <전체화면 이름={이름} 닫기={() => setFullscreen(false)} 칸={전체차트칸}
          머리={<>
            <봉고르기 봉={봉} 고르기={set봉} 묶음={묶음} />
            <모양고르기 모양={chartType} set모양={setChartType} 로그={logScale} set로그={setLogScale} />
          </>}>
          {/* 높이를 재기 전에는 안 그린다. 임시 높이로 한 번 그렸다가 다시 만들면 그 자체가 흔들림이다 */}
          {전체차트높이 > 0 && (
            <Suspense fallback={<div style={{ height: Math.max(260, 전체차트높이) }} />}>
              <StockChart key={보기열쇠} data={ohlcv} height={Math.max(260, 전체차트높이)}
                          isKR={isKR} 포인트={포인트} chartType={chartType} logScale={logScale} 더받기={더받기}/>
            </Suspense>
          )}
        </전체화면>
      ) : null}
    </>
  );
}

function ChartTab({ market, symbol, isKR, 이름, 차트높이, 시세주기, 전일종가, 통화, 환율, on분봉 }: {
  market: string;
  symbol: string;
  isKR: boolean;
  이름: string;
  차트높이: number;
  /** 분봉을 다시 물을 간격 — 장이 닫혔으면 false */
  시세주기: number | false;
  /** 흐름 '1일' 의 기준 — 첫 5분봉이 아니라 전일 종가와 견줘야 머리의 등락률과 같은 숫자가 된다 */
  전일종가?: number | null;
  /** 흐름 그래프의 값 표기 — 원화로 보기를 켜면 KRW */
  통화: "KRW" | "USD";
  환율?: number;
  /** 분봉 캔들을 보는 중인가를 본체에 알린다 — 그동안은 본체가 상세(시세)를 덜 묻는다 */
  on분봉?: (보는중: boolean) => void;
}) {
  /* 봉·모양·LOG 는 한 번 정하면 그 사람의 습관이다 — 이 기기에 기억한다 */
  const [candleType, setCandleType] = use저장된값<string>("차트봉", "1d",
    (v) => CANDLE_GROUPS.some((g) => g.options.some((o) => o.value === v)) ? (v as string) : undefined);
  /* 대부분은 '얼마나 올랐나' 하나를 보러 온다 — 그 답(흐름)을 먼저, 캔들은 '자세히' 뒤에. 한 번 자세히로 한 사람은
     다음에도 그럴 것이므로 기억한다 */
  const [자세한차트, set자세한차트] = use저장된값<boolean>("자세한차트", false);
  const [다받기, set다받기] = useState(false);
  useEffect(() => { set다받기(false); }, [candleType]);

  const isIntraday = 분봉들.includes(candleType);
  const 캔들보임 = 자세한차트;
  /* 분봉 캔들을 보는 동안은 위(상세)가 시세를 쉬게 알린다. 다른 탭으로 가며 이 탭이 내려가면 '안 본다' 로 되돌린다 —
     안 되돌리면 재무 탭을 보는 내내 상세가 시세를 다시 묻지 않는다 */
  useEffect(() => {
    const 봄 = isIntraday && 캔들보임;
    on분봉?.(봄);
    return () => { if (봄) on분봉?.(false); };
  }, [isIntraday, 캔들보임, on분봉]);

  const chartPeriod = 캔들기간(candleType, 다받기);
  const { data: ohlcv, isFetching: fetchingChart, error, refetch: refetchChart } = useQuery({
    /* 열쇠를 readonly 로 — 빌때재촉(utils/refetch)이 받는 질의의 열쇠 꼴(QueryKey)과 맞춘다 */
    queryKey: ["stock-ohlcv", market, symbol, candleType, chartPeriod] as readonly unknown[],
    queryFn: () => stocksApi.getOHLCV(market, symbol, chartPeriod, candleType),
    enabled: !!symbol && 캔들보임, retry: 1,
    staleTime: isIntraday ? 15_000 : 21_600_000,
    /* 더 받는 동안(2년 → 전체) 앞 그림을 그대로 둔다 */
    placeholderData: (prev) => prev,
    /* 분봉은 장중에 다시 묻는다. 일봉 이상은 비었을 때만 몇 번 재촉한다 — 서버 캐시가 아직 안 찼을 수 있다.
       예전엔 바깥 카운터(useRef)를 refetchInterval 함수 안에서 올렸는데, 그 함수는 그릴 때마다 불려 실시간 시세가
       들어올 때마다 횟수가 줄었다(점검). 빌때재촉은 질의가 스스로 센 '받은 횟수' 만 본다 */
    refetchInterval: isIntraday ? 시세주기
      /* 실패하면 다시 묻지 않는다 — 상장폐지·심볼 오타에 1분마다 두드리지 않게. 화면의 '다시 시도' 로 묻는다 */
      : (q) => (q.state.status === "error" ? false : 빌때재촉<OHLCV[]>(false)(q)),
  });


  /* 왼쪽 끝까지 밀어 보면 전체를 받는다 — 일봉만(나머지는 처음부터 전체) */
  const 더받기 = candleType === "1d" && !다받기 ? () => set다받기(true) : undefined;
  const 보기열쇠 = `${market}:${symbol}:${candleType}`;

  if (!자세한차트) {
    /* 높이를 자세히 차트와 같은 값으로 준다 — 오갈 때 화면이 안 튄다 */
    return (
      <PriceTrend market={market} symbol={symbol} 통화={통화} 환율={환율}
                  height={차트높이} 이름={이름} 기준값={전일종가 ?? undefined}
                  자세히={() => set자세한차트(true)} />
    );
  }

  return (
    <캔들카드 이름={이름} 봉={candleType} set봉={setCandleType} ohlcv={ohlcv} fetchingChart={fetchingChart}
              error={error} refetchChart={refetchChart} isKR={isKR} 차트높이={차트높이}
              더받기={더받기} 보기열쇠={보기열쇠} 간단히={() => set자세한차트(false)} />
  );
}

/* 화면 본체가 시세를 받아 다시 그려질 때 이 탭까지 다시 그리지 않게 — 받는 값이 같으면 건너뛴다 */
export default memo(ChartTab);
