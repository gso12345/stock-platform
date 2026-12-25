/**
 * 커뮤니티 피드 — 위쪽 두 줄(전체·오늘 인기·팔로잉 / 시장·차례)과 글 목록.
 *
 * 앱처럼 쓰게 짰다(사용자: "피드탭 디자인, 사용자편의성 개선하고 싶어 앱느낌 나도록").
 *   · 목록은 끝에 닿기 조금 전에 다음 쪽이 저절로 붙는다(feed/ListEnd)
 *   · 보는 동안 올라온 글은 '새 글 3개' 로 알린다(feed/NewPostsButton) — 읽던 목록이 저절로 바뀌지 않는다
 *   · 글을 열었다가 뒤로 오면 고른 것도 보던 자리도 그대로다(hooks/useKeptPosition)
 *   · 글쓰기는 휴대폰에서 오른쪽 아래 둥근 단추, PC 에서 위쪽 줄의 단추
 *
 * 글 하나의 모양과 누르는 일은 community/post 에 있다 — 글 화면·종목 토론·내 글 모아 보기가 같이 쓴다.
 */
import { useEffect, useRef, useState } from "react";
import { useInfiniteQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { AlertCircle, ArrowUpDown, Bookmark, Flame, PenLine, Rss, Search, Users, X } from "lucide-react";
import 목록끝 from "@/components/community/feed/ListEnd";
import 새글단추 from "@/components/community/feed/NewPostsButton";
import { 다음쪽, 첫피드, 피드받기, 한줄로, type 고른피드 } from "@/components/community/feed/feedData";
import 글목록 from "@/components/community/post/PostList";
import { 목록뼈대 } from "@/components/community/post/PostRow";
import { UnderlineTabs, ChipTabs, 칩탭모양, cn, 빈화면, Button, type TabItem } from "@/components/ui";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { use떠날때고름, use보던자리 } from "@/hooks/useKeptPosition";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 화면미리받기 } from "@/routes/pages";
import { useAuthStore } from "@/store/authStore";
import { 첫쪽만남기기 } from "@/utils/firstPageOnly";
import { 맨위로 } from "@/utils/scrollToTop";
import { 한가할때 } from "@/utils/whenIdle";

const 피드종류: TabItem[] = [
  { id: "all",       label: "전체" },
  { id: "hot",       label: "오늘 인기" },
  { id: "following", label: "팔로잉" },
];

/** 다른 메뉴(관심종목·스크리닝·퀀트)와 같은 말 — 'KR·US' 대신 '국내·해외' */
const 시장칩: TabItem[] = [
  { id: "ALL", label: "전체" },
  { id: "KR",  label: "국내" },
  { id: "US",  label: "해외" },
  { id: "ETF", label: "ETF" },
];

