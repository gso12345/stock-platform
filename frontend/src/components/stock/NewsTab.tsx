/** 뉴스·공시 탭 — 종목 상세의 '뉴스/공시'.
 *
 * 원래 StockDetail.tsx 본문 안에 있었다. 화면 본체가 2,082줄이라
 * 값 하나를 고치려고 열면 어디를 봐야 하는지부터 찾아야 했다.
 *
 * 받기도 여기서 한다 — 예전엔 본체가 받아 넘겼는데, 실패(isError)를 안 넘겨서 뉴스가 실패하면 '뉴스 데이터가 없습니다'
 * 라고 했다(점검). 정렬·서브탭도 이 탭의 것이라 여기 둔다. 열쇠는 본체의 미리받기와 같다(["stock-news", 시장, 종목, 정렬]).
 */
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Newspaper, FileText, ExternalLink, DollarSign } from "lucide-react";
import { Tabs, 못불러옴 } from "@/components/ui";
import { stocksApi } from "@/api/stocks";
import { 원화인가, 환산값, 가격글, type 돈표기 } from "@/utils/종목표기";
import { DisclosurePanel } from "@/components/stock/EtfHoldingsTab";
import { SectionTitle } from "@/components/stock/DetailBits";
import { safeExternalUrl } from "@/utils/url";
import { fmtNewsDateTime, fmtKRW, fmtUSD } from "@/utils/formatters";
import { 한국기사인가 } from "@/utils/뉴스";
import type { 뉴스항목 } from "@/types";

/** 뉴스를 한 번에 몇 건씩 펴 보이나 — 서버는 최신순 80건까지 준다(routes/stocks/news 종목뉴스_최대) */
export const 뉴스_한번에 = 20;

export type 말칸 = "전체" | "국내" | "해외";

/**
 * 기사 사진 칸 — 모든 기사에 80×80 칸을 둔다(사용자: "뉴스 사진 모두 나오도록 해줘").
 *
 * 서버가 사진을 실어 준 기사(네이버·종합피드)는 바로 그린다. 없는 기사(구글 뉴스 검색은 다 그렇다)는 **칸이 화면에
 * 들어올 때** 서버에 묻는다(stocksApi.getNewsImage — 서버가 기사면의 대표 사진을 읽어 준다). 80건을 한꺼번에 묻지
 * 않게 보이는 것만. 묻는 동안은 칸이 깜박이고, 끝내 없거나 그림이 깨지면 언론사 이름을 적은 신문 칸이 남는다 —
 * 예전처럼 칸을 없애면 줄마다 글 시작 자리가 들쭉날쭉했다.
 */
export function 기사사진({ item }: { item: Pick<뉴스항목, "link" | "image" | "source"> }) {
  const 바로 = safeExternalUrl(item.image ?? undefined);
  const 칸 = useRef<HTMLDivElement>(null);
  const [보임, set보임] = useState(false);
  const [깨짐, set깨짐] = useState(false);
  useEffect(() => {
    if (바로 || 보임) return;
    const el = 칸.current;
    if (!el) return;
    if (typeof IntersectionObserver === "undefined") { set보임(true); return; }
    const 보기 = new IntersectionObserver((것들) => {
      if (것들.some((e) => e.isIntersecting)) { set보임(true); 보기.disconnect(); }
    }, { rootMargin: "200px 0px" });
    보기.observe(el);
    return () => 보기.disconnect();
  }, [바로, 보임]);
  const { data: 찾은것, isFetching } = useQuery({
    queryKey: ["news-image", item.link],
    queryFn: () => stocksApi.getNewsImage(item.link),
    enabled: !바로 && 보임 && !!item.link,
    /* 같은 기사에는 늘 같은 답이다 — 서버도 하루 기억한다 */
    staleTime: Infinity,
    gcTime: 30 * 60_000,
    retry: false,
  });
  const 주소 = 바로 || safeExternalUrl(찾은것?.image ?? undefined);
  return (
    <div ref={칸} data-testid="기사사진"
      className={`w-20 h-20 rounded-lg flex-shrink-0 overflow-hidden bg-bg-elevated ${!주소 && isFetching ? "animate-pulse" : ""}`}>
      {주소 && !깨짐 ? (
        <img
          src={주소}
          alt=""
          loading="lazy"
          decoding="async"
          width={80}
          height={80}
          referrerPolicy="no-referrer"
          className="w-full h-full object-cover"
          onError={() => set깨짐(true)}
        />
      ) : !isFetching && (깨짐 || (찾은것 !== undefined || !item.link)) ? (
        <div className="w-full h-full flex flex-col items-center justify-center gap-1 px-1.5 text-text-dim" aria-hidden="true">
          <Newspaper size={20} />
          {item.source && <span className="text-2xs leading-tight text-center line-clamp-2 break-all">{item.source}</span>}
        </div>
      ) : null}
    </div>
  );
}

