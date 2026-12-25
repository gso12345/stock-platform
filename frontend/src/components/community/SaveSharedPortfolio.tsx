/**
 * 피드에 공유된 포트폴리오를 관심종목·내 포트폴리오에 담는다 — 사용자: "피드 공유 포트폴리오 관심종목이나 내 포트폴리오에
 * 추가". 글 상세(창·화면)의 포트폴리오 그림 바로 아래에 있다.
 *
 *   · 관심종목: 고른 종목을 고른 폴더에 한 번에(그 폴더에 이미 있는 종목은 건너뛰고 몇 개인지 알려 준다)
 *   · 내 포트폴리오: 비중만 공유한 글은 넣을 돈을 받아 비중대로 나눠 담고(투자 대가 담기와 같다), 수량·평균단가까지
 *     보이는 글은 그대로 담는다. 기본은 새 포트폴리오('○○님 포트폴리오') — 남의 것이 내 실제 자산 합계에 섞이지 않게.
 *     고른 포트폴리오에 담을 수도 있다(이미 있는 종목은 건너뛴다 — 같은 종목이 두 줄로 갈리지 않게)
 *   · 로그인 안 했으면 로그인 화면으로. 담을 수 없는 줄(현금 따위)은 빼고 몇 개 뺐는지 말한다
 */
import { useId, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Star, Wallet, X, Check } from "lucide-react";
import { watchlistApi, watchlistFolderApi, portfolioApi } from "@/api/stocks";
import { useAuthStore } from "@/store/authStore";
import { Modal, MarketBadge } from "@/components/ui";
import ModalFooter from "@/components/ui/ModalFooter";
import { 넣을돈설명, 넣을돈칸 } from "@/components/portfolio/AmountToSplit";
import { use비중나누기 } from "@/hooks/useSplitByWeight";
import { 읽을수있는오류 } from "@/utils/errors";
import { 담을줄, 주식수글 } from "@/utils/splitByWeight";
import type { 관심폴더 } from "@/types";
import type { 붙인종목 } from "./types";

export type 담을곳 = "watchlist" | "portfolio";

/** 폴더를 안 고르면 서버가 이 이름의 폴더에 넣는다(routes/watchlist._ensure_default_folder) */
const 기본폴더이름 = "기본 관심목록";
const 시장들 = new Set(["KR", "US", "ETF"]);

/** 관심종목에 담을 수 있는 줄 — 서버가 받는 꼴(영문·숫자·점·빼기)과 시장 */
export function 관심담을수있나(x: 붙인종목): boolean {
  return 시장들.has(x.market) && /^[A-Za-z0-9.-]{1,20}$/.test(x.symbol);
}

/** 포트폴리오에 담을 수 있는 줄 — 수량이 있고 평단이 0 이상이어야 한다 */
export function 보유담을수있나(x: 붙인종목): boolean {
  return 시장들.has(x.market) && /^[A-Za-z0-9.\-가-힣]{1,20}$/.test(x.symbol)
    && typeof x.shares === "number" && Number.isFinite(x.shares) && x.shares > 0
    && typeof x.avg_price === "number" && Number.isFinite(x.avg_price) && x.avg_price >= 0;
}

/** 새 포트폴리오의 처음 이름 — "홍길동님 포트폴리오"(100자 안으로) */
export function 새포트폴리오이름(작성자: string): string {
  const 이름 = 작성자.trim();
  return (이름 ? `${이름}님 포트폴리오` : "공유받은 포트폴리오").slice(0, 100);
}

/** 담기 단추 — 피드 글·투자 대가 화면이 같이 쓴다 */
export const 단추모양 =
  "flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-border " +
  "text-xs font-semibold text-text-secondary hover:border-accent-blue/50 hover:text-accent-blue transition-colors";

export default function 포트폴리오담기({ items, 작성자 }: { items: 붙인종목[]; 작성자: string }) {
  const [열린곳, set열린곳] = useState<담을곳 | null>(null);
  const 로그인함 = useAuthStore((s) => s.isLoggedIn);
  const navigate = useNavigate();
  const 열기 = (곳: 담을곳) => {
    if (!로그인함) { navigate("/login"); return; }
    set열린곳(곳);
  };
  if (!items?.length) return null;
  return (
    <>
      <div className="flex gap-2" role="group" aria-label="공유된 포트폴리오 담기">
        <button type="button" className={단추모양} onClick={() => 열기("watchlist")}>
          <Star size={13} aria-hidden /> 관심종목에 담기
        </button>
        <button type="button" className={단추모양} onClick={() => 열기("portfolio")}>
          <Wallet size={13} aria-hidden /> 내 포트폴리오에 담기
        </button>
      </div>
      {열린곳 && <담기창 곳={열린곳} items={items} 작성자={작성자} 닫기={() => set열린곳(null)} />}
    </>
  );
}

