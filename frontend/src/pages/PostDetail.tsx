/**
 * 글 하나와 그 댓글.
 *
 * 목록에서 눌러 왔으면 받아 둔 글을 곧바로 보여 주고(제목·본문·사진·투표), 새 값과 댓글은 뒤이어 받는다. 글의 모양과
 * 하는 일은 피드와 같은 것을 쓴다(PostRow·usePostActions). 댓글 입력칸은 화면 아래에 붙는다 — 댓글 목록 위에 두면
 * 읽다가 쓰려고 다시 올라가야 했다.
 */
import { useCallback, useEffect, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { Button, cn, 못불러옴 } from "@/components/ui";
import type { 글자료 } from "@/components/community/types";
import { 댓글입력줄 } from "@/components/community/post/CommentBar";
import { 댓글목록 } from "@/components/community/post/CommentList";
import { 글모두고치기, 글열쇠, 목록의글 } from "@/components/community/post/postCache";
import 글줄, { 글판, 목록뼈대 } from "@/components/community/post/PostRow";
import { use댓글 } from "@/components/community/post/useComments";
import { use글일 } from "@/components/community/post/usePostActions";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { 응답코드 } from "@/utils/errors";

export default function PostDetail() {
  const { postId = "" } = useParams<{ postId: string }>();
  /* 글이 바뀌면 처음부터 — 쓰다 만 댓글이나 고른 순서가 다음 글로 따라가지 않게 */
  return <글화면 key={postId} 글번호={Number(postId)} />;
}

function 글화면({ 글번호 }: { 글번호: number }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { key } = useLocation();
  /* 링크로 바로 들어왔으면 돌아갈 화면이 없다 — 피드로 */
  const 뒤로 = useCallback(
    () => (key === "default" ? navigate("/feed", { replace: true }) : navigate(-1)), [key, navigate]);

  const { data: 글, isLoading, error, refetch } = useQuery<글자료>({
    queryKey: 글열쇠(글번호),
    queryFn: () => communityApi.getPost(글번호),
    staleTime: 60_000,
    initialData: () => 목록의글(qc, 글번호),
    initialDataUpdatedAt: 0,
  });
  /* 그사이 지워졌거나 가려진 글 — 받아 둔 목록에서도 뺀다. '못 불러왔다' 와 다르다: 다시 눌러도 소용없다 */
  const 없는글 = 응답코드(error) === 404;
  useEffect(() => { if (없는글) 글모두고치기(qc, 글번호, () => null); }, [없는글, qc, 글번호]);

  /* 탭 제목 — 글 제목(없으면 본문 앞부분) */
  use문서제목(글 && !없는글 ? (글.title?.trim() || 글.body?.replace(/\s+/g, " ").trim().slice(0, 30) || "글") : null);

  /* 앞 화면에서 내려가 있던 만큼 내려간 채로 열리지 않게 */
  const 판 = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const 본문 = 판.current?.closest("main");
    if (본문) 본문.scrollTop = 0;
  }, []);

  return (
    <div ref={판} className="max-w-2xl mx-auto min-h-full flex flex-col">
      <header className="sticky top-0 z-20 -mt-3 md:-mt-5 -mx-4 classic:-mx-3 md:mx-0 classic:md:mx-0 px-2 h-12 flex items-center gap-1 bg-bg-primary/90 backdrop-blur-md">
        <button type="button" aria-label="뒤로" onClick={뒤로}
          className="p-2 rounded-full text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
          <ArrowLeft size={20} />
        </button>
        <h1 className="text-sm font-semibold text-text-primary">게시글</h1>
      </header>

      {isLoading ? <목록뼈대 줄={1} />
        : 없는글 || (!글 && !error) ? (
          <div className="flex flex-col items-center justify-center min-h-[50vh] gap-3">
            <p className="text-text-muted text-sm">게시글을 찾을 수 없습니다</p>
            <Button onClick={뒤로} variant="link" className="text-xs">돌아가기</Button>
          </div>
        )
          /* 받아 둔 글이 있으면 새로 받기에 실패해도 그대로 보여 준다 */
          : !글 ? <못불러옴 사유={error} 다시={() => refetch()} />
            : <글과댓글 글={글} 뒤로={뒤로} />}
    </div>
  );
}

function 글과댓글({ 글, 뒤로 }: { 글: 글자료; 뒤로: () => void }) {
  const { 일, 창들 } = use글일({ 지운뒤: 뒤로, 서버먼저: true });
  const 댓글 = use댓글(글.id);
  const 칸 = useRef<HTMLTextAreaElement>(null);
  return (
    <>
      <div className={cn(글판, "mb-3 lg:mb-6")}>
        <글줄 post={글} 일={일} onComments={() => 칸.current?.focus()} 통째 사진펼침 />
        <댓글목록 댓글={댓글} />
      </div>
      <div className="flex-1" />
      <댓글입력줄 일={댓글.일} 칸={칸} />
      {댓글.창들}
      {창들}
    </>
  );
}
