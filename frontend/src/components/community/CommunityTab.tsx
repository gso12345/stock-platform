/** 종목 상세의 '종목 토론' — 글쓰기 칸과 글 목록(차례·쪽 넘기기). 글 하나의 모양과 하는 일은 피드와 같다(post). */
import { useState, useRef, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare, AlertCircle, RefreshCw, ArrowUpDown } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { communityApi } from "@/api/stocks";
import { 빈화면, Button } from "@/components/ui";
import Pagination from "@/components/ui/Pagination";
import { PAGE_SIZE, type 피드쪽 } from "./feed/feedData";
import { 글목록다시, 종목글열쇠 } from "./post/postCache";
import 글목록 from "./post/PostList";
import { 목록뼈대 } from "./post/PostRow";
import { 종목글쓰기 } from "./write/StockPostForm";

type 차례 = "latest" | "likes";

export default function CommunityTab({ market, symbol }: { market: string; symbol: string }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<차례>("latest");
  const 글칸 = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { setPage(1); }, [symbol, market]);

  useEffect(() => {
    const postId = searchParams.get("post");
    if (!postId) return;
    setSearchParams((prev) => { prev.delete("post"); return prev; }, { replace: true });
    navigate(`/post/${postId}`);
  }, [searchParams, setSearchParams, navigate]);

  const 받을것 = (s: 차례) => ({
    queryKey: [...종목글열쇠(market, symbol), page, s],
    queryFn: (): Promise<피드쪽> => communityApi.getPosts(market, symbol, page, s),
  });
  const { data, isFetching, isError, isPlaceholderData, refetch } = useQuery({
    ...받을것(sort),
    staleTime: 120_000,
    // 쪽·차례를 바꾸는 동안만 앞 목록을 둔다 — 종목을 옮겼는데 앞 종목의 글이 보이면 안 된다
    placeholderData: (앞자료, 앞질의) =>
      (앞질의?.queryKey[1] === market && 앞질의?.queryKey[2] === symbol ? 앞자료 : undefined),
  });

  const posts = data?.items ?? [];
  const total = data?.total ?? 0;
  const 다른차례: 차례 = sort === "latest" ? "likes" : "latest";

  return (
    // 너비는 피드·글 화면과 같게 — PC 에서 옆으로 길게 늘어나면 읽기 어렵다
    <div className="w-full max-w-2xl mx-auto flex flex-col gap-3">
      {/* 헤더 */}
      <div className="flex items-center justify-between px-1">
        <div className="flex items-center gap-2">
          <MessageSquare size={14} className="text-text-muted" />
          <span className="text-sm font-semibold text-text-primary">종목 토론</span>
          {total > 0 && (
            <span className="text-xs text-text-dim bg-bg-elevated px-1.5 py-0.5 rounded-full border border-border">
              {total.toLocaleString()}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1">
          <button type="button"
            onClick={() => { setSort(다른차례); setPage(1); }}
            onMouseEnter={() => qc.prefetchQuery({ ...받을것(다른차례), staleTime: 30_000 })}
            aria-label={`정렬 바꾸기 — 지금 ${sort === "latest" ? "최신순" : "좋아요순"}`}
            className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs text-text-dim border border-border hover:border-accent-blue/40 hover:text-accent-blue transition-all"
          >
            <ArrowUpDown size={11} />
            {sort === "latest" ? "최신순" : "좋아요순"}
          </button>
          <button type="button" onClick={() => refetch()} title="새로고침" aria-label="새로고침"
            className="p-1.5 text-text-dim hover:text-text-primary transition-colors">
            <RefreshCw size={13} className={isFetching ? "animate-spin" : undefined} />
          </button>
        </div>
      </div>

      <종목글쓰기 market={market} symbol={symbol} 글칸={글칸} 올렸다={() => { setPage(1); 글목록다시(qc); }} />

      {posts.length > 0 ? (
        <글목록 글들={posts} 흐리게={isPlaceholderData} 종목숨김 />
      ) : isError ? (
        <div className="flex flex-col items-center justify-center py-10 gap-3 text-text-dim">
          <AlertCircle size={32} className="opacity-30" />
          <p className="text-sm">의견을 불러올 수 없습니다</p>
          <Button onClick={() => refetch()} variant="link" className="text-xs">다시 시도</Button>
        </div>
      ) : !data ? (
        <목록뼈대 줄={3} />
      ) : (
        <빈화면
          icon={MessageSquare}
          title="아직 의견이 없어요"
          hint="이 종목을 어떻게 보는지 남겨보세요. 첫 글이 대화의 시작이 됩니다"
          action={{
            /* 글쓰기 칸이 바로 위에 있다. 커서까지 옮겨 주면 누른 다음에 할 일이 남지 않는다 */
            label: "첫 의견 남기기",
            onClick: () => {
              글칸.current?.scrollIntoView({ behavior: "smooth", block: "center" });
              글칸.current?.focus();
            },
          }}
        />
      )}

      <Pagination page={page} totalPages={Math.ceil(total / PAGE_SIZE)} onChange={setPage} numbered className="py-1" />
    </div>
  );
}
