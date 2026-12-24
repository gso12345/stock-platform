/**
 * 투자 대가의 포트폴리오를 관심종목·내 포트폴리오에 담는다 — 사용자: "투자 대가의 포트폴리오를 관심종목이나 내 포트폴리오에
 * 추가하는 기능 만들어줘". 대가 상세의 요약 카드 아래에 있다. 피드 글의 '포트폴리오 담기'(community/SaveSharedPortfolio)와
 * 같은 단추·같은 창 모양이다.
 *
 *   · 관심종목: 고른 종목을 대가 이름의 폴더('워런 버핏 포트폴리오')에 — 기본 관심목록에 수십 종목이 섞이지 않게.
 *     그 이름의 폴더가 이미 있으면 거기에, 다른 폴더를 고를 수도 있다
 *   · 내 포트폴리오: 대가의 주식 수는 수천만 주라 그대로 담을 수 없다(13F 는 주식 수도 화면에 보내지 않는다). 넣을 돈을
 *     받아 고른 종목의 비중대로 나누고, 오늘 시세로 주식 수를 낸다(소수점 넷째 자리 — 해외 소수점 거래). 평단은 오늘 값,
 *     환율은 오늘 환율. 기본은 새 포트폴리오('워런 버핏 따라하기') — 내 실제 자산 합계에 섞이지 않게
 *   · 원화·달러 둘 다 — 사용자: "투자 대가에서 내 포트폴리오 담기 원화 외화 모두 가능하도록 만들어줘". 내 자산의 종목
 *     추가 창의 '입력 통화'와 같은 뜻이다. 원화면 넣을 돈을 원으로 받고 평단을 원(오늘 시세 × 오늘 환율)으로 적는다.
 *     달러면 넣을 돈을 달러로 받고 평단을 달러로, 매수 환율을 오늘 환율로 적는다
 *   · 눌러서 갈 수 있는 종목(우리 종목 DB 에 있는 미국 주식·ETF)만. 서버가 한 번에 50개까지 받는다 — 비중 큰 50종목까지
 *   · 로그인 안 했으면 로그인 화면으로
 */
import { useId, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Star, Wallet, X, Check } from "lucide-react";
import { watchlistApi, watchlistFolderApi, portfolioApi } from "@/api/stocks";
import type { 대가종목 } from "@/api/gurus";
import { useAuthStore } from "@/store/authStore";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { Modal, MarketBadge } from "@/components/ui";
import ModalFooter from "@/components/ui/ModalFooter";
import { 단추모양, type 담을곳 } from "@/components/community/SaveSharedPortfolio";
import { 읽을수있는오류 } from "@/utils/errors";
import { fmtUSDFull } from "@/utils/formatters";
import type { 관심폴더 } from "@/types";

/** 서버가 한 번에 받는 수(관심종목·포트폴리오 모두 50) — 시세도 한 번에 50개 */
export const 한번에최대 = 50;
/** 처음에 골라 두는 수 — 상위 10종목 */
export const 처음고름 = 10;
/** 넣을 돈의 처음 값 — 원화 1,000만 원, 달러 1만 달러 */
export const 처음금액 = 10_000_000;
export const 처음달러 = 10_000;
/** 담을 통화 — 내 자산 종목 추가 창의 '입력 통화'와 같다 */
export type 담을통화 = "KRW" | "USD";
const 금액최대: Record<담을통화, number> = { KRW: 100_000_000_000, USD: 100_000_000 };

export interface 담을대가종목 { symbol: string; market: string; name: string; weight: number }

/** 담을 수 있는 줄 — 티커가 있고 눌러서 갈 수 있는(미국·ETF) 것만, 겹치면 하나, 비중 큰 순으로 최대 50개 */
export function 대가담을것(보유: 대가종목[], 최대 = 한번에최대): 담을대가종목[] {
  const 본것 = new Set<string>();
  const 줄: 담을대가종목[] = [];
  for (const h of [...보유].sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0))) {
    const s = (h.symbol || "").trim();
    if (!s || !(h.market === "US" || h.market === "ETF") || !/^[A-Za-z0-9.-]{1,20}$/.test(s) || 본것.has(s)) continue;
    본것.add(s);
    줄.push({ symbol: s, market: h.market, name: (h.display || s).slice(0, 100), weight: h.weight ?? 0 });
    if (줄.length >= 최대) break;
  }
  return 줄;
}

