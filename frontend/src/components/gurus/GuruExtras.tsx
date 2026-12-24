/** 투자 대가 화면에 더한 것 — 새 공시 알림(팔로우) · 원화 어림 · 공시 뒤 수익률 · 비중 원그래프(종목별·업종별) ·
 *  분기별 흐름 · 내 자산과 겹치는 종목. 목록(Gurus)과 한 사람(GuruDetail)이 함께 쓴다 */
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, BellRing } from "lucide-react";
import {
  gurusApi, type 공시뒤수익률, type 대가종목, type 분기흐름, type 업종비중,
} from "@/api/gurus";
import { Card, cn } from "@/components/ui";
import 비중원그래프, { type 비중보기 } from "@/components/chart/WeightDonut";
import { useAuthStore } from "@/store/authStore";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { fmtUSD } from "@/utils/formatters";
import { 종목주소 } from "@/utils/stockPath";
import { 분기이름, 비중글, 날짜글, use사고판색 } from "./GuruCommon";

/** 내가 팔로우한 대가 id 들의 이름표 — 목록 카드의 종 표시와 한 사람 화면의 단추가 함께 쓴다 */
export const 팔로우열쇠 = ["guru-follows"] as const;

/** 내가 팔로우한 대가 id — 로그인 안 했으면 빈 목록(묻지 않는다) */
export function use팔로우() {
  const isLoggedIn = useAuthStore((s) => s.isLoggedIn);
  const { data } = useQuery({
    queryKey: 팔로우열쇠, queryFn: gurusApi.follows, enabled: isLoggedIn, staleTime: 5 * 60_000,
  });
  return isLoggedIn ? (data ?? []) : [];
}

/** 새 공시 알림 단추 — 켜 두면 이 대가가 새 13F 를 낼 때 알림(알림 화면 + 휴대폰 알림을 켰으면 휴대폰에도).
 *  로그인 안 했으면 로그인 화면으로 */
export function 팔로우단추({ id, 이름 }: { id: string; 이름: string }) {
  const isLoggedIn = useAuthStore((s) => s.isLoggedIn);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const 켜짐 = use팔로우().includes(id);
  const [실패, set실패] = useState(false);
  const 바꾸기 = useMutation({
    mutationFn: (켜기: boolean) => (켜기 ? gurusApi.follow(id) : gurusApi.unfollow(id)),
    onMutate: (켜기: boolean) => {
      const 전 = qc.getQueryData<string[]>(팔로우열쇠);
      qc.setQueryData<string[]>(팔로우열쇠, (xs = []) => (켜기 ? [...xs.filter((x) => x !== id), id] : xs.filter((x) => x !== id)));
      set실패(false);
      return { 전 };
    },
    onError: (_e, _v, ctx) => {
      qc.setQueryData(팔로우열쇠, ctx?.전);
      set실패(true);
    },
    onSuccess: (xs) => qc.setQueryData(팔로우열쇠, xs),
  });
  return (
    <div className="flex flex-col items-end gap-1 shrink-0">
      <button type="button" aria-pressed={켜짐} disabled={바꾸기.isPending}
              onClick={() => { if (!isLoggedIn) { navigate("/login"); return; } 바꾸기.mutate(!켜짐); }}
              title={켜짐 ? "새 공시 알림 끄기" : `${이름}의 새 13F 공시가 나오면 알려 드려요`}
              className={cn(
                "flex items-center gap-1.5 h-9 px-3 rounded-xl border text-xs font-semibold whitespace-nowrap transition-colors",
                "disabled:opacity-60",
                켜짐 ? "border-accent-yellow/50 bg-accent-yellow/10 text-accent-yellow"
                     : "border-border text-text-secondary hover:border-accent-yellow/60 hover:text-accent-yellow",
              )}>
        {켜짐 ? <BellRing size={14} aria-hidden="true" /> : <Bell size={14} aria-hidden="true" />}
        {켜짐 ? "알림 받는 중" : "새 공시 알림"}
      </button>
      {실패 && <span className="text-2xs text-accent-red" role="alert">잠시 뒤 다시 눌러 주세요</span>}
    </div>
  );
}

/** 달러 → 원화 어림 — '약 426조 원'. 환율이나 값이 없으면 빈 글 */
export function 원화어림글(usd: number | null | undefined, 환율: number): string {
  if (usd == null || !Number.isFinite(usd) || usd <= 0 || !(환율 > 0)) return "";
  const v = usd * 환율;
  if (v >= 1e12) return `약 ${(v / 1e12).toLocaleString("ko-KR", { maximumFractionDigits: v >= 1e13 ? 0 : 1 })}조 원`;
  if (v >= 1e8) return `약 ${Math.round(v / 1e8).toLocaleString("ko-KR")}억 원`;
  return `약 ${Math.round(v / 1e4).toLocaleString("ko-KR")}만 원`;
}

