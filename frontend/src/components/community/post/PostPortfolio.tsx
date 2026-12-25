/** 글에 붙은 포트폴리오를 글을 연 화면에서 — 원 그래프와 담기 단추. 포트폴리오 글을 열 때만 받는다(PostRow 의 lazy). */
import PortfolioSnapshot from "@/components/portfolio/PortfolioSnapshot";
import 포트폴리오담기, { 보유담을수있나, 평단글 } from "@/components/community/SaveSharedPortfolio";
import { 주식수글 } from "@/utils/splitByWeight";
import type { 붙인종목 } from "../types";

export default function 글포트폴리오({ items, 작성자, 수량공개 }: {
  items: 붙인종목[];
  작성자: string;
  /** 글쓴이가 수량·평균단가까지 보이기로 한 글 */
  수량공개: boolean;
}) {
  return (
    <div className="flex flex-col gap-2">
      <PortfolioSnapshot items={items} />
      {수량공개 && (
        <ul aria-label="수량과 평균단가" className="rounded-xl bg-bg-elevated/60 border border-border/60 px-3 py-2 flex flex-col gap-1">
          {items.filter(보유담을수있나).map((x, i) => (
            <li key={`${x.symbol}-${i}`} className="flex items-center gap-2 text-xs">
              <span className="flex-1 min-w-0 truncate text-text-secondary">{x.name || x.symbol}</span>
              <span className="num text-text-primary">{주식수글(x.shares!)}주 · {평단글(x)}</span>
            </li>
          ))}
        </ul>
      )}
      {/* 공유된 종목을 내 관심종목·포트폴리오에(사용자: "피드 공유 포트폴리오 관심종목이나 내 포트폴리오에 추가") */}
      <포트폴리오담기 items={items} 작성자={작성자} />
    </div>
  );
}