/** 대가 이름의 관심 폴더 — 폴더 이름은 50자까지 */
export function 대가폴더이름(이름: string): string {
  return `${이름.trim() || "투자 대가"} 포트폴리오`.slice(0, 50);
}

/** 새 포트폴리오의 처음 이름 — '워런 버핏 따라하기' */
export function 대가포트폴리오이름(이름: string): string {
  return `${이름.trim() || "투자 대가"} 따라하기`.slice(0, 100);
}

export interface 나눈줄 { symbol: string; market: string; name: string; shares: number; price: number; 달러: number }

/** 서버에 보낼 한 줄 — 원화면 평단을 원(오늘 시세 × 오늘 환율, 원 단위 반올림)으로, 달러면 달러 평단에 오늘 환율을 매수
 *  환율로 붙인다. 내 자산이 원화로 담은 해외 종목은 평단을 원으로 읽고(매수 환율 없음), 달러로 담은 것은 매수 환율로
 *  원화 매입금액을 낸다 — 둘 다 담는 날의 원화 매입금액은 같다 */
export function 담을줄(x: 나눈줄, 통화: 담을통화, 환율: number) {
  const 기본 = { symbol: x.symbol, market: x.market, name: x.name, shares: x.shares };
  return 통화 === "KRW"
    ? { ...기본, avg_price: Math.round(x.price * 환율), currency: "KRW" as const, input_exchange_rate: null }
    : { ...기본, avg_price: x.price, currency: "USD" as const, input_exchange_rate: 환율 > 0 ? 환율 : null };
}

/** 넣을 돈(달러)을 고른 종목의 비중대로 나눠 오늘 시세로 주식 수를 낸다(넷째 자리에서 버림 — 넣을 돈을 넘지 않게).
 *  시세를 못 받은 종목은 빼고 남은 종목끼리 비중을 다시 나눈다. 너무 적어 0주가 되는 것도 뺀다 */
export function 금액나누기(고른것: 담을대가종목[], 시세: Map<string, number>, 달러: number): { 줄: 나눈줄[]; 뺀것: string[] } {
  const 값있음 = 고른것.filter((x) => { const p = 시세.get(x.symbol); return !!p && Number.isFinite(p) && p > 0; });
  const 합 = 값있음.reduce((s, x) => s + Math.max(0, x.weight), 0);
  const 줄: 나눈줄[] = [];
  const 뺀것 = 고른것.filter((x) => !값있음.includes(x)).map((x) => x.symbol);
  if (!(달러 > 0)) return { 줄, 뺀것: 고른것.map((x) => x.symbol) };
  for (const x of 값있음) {
    const price = 시세.get(x.symbol)!;
    /* 비중을 모르면(0) 고른 것끼리 똑같이. 곱하고 나서 나눈다 — 7000 × (10/70) 은 999.999… 라 25주가 24.9999주가 된다 */
    const 몫돈 = 합 > 0 ? (달러 * Math.max(0, x.weight)) / 합 : 달러 / 값있음.length;
    const shares = Math.floor((몫돈 / price) * 10_000 + 1e-6) / 10_000;
    if (shares <= 0) { 뺀것.push(x.symbol); continue; }
    줄.push({ symbol: x.symbol, market: x.market, name: x.name, shares, price, 달러: shares * price });
  }
  return { 줄, 뺀것 };
}

export default function 대가담기({ 이름, 보유 }: { 이름: string; 보유: 대가종목[] }) {
  const [열린곳, set열린곳] = useState<담을곳 | null>(null);
  const 로그인함 = useAuthStore((s) => s.isLoggedIn);
  const navigate = useNavigate();
  const 후보 = useMemo(() => 대가담을것(보유), [보유]);
  if (!후보.length) return null;
  const 열기 = (곳: 담을곳) => {
    if (!로그인함) { navigate("/login"); return; }
    set열린곳(곳);
  };
  return (
    <>
      <div className="flex gap-2" role="group" aria-label={`${이름} 포트폴리오 담기`}>
        <button type="button" className={단추모양} onClick={() => 열기("watchlist")}>
          <Star size={13} aria-hidden /> 관심종목에 담기
        </button>
        <button type="button" className={단추모양} onClick={() => 열기("portfolio")}>
          <Wallet size={13} aria-hidden /> 내 포트폴리오에 담기
        </button>
      </div>
      {열린곳 && <담기창 곳={열린곳} 후보={후보} 이름={이름} 전체수={보유.length} 닫기={() => set열린곳(null)} />}
    </>
  );
}

