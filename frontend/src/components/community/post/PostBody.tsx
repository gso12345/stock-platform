/** 글의 내용 — 제목, 본문, 사진, 투표, 종목 태그, 붙인 포트폴리오. */
import { lazy, Suspense } from "react";
import { Link } from "react-router-dom";
import PortfolioSnapshot from "@/components/portfolio/PortfolioSnapshot";
import { 갈수있는태그 } from "@/components/community/StockChips";
import type { 글자료 } from "../types";

/* 담기 단추·창은 포트폴리오를 붙인 글에서만 쓴다 — 미리 넣으면 피드가 처음 받는 양에 창·폴더 고르기까지 딸려 와
   예산(500KB)을 넘었다(511KB). 그 글을 열 때 따로 받는다 */
const 포트폴리오담기 = lazy(() => import("@/components/community/SaveSharedPortfolio"));

export function 글내용({ 글, 투표하기, 사진크게 }: {
  글: 글자료;
  투표하기: (몇번째: number) => void;
  사진크게: (주소: string) => void;
}) {
  const 담은종목 = 글.portfolio ?? [];
  return (
    <>
      {글.title && (
        <h1 className="text-lg sm:text-xl font-bold text-text-primary leading-snug">{글.title}</h1>
      )}

      {글.body && (
        <p className="text-sm sm:text-base text-text-secondary leading-relaxed whitespace-pre-wrap break-words">
          {글.body}
        </p>
      )}

      {/* 사진 — 누르면 크게 */}
      {글.image && (
        <button type="button" aria-label="사진 크게 보기" onClick={() => 사진크게(글.image)}
          className="block w-full overflow-hidden rounded-2xl border border-border/60">
          <img src={글.image} alt="첨부 사진" className="w-full max-h-96 object-cover" />
        </button>
      )}

      {글.poll && (
        <div className="bg-bg-elevated rounded-2xl p-4 space-y-3">
          <p className="text-sm font-semibold text-text-primary">{글.poll.question}</p>
          <div className="space-y-2">
            {글.poll.options.map((opt: string, i: number) => {
              const voted = 글.poll!.my_vote !== null;
              const pct = 글.poll!.total > 0
                ? Math.round((글.poll!.counts[i] / 글.poll!.total) * 100) : 0;
              const isMy = 글.poll!.my_vote === i;
              return (
                <button key={i} disabled={voted}
                  onClick={() => 투표하기(i)}
                  className={`w-full relative text-left px-4 py-3 rounded-xl border transition-all overflow-hidden text-sm font-medium ${
                    voted ? (isMy ? "border-accent-blue text-accent-blue" : "border-border text-text-muted") : "border-border hover:border-accent-blue/50 hover:bg-bg-card text-text-primary"
                  }`}>
                  {voted && (
                    <div className={`absolute inset-0 ${isMy ? "bg-accent-blue/10" : "bg-bg-card/50"}`}
                      style={{ width: `${pct}%`, transition: "width 0.5s ease" }} />
                  )}
                  <span className="relative z-10 flex justify-between">
                    <span>{opt}</span>
                    {voted && <span className="font-bold">{pct}%</span>}
                  </span>
                </button>
              );
            })}
          </div>
          <p className="text-xs text-text-dim text-right">총 {글.poll.total}명 투표</p>
        </div>
      )}

      {/* 종목 태그 — 갈 수 있는 것만 링크로(종목주소). 태그는 글쓴이가 적은 글자다 */}
      {갈수있는태그<any>(글.tags).length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {갈수있는태그<any>(글.tags).map((t: any) => (
            <Link key={`${t.market}-${t.symbol}`} to={t.주소}
              className="text-xs px-2.5 py-1 bg-accent-blue/10 text-accent-blue rounded-lg font-semibold hover:bg-accent-blue/20 transition-colors">
              #{(t as any).market === "KR" && (t as any).name ? (t as any).name : t.symbol}
            </Link>
          ))}
        </div>
      )}

      {담은종목.length > 0 && (
        <div className="flex flex-col gap-2">
          <PortfolioSnapshot items={담은종목} />
          {/* 공유된 종목을 내 관심종목·포트폴리오에(사용자: "피드 공유 포트폴리오 관심종목이나 내 포트폴리오에 추가") */}
          <Suspense fallback={null}><포트폴리오담기 items={담은종목} 작성자={글.username} /></Suspense>
        </div>
      )}
    </>
  );
}
