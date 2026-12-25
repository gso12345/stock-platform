/** 내 글 모아 보기 — 내가 쓴 글 · 좋아요한 글 · 저장한 글. 피드의 책갈피 단추와 내 프로필에서 연다. */
import { useRef, useState } from "react";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, Bookmark, Heart, PenLine, type LucideIcon } from "lucide-react";
import { communityApi } from "@/api/stocks";
import type { 내글종류 } from "@/api/community";
import 로그인필요 from "@/components/account/LoginRequired";
import 목록끝 from "@/components/community/feed/ListEnd";
import { 다음쪽, 한줄로, type 피드쪽 } from "@/components/community/feed/feedData";
import { 내글열쇠 } from "@/components/community/post/postCache";
import 글목록 from "@/components/community/post/PostList";
import { 목록뼈대 } from "@/components/community/post/PostRow";
import { UnderlineTabs, 못불러옴, 빈화면 } from "@/components/ui";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { use떠날때고름, use보던자리 } from "@/hooks/useKeptPosition";
import { useAuthStore } from "@/store/authStore";
import { 첫쪽만남기기 } from "@/utils/firstPageOnly";

const 종류들: Record<내글종류, { 탭: string; 그림: LucideIcon; 빈말: string; 도움: string; 할일: string; 길: string }> = {
  posts: { 탭: "쓴 글", 그림: PenLine, 빈말: "아직 쓴 글이 없어요", 도움: "쓴 글이 여기에 모여요", 할일: "글쓰기", 길: "/feed/write" },
  likes: { 탭: "좋아요", 그림: Heart, 빈말: "좋아요한 글이 없어요", 도움: "하트를 누른 글이 여기에 모여요", 할일: "피드 보기", 길: "/feed" },
  saved: { 탭: "저장", 그림: Bookmark, 빈말: "저장한 글이 없어요", 도움: "글 아래 책갈피를 누르면 여기에 모여요", 할일: "피드 보기", 길: "/feed" },
};
const 탭들 = (Object.keys(종류들) as 내글종류[]).map((id) => ({ id, label: 종류들[id].탭 }));

export default function MyPosts() {
  use문서제목("내 글 모아 보기");
  const { isLoggedIn } = useAuthStore();
  const navigate = useNavigate();
  const { key } = useLocation();
  const qc = useQueryClient();
  /* 고른 탭은 주소에 — 글을 열었다가 뒤로 와도 그 탭이다 */
  const [주소값, set주소값] = useSearchParams();
  const 고른탭 = 주소값.get("tab") as 내글종류 | null;
  const 종류: 내글종류 = 고른탭 && 고른탭 in 종류들 ? 고른탭 : "posts";
  const 칸 = useRef<HTMLDivElement>(null);

  const 돌아왔나 = use떠날때고름<내글종류>() !== undefined;
  useState(() => { if (!돌아왔나) 첫쪽만남기기(qc, { queryKey: 내글열쇠() }); });

  const { data, error, isFetching, refetch, fetchNextPage, hasNextPage, isFetchingNextPage, isFetchNextPageError } = useInfiniteQuery({
    queryKey: 내글열쇠(종류),
    queryFn: ({ pageParam }): Promise<피드쪽> => communityApi.getMyPosts(종류, pageParam),
    initialPageParam: 1,
    getNextPageParam: 다음쪽,
    staleTime: 60_000,
    enabled: isLoggedIn,
  });
  const 글들 = 한줄로(data);
  use보던자리(칸, 종류, 글들.length > 0);

  if (!isLoggedIn) return <로그인필요 icon={Bookmark} 글="내 글을 모아 보려면 로그인이 필요합니다" />;

  const { 그림, 빈말, 도움, 할일, 길 } = 종류들[종류];
  return (
    <div ref={칸} className="max-w-2xl mx-auto flex flex-col gap-3 pb-6">
      <div className="flex items-center gap-1 -ml-2">
        <button type="button" aria-label="뒤로"
          onClick={() => (key === "default" ? navigate("/feed", { replace: true }) : navigate(-1))}
          className="p-2 rounded-full text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
          <ArrowLeft size={20} />
        </button>
        <h1 className="text-sm font-semibold text-text-primary">내 글 모아 보기</h1>
      </div>

      <UnderlineTabs ariaLabel="내 글 종류" tabs={탭들} active={종류}
        onChange={(id) => set주소값(id === "posts" ? {} : { tab: id }, { replace: true })} />

      {글들.length > 0 ? (
        <div>
          <글목록 글들={글들} />
          <목록끝 더있나={hasNextPage} 받는중={isFetchingNextPage} 못받음={isFetchNextPageError} 더받기={fetchNextPage}
            글수={data?.pages[0]?.total ?? 글들.length} />
        </div>
      ) : error ? <못불러옴 사유={error} 다시={() => refetch()} />
        : isFetching || !data ? <목록뼈대 />
          : <빈화면 icon={그림} title={빈말} hint={도움} action={{ label: 할일, onClick: () => navigate(길) }} />}
    </div>
  );
}
