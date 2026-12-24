/** 종목 상세의 '종목 토론' — 글쓰기 칸과 글 목록(정렬·쪽 넘기기). */
import { useState, useRef, useEffect } from "react";
import { useQuery, useMutation, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import { MessageSquare, AlertCircle, RefreshCw, ArrowUpDown } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { useAuthStore } from "@/store/authStore";
import { useNavigate, useSearchParams } from "react-router-dom";
import { 빈화면, ConfirmDialog, Button } from "@/components/ui";
import Pagination from "@/components/ui/Pagination";
import { PostCard } from "./PostCard";
import type { 글자료 } from "./types";
import { 종목글쓰기 } from "./write/StockPostForm";

export default function CommunityTab({ market, symbol }: { market: string; symbol: string }) {
  const { isLoggedIn, userId } = useAuthStore();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  /* 지울 글을 들고 있어야 확인창에 무엇을 지우는지 보여 줄 수 있다 */
  const [지울글, set지울글] = useState<any>(null);
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<"latest" | "likes">("latest");
  const 글칸 = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { setPage(1); }, [symbol, market]);

  useEffect(() => {
    const postId = searchParams.get("post");
    if (!postId) return;
    setSearchParams((prev) => { prev.delete("post"); return prev; }, { replace: true });
    navigate(`/post/${postId}`);
  }, [searchParams, setSearchParams, navigate]);

  const key = ["community", market, symbol, page, sort];

  const { data, isLoading, isFetching, isError, refetch } = useQuery({
    queryKey: key,
    queryFn: () => communityApi.getPosts(market, symbol, page, sort),
    staleTime: 120_000,
    refetchInterval: 300_000,
    placeholderData: keepPreviousData,
  });

  const posts: 글자료[] = data?.items ?? [];
  const total: number = data?.total ?? 0;
  const totalPages = Math.ceil(total / 20);

  const invalidate = () =>
    qc.invalidateQueries({ queryKey: ["community", market, symbol] });

  const likeMutation = useMutation({
    mutationFn: (postId: number) => communityApi.togglePostLike(postId),
    onMutate: async (postId) => {
      await qc.cancelQueries({ queryKey: key });
      const prev = qc.getQueryData<any>(key);
      if (prev) {
        qc.setQueryData(key, {
          ...prev,
          items: prev.items.map((p: 글자료) =>
            p.id === postId
              ? { ...p, liked: !p.liked, like_count: p.liked ? p.like_count - 1 : p.like_count + 1 }
              : p
          ),
        });
      }
      return { prev };
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.prev) qc.setQueryData(key, ctx.prev);
    },
  });

  const voteMutation = useMutation({
    mutationFn: ({ postId, optionIndex }: { postId: number; optionIndex: number }) =>
      communityApi.votePoll(postId, optionIndex),
    onSuccess: (data, { postId }) => {
      qc.setQueryData(key, (prev: any) => {
        if (!prev) return prev;
        return {
          ...prev,
          items: prev.items.map((p: 글자료) =>
            p.id === postId && p.poll
              ? { ...p, poll: { ...p.poll, counts: data.counts, total: data.total, my_vote: data.my_vote } }
              : p
          ),
        };
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (postId: number) => communityApi.deletePost(market, symbol, postId),
    onSuccess: invalidate,
  });

  return (
    <div className="flex flex-col gap-3">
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
          <button
            onClick={() => setSort((s) => (s === "latest" ? "likes" : "latest"))}
            onMouseEnter={() => {
              const nextSort = sort === "latest" ? "likes" : "latest";
              qc.prefetchQuery({ queryKey: ["community", market, symbol, page, nextSort], queryFn: () => communityApi.getPosts(market, symbol, page, nextSort), staleTime: 30_000 });
            }}
            className="flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs text-text-dim border border-border hover:border-accent-blue/40 hover:text-accent-blue transition-all"
          >
            <ArrowUpDown size={11} />
            {sort === "latest" ? "최신순" : "좋아요순"}
          </button>
          <button
            onClick={() => refetch()}
            className="p-1.5 text-text-dim hover:text-text-primary transition-colors"
            title="새로고침"
          >
            <RefreshCw size={13} />
          </button>
        </div>
      </div>

      <종목글쓰기 market={market} symbol={symbol} 글칸={글칸} 올렸다={() => { setPage(1); invalidate(); }} />

      {/* 에러 */}
      {isError && (
        <div className="flex flex-col items-center justify-center py-10 gap-3 text-text-dim">
          <AlertCircle size={32} className="opacity-30" />
          <p className="text-sm">의견을 불러올 수 없습니다</p>
          <Button onClick={() => refetch()} variant="link" className="text-xs">
            다시 시도
          </Button>
        </div>
      )}

      {/* 로딩 스켈레톤 */}
      {isLoading && !isError && (
        <div className="flex flex-col gap-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="bg-bg-card border border-border rounded-2xl p-4 animate-pulse">
              <div className="flex gap-3">
                <div className="w-6 h-6 rounded-full bg-bg-elevated" />
                <div className="flex-1 flex flex-col gap-2">
                  <div className="h-2.5 bg-bg-elevated rounded w-24" />
                  <div className="h-2 bg-bg-elevated rounded w-full" />
                  <div className="h-2 bg-bg-elevated rounded w-3/4" />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* 빈 상태 */}
      {!isLoading && !isError && posts.length === 0 && (
        <빈화면
          icon={MessageSquare}
          title="아직 의견이 없어요"
          hint="이 종목을 어떻게 보는지 남겨보세요. 첫 글이 대화의 시작이 됩니다"
          action={{
            /* 글쓰기 칸이 바로 위에 있다. 커서까지 옮겨 주면 누른 다음에
               할 일이 남지 않는다 */
            label: "첫 의견 남기기",
            onClick: () => {
              글칸.current?.scrollIntoView({ behavior: "smooth", block: "center" });
              글칸.current?.focus();
            },
          }}
        />
      )}

      {/* 게시글 목록 */}
      {!isLoading && !isError && posts.length > 0 && (
        <div className={`flex flex-col gap-2 transition-opacity duration-150 ${isFetching ? "opacity-60" : "opacity-100"}`}>
          {posts.map((post) => (
            <PostCard
              key={post.id}
              post={post}
              uid={userId ?? undefined}
              isLoggedIn={isLoggedIn}
              market={market}
              symbol={symbol}
              onDelete={(id) => set지울글(posts.find((x: any) => x.id === id) ?? null)}
              onLike={(id) => likeMutation.mutate(id)}
              onVote={(postId, optionIndex) => voteMutation.mutate({ postId, optionIndex })}
              onOpen={(p) => navigate(`/post/${p.id}`)}
            />
          ))}
        </div>
      )}

      {/* 페이지네이션 */}
      <Pagination page={page} totalPages={totalPages} onChange={setPage} numbered className="py-1" />

      {/* 브라우저 기본 confirm 을 걷어냈다. 앱 모양과 따로 놀고,
          어느 글을 지우는지 보여 줄 수 없었다 */}
      {지울글 && (
        <ConfirmDialog
          title="글을 삭제할까요?"
          message="지운 글은 되돌릴 수 없습니다. 달린 댓글도 함께 사라집니다."
          대상={(지울글.title || 지울글.body || "(내용 없음)").slice(0, 40)}
          확인글="삭제"
          진행중={deleteMutation.isPending}
          onConfirm={() => { deleteMutation.mutate(지울글.id); set지울글(null); }}
          onClose={() => set지울글(null)}
        />
      )}
    </div>
  );
}
