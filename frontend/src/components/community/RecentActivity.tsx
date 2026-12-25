/** 최근 활동 — 내 프로필과 다른 사람 프로필이 같이 쓴다. 누르면 그 글이 열린다. */
import type { ReactNode } from "react";
import { FileText } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { cn } from "@/components/ui";
import { timeAgo } from "@/utils/formatters";
import { 글미리받기 } from "./post/postCache";
import { 종목이름 } from "./StockChips";

export interface 활동 {
  type: "post" | "comment";
  id: number;
  /** 댓글이 달린 글 — 글 활동에는 없다 */
  post_id?: number;
  symbol?: string | null;
  market?: string | null;
  name?: string | null;
  title?: string | null;
  body?: string | null;
  content?: string | null;
  created_at: string;
}

export default function 최근활동({ 것들, 옆에 }: {
  것들: 활동[] | undefined;
  /** 제목 오른쪽에 둘 것 */
  옆에?: ReactNode;
}) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  return (
    <div className="bg-bg-card border border-border rounded-2xl p-5 flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <FileText size={14} className="text-accent-blue" />
        <h2 className="flex-1 text-sm font-bold text-text-primary">최근 활동</h2>
        {옆에}
      </div>
      {!것들?.length ? (
        <p className="text-xs text-text-dim text-center py-4">활동 내역이 없습니다</p>
      ) : (
        <div className="flex flex-col divide-y divide-border/50">
          {것들.map((것) => {
            const 글인가 = 것.type === "post";
            const 글번호 = 글인가 ? 것.id : 것.post_id!;
            /* 누를 낌새가 보일 때 그 글만 미리 받는다 — 목록을 통째로 미리 받으면 열어 보지도 않은 글의 조회수가 오른다 */
            const 미리 = () => 글미리받기(qc, 글번호);
            return (
              <div key={`${것.type}-${것.id}`} className="flex gap-3 py-2.5">
                <span className={cn("text-2xs font-bold px-1.5 py-0.5 rounded shrink-0 h-fit mt-0.5",
                  글인가 ? "bg-accent-blue/15 text-accent-blue" : "bg-accent-purple/15 text-accent-purple")}>
                  {글인가 ? "게시글" : "댓글"}
                </span>
                <div className="flex-1 min-w-0">
                  <button type="button" onClick={() => navigate(`/post/${글번호}`)}
                    onPointerEnter={미리} onPointerDown={미리} onFocus={미리}
                    className="text-sm text-text-secondary hover:text-accent-blue transition-colors line-clamp-2 break-words text-left w-full">
                    {글인가 ? (것.title || 것.body) : 것.content}
                  </button>
                  <p className="text-2xs text-text-dim mt-0.5 truncate">
                    {것.symbol && `${종목이름(것.name, 것.symbol)} · `}{timeAgo(것.created_at)}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