function 담기창({ 곳, 후보, 이름, 전체수, 닫기 }: {
  곳: 담을곳;
  후보: 담을대가종목[];
  이름: string;
  전체수: number;
  닫기: () => void;
}) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const 제목id = useId();
  const 관심 = 곳 === "watchlist";
  const [고름, set고름] = useState<Set<string>>(() => new Set(후보.slice(0, 처음고름).map((x) => x.symbol)));
  const 모두 = 고름.size === 후보.length;
  const 바꾸기 = (s: string) => set고름((앞) => {
    const 새 = new Set(앞);
    if (새.has(s)) 새.delete(s); else 새.add(s);
    return 새;
  });
  const 고른것 = 후보.filter((x) => 고름.has(x.symbol));
  const 고른비중 = 고른것.reduce((s, x) => s + x.weight, 0);

  /* 관심종목 — 폴더. 대가 이름의 폴더가 있으면 거기, 없으면 새로 만든다('new') */
  const 폴더질의 = useQuery({
    queryKey: ["watchlist-folders"],
    queryFn: () => watchlistFolderApi.getFolders(),
    enabled: 관심,
    staleTime: 600_000,
  });
  const 폴더들: 관심폴더[] = 폴더질의.data ?? [];
  const 새폴더이름 = 대가폴더이름(이름);
  const 같은이름폴더 = 폴더들.find((f) => f.name === 새폴더이름);
  const [폴더, set폴더] = useState<number | "new" | null>(null);    // null — 대가 이름의 폴더(있으면 그것, 없으면 새로)
  const 담을폴더: number | "new" = 폴더 ?? 같은이름폴더?.id ?? "new";

  /* 내 포트폴리오 — 통화, 넣을 돈, 오늘 시세. 넣을 돈은 통화마다 따로 둔다 — 오갈 때 환율로 바꾸면 반올림이 쌓여
     1,000만 원이 10,000,200원으로 돌아온다 */
  const 환율 = useExchangeRate();
  const [통화, set통화] = useState<담을통화>("KRW");
  const [금액들, set금액들] = useState<Record<담을통화, number>>({ KRW: 처음금액, USD: 처음달러 });
  const 금액 = 금액들[통화];
  const set금액 = (v: number) => set금액들((앞) => ({ ...앞, [통화]: v }));
  const 달러 = 통화 === "USD" ? 금액 : 환율 > 0 ? 금액 / 환율 : 0;
  const 원화 = 통화 === "KRW";
  /** 담을 통화로 적은 돈 */
  const 돈글 = (달러값: number) => (원화 ? 원글(달러값 * 환율) : fmtUSDFull(달러값));
  const 시세질의 = useQuery({
    queryKey: ["guru-add-prices", 후보.map((x) => x.symbol).join(",")],
    queryFn: ({ signal }) => watchlistApi.getPrices(후보.map((x) => x.symbol), 후보.map((x) => x.market), signal),
    enabled: !관심,
    staleTime: 60_000,
  });
  const 시세 = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of 시세질의.data ?? []) if (r?.symbol && typeof r.price === "number") m.set(r.symbol, r.price);
    return m;
  }, [시세질의.data]);
  const 나눔 = useMemo(() => 금액나누기(고른것, 시세, 달러), [고른것, 시세, 달러]);
  const 나눈것 = useMemo(() => new Map(나눔.줄.map((r) => [r.symbol, r])), [나눔]);

  const pf질의 = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => portfolioApi.getPortfolios(),
    enabled: !관심,
    staleTime: 60_000,
  });
  const 포트폴리오들: { id: number; name: string; count: number }[] = Array.isArray(pf질의.data) ? pf질의.data : [];
  const [새로, set새로] = useState(true);
  const [새이름, set새이름] = useState(() => 대가포트폴리오이름(이름));
  const [고른pf, set고른pf] = useState<number | null>(null);
  const 담을pf = 고른pf ?? 포트폴리오들[0]?.id ?? null;

  const [결과, set결과] = useState<{ 담음: number; 건너뜀: number; 뺌: number; 이름?: string } | null>(null);
  const 담기 = useMutation({
    mutationFn: async () => {
      if (관심) {
        let folder_id: number;
        if (담을폴더 === "new") {
          const f = await watchlistFolderApi.createFolder(새폴더이름);
          folder_id = f.id;
        } else {
          folder_id = 담을폴더;
        }
        const r = await watchlistApi.addItemsBulk({
          folder_id,
          items: 고른것.map((x) => ({ symbol: x.symbol, market: x.market, name: x.name })),
        });
        return { 담음: r.added.length, 건너뜀: r.skipped.length, 뺌: 0, 이름: 담을폴더 === "new" ? 새폴더이름 : undefined };
      }
      const r = await portfolioApi.addItemsBulk({
        ...(새로 ? { new_portfolio_name: 새이름.trim() } : { portfolio_id: 담을pf ?? undefined }),
        items: 나눔.줄.map((x) => 담을줄(x, 통화, 환율)),
      });
      return { 담음: r.added.length, 건너뜀: r.skipped.length, 뺌: 나눔.뺀것.length, 이름: r.portfolio?.name };
    },
    onSuccess: (r) => {
      if (관심) {
        qc.invalidateQueries({ queryKey: ["watchlist-folders"] });
        qc.invalidateQueries({ queryKey: ["watchlist-items"] });
        qc.invalidateQueries({ queryKey: ["watchlist-items-check"] });
      } else {
        qc.invalidateQueries({ queryKey: ["portfolios"] });
        qc.invalidateQueries({ queryKey: ["portfolio-items-all"] });
        qc.invalidateQueries({ queryKey: ["portfolio-prices"] });
      }
      set결과(r);
    },
    onError: (e: any) => {
      if (e?.response?.status === 401) navigate("/login");
    },
  });

  const 확인가능 = 고름.size > 0 && (관심
    || (나눔.줄.length > 0 && (새로 ? 새이름.trim().length > 0 : 담을pf != null)));
  const 제목 = 관심 ? "관심종목에 담기" : "내 포트폴리오에 담기";
  const 담을수 = 관심 ? 고름.size : 나눔.줄.length;

  return (
    <Modal maxWidth="max-w-md" onClose={담기.isPending ? undefined : 닫기} 시트>
      <div role="dialog" aria-modal="true" aria-labelledby={제목id} className="flex flex-col min-h-0">
        <div className="flex items-center gap-2 px-4 py-3.5 border-b border-border">
          {관심 ? <Star size={14} className="text-accent-blue" aria-hidden /> : <Wallet size={14} className="text-accent-blue" aria-hidden />}
          <h3 id={제목id} className="flex-1 text-sm font-bold text-text-primary">{제목}</h3>
          <button type="button" aria-label="닫기" onClick={닫기} disabled={담기.isPending}
            className="p-1 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
            <X size={14} />
          </button>
        </div>

        {결과 ? (
          <div className="p-5 flex flex-col items-center gap-2 text-center" role="status">
            <span className="w-10 h-10 rounded-full bg-accent-blue/10 flex items-center justify-center">
              <Check size={20} className="text-accent-blue" aria-hidden />
            </span>
            <p className="text-sm font-semibold text-text-primary break-keep">
              {결과.담음 > 0 ? `${결과.담음}개 담았어요` : "새로 담은 종목이 없어요"}
              {결과.이름 ? ` — ${결과.이름}` : ""}
            </p>
            {결과.건너뜀 > 0 && (
              <p className="text-xs text-text-muted">{결과.건너뜀}개는 이미 있어서 건너뛰었어요</p>
            )}
            {결과.뺌 > 0 && (
              <p className="text-xs text-text-muted">{결과.뺌}개는 시세를 못 받았거나 너무 적어 뺐어요</p>
            )}
            <div className="flex gap-2 mt-2 w-full">
              <button type="button" onClick={닫기}
                className="flex-1 px-4 py-2 text-sm font-semibold rounded-lg border border-border text-text-muted hover:text-text-primary">
                닫기
              </button>
              <button type="button" onClick={() => navigate(관심 ? "/watchlist" : "/portfolio")}
                className="flex-1 px-4 py-2 text-sm font-semibold rounded-lg bg-accent-blue text-white">
                {관심 ? "관심종목 보기" : "내 자산 보기"}
              </button>
            </div>
          </div>
        ) : (
          <>
            <div className="px-4 pt-3 pb-1 flex items-center justify-between gap-2">
              <p className="text-2xs text-text-muted break-keep">
                {고름.size}개 고름 · 포트폴리오의 {고른비중.toFixed(1)}%
              </p>
              {후보.length > 1 && (
                <button type="button" className="text-2xs font-semibold text-accent-blue hover:underline shrink-0"
                  onClick={() => set고름(모두 ? new Set() : new Set(후보.map((x) => x.symbol)))}>
                  {모두 ? "모두 풀기" : "모두 고르기"}
                </button>
              )}
            </div>
            <ul className="px-2 pb-2 max-h-64 overflow-y-auto overscroll-contain" aria-label="담을 종목">
              {후보.map((x) => {
                const 나눈 = 나눈것.get(x.symbol);
                return (
                  <li key={x.symbol}>
                    <label className="flex items-center gap-2.5 px-2 py-2 rounded-lg hover:bg-bg-elevated cursor-pointer">
                      <input type="checkbox" checked={고름.has(x.symbol)} onChange={() => 바꾸기(x.symbol)}
                        className="accent-accent-blue w-4 h-4 shrink-0" aria-label={`${x.name} 담기`} />
                      <MarketBadge market={x.market} name={x.name} />
                      <span className="flex-1 min-w-0">
                        <span className="block text-sm text-text-primary truncate">{x.name}</span>
                        <span className="block text-2xs text-text-muted font-mono truncate">
                          {x.symbol}
                          {!관심 && 고름.has(x.symbol) && (나눈
                            ? ` · ${주식수글(나눈.shares)}주 · ${돈글(나눈.달러)}`
                            : 시세질의.isLoading ? " · 시세 받는 중" : " · 시세 없음")}
                        </span>
                      </span>
                      <span className="text-xs font-mono text-text-secondary shrink-0">{x.weight.toFixed(1)}%</span>
                    </label>
                  </li>
                );
              })}
            </ul>
            {전체수 > 후보.length && (
              <p className="px-4 pb-2 text-2xs text-text-dim break-keep">
                {전체수 - 후보.length}개는 뺐어요 — 비중 큰 {한번에최대}종목까지 한 번에 담을 수 있고, 종목 화면이 없는 것은 담을 수 없어요
              </p>
            )}

            <div className="px-4 py-3 border-t border-border flex flex-col gap-2">
              {관심 ? (
                <label className="flex items-center gap-2 text-xs text-text-secondary">
                  <span className="shrink-0">담을 폴더</span>
                  <select value={String(담을폴더)} aria-label="담을 폴더"
                    onChange={(e) => set폴더(e.target.value === "new" ? "new" : Number(e.target.value))}
                    className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary">
                    {!같은이름폴더 && <option value="new">새 폴더: {새폴더이름}</option>}
                    {폴더들.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                  </select>
                </label>
              ) : (
                <fieldset className="flex flex-col gap-2">
                  <legend className="sr-only">담을 포트폴리오</legend>
                  {/* 내 자산 종목 추가 창의 '입력 통화'와 같은 단추 */}
                  <div className="flex items-center gap-2 text-xs text-text-secondary" role="group" aria-label="담을 통화">
                    <span className="shrink-0">통화</span>
                    {(["KRW", "USD"] as const).map((c) => (
                      <button key={c} type="button" aria-pressed={통화 === c} onClick={() => set통화(c)}
                        className={`flex-1 py-1.5 text-xs font-bold rounded-lg border transition-all ${
                          통화 === c
                            ? c === "USD"
                              ? "bg-accent-green/15 border-accent-green/30 text-accent-green"
                              : "bg-accent-blue/15 border-accent-blue/30 text-accent-blue"
                            : "border-border text-text-muted hover:text-text-primary"
                        }`}>
                        {c === "USD" ? "달러 ($)" : "원화 (₩)"}
                      </button>
                    ))}
                  </div>
                  <label className="flex items-center gap-2 text-xs text-text-secondary">
                    <span className="shrink-0">넣을 돈</span>
                    <input inputMode="numeric" value={금액 ? 금액.toLocaleString("ko-KR") : ""}
                      aria-label={원화 ? "넣을 돈(원)" : "넣을 돈(달러)"}
                      onChange={(e) => set금액(Math.min(금액최대[통화], Number(e.target.value.replace(/[^\d]/g, "")) || 0))}
                      className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary text-right font-mono" />
                    <span className="shrink-0">{원화 ? "원" : "달러"}</span>
                  </label>
                  <label className="flex items-center gap-2 text-xs text-text-secondary">
                    <input type="radio" name="대가담을pf" checked={새로} onChange={() => set새로(true)} className="accent-accent-blue" />
                    <span className="shrink-0">새 포트폴리오</span>
                    <input value={새이름} maxLength={100} onChange={(e) => set새이름(e.target.value)} disabled={!새로}
                      aria-label="새 포트폴리오 이름"
                      className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary disabled:opacity-50" />
                  </label>
                  <label className="flex items-center gap-2 text-xs text-text-secondary">
                    <input type="radio" name="대가담을pf" checked={!새로} onChange={() => set새로(false)} className="accent-accent-blue"
                      disabled={!포트폴리오들.length} />
                    <span className="shrink-0">내 포트폴리오</span>
                    <select value={담을pf ?? ""} onChange={(e) => set고른pf(Number(e.target.value))} disabled={새로 || !포트폴리오들.length}
                      aria-label="담을 내 포트폴리오"
                      className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary disabled:opacity-50">
                      {포트폴리오들.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </label>
                  <p className="text-2xs text-text-dim break-keep">
                    넣을 돈{금액 > 0 && 환율 > 0 ? `(약 ${원화 ? fmtUSDFull(달러) : 원글(금액 * 환율)})` : ""}을 고른 종목의 비중대로 나눠 오늘 시세로 담아요(소수점 주식).
                    {원화
                      ? ` 평단은 원화로 적어요 — 오늘 환율 ${환율글(환율)}원으로 바꾼 값.`
                      : ` 평단은 달러로, 매수 환율은 오늘 환율 ${환율글(환율)}원으로 적어요.`}
                    {" "}이미 있는 종목은 건너뛰고, 담은 뒤 내 자산에서 고칠 수 있어요
                  </p>
                  {시세질의.isError && (
                    <p className="text-2xs text-accent-red" role="alert">시세를 받지 못했어요. 잠시 뒤 다시 열어 주세요</p>
                  )}
                </fieldset>
              )}
              {담기.isError && (
                <p className="text-2xs text-accent-red" role="alert">
                  {읽을수있는오류((담기.error as any)?.response?.data?.detail, "담지 못했어요. 잠시 뒤 다시 해 주세요")}
                </p>
              )}
            </div>
            <ModalFooter onCancel={닫기} onConfirm={() => 담기.mutate()} 진행중={담기.isPending} 확인가능={확인가능}
              확인글={담기.isPending ? "담는 중..." : `${담을수}개 담기`} />
          </>
        )}
      </div>
    </Modal>
  );
}

/** 주식 수 — 소수는 넷째 자리까지 */
function 주식수글(n: number): string {
  return n.toLocaleString("ko-KR", { maximumFractionDigits: 4 });
}

/** 원 — 만 원 아래는 버리지 않고 그대로(천 단위 쉼표) */
function 원글(v: number): string {
  return `${Math.round(v).toLocaleString("ko-KR")}원`;
}

/** 환율 — 원 단위(소수는 버리지 않고 반올림) */
function 환율글(v: number): string {
  return Math.round(v).toLocaleString("ko-KR");
}
