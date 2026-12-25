/**
 * 화면(src/)의 원문 읽기 — 코드 글을 보고 규칙을 지키는지 따지는 시험이 쓴다.
 *
 * 큰 화면은 주제별 파일로 나눠 두었다. 화면 파일 하나만 읽으면 "…가 없어야 한다" 는 시험은 조각으로 옮겨 간 코드를
 * 못 보고도 계속 통과한다 — 아무것도 안 지키게 된다. 그래서 나눠 둔 조각까지 모두 이어 붙여 준다.
 */
import fs from "fs";
import path from "path";

const 뿌리 = path.resolve(__dirname, "..");

const 글부품 = (...이름들: string[]) => 이름들.map((f) => `components/community/post/${f}`);
/** 글 하나의 모양과 하는 일, 그 댓글 — 글을 보여 주는 화면이 모두 쓴다 */
const 글과댓글 = 글부품(
  "PostRow.tsx", "PostPhotos.tsx", "PostPoll.tsx", "PostPortfolio.tsx", "PostEditor.tsx", "postCache.ts", "usePostActions.tsx",
  "CommentInput.tsx", "CommentList.tsx", "useComments.tsx",
);
/** 글 목록 — 댓글은 그 자리에서 창으로 본다 */
const 글들 = [...글과댓글, ...글부품("PostList.tsx", "CommentPopup.tsx")];

/** 화면 → 나눠 둔 조각(파일이나 폴더). 화면을 더 나누면 여기에도 적는다. src/__tests__/rules/screenSource.test.ts 가
 *  조각이 정말 있는지, 화면이 정말 쓰는지 본다 */
export const 조각들: Record<string, string[]> = {
  "pages/Backtest.tsx": ["components/backtest/signal", "hooks/backtest"],
  "pages/ChatRoom.tsx": [
    "components/dm/ChatHeader.tsx", "components/dm/MessageList.tsx", "components/dm/ChatBubble.tsx",
    "components/dm/ChatComposer.tsx",
    "hooks/chat",
  ],
  "pages/Dashboard.tsx": ["components/dashboard"],
  "pages/Feed.tsx": ["components/community/feed", ...글들],
  "pages/FeedWrite.tsx": [
    "components/community/write/DraftNotice.tsx", "components/community/write/StockPicker.tsx",
    "components/community/write/PortfolioFields.tsx", "components/community/write/PollFields.tsx",
    "components/community/write/TagFields.tsx", "components/community/write/PhotoFields.tsx",
    "components/community/write/WriteToolbar.tsx",
    "hooks/community",
  ],
  "pages/Portfolio.tsx": [
    "components/portfolio/PortfolioBar.tsx", "components/portfolio/PortfolioHeader.tsx",
    "components/portfolio/SummaryCard.tsx", "components/portfolio/WeightsTab.tsx",
    "components/portfolio/HoldingsTable.tsx", "components/portfolio/holdingsSummary.ts",
    "components/portfolio/previewHoldings.ts",
    "hooks/portfolio",
  ],
  "pages/MyPosts.tsx": ["components/community/feed/feedData.ts", "components/community/feed/ListEnd.tsx", ...글들],
  "pages/PostDetail.tsx": [...글과댓글, ...글부품("CommentBar.tsx")],
  "pages/StockDetail.tsx": [
    "components/stock/StockHeader.tsx", "components/stock/StockStats.tsx", "components/stock/CompanyInfo.tsx",
    "hooks/stock",
  ],
  "pages/Watchlist.tsx": [
    "components/watchlist/WatchlistHeader.tsx", "components/watchlist/WatchlistTabs.tsx",
    "components/watchlist/RecentStocks.tsx", "components/watchlist/PortfolioStocks.tsx",
    "components/watchlist/PreviewList.tsx", "components/watchlist/FolderGroups.tsx",
    "hooks/watchlist",
  ],
  "components/admin/SystemTab.tsx": ["components/admin/system"],
  "components/backtest/AllocationForm.tsx": [
    "components/backtest/allocation/settings.ts", "components/backtest/allocation/SettingInputs.tsx",
    "components/backtest/allocation/assets.ts", "components/backtest/allocation/AssetPicker.tsx",
  ],
  "components/backtest/AllocationResult.tsx": [
    "components/backtest/allocation/resultText.ts", "components/backtest/allocation/AssetGrowth.tsx",
    "components/backtest/allocation/Drawdown.tsx", "components/backtest/allocation/YearlyReturns.tsx",
    "components/backtest/allocation/ResultMetrics.tsx", "components/backtest/allocation/ResultNotes.tsx",
  ],
  "components/chart/StockChart.tsx": ["components/chart/stock"],
  "components/community/CommunityTab.tsx": [
    ...글들,
    "components/community/write/StockPostForm.tsx", "components/community/write/wakeServer.ts",
    "components/community/write/PollFields.tsx", "components/community/write/TagFields.tsx",
    "components/community/write/PhotoFields.tsx", "components/community/write/WriteToolbar.tsx",
  ],
  "components/portfolio/AssetHistory.tsx": ["components/portfolio/historySeries.ts"],
  "components/portfolio/DividendCalendar.tsx": ["components/portfolio/dividend"],
  "components/stock/FinancialTab.tsx": ["components/stock/financial"],
};

/** 조각 하나가 가리키는 파일들(src/ 기준) — 폴더면 그 안의 .ts·.tsx 모두 */
export function 조각파일(조각: string): string[] {
  const 자리 = path.join(뿌리, 조각);
  if (!fs.statSync(자리).isDirectory()) return [조각];
  return fs.readdirSync(자리).filter((f) => /\.tsx?$/.test(f)).sort().map((f) => `${조각}/${f}`);
}

/** 화면원문("pages/Dashboard.tsx") — 나눠 둔 조각이 없는 파일이면 그 파일만 */
export function 화면원문(길: string): string {
  const 파일들 = [길, ...(조각들[길] ?? []).flatMap(조각파일)];
  return 파일들.map((f) => fs.readFileSync(path.join(뿌리, f), "utf-8")).join("\n");
}
