/**
 * 투자 대가 한 사람 — 최근 13F 의 보유 종목 전부(평가액 큰 것부터)와 앞 분기보다 바뀐 것.
 *
 * 걸러 보기: 전체 · 신규 · 추가 · 축소 · 매도 — 목록 카드의 '이번 분기 신규·추가·축소·매도' 와 같은 말, 같은 수.
 * 예전엔 서버가 평가액 큰 300종목만 보내고 화면이 그걸로 탭 수를 세서, 국민연금은 카드에 '신규 14' 인데 탭에는
 * '새로 산 4' 였다. 지금은 서버가 다 보내고 탭 수도 센다(counts).
 * 종목 찾기(이름·티커)와 정렬(비중·변화·이름). 종목이 많은 곳(브리지워터 · 국민연금은 수백 종목)은 앞의 50개만
 * 그리고 '더 보기' 로 늘린다 — 폰에서 수백 줄을 한 번에 그리면 화면이 굳는다.
 */
import { Suspense, lazy, useDeferredValue, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Crown, ExternalLink, Search, X } from "lucide-react";
import { gurusApi, type 대가종목 } from "@/api/gurus";
import { Card, ChipTabs, INPUT_CLASS, RowSkeleton, UnderlineTabs, cn, 못불러옴, 빈화면 } from "@/components/ui";
import { BackButton } from "@/components/ui/BackButton";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { fmtUSD } from "@/utils/formatters";
import { 종목주소 } from "@/utils/stockPath";
import { safeExternalUrl } from "@/utils/url";
import {
  공시안내, 분기이름, 비중글, 날짜글, 변화표시, 분할표시, 비중막대, 받지못함,
} from "@/components/gurus/GuruCommon";
import {
  겹치는종목칸, 공시뒤수익률칸, 기호꼴, 대가비중칸, 분기흐름칸, 원화어림글, 팔로우단추, use내해외보유,
} from "@/components/gurus/GuruExtras";

/* 담기 창(관심종목·내 포트폴리오)은 누를 때만 쓰인다 — 피드 글의 포트폴리오 담기처럼 따로 받는다 */
const 대가담기 = lazy(() => import("@/components/gurus/SaveGuruPortfolio"));

const 받는중_간격 = 5_000;
const 한번에 = 50;

type 거름 = "all" | "new" | "add" | "reduce" | "sold";
/** 보유 종목 아래의 큰 탭 — 보유 종목(거르기·찾기) · 비중(원그래프 — 종목별·업종별) · 분기별 흐름 */
type 보기 = "holdings" | "weights" | "flow";
type 순서 = "weight" | "change" | "name";

/** 평가액 순은 비중 순과 같다(비중 = 평가액 ÷ 합) — 그래서 따로 두지 않는다 */
const 순서들: { id: 순서; label: string }[] = [
  { id: "weight", label: "비중 큰 순" },
  { id: "change", label: "많이 늘린 순" },
  { id: "name", label: "이름 순" },
];

function 없는사람인가(e: unknown): boolean {
  return (e as { response?: { status?: number } } | null)?.response?.status === 404;
}

/** 많이 늘린 순의 열쇠 — 신규가 맨 위, 그다음 늘린 몫이 큰 것, 유지, 줄인 몫이 작은 것 */
function 변화열쇠(h: 대가종목): number {
  if (h.change === "new") return Number.POSITIVE_INFINITY;
  if (h.change === "add" || h.change === "reduce") return h.change_pct ?? 0;
  if (h.change === "same") return 0;
  return Number.NEGATIVE_INFINITY;           // 앞 분기를 모른다
}

/** 찾는 말 — 띄어쓰기·대소문자는 보지 않는다 */
function 맞나(h: 대가종목, 말: string): boolean {
  if (!말) return true;
  const 글 = `${h.display} ${h.symbol ?? ""} ${h.issuer ?? ""}`.toLowerCase().replace(/\s+/g, "");
  return 글.includes(말);
}