function 담기창({ 곳, items, 작성자, 닫기 }: {
  곳: 담을곳;
  items: 붙인종목[];
  작성자: string;
  닫기: () => void;
}) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const 제목id = useId();
  const 관심 = 곳 === "watchlist";
  /* 수량이 하나도 없으면 비중만 공유한 글이다 — 넣을 돈을 받아 나눠 담는다 */
  const 비중으로 = !관심 && !items.some(보유담을수있나);
  const 후보 = useMemo(() => {
    const 본것 = new Set<string>();
    return items.filter((x) => {
      const 되나 = 관심 ? 관심담을수있나(x) : 비중으로 ? 관심담을수있나(x) && (x.weight ?? 0) > 0 : 보유담을수있나(x);
      if (!되나 || 본것.has(x.symbol)) return false;
      본것.add(x.symbol);
      return true;
    }).map((x) => ({ ...x, name: x.name || x.symbol, weight: x.weight ?? 0 }));
  }, [items, 관심, 비중으로]);
  const 뺀수 = items.length - 후보.length;
  const [고름, set고름] = useState<Set<string>>(() => new Set(후보.map((x) => x.symbol)));
  const 모두 = 고름.size === 후보.length && 후보.length > 0;
  const 바꾸기 = (s: string) => set고름((앞) => {
    const 새 = new Set(앞);
    if (새.has(s)) 새.delete(s); else 새.add(s);
    return 새;
  });

  const 고른것 = useMemo(() => 후보.filter((x) => 고름.has(x.symbol)), [후보, 고름]);
  const 나누기 = use비중나누기(후보, 고른것, 비중으로);

  const 폴더질의 = useQuery({
    queryKey: ["watchlist-folders"],
    queryFn: () => watchlistFolderApi.getFolders(),
    enabled: 관심,
    staleTime: 600_000,
  });
  const 폴더들: 관심폴더[] = 폴더질의.data ?? [];
  const 기본폴더 = 폴더들.find((f) => f.name === 기본폴더이름);
  const [폴더, set폴더] = useState<number | null>(null);         // null — 기본 관심목록

  const pf질의 = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => portfolioApi.getPortfolios(),
    enabled: !관심,
    staleTime: 60_000,
  });
  const 포트폴리오들: { id: number; name: string; count: number }[] = Array.isArray(pf질의.data) ? pf질의.data : [];
  const [새로, set새로] = useState(true);
  const [새이름, set새이름] = useState(() => 새포트폴리오이름(작성자));
  const [고른pf, set고른pf] = useState<number | null>(null);
  const 담을pf = 고른pf ?? 포트폴리오들[0]?.id ?? null;

  const [결과, set결과] = useState<{ 담음: number; 건너뜀: number; 뺌: number; 이름?: string } | null>(null);
  const 담기 = useMutation({
    mutationFn: async () => {
      if (관심) {
        const r = await watchlistApi.addItemsBulk({
          folder_id: 폴더 ?? 기본폴더?.id ?? null,
          items: 고른것.map((x) => ({ symbol: x.symbol, market: x.market, name: x.name })),
        });
        return { 담음: r.added.length, 건너뜀: r.skipped.length, 뺌: 0 };
      }
      const r = await portfolioApi.addItemsBulk({
        ...(새로 ? { new_portfolio_name: 새이름.trim() } : { portfolio_id: 담을pf ?? undefined }),
        items: 비중으로 ? 나누기.나눔.줄.map((x) => 담을줄(x, 나누기.통화, 나누기.환율)) : 고른것.map((x) => ({
          symbol: x.symbol, market: x.market, name: x.name,
          shares: x.shares as number, avg_price: x.avg_price as number,
          currency: x.currency || null, input_exchange_rate: x.input_exchange_rate ?? null,
          asset_class: x.asset_class || null,
        })),
      });
      return { 담음: r.added.length, 건너뜀: r.skipped.length, 뺌: 비중으로 ? 나누기.나눔.뺀것.length : 0, 이름: r.portfolio?.name };
    },
    onSuccess: (r) => {
      if (관심) {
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

  const 담을수 = 비중으로 ? 나누기.나눔.줄.length : 고름.size;
  const 확인가능 = 담을수 > 0 && (관심 || (새로 ? 새이름.trim().length > 0 : 담을pf != null));
  const 제목 = 관심 ? "관심종목에 담기" : "내 포트폴리오에 담기";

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
            <p className="text-sm font-semibold text-text-primary">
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
              <p className="text-2xs text-text-muted">{작성자 ? `${작성자}님이 공유한 ` : "공유된 "}{후보.length}개 종목</p>
              {후보.length > 1 && (
                <button type="button" className="text-2xs font-semibold text-accent-blue hover:underline"
                  onClick={() => set고름(모두 ? new Set() : new Set(후보.map((x) => x.symbol)))}>
                  {모두 ? "모두 풀기" : "모두 고르기"}
                </button>
              )}
            </div>
            <ul className="px-2 pb-2 max-h-64 overflow-y-auto overscroll-contain" aria-label="담을 종목">
              {후보.map((x) => {
                const 나눈 = 나누기.나눈것.get(x.symbol);
                const 덧붙임 = 관심 ? ""
                  : !비중으로 ? ` · ${주식수글(x.shares as number)}주 · 평단 ${평단글(x)}`
                    : !고름.has(x.symbol) ? ""
                      : 나눈 ? ` · ${주식수글(나눈.shares)}주 · ${나누기.돈글(나눈.달러)}`
                        : 나누기.시세받는중 ? " · 시세 받는 중" : " · 시세 없음";
                return (
                  <li key={x.symbol}>
                    <label className="flex items-center gap-2.5 px-2 py-2 rounded-lg hover:bg-bg-elevated cursor-pointer">
                      <input type="checkbox" checked={고름.has(x.symbol)} onChange={() => 바꾸기(x.symbol)}
                        className="accent-accent-blue w-4 h-4 shrink-0" aria-label={`${x.name} 담기`} />
                      <MarketBadge market={x.market} name={x.name} />
                      <span className="flex-1 min-w-0">
                        <span className="block text-sm text-text-primary truncate">{x.name}</span>
                        <span className="block text-2xs text-text-muted font-mono truncate">{x.symbol}{덧붙임}</span>
                      </span>
                      {비중으로 && <span className="text-xs font-mono text-text-secondary shrink-0">{(x.weight * 100).toFixed(1)}%</span>}
                    </label>
                  </li>
                );
              })}
            </ul>
            {뺀수 > 0 && (
              <p className="px-4 pb-2 text-2xs text-text-dim">담을 수 없는 {뺀수}개(현금 따위)는 뺐어요</p>
            )}

            <div className="px-4 py-3 border-t border-border flex flex-col gap-2">
              {관심 ? (
                <label className="flex items-center gap-2 text-xs text-text-secondary">
                  <span className="shrink-0">담을 폴더</span>
                  <select value={폴더 ?? ""} onChange={(e) => set폴더(e.target.value ? Number(e.target.value) : null)}
                    className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary">
                    <option value="">{기본폴더이름}</option>
                    {폴더들.filter((f) => f !== 기본폴더).map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                  </select>
                </label>
              ) : (
                <fieldset className="flex flex-col gap-2">
                  <legend className="sr-only">담을 포트폴리오</legend>
                  {비중으로 && <넣을돈칸 나누기={나누기} />}
                  <label className="flex items-center gap-2 text-xs text-text-secondary">
                    <input type="radio" name="담을pf" checked={새로} onChange={() => set새로(true)} className="accent-accent-blue" />
                    <span className="shrink-0">새 포트폴리오</span>
                    <input value={새이름} maxLength={100} onChange={(e) => set새이름(e.target.value)} disabled={!새로}
                      aria-label="새 포트폴리오 이름"
                      className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary disabled:opacity-50" />
                  </label>
                  <label className="flex items-center gap-2 text-xs text-text-secondary">
                    <input type="radio" name="담을pf" checked={!새로} onChange={() => set새로(false)} className="accent-accent-blue"
                      disabled={!포트폴리오들.length} />
                    <span className="shrink-0">내 포트폴리오</span>
                    <select value={담을pf ?? ""} onChange={(e) => set고른pf(Number(e.target.value))} disabled={새로 || !포트폴리오들.length}
                      aria-label="담을 내 포트폴리오"
                      className="flex-1 min-w-0 bg-bg-primary border border-border rounded-lg px-2 py-1.5 text-sm text-text-primary disabled:opacity-50">
                      {포트폴리오들.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </label>
                  {비중으로 ? <넣을돈설명 나누기={나누기} /> : (
                    <p className="text-2xs text-text-dim break-keep">
                      공유한 사람의 수량·평단 그대로 담아요. 이미 있는 종목은 건너뛰고, 담은 뒤 내 자산에서 고칠 수 있어요
                    </p>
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

/** 평단 — 원은 정수, 달러는 소수 둘째 자리 */
export function 평단글(x: 붙인종목): string {
  const 달러 = (x.currency || (x.market === "KR" ? "KRW" : "USD")) === "USD";
  const v = x.avg_price as number;
  return 달러 ? `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : `${Math.round(v).toLocaleString("ko-KR")}원`;
}