export default function Feed() {
  use문서제목("피드");
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { isLoggedIn } = useAuthStore();
  const 넓음 = use넓은화면();
  const 칸 = useRef<HTMLDivElement>(null);

  const 떠날때 = use떠날때고름<고른피드>();
  const [고른, set고른] = useState<고른피드>(() => {
    if (떠날때) return 떠날때;
    첫쪽만남기기(qc, { queryKey: ["feed"] });       // 새로 들어왔다 — 맨 위부터 본다
    return 첫피드;
  });
  const { 보기, 차례, 시장, 검색어 } = 고른;
  const 바꾸기 = (바꿀것: Partial<고른피드>) => set고른((앞) => ({ ...앞, ...바꿀것 }));

  /* 검색 — 돋보기를 누를 때만 칸을 편다. 치는 동안 매 글자마다 서버를 부르면 0.15 CPU 짜리 서버가
     그대로 막힌다 — 잠깐 멈췄을 때만 보낸다. 검색어가 바뀌면 이름표가 바뀌어 1쪽부터 새로 받는다 */
  const [검색열림, set검색열림] = useState(!!떠날때?.검색어);
  const [검색입력, set검색입력] = useState(떠날때?.검색어 ?? "");
  useEffect(() => {
    const t = setTimeout(() => set고른((앞) => {
      const 새것 = 검색입력.trim();
      return 앞.검색어 === 새것 ? 앞 : { ...앞, 검색어: 새것 };
    }), 350);
    return () => clearTimeout(t);
  }, [검색입력]);
  const 검색닫기 = () => { set검색열림(false); set검색입력(""); 바꾸기({ 검색어: "" }); };

  const {
    data, dataUpdatedAt, isError, isFetching, isPlaceholderData, isRefetching, refetch,
    fetchNextPage, hasNextPage, isFetchingNextPage, isFetchNextPageError,
  } = useInfiniteQuery({ ...피드받기(고른), getNextPageParam: 다음쪽, staleTime: 120_000, placeholderData: keepPreviousData });

  const posts = 한줄로(data);
  const 없음 = posts.length === 0;
  use보던자리(칸, 고른, !없음 && !isPlaceholderData);

  /* 글 화면의 코드를 미리 — 처음 누른 글이 코드를 받는 왕복 없이 곧바로 열린다 */
  useEffect(() => 한가할때(() => 화면미리받기("/post")), []);

  /** 마우스를 올리면 그 목록의 첫 쪽을 미리 받는다(PC) */
  const 미리받기 = (바꿀것: Partial<고른피드>) => {
    if (바꿀것.보기 === "following" && !isLoggedIn) return;
    qc.prefetchInfiniteQuery({ ...피드받기({ ...고른, ...바꿀것 }), staleTime: 30_000 });
  };
  const 로그인하고 = (길: string) => navigate(isLoggedIn ? 길 : "/login");
  const 보기바꾸기 = (새보기: 고른피드["보기"]) => {
    if (새보기 === "following" && !isLoggedIn) navigate("/login");
    else 바꾸기({ 보기: 새보기 });
  };

  const 새글보기 = () => {
    맨위로(칸.current?.closest("main"));
    첫쪽만남기기(qc, { queryKey: 피드받기(고른).queryKey });
    refetch();
  };
  /* '새 글' 은 최신순으로 볼 때만 뜻이 있다 — 다른 차례에서는 맨 위에 오지 않는다 */
  const 최신순인가 = 보기 === "all" && 차례 === "latest" && !검색어 && !isPlaceholderData;
  const 맨위글 = Math.max(0, ...(data?.pages[0]?.items ?? []).map((p) => p.id));
  const 다른차례 = 차례 === "latest" ? "likes" : "latest";

  return (
    <div ref={칸} className="max-w-2xl mx-auto flex flex-col gap-3 pb-24 lg:pb-6">
      <h1 className="sr-only">피드</h1>

      {/* 위쪽 1 — 전체 | 오늘 인기 | 팔로잉 ··· 모아 보기 · 검색 (PC 는 글쓰기도) */}
      <UnderlineTabs
        ariaLabel="피드 종류"
        tabs={피드종류}
        active={보기}
        onChange={(id) => 보기바꾸기(id as 고른피드["보기"])}
        onHover={(id) => 미리받기({ 보기: id as 고른피드["보기"] })}
        끝={<>
          <button type="button" aria-label="저장한 글과 내 글" title="저장한 글과 내 글" onClick={() => 로그인하고("/feed/mine?tab=saved")}
            className="p-2 rounded-full text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
            <Bookmark size={20} />
          </button>
          <button type="button" aria-label={검색열림 ? "검색 닫기" : "검색"} aria-expanded={검색열림}
            onClick={() => (검색열림 ? 검색닫기() : set검색열림(true))}
            className={cn("p-2 rounded-full transition-colors",
              검색열림 ? "text-accent-blue bg-accent-blue/10" : "text-text-muted hover:text-text-primary hover:bg-bg-elevated")}>
            {검색열림 ? <X size={20} /> : <Search size={20} />}
          </button>
          {넓음 && (
            <Button size="sm" onClick={() => 로그인하고("/feed/write")} className="ml-1 flex items-center gap-1.5 py-1.5">
              <PenLine size={14} />글쓰기
            </Button>
          )}
        </>}
      />

      {검색열림 && (
        <div className="relative fade-in">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-text-dim pointer-events-none" />
          <input
            type="search"
            aria-label="피드 검색"
            // 검색해 둔 목록으로 돌아왔을 때는 자판을 올리지 않는다
            autoFocus={!떠날때?.검색어}
            value={검색입력}
            onChange={(e) => set검색입력(e.target.value)}
            placeholder="종목·제목·내용·태그로 검색"
            maxLength={50}
            // 브라우저가 search 칸에 따로 붙이는 지우기(×)는 감춘다 — 오른쪽의 '검색어 지우기' 와 × 가 둘이 됐다
            className="w-full pl-9 pr-9 py-2.5 bg-bg-card border border-border rounded-xl text-sm text-text-primary placeholder:text-text-dim focus:outline-none focus:border-accent-blue/50 transition-colors [&::-webkit-search-cancel-button]:hidden"
          />
          {검색입력 && (
            <button type="button" onClick={() => set검색입력("")} aria-label="검색어 지우기"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded-full text-text-dim hover:text-text-primary hover:bg-bg-elevated transition-colors">
              <X size={13} />
            </button>
          )}
        </div>
      )}

      {/* 위쪽 2 — 시장 칩 ··· 차례. 오늘 인기는 그것이 곧 차례라 단추가 없다 */}
      <div className="flex items-center gap-2">
        <ChipTabs ariaLabel="시장" tabs={시장칩} active={시장} className="flex-1 min-w-0"
          onChange={(id) => 바꾸기({ 시장: id as 고른피드["시장"] })}
          onHover={(id) => 미리받기({ 시장: id as 고른피드["시장"] })} />
        {보기 !== "hot" && (
          <button type="button" onClick={() => 바꾸기({ 차례: 다른차례 })} onMouseEnter={() => 미리받기({ 차례: 다른차례 })}
            aria-label={`정렬 바꾸기 — 지금 ${차례 === "latest" ? "최신순" : "좋아요순"}`}
            className={cn(칩탭모양(false), "flex-shrink-0")}>
            <ArrowUpDown size={13} />
            {차례 === "latest" ? "최신순" : "좋아요순"}
          </button>
        )}
      </div>

      {최신순인가 && !없음 && (
        <새글단추 맨위글={맨위글} 시장={시장 === "ALL" ? undefined : 시장} 받은때={dataUpdatedAt} 보기={새글보기} 받는중={isRefetching} />
      )}

      {!없음 ? (
        /* 뒤에서 새로 받다가 실패해도 받아 둔 글은 그대로 보여 준다 */
        <div>
          <글목록 글들={posts} 흐리게={isPlaceholderData} />
          <목록끝 더있나={hasNextPage} 받는중={isFetchingNextPage} 못받음={isFetchNextPageError} 더받기={fetchNextPage}
            글수={data?.pages[0]?.total ?? posts.length} />
        </div>
      ) : isError ? (
        <div className="flex flex-col items-center justify-center py-14 gap-3 text-text-dim">
          <AlertCircle size={32} className="opacity-30" />
          <p className="text-sm">피드를 불러올 수 없습니다</p>
          <Button onClick={() => refetch()} variant="link" className="text-xs">다시 시도</Button>
        </div>
      ) : isFetching || !data ? (
        <목록뼈대 />
      ) : 검색어 ? (
        /* 찾던 것이 없는 것이지 피드가 빈 것이 아니다 — "첫 글을 남겨보세요" 를 내밀지 않는다 */
        <빈화면 icon={Search} title={`"${검색어}" 에 대한 글이 없어요`}
          hint="종목코드나 종목명으로도 찾을 수 있어요. 시장 칩이 골라져 있으면 '전체' 로 풀어보세요"
          action={{ label: "검색 지우기", onClick: () => set검색입력("") }} />
      ) : 보기 === "hot" ? (
        <빈화면 icon={Flame} title="오늘 인기 글이 아직 없어요" hint="하루 안에 쓴 글 가운데 좋아요나 댓글이 많은 글이 모여요"
          action={{ label: "전체 피드 보기", onClick: () => 보기바꾸기("all") }} />
      ) : 보기 === "following" ? (
        /* 전체에는 글이 있으니 바로 읽을 것이 생기고, 마음에 드는 사람을 그 자리에서 팔로우하면 이 화면이 채워진다 */
        <빈화면 icon={Users} title="아직 팔로우한 사람의 글이 없어요"
          hint="전체 피드에서 마음에 드는 글을 쓴 사람을 팔로우하면 여기에 모여요"
          action={{ label: "전체 피드 보기", onClick: () => 보기바꾸기("all") }} />
      ) : (
        <빈화면 icon={Rss} title="아직 게시글이 없어요"
          hint="첫 글을 남겨보세요. 종목을 함께 붙이면 다른 사람이 찾아보기 좋아요"
          action={{ label: "첫 글 쓰기", onClick: () => 로그인하고("/feed/write") }} />
      )}

      {/* 글쓰기 — 휴대폰은 오른쪽 아래 둥근 단추(아래 탭 바로 위). 스크롤해도 늘 그 자리에 있다 */}
      {!넓음 && (
        <button type="button" aria-label="글쓰기" onClick={() => 로그인하고("/feed/write")}
          className="fixed right-4 z-30 w-14 h-14 rounded-full bg-accent-blue text-white shadow-float flex items-center justify-center active:scale-95 transition-transform"
          style={{ bottom: "calc(3.5rem + env(safe-area-inset-bottom) + 1rem)" }}>
          <PenLine size={22} />
        </button>
      )}
    </div>
  );
}
