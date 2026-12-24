/** 로그인 전의 목록 — 예시 폴더와 예시 종목. */
import { Card } from "@/components/ui";
import { PREVIEW_FOLDERS, PreviewItemRow } from "./Preview";
import { 관심표머리 } from "./ItemRow";
import { Star, ChevronDown } from "lucide-react";
import { 시장글 } from "@/utils/etf";
import { useNavigate } from "react-router-dom";
import type { 탭칸 } from "@/hooks/watchlist/useTabOrder";
import type { 지표묶음 } from "@/hooks/watchlist/useWatchlistMetrics";
import type { PreviewItem } from "./Preview";

export function 예시목록({ 종목들, 정렬된탭, marketTab, folderTab, 지표들 }: {
  종목들: PreviewItem[];
  정렬된탭: 탭칸[];
  marketTab: string;
  folderTab: number | "all" | "recent";
  지표들: 지표묶음;
}) {
  const navigate = useNavigate();
  const mktFiltered = marketTab === "전체" ? 종목들 : 종목들.filter(i => 시장글(i.market, i.name) === marketTab);
  const shown = folderTab === "all" ? mktFiltered : mktFiltered.filter(i => i.folderId === folderTab);
  /* 본문 폴더 순서도 탭 줄과 같아야 한다. 탭에서 순서를 바꿔 놓고
     아래 목록은 그대로면, 바꾼 것이 안 먹은 줄 안다 */
  const 탭순 = 정렬된탭.filter(t => t.종류 === "folder").map(t => t.id);
  const visibleFolders = 탭순
    .map(id => PREVIEW_FOLDERS.find(f => f.id === id))
    .filter((f): f is typeof PREVIEW_FOLDERS[number] => !!f && shown.some(i => i.folderId === f.id));

  return (
    <div className="flex flex-col gap-3">
      {visibleFolders.map(folder => (
        <Card key={folder.id} className="p-0 overflow-hidden">
          <div className="flex items-center gap-2 px-4 py-3 border-b border-border bg-bg-card">
            <ChevronDown size={14} className="text-text-muted" />
            <span className="flex-1 text-sm font-semibold text-text-primary">{folder.name}</span>
            <span className="text-xs text-text-muted bg-bg-secondary px-2 py-0.5 rounded-full">{shown.filter(i => i.folderId === folder.id).length}</span>
          </div>
          <관심표머리 간단 />
          {shown.filter(i => i.folderId === folder.id).map(item => (
            <PreviewItemRow key={item.id} item={item} 지표={지표들?.[`${item.market}:${item.symbol}`]}
              onNavigate={() => navigate(`/stocks/${item.market}/${encodeURIComponent(item.symbol)}`)} />
          ))}
        </Card>
      ))}
      {shown.length === 0 && (
        <Card>
          <div className="flex flex-col items-center justify-center py-10 gap-2">
            <Star size={28} className="text-text-muted/40" />
            <p className="text-text-muted text-sm">해당 시장의 예시 종목이 없습니다</p>
          </div>
        </Card>
      )}
    </div>
  );
}
