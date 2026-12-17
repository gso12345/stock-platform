/**
 * 투자 대가 한 사람 — 최근 13F 의 보유 종목 전부(평가액 큰 것부터)와 앞 분기보다 바뀐 것.
 *
 * 걸러 보기: 전체 · 새로 산 · 늘린 · 줄인 · 다 판. 종목이 많은 곳(브리지워터 · 국민연금은 수백 종목)은
 * 앞의 50개만 그리고 '더 보기' 로 늘린다 — 폰에서 수백 줄을 한 번에 그리면 화면이 굳는다.
 */
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ChevronLeft, Crown, ExternalLink } from "lucide-react";
import { gurusApi, type 대가종목 } from "@/api/gurus";
import { Card, ChipTabs, RowSkeleton, 못불러옴, 빈화면 } from "@/components/ui";
import { 종목주소 } from "@/utils/종목주소";
import { safeExternalUrl } from "@/utils/url";
import {
  공시안내, 달러로, 분기이름, 비중글, 날짜글, 변화표시, 비중막대,
} from "@/components/gurus/대가공통";

const 받는중_간격 = 5_000;
const 한번에 = 50;

type 거름 = "all" | "new" | "add" | "reduce" | "sold";

function 없는사람인가(e: unknown): boolean {
  return (e as { response?: { status?: number } } | null)?.response?.status === 404;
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

  const 뒤로 = (
    <Link to="/gurus" className="inline-flex items-center gap-0.5 w-fit text-xs text-text-muted hover:text-text-primary">
      <ChevronLeft size={14} aria-hidden="true" />투자 대가
    </Link>
  );

  if (isLoading) {
    return <div className="flex flex-col gap-4 max-w-4xl mx-auto pb-20">{뒤로}<RowSkeleton rows={6} /></div>;
  }
  if (!data) {
    return (
      <div className="flex flex-col gap-4 max-w-4xl mx-auto pb-20">
        {뒤로}
        {없는사람인가(error) ? (
          <빈화면 icon={Crown} title="모르는 투자자예요" hint="주소가 바뀌었을 수 있어요. 목록에서 다시 골라 주세요." />
        ) : (
          <못불러옴 사유={error} 다시={() => refetch()} />
        )}
      </div>
    );
  }

  const 보유 = data.holdings ?? [];
  const 판것 = data.sold ?? [];
  const 수 = {
    all: 보유.length + (data.rest?.count ?? 0),
    new: 보유.filter((h) => h.change === "new").length,
    add: 보유.filter((h) => h.change === "add").length,
    reduce: 보유.filter((h) => h.change === "reduce").length,
    sold: data.sold_count ?? 판것.length,
  };
  const 앞분기있음 = !!data.prev_period;
  const 탭들 = [
    { id: "all", label: "전체", count: 수.all },
    ...(앞분기있음 ? [
      { id: "new", label: "새로 산", count: 수.new },
      { id: "add", label: "늘린", count: 수.add },
      { id: "reduce", label: "줄인", count: 수.reduce },
      { id: "sold", label: "다 판", count: 수.sold },
    ] : []),
  ];
  const 줄들: 대가종목[] = 고른것 === "sold" ? 판것
    : 고른것 === "all" ? 보유 : 보유.filter((h) => h.change === 고른것);
  const 최대 = Math.max(0, ...줄들.map((h) => (고른것 === "sold" ? h.prev_weight : h.weight) ?? 0));
  const 원문 = safeExternalUrl(data.source_url);
  const 앞합 = data.prev_total ?? null;
  const 증감 = 앞합 && data.total ? (data.total / 앞합 - 1) * 100 : null;

  return (
    <div className="flex flex-col gap-4 max-w-4xl mx-auto pb-20">
      {뒤로}
      <div>
        <h1 className="text-2xl font-bold text-text-primary">{data.name}</h1>
        <p className="text-text-muted text-xs mt-0.5 break-keep">{data.en} · {data.firm} · {data.style}</p>
      </div>

      {!data.loaded ? (
        data.failed ? (
          <빈화면 icon={Crown} title="SEC 공시를 받지 못했어요" hint="조금 뒤에 다시 열어 주세요."
                 action={{ label: "다시 불러오기", onClick: () => refetch() }} />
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
            <요약칸 이름="주식 평가액" 값={달러로(data.total)}
                    덧={증감 != null ? `앞 분기 ${증감 >= 0 ? "+" : ""}${증감.toFixed(1)}%` : undefined} />
            <요약칸 이름="종목 수" 값={`${data.count ?? 0}개`} />
            <요약칸 이름="기준" 값={분기이름(data.period)} 덧={`${분기이름(data.prev_period) || "앞 분기"}와 견줌`} />
            <요약칸 이름="공시" 값={날짜글(data.filed).replace(/^\d{4}년 /, "")}
                    덧={data.amended ? "고친 공시까지 반영" : 날짜글(data.filed).slice(0, 5)} />
          </Card>

          <section className="flex flex-col gap-3" aria-labelledby="대가-보유">
            <div className="flex items-baseline justify-between gap-2 flex-wrap">
              <h2 id="대가-보유" className="text-sm font-bold text-text-primary">보유 종목</h2>
              <span className="text-2xs text-text-dim break-keep">
                {고른것 === "sold" ? "앞 분기 비중" : "비중"} · 평가액 · 앞 분기보다 주식 수
              </span>
            </div>
            {탭들.length > 1 && (
              <ChipTabs tabs={탭들} active={고른것} ariaLabel="보유 종목 거르기" idPrefix="대가-거름"
                        onChange={(t) => { set고른것(t as 거름); set보일수(한번에); }} />
            )}
            <div role="tabpanel" id="대가-거름-panel" aria-labelledby={`대가-거름-tab-${고른것}`}>
              <Card className="p-0">
                {줄들.length === 0 ? (
                  <p className="px-4 py-6 text-center text-xs text-text-dim">이번 분기에 해당하는 종목이 없어요</p>
                ) : (
                  <ol className="divide-y divide-border">
                    {줄들.slice(0, 보일수).map((h, i) => (
                      <보유줄 key={h.cusip} h={h} 순위={i + 1} 최대={최대} 다팜={고른것 === "sold"} />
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
              {고른것 === "all" && !!data.rest?.count && (
                <p>평가액이 작은 {data.rest.count}종목(합쳐서 {비중글(data.rest.weight)})은 줄였어요.</p>
              )}
              {고른것 === "sold" && 수.sold > 판것.length && (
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
          <공시안내 />
        </>
      )}
    </div>
  );
}

function 요약칸({ 이름, 값, 덧 }: { 이름: string; 값: string; 덧?: string }) {
  return (
    <div className="min-w-0">
      <p className="text-2xs text-text-muted">{이름}</p>
      <p className="text-base font-bold text-text-primary tabular-nums truncate">{값}</p>
      {덧 && <p className="text-2xs text-text-dim truncate">{덧}</p>}
    </div>
  );
}

function 보유줄({ h, 순위, 최대, 다팜 }: { h: 대가종목; 순위: number; 최대: number; 다팜: boolean }) {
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
          <span className="text-2xs text-text-dim shrink-0">{h.symbol ?? h.cls}</span>
        </div>
        <비중막대 weight={비중} 최대={최대} />
      </div>
      <div className="text-right shrink-0 w-[5.25rem] sm:w-28">
        <p className="text-sm font-semibold tabular-nums text-text-primary">{비중글(비중)}</p>
        <p className="text-2xs text-text-muted tabular-nums whitespace-nowrap">{달러로(h.value)}</p>
      </div>
      <div className="w-11 sm:w-16 text-right shrink-0">
        <변화표시 change={h.change} pct={h.change_pct} 다팜={다팜} />
      </div>
    </li>
  );
}