/** 수익률 글 — '+3.3%' · '−2.1%' */
function 수익률글(p: number): string {
  return `${p >= 0 ? "+" : "−"}${Math.abs(p).toFixed(1)}%`;
}

/** 목록 카드에 한 줄 — '공시 뒤 +3.3% · S&P 500 +5.0%' */
export function 수익률한줄({ r }: { r: 공시뒤수익률 }) {
  const { 산색, 판색 } = use사고판색();
  return (
    <p className="text-2xs text-text-muted flex flex-wrap gap-x-1.5"
       title={`${날짜글(r.since)} 공시 때 그 비중대로 샀다면 ${날짜글(r.asof)} 종가까지(비중 큰 종목 ${r.cover.toFixed(0)}% 기준, 배당 빼고)`}>
      <span>공시 뒤</span>
      <span className={cn("font-semibold tabular-nums", r.ret >= 0 ? 산색 : 판색)}>{수익률글(r.ret)}</span>
      {r.spy != null && (
        <span className="text-text-dim">· S&amp;P 500 <span className="tabular-nums">{수익률글(r.spy)}</span></span>
      )}
    </p>
  );
}

/** 공시 뒤 수익률 — 공시한 날 종가에 그 비중대로 샀다면 지금까지. S&P 500 과 견준다 */
export function 공시뒤수익률칸({ r }: { r: 공시뒤수익률 }) {
  const { 산색, 판색 } = use사고판색();
  const 짧은날 = (d: string) => 날짜글(d).replace(/^\d{4}년 /, "");
  const 앞섬 = r.spy != null ? r.ret - r.spy : null;
  return (
    <Card className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-bold text-text-primary">공시 뒤 수익률</h2>
        <span className="text-2xs text-text-dim whitespace-nowrap">{짧은날(r.since)} → {짧은날(r.asof)}</span>
      </div>
      <div className="flex items-end gap-5">
        <div>
          <p className="text-2xs text-text-muted">이 포트폴리오</p>
          <p className={cn("text-xl font-bold tabular-nums", r.ret >= 0 ? 산색 : 판색)}>{수익률글(r.ret)}</p>
        </div>
        {r.spy != null && (
          <div>
            <p className="text-2xs text-text-muted">S&amp;P 500</p>
            <p className="text-base font-semibold tabular-nums text-text-secondary">{수익률글(r.spy)}</p>
          </div>
        )}
        {앞섬 != null && (
          <p className="text-2xs text-text-muted pb-1 break-keep">
            지수보다 <span className={cn("font-semibold tabular-nums", 앞섬 >= 0 ? 산색 : 판색)}>
              {`${Math.abs(앞섬).toFixed(1)}%p ${앞섬 >= 0 ? "앞섬" : "뒤짐"}`}
            </span>
          </p>
        )}
      </div>
      <p className="text-2xs text-text-dim break-keep">
        공시한 날 종가에 이 비중대로 샀다면 — 비중 큰 종목 {r.cover.toFixed(0)}% 기준, 배당 빼고 주가만 봤어요.
      </p>
    </Card>
  );
}

/** 원 그래프 목록의 금액 — '$75.9B' 처럼 짧게(좁은 값 칸) */
function 목록달러(v: number): string {
  return 짧은달러(v) || fmtUSD(v);
}

/** 비중 — 종목별(평가액 큰 일곱 + 기타) · 업종별. 내 자산 '비중' 과 같은 원그래프(비중원그래프).
 *  사용자: "대가 포트폴리오도 … 원그래프가 없어서 보기 불편한거 같아 — 다른 메뉴와 통일된 그래프로".
 *  종목별의 기타에는 화면에 다 보내지 않은 나머지 종목(rest)까지 든다. 업종의 '기타'(분류 없음)는 회색 기타 조각으로 —
 *  계열 색을 받은 '기타' 조각이 회색 '기타' 와 따로 있으면 무엇이 무엇인지 헷갈린다 */