export default function GuruDetail() {
  const { id = "" } = useParams();
  const { data, error, isLoading, refetch } = useQuery({
    queryKey: ["guru", id],
    queryFn: () => gurusApi.detail(id),
    staleTime: 10 * 60_000,
    refetchInterval: (q) => (q.state.data?.refreshing && !q.state.data?.loaded ? 받는중_간격 : false),
    retry: (n, e) => !없는사람인가(e) && n < 2,
  });
  const [고른것, set고른것] = useState<거름>("all");
  const [보일수, set보일수] = useState(한번에);
  const [찾기, set찾기] = useState("");
  const [줄순서, set줄순서] = useState<순서>("weight");
  const [볼것, set볼것] = useState<보기>("holdings");
  const 환율 = useExchangeRate();
  const 내것 = use내해외보유();
  const 찾는말 = useDeferredValue(찾기.trim().toLowerCase().replace(/\s+/g, ""));
  use문서제목(data?.name ? `${data.name} 포트폴리오` : "투자 대가");

  const 보유 = useMemo(() => data?.holdings ?? [], [data]);
  const 판것 = useMemo(() => data?.sold ?? [], [data]);
  const 다팜 = 고른것 === "sold";
  const 줄들: 대가종목[] = useMemo(() => {
    const 고른줄 = 다팜 ? 판것 : 고른것 === "all" ? 보유 : 보유.filter((h) => h.change === 고른것);
    const 걸린 = 찾는말 ? 고른줄.filter((h) => 맞나(h, 찾는말)) : 고른줄;
    if (줄순서 === "name") return [...걸린].sort((a, b) => a.display.localeCompare(b.display, "ko"));
    if (줄순서 === "change" && !다팜) return [...걸린].sort((a, b) => 변화열쇠(b) - 변화열쇠(a));
    return 걸린;                              // 서버가 평가액(비중) 큰 순으로 보낸다
  }, [다팜, 판것, 보유, 고른것, 찾는말, 줄순서]);

  const 머리 = (제목?: string, 덧?: string, 끝?: React.ReactNode) => (
    <div className="flex items-start gap-3 min-w-0">
      {/* 종목 상세와 같은 뒤로 단추 — 주소로 바로 열었으면 대가 목록으로 */}
      <BackButton className="mt-0.5" 갈곳="/gurus" />
      {제목 && (
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold text-text-primary leading-tight">{제목}</h1>
          {덧 && <p className="text-text-muted text-xs mt-0.5 break-keep">{덧}</p>}
        </div>
      )}
      {끝}
    </div>
  );

  if (isLoading) {
    return <div className="flex flex-col gap-4 max-w-4xl mx-auto pb-20">{머리()}<RowSkeleton rows={6} /></div>;
  }
  if (!data) {
    return (
      <div className="flex flex-col gap-4 max-w-4xl mx-auto pb-20">
        {머리()}
        {없는사람인가(error) ? (
          <빈화면 icon={Crown} title="모르는 투자자예요" hint="주소가 바뀌었을 수 있어요. 목록에서 다시 골라 주세요." />
        ) : (
          <못불러옴 사유={error} 다시={() => refetch()} />
        )}
      </div>
    );
  }

  const 수 = {
    all: data.counts?.all ?? 보유.length + (data.rest?.count ?? 0),
    new: data.counts?.new ?? 보유.filter((h) => h.change === "new").length,
    add: data.counts?.add ?? 보유.filter((h) => h.change === "add").length,
    reduce: data.counts?.reduce ?? 보유.filter((h) => h.change === "reduce").length,
    sold: data.counts?.sold ?? data.sold_count ?? 판것.length,
  };
  const 앞분기있음 = !!data.prev_period;
  const 탭들 = [
    { id: "all", label: "전체", count: 수.all },
    ...(앞분기있음 ? [
      { id: "new", label: "신규", count: 수.new },
      { id: "add", label: "추가", count: 수.add },
      { id: "reduce", label: "축소", count: 수.reduce },
      { id: "sold", label: "매도", count: 수.sold },
    ] : []),
  ];
  const 최대 = Math.max(0, ...줄들.map((h) => (다팜 ? h.prev_weight : h.weight) ?? 0));
  const 원문 = safeExternalUrl(data.source_url);
  const 앞합 = data.prev_total ?? null;
  const 증감 = 앞합 && data.total ? (data.total / 앞합 - 1) * 100 : null;
  const 다시처음 = () => set보일수(한번에);
  const 원화 = 원화어림글(data.total, 환율);
  const 흐름있음 = !!data.flow && data.flow.periods.length >= 2;
  /* 비중 — 내 자산 '비중' 과 같은 원그래프(종목별 · 업종별). 업종을 못 받았으면 종목별만 */
  const 비중있음 = 보유.some((h) => h.value > 0);
  const 큰탭들 = [
    { id: "holdings", label: "보유 종목" },
    ...(비중있음 ? [{ id: "weights", label: "비중" }] : []),
    ...(흐름있음 ? [{ id: "flow", label: "분기별 흐름" }] : []),
  ];
  const 지금보기: 보기 = 큰탭들.some((t) => t.id === 볼것) ? 볼것 : "holdings";

  return (
    <div className="flex flex-col gap-4 max-w-4xl mx-auto pb-20">
      {머리(data.name, `${data.en} · ${data.firm} · ${data.style}`, <팔로우단추 id={data.id} 이름={data.name} />)}

      {!data.loaded ? (
        data.failed ? (
          <받지못함 needsContact={data.needs_contact} 다시={() => refetch()} />
        ) : (
          <>
            <p className="text-xs text-text-muted" role="status">SEC 에서 공시를 받는 중이에요 — 처음 한 번은 30초쯤 걸려요</p>
            <RowSkeleton rows={6} />
          </>
        )
      ) : (
        <>
          {data.stale && (
            <Card className="flex items-start gap-2 border-accent-yellow/40">
              <AlertTriangle size={16} className="text-accent-yellow shrink-0 mt-0.5" aria-hidden="true" />
              <p className="text-xs text-text-secondary break-keep">
                {분기이름(data.period)} 공시가 마지막이에요. 그 뒤로 13F 를 내지 않아 지금 보유와 다를 수 있어요.
              </p>
            </Card>
          )}

          <Card className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <요약칸 이름="주식 평가액" 값={fmtUSD(data.total)} 덧={원화 || undefined}
                    덧2={증감 != null ? `앞 분기 ${증감 >= 0 ? "+" : ""}${증감.toFixed(1)}%` : undefined} />
            <요약칸 이름="종목 수" 값={`${data.count ?? 0}개`} />
            <요약칸 이름="기준" 값={분기이름(data.period)} 덧={`${분기이름(data.prev_period) || "앞 분기"}와 견줌`} />
            <요약칸 이름="공시" 값={날짜글(data.filed).replace(/^\d{4}년 /, "")}
                    덧={data.amended ? "고친 공시까지 반영" : 날짜글(data.filed).slice(0, 5)} />
          </Card>

          {/* 사용자: "투자 대가의 포트폴리오를 관심종목이나 내 포트폴리오에 추가하는 기능" */}
          <Suspense fallback={null}><대가담기 이름={data.name} 보유={보유} /></Suspense>

          {(data.returns || (내것 && 내것.size > 0)) && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {data.returns && <공시뒤수익률칸 r={data.returns} />}
              {내것 && 내것.size > 0 && <겹치는종목칸 보유={보유} 내것={내것} />}
            </div>
          )}

          {큰탭들.length > 1 && (
            <UnderlineTabs tabs={큰탭들} active={지금보기} onChange={(t) => set볼것(t as 보기)}
                           ariaLabel="대가 포트폴리오 보기" idPrefix="대가-보기" />
          )}

          {지금보기 === "flow" && data.flow && (
            <section role="tabpanel" id="대가-보기-panel" aria-labelledby="대가-보기-tab-flow">
              <Card><분기흐름칸 flow={data.flow} /></Card>
            </section>
          )}
          {지금보기 === "weights" && (
            <section role="tabpanel" id="대가-보기-panel" aria-labelledby="대가-보기-tab-weights">
              <대가비중칸 보유={보유} 나머지={data.rest} sectors={data.sectors} total={data.total ?? 0} />
            </section>
          )}

          {지금보기 === "holdings" && (
          <section className="flex flex-col gap-3" aria-labelledby="대가-보유"
                   {...(큰탭들.length > 1 ? { role: "tabpanel", id: "대가-보기-panel" } : {})}>
            <div className="flex items-baseline justify-between gap-2 flex-wrap">
              <h2 id="대가-보유" className={cn("text-sm font-bold text-text-primary", 큰탭들.length > 1 && "sr-only")}>보유 종목</h2>
              <span className="text-2xs text-text-dim break-keep">
                {다팜 ? "앞 분기 비중" : "비중"} · 평가액 · 앞 분기보다 주식 수
              </span>
            </div>
            {탭들.length > 1 && (
              <ChipTabs tabs={탭들} active={고른것} ariaLabel="보유 종목 거르기" idPrefix="대가-거름"
                        onChange={(t) => { set고른것(t as 거름); 다시처음(); }} />
            )}
            <div className="flex gap-2">
              <div className="relative flex-1 min-w-0">
                <Search size={14} aria-hidden="true"
                        className="absolute left-3 top-1/2 -translate-y-1/2 text-text-muted pointer-events-none" />
                <input type="search" value={찾기} maxLength={40} aria-label="보유 종목에서 찾기"
                       placeholder="종목 이름·티커로 찾기"
                       onChange={(e) => { set찾기(e.target.value); 다시처음(); }}
                       className={cn(INPUT_CLASS, "pl-9 pr-9 [&::-webkit-search-cancel-button]:hidden")} />
                {찾기 && (
                  <button type="button" onClick={() => { set찾기(""); 다시처음(); }} aria-label="찾는 말 지우기"
                          className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded text-text-muted hover:text-text-primary">
                    <X size={14} />
                  </button>
                )}
              </div>
              <select value={줄순서} aria-label="보유 종목 정렬"
                      onChange={(e) => { set줄순서(e.target.value as 순서); 다시처음(); }}
                      className={cn(INPUT_CLASS, "w-auto shrink-0")}>
                {순서들.filter((o) => !(다팜 && o.id === "change")).map((o) => (
                  <option key={o.id} value={o.id}>{o.label}</option>
                ))}
              </select>
            </div>
            <div role="tabpanel" id="대가-거름-panel" aria-labelledby={`대가-거름-tab-${고른것}`}>
              <Card className="p-0">
                {줄들.length === 0 ? (
                  <p className="px-4 py-6 text-center text-xs text-text-dim">
                    {찾는말 ? `‘${찾기.trim()}’에 맞는 종목이 없어요` : "이번 분기에 해당하는 종목이 없어요"}
                  </p>
                ) : (
                  <ol className="divide-y divide-border">
                    {줄들.slice(0, 보일수).map((h, i) => (
                      <보유줄 key={h.cusip} h={h} 순위={i + 1} 최대={최대} 다팜={다팜}
                              내것={!!h.symbol && !!내것?.has(기호꼴(h.symbol))} />
                    ))}
                  </ol>
                )}
                {줄들.length > 보일수 && (
                  <button type="button" onClick={() => set보일수((n) => n + 한번에 * 4)}
                          className="w-full border-t border-border py-3 text-xs font-semibold text-accent-blue hover:bg-bg-elevated rounded-b-xl">
                    {Math.min(한번에 * 4, 줄들.length - 보일수)}개 더 보기 ({줄들.length - 보일수}개 남음)
                  </button>
                )}
              </Card>
            </div>
            <div className="flex flex-col gap-1 text-2xs text-text-dim break-keep">
              {다팜 && 수.sold > 판것.length && (
                <p>앞 분기 비중이 큰 {판것.length}종목만 보여요(모두 {수.sold}종목).</p>
              )}
              {(!!data.options?.count || !!data.bonds?.count) && (
                <p>
                  {[data.options?.count ? `옵션 ${data.options.count}건` : "", data.bonds?.count ? `전환사채 등 ${data.bonds.count}건` : ""]
                    .filter(Boolean).join(" · ")}은 비중에서 뺐어요.
                </p>
              )}
              {원문 && (
                <a href={원문} target="_blank" rel="noopener noreferrer"
                   className="inline-flex items-center gap-1 w-fit text-accent-blue hover:underline">
                  SEC 원문 보기<ExternalLink size={11} aria-hidden="true" />
                </a>
              )}
            </div>
          </section>
          )}
          <공시안내 />
        </>
      )}
    </div>
  );
}