export default function NewsTab({ market, symbol, isKR, 돈 }: {
  market: string;
  symbol: string;
  isKR: boolean;
  /** 금액 적기 — 해외 종목을 원화로 보면 원화로(화면 본체의 '원화환산' 과 같은 것) */
  돈: 돈표기;
}) {
  const sym = symbol;
  const [newsSort, setNewsSort] = useState<"latest" | "popular">("latest");
  const [newsSubTab, setNewsSubTab] = useState<"news" | "disclosure">("news");
  /* 예전엔 서버가 8건 남짓만 줘서 다 깔아도 됐다(사용자: "종목상세탭 뉴스 너무 적게 나오는 거 같아"). 이제 80건까지
     오므로 20건씩 편다 — 정렬을 바꾸면 처음부터 */
  const [보일수, set보일수] = useState(뉴스_한번에);
  /* 해외 종목은 한국 기사와 해외(영어) 기사를 나눠 본다 — 내 자산 뉴스와 같은 칩(사용자: "해외종목상세탭 뉴스는
     내 자산 뉴스처럼 국내뉴스와 해외뉴스 나눠서 볼 수 있도록") */
  const [칸, set칸] = useState<말칸>("전체");

  const { data: stockNews, isLoading: loadingNews, error: 뉴스오류, refetch: 뉴스다시 } = useQuery<뉴스항목[]>({
    queryKey: ["stock-news", market, symbol, newsSort],
    queryFn: () => stocksApi.getNews(market, symbol, newsSort),
    enabled: !!symbol && newsSubTab === "news",
    staleTime: 300_000,
    retry: 1,
  });
  /* 실적 — 본체가 머리의 'D-day' 배지로 이미 받아 둔 것을 같은 열쇠로 읽는다(새 요청 없음) */
  const { data: earningsData } = useQuery({
    queryKey: ["earnings", market, symbol],
    queryFn: () => stocksApi.getEarnings(market, symbol),
    enabled: !!symbol,
    staleTime: 3_600_000,
  });
  /** 큰 금액 — 원화로 보면 원화로. 예전엔 본체의 fmt 를 받아 썼다 */
  const fmt = (v: number | null | undefined) =>
    v == null ? "—" : 원화인가(돈) ? fmtKRW(환산값(v, 돈)) : fmtUSD(v);

  return (
    <div className="flex flex-col gap-4">
      {/* 서브탭 선택 */}
      <Tabs
        fill={false} size="md" className="w-fit"
        ariaLabel="뉴스·공시 선택"
        tabs={[
          { id: "news", label: "뉴스", icon: Newspaper },
          { id: "disclosure", label: "공시", icon: FileText },
        ]}
        active={newsSubTab}
        onChange={(id) => setNewsSubTab(id as "news" | "disclosure")}
      />

      {/* ── 뉴스 서브탭 ── */}
      {newsSubTab==="news" && (
        <>
      {/* 종목 뉴스 */}
      <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
        <div className="px-4 py-3 border-b border-border flex items-center justify-between">
          <h2 className="text-base font-semibold text-text-primary">관련 뉴스</h2>
          {/* 누르는 자리를 위아래로 넓힌다(tap-y) — 글자 칩이 18px 남짓이라 휴대폰에서 누르기 어려웠다(점검) */}
          <div className="flex gap-1">
            {(["latest","popular"] as const).map(s=>(
              <button key={s} aria-pressed={newsSort===s}
                onClick={()=>{ setNewsSort(s); set보일수(뉴스_한번에); }}
                className={`tap-y px-2 py-0.5 text-xs rounded font-semibold transition-all ${newsSort===s?"bg-accent-blue text-white":"text-text-muted hover:text-text-primary"}`}>
                {s==="latest"?"최신순":"인기순"}
              </button>
            ))}
          </div>
        </div>
        {뉴스오류 && !stockNews ? (
          /* 예전엔 실패해도 '뉴스 데이터가 없습니다' — 원래 뉴스가 없는 종목처럼 보였다 */
          <못불러옴 사유={뉴스오류} 다시={() => 뉴스다시()} compact />
        ) : loadingNews ? (
          <ul role="status" aria-label="뉴스 불러오는 중">
            {Array.from({ length: 4 }).map((_, i) => (
              <li key={i} className="flex items-start gap-3 px-4 py-3 border-b border-border/30 last:border-0">
                <div className="w-20 h-20 rounded-lg bg-bg-elevated animate-pulse flex-shrink-0" />
                <div className="flex-1 flex flex-col gap-2 pt-1">
                  <div className="h-4 rounded bg-bg-elevated animate-pulse" />
                  <div className="h-3 w-1/3 rounded bg-bg-elevated animate-pulse" />
                </div>
              </li>
            ))}
          </ul>
        ) : (stockNews?.length ?? 0) > 0 ? (() => {
          // 정렬은 서버가 처리한다 (인기도 산식을 노출하지 않기 위해)
          const 전체 = stockNews ?? [];
          const 한국수 = 전체.filter((it) => 한국기사인가(it)).length;
          const 해외수 = 전체.length - 한국수;
          /* 한쪽이 비어 있으면 칩을 안 그린다 — 눌러 봐야 '없어요' 만 나오는 칩은 고장으로 읽힌다 */
          const 칩 = !isKR && 한국수 > 0 && 해외수 > 0;
          const 고른칸 = 칩 ? 칸 : "전체";
          const sorted = 고른칸 === "전체" ? 전체 : 전체.filter((it) => 한국기사인가(it) === (고른칸 === "국내"));
          const 남은수 = sorted.length - 보일수;
          const 칸별수: Record<말칸, number> = { 전체: 전체.length, 국내: 한국수, 해외: 해외수 };
          return (
            <>
              {칩 && (
                <div className="flex gap-1 px-4 pt-3" role="group" aria-label="한국 기사·해외 기사">
                  {(["전체", "국내", "해외"] as const).map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => { set칸(c); set보일수(뉴스_한번에); }}
                      aria-pressed={고른칸 === c}
                      className={`tap-y px-2.5 py-1 rounded-full text-2xs font-medium border transition-colors ${
                        고른칸 === c
                          ? "border-accent-blue/50 bg-accent-blue/10 text-accent-blue"
                          : "border-border text-text-muted hover:text-text-primary"
                      }`}
                    >
                      {c === "전체" ? "전체" : c === "국내" ? "한국 기사" : "해외 기사"}
                      <span className="ml-1 tabular-nums opacity-70">{칸별수[c]}</span>
                    </button>
                  ))}
                </div>
              )}
              <ul>
                {sorted.slice(0, 보일수).map((item, i) => (
                  <li key={item.link ?? i} className="border-b border-border/30 last:border-0">
                    <a href={safeExternalUrl(item.link)} target="_blank" rel="noopener noreferrer nofollow"
                      className="flex items-start gap-3 px-4 py-3 hover:bg-bg-hover transition-colors group">
                      {/* 모든 기사에 사진 칸 — 사진이 없는 기사는 보일 때 서버에 묻는다(기사사진) */}
                      <기사사진 item={item} />
                      <div className="flex-1 min-w-0">
                        <p className="text-base text-text-primary group-hover:text-accent-blue transition-colors line-clamp-2">{item.title}</p>
                        <div className="flex items-center gap-2 mt-1">
                          {item.source && <span className="text-xs text-accent-blue/70 font-medium">{item.source}</span>}
                          {item.published && (
                            <span className="text-xs text-text-muted">
                              {typeof item.published === "number"
                                ? new Date(item.published*1000).toLocaleDateString("ko-KR")
                                : fmtNewsDateTime(item.published)}
                            </span>
                          )}
                        </div>
                        {item.summary && <p className="text-sm text-text-muted mt-1 line-clamp-2">{item.summary}</p>}
                      </div>
                      <ExternalLink size={13} className="text-text-muted flex-shrink-0 mt-1"/>
                    </a>
                  </li>
                ))}
              </ul>
              {남은수 > 0 && (
                <button type="button" onClick={() => set보일수((n) => n + 뉴스_한번에)}
                  className="w-full py-3 border-t border-border/30 text-sm font-semibold text-accent-blue hover:bg-bg-hover transition-colors">
                  뉴스 더 보기 <span className="text-text-muted font-normal">({남은수}건 더)</span>
                </button>
              )}
            </>
          );
        })() : (
          <p className="py-8 text-center text-text-muted text-base">최근 뉴스가 없어요</p>
        )}
      </div>
      {/* 실적발표 */}
      {earningsData && (earningsData.upcoming?.length > 0 || earningsData.history?.length > 0) && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="px-4 py-3 border-b border-border flex items-center justify-between">
            <h2 className="text-base font-semibold text-text-primary">실적발표</h2>
            <DollarSign size={14} className="text-text-muted"/>
          </div>
          <div className="p-4 flex flex-col gap-4">
            {/* 예정 실적 */}
            {earningsData.upcoming?.length > 0 && (
              <div>
                <SectionTitle>예정 발표일</SectionTitle>
                <div className="flex flex-wrap gap-2">
                  {earningsData.upcoming.filter(Boolean).map((dt: string, i: number) => (
                    <span key={i} className="px-3 py-1.5 rounded-lg bg-accent-blue/10 border border-accent-blue/30 text-accent-blue text-sm font-mono font-semibold">
                      {dt}
                    </span>
                  ))}
                  {earningsData.eps_estimate != null && (
                    <span className="px-3 py-1.5 rounded-lg bg-bg-elevated border border-border text-text-muted text-sm">
                      EPS 예상: {가격글(earningsData.eps_estimate, 돈) ?? "—"}
                    </span>
                  )}
                  {/* 매출 예상도 같이 온다. EPS 만 쓰고 버리고 있었다 */}
                  {earningsData.revenue_estimate != null && (
                    <span className="px-3 py-1.5 rounded-lg bg-bg-elevated border border-border text-text-muted text-sm">
                      매출 예상: {fmt(earningsData.revenue_estimate)}
                    </span>
                  )}
                </div>
              </div>
            )}
            {/* 과거 실적 */}
            {earningsData.history?.length > 0 && (
              <div>
                <SectionTitle>과거 실적</SectionTitle>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-text-muted border-b border-border">
                        <th className="text-left pb-2 font-medium">연도</th>
                        <th className="text-right pb-2 font-medium">매출</th>
                        <th className="text-right pb-2 font-medium">순이익</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[...earningsData.history].reverse().map((row: any) => (
                        <tr key={row.period} className="border-b border-border/30 hover:bg-bg-hover">
                          <td className="py-1.5 font-mono text-text-muted">{row.period}</td>
                          {/* 값은 글자색 — 초록·빨강은 오름·내림 색(설정에 따라 뜻이 바뀐다)이라 '흑자·적자' 를 칠하면 반대로
                              읽힌다. 적자는 '-' 가 말한다 */}
                          <td className="py-1.5 text-right font-mono text-text-primary num">{fmt(row.revenue)}</td>
                          <td className="py-1.5 text-right font-mono text-text-primary num">{fmt(row.earnings)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

        </>
      )}

      {/* ── 공시 서브탭 ── */}
      {newsSubTab==="disclosure" && (
        isKR
          ? <DisclosurePanel symbol={sym} />
          : (
            <div className="rounded-xl border border-border bg-bg-card flex items-center justify-center py-16">
              <p className="text-text-muted text-base">공시는 국내 종목만 볼 수 있어요</p>
            </div>
          )
      )}
    </div>
  );
}