export function 대가비중칸({ 보유, 나머지, sectors, total }: {
  보유: 대가종목[];
  나머지?: { count: number; value: number } | null;
  sectors?: 업종비중[] | null;
  total: number;
}) {
  const 업종들 = (sectors ?? []).filter((s) => s.name !== "기타");
  const 분류없음 = (sectors ?? []).find((s) => s.name === "기타");
  const 보기들: 비중보기[] = [
    {
      id: "holdings",
      label: "종목별",
      단위: "종목",
      값글: 목록달러,
      조각들: 보유.map((h) => ({
        id: h.cusip, name: h.display, value: h.value, 덧: h.symbol, 주소: 종목주소(h.market, h.symbol),
      })),
      남은것: 나머지 && 나머지.value > 0 ? { value: 나머지.value, 개수: 나머지.count } : null,
    },
  ];
  if (업종들.length && total > 0) {
    보기들.push({
      id: "sectors",
      label: "업종별",
      목록최대: 12,
      값글: 목록달러,
      조각들: 업종들.map((s) => ({ name: s.name, value: (s.weight / 100) * total })),
      남은것: 분류없음 ? { value: (분류없음.weight / 100) * total, 이름: "기타(분류 없음)" } : null,
      아래: (
        <p className="text-2xs text-text-dim break-keep">
          업종은 나스닥 분류예요. ETF 는 따로 모았고, 분류가 없는 종목은 기타예요.
        </p>
      ),
    });
  }
  return <비중원그래프 보기들={보기들} />;
}

/** '2026-09-30' → '26.3Q' — 좁은 칸의 분기 이름 */
export function 분기짧게(기간: string): string {
  const m = /^(\d{2})(\d{2})-(\d{2})-\d{2}$/.exec(기간);
  return m ? `${m[2]}.${Math.ceil(Number(m[3]) / 3)}Q` : 기간;
}

/** 막대 위에 얹는 짧은 달러 — '$304B' · '$1.2T' · '$850M' */
function 짧은달러(v: number | null): string {
  if (v == null || !Number.isFinite(v) || v <= 0) return "";
  if (v >= 1e12) return `$${(v / 1e12).toFixed(1)}T`;
  if (v >= 1e10) return `$${Math.round(v / 1e9)}B`;
  if (v >= 1e9) return `$${(v / 1e9).toFixed(1)}B`;
  return `$${Math.round(v / 1e6)}M`;
}

/** 비중 칸의 바탕 — 한 가지 색(파랑)의 진하기로. 비중이 클수록 진하다 */
function 칸바탕(w: number | null, 최대: number): React.CSSProperties | undefined {
  if (w == null || !(최대 > 0)) return undefined;
  const 몫 = Math.min(1, w / 최대);
  return { backgroundColor: `color-mix(in srgb, var(--accent-blue) ${Math.round(8 + 37 * 몫)}%, transparent)` };
}

/** 비중 표의 첫 칸(종목) — 옆으로 밀어도 붙어 있다. 표를 감싼 상자의 왼쪽 여백(1rem)으로
 *  밀려난 숫자가 비쳐 보이지 않게, 그만큼 왼쪽을 카드 바탕색 그림자로 덮는다 */
const 붙는칸 = "sticky left-0 z-10 bg-bg-card shadow-[-1rem_0_0_var(--bg-card)] text-left pr-2";