function 요약칸({ 이름, 값, 덧, 덧2 }: { 이름: string; 값: string; 덧?: string; 덧2?: string }) {
  return (
    <div className="min-w-0">
      <p className="text-2xs text-text-muted">{이름}</p>
      <p className="text-base font-bold text-text-primary tabular-nums truncate">{값}</p>
      {덧 && <p className="text-2xs text-text-dim truncate">{덧}</p>}
      {덧2 && <p className="text-2xs text-text-dim truncate">{덧2}</p>}
    </div>
  );
}

function 보유줄({ h, 순위, 최대, 다팜, 내것 }: { h: 대가종목; 순위: number; 최대: number; 다팜: boolean; 내것: boolean }) {
  const 주소 = 종목주소(h.market, h.symbol);
  const 비중 = (다팜 ? h.prev_weight : h.weight) ?? 0;
  return (
    <li className="flex items-center gap-3 px-4 py-2.5">
      <span className="w-6 text-2xs text-text-dim tabular-nums shrink-0">{순위}</span>
      <div className="min-w-0 flex-1 flex flex-col gap-1">
        <div className="flex items-baseline gap-1.5 min-w-0">
          {주소 ? (
            <Link to={주소} className="text-sm font-semibold text-text-primary truncate hover:underline">{h.display}</Link>
          ) : (
            <span className="text-sm font-semibold text-text-primary truncate" title={h.issuer}>{h.display}</span>
          )}
          {/* 우리 종목 DB 에 없는 티커(새 상장·상장 폐지)도 글로는 보인다 — 예전엔 13F 종류('COM')가 그 자리에 나왔다 */}
          {h.symbol && <span className="text-2xs text-text-dim shrink-0">{h.symbol}</span>}
          {!다팜 && <분할표시 split={h.split} />}
          {내것 && (
            <span className="text-2xs font-semibold text-accent-blue shrink-0 whitespace-nowrap" title="내 자산에도 있는 종목">
              내 보유
            </span>
          )}
        </div>
        {/* 증권 번호가 바뀐 종목(본사 이전·회사를 다시 세움) — 예전엔 옛 번호는 '매도', 새 번호는 '신규' 로 갈렸다 */}
        {h.from_name && !다팜 && (
          <p className="text-2xs text-text-dim truncate" title="증권 번호가 바뀌었어요 — 앞 분기의 옛 번호 주식 수와 견줬어요">
            앞 분기 ‘{h.from_name}’에서 이어짐
          </p>
        )}
        <비중막대 weight={비중} 최대={최대} />
      </div>
      <div className="text-right shrink-0 w-[5.25rem] sm:w-28">
        <p className="text-sm font-semibold tabular-nums text-text-primary">{비중글(비중)}</p>
        <p className="text-2xs text-text-muted tabular-nums whitespace-nowrap">{fmtUSD(h.value)}</p>
      </div>
      <div className="w-12 sm:w-16 flex justify-end shrink-0">
        <변화표시 change={h.change} pct={h.change_pct} 다팜={다팜} />
      </div>
    </li>
  );
}