/** 분기별 흐름 — 위: 분기마다 주식 평가액(막대) · 종목 수. 아래: 지금 상위 10종목의 분기별 비중(진할수록 큼) */
export function 분기흐름칸({ flow }: { flow: 분기흐름 }) {
  const 최대합 = Math.max(0, ...flow.totals.map((t) => t ?? 0));
  const 최대비중 = Math.max(0, ...flow.rows.flatMap((r) => r.weights.map((w) => w ?? 0)));
  const 막대높이 = 72;
  // 같은 회사의 다른 종류(구글 GOOGL·GOOG)는 이름이 같아 — 그때만 티커를 곁들인다
  const 이름수 = new Map<string, number>();
  for (const r of flow.rows) 이름수.set(r.display, (이름수.get(r.display) ?? 0) + 1);
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h3 className="text-xs font-semibold text-text-secondary mb-2">분기별 주식 평가액</h3>
        <ol className="flex items-end gap-1.5" aria-label="분기별 주식 평가액">
          {flow.periods.map((p, i) => {
            const t = flow.totals[i];
            const 높이 = 최대합 > 0 && t ? Math.max(2, Math.round((t / 최대합) * 막대높이)) : 0;
            const 마지막 = i === flow.periods.length - 1;
            return (
              <li key={p} className="flex-1 min-w-0 flex flex-col items-center gap-1"
                  title={`${분기이름(p)} · ${fmtUSD(t)} · ${flow.counts[i] ?? 0}종목`}>
                <span className={cn("text-2xs tabular-nums whitespace-nowrap", 마지막 ? "text-text-primary font-semibold" : "text-text-muted")}>
                  {짧은달러(t)}
                </span>
                <div className="w-full flex items-end justify-center" style={{ height: 막대높이 }}>
                  <div className={cn("w-full max-w-[2.75rem] rounded-t", 마지막 ? "bg-accent-blue" : "bg-accent-blue/45")}
                       style={{ height: 높이 }} />
                </div>
                <span className="text-2xs text-text-dim whitespace-nowrap">{분기짧게(p)}</span>
                <span className="sr-only">{`${분기이름(p)} ${fmtUSD(t)} ${flow.counts[i] ?? 0}종목`}</span>
              </li>
            );
          })}
        </ol>
      </div>
      <div>
        <h3 className="text-xs font-semibold text-text-secondary mb-2">지금 상위 종목의 분기별 비중</h3>
        <div className="overflow-x-auto -mx-4 px-4">
          <table className="w-full min-w-[36rem] text-xs border-separate border-spacing-y-0.5">
            <thead>
              <tr className="text-2xs text-text-dim">
                <th scope="col" className={cn(붙는칸, "font-medium pb-1")}>종목</th>
                {flow.periods.map((p) => (
                  <th key={p} scope="col" className="font-medium text-right px-1 pb-1 whitespace-nowrap">{분기짧게(p)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {flow.rows.map((r) => {
                const 주소 = 종목주소(r.market, r.symbol);
                const 이름 = (
                  <>
                    {r.display}
                    {r.symbol && (이름수.get(r.display) ?? 0) > 1 && (
                      <>{" "}<span className="text-2xs font-normal text-text-dim">{r.symbol}</span></>
                    )}
                  </>
                );
                return (
                  <tr key={r.cusip}>
                    <th scope="row" className={cn(붙는칸, "font-semibold max-w-[9rem]")}>
                      {주소 ? (
                        <Link to={주소} className="block truncate text-text-primary hover:underline">{이름}</Link>
                      ) : (
                        <span className="block truncate text-text-primary">{이름}</span>
                      )}
                    </th>
                    {r.weights.map((w, i) => (
                      <td key={flow.periods[i]} style={칸바탕(w, 최대비중)}
                          className={cn("text-right tabular-nums px-1.5 py-1 rounded whitespace-nowrap",
                                        w == null ? "text-text-dim" : "text-text-primary")}>
                        {w == null ? "–" : 비중글(w)}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-2xs text-text-dim break-keep">
          ‘–’ 는 그 분기에 없었거나 아주 작았던 것(그 분기 상위 200종목 밖)이에요. 진할수록 비중이 커요.
        </p>
      </div>
    </div>
  );
}

/** 종목 기호를 견줄 꼴로 — 'BRK.B' · 'brk/b' → 'BRK-B' */
export function 기호꼴(s: string | null | undefined): string {
  return String(s ?? "").trim().toUpperCase().replace(/[./]/g, "-");
}

/** 내 자산에 든 해외 종목 기호(견줄 꼴) — 로그인 안 했거나 아직 못 받았으면 null */
export function use내해외보유(): Set<string> | null {
  const isLoggedIn = useAuthStore((s) => s.isLoggedIn);
  const { data } = use보유목록(isLoggedIn);
  return useMemo(() => {
    if (!isLoggedIn || !data) return null;
    return new Set(data.filter((x) => x.market !== "KR").map((x) => 기호꼴(x.symbol)));
  }, [isLoggedIn, data]);
}

/** 내 자산과 겹치는 종목 — 이 대가도 가진 내 종목(대가의 비중 큰 순). 겹치는 게 없으면 한 줄로 */
export function 겹치는종목칸({ 보유, 내것 }: { 보유: 대가종목[]; 내것: Set<string> }) {
  const 겹침 = 보유.filter((h) => h.symbol && 내것.has(기호꼴(h.symbol)));
  return (
    <Card className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-bold text-text-primary">내 자산과 겹치는 종목</h2>
        <span className="text-2xs text-text-dim">{겹침.length}종목</span>
      </div>
      {겹침.length === 0 ? (
        <p className="text-xs text-text-dim break-keep">내 자산의 해외 종목 중 이 대가도 가진 종목이 없어요.</p>
      ) : (
        <ul className="flex flex-wrap gap-1.5">
          {겹침.slice(0, 12).map((h) => {
            const 주소 = 종목주소(h.market, h.symbol);
            const 안 = (
              <>
                <span className="truncate max-w-[9rem]">{h.display}</span>
                <span className="tabular-nums text-text-muted">{비중글(h.weight)}</span>
              </>
            );
            return (
              <li key={h.cusip}>
                {주소 ? (
                  <Link to={주소} className="flex items-center gap-1.5 rounded-lg border border-border px-2 py-1 text-xs text-text-primary hover:border-accent-blue/50">
                    {안}
                  </Link>
                ) : (
                  <span className="flex items-center gap-1.5 rounded-lg border border-border px-2 py-1 text-xs text-text-primary">{안}</span>
                )}
              </li>
            );
          })}
          {겹침.length > 12 && <li className="self-center text-2xs text-text-dim">외 {겹침.length - 12}종목</li>}
        </ul>
      )}
      <p className="text-2xs text-text-dim">숫자는 이 대가 포트폴리오에서의 비중이에요.</p>
    </Card>
  );
}
