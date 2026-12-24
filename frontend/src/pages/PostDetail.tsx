/**
 * 글 상세.
 *
 * 피드를 앱처럼 다시 짜면서(사용자: "피드탭 디자인, 사용자편의성 개선하고 싶어 앱느낌 나도록") 함께 맞췄다 —
 *   · 위 띠의 '005930' 칩이 작성자 밑 종목과 겹쳐서 뺐다. 위 띠는 ← 와 ⋯ 만(수정·삭제·링크 복사·신고)
 *   · 종목은 코드 대신 이름(종목칩), 사진은 누르면 크게(사진보기), 공유는 휴대폰 공유 창(utils/share)
 *   · 깃발 아이콘·댓글마다 붙은 '신고' 글자·'수정 삭제' 글자는 ⋯ 메뉴로(글메뉴)
 *   · 댓글 입력칸을 화면 아래에 붙였다(사용자가 고른 11번). 예전에는 댓글 목록 위에 있어 댓글을 읽다가 쓰려면
 *     다시 올라가야 했고, 댓글 창(아래에서 올라오는 것)은 입력칸이 아래라 둘이 달랐다. 휴대폰은 아래 탭 바로
 *     위, 자판이 올라오면 자판 바로 위. 입력칸 옆 내 아바타도 닉네임·색·사진으로(예전에는 아이디 첫 글자 'P')
 */
import { useState, useRef } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Trash2, Pencil, Flag, Link2 } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { useAuthStore } from "@/store/authStore";
import 글메뉴, { type 메뉴항목 } from "@/components/community/PostMenu";
import 사진보기 from "@/components/community/PhotoViewer";
import 신고창, { 신고보내기 } from "@/components/community/ReportModal";
import { use확인, use알림 } from "@/hooks/useDialogs";
import { Button, 못불러옴 } from "@/components/ui";
import { 글공유, 글주소, 링크복사, 공유알림 } from "@/utils/share";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import type { 댓글자료 } from "@/components/community/types";
import { PostSkeleton } from "@/components/community/post/PostSkeleton";
import { 글작성자 } from "@/components/community/post/PostAuthor";
import { 글내용 } from "@/components/community/post/PostBody";
import { 글단추줄 } from "@/components/community/post/PostActions";
import { 글고치기, type 고친글 } from "@/components/community/post/PostEditor";
import { 댓글목록, type 댓글순서 } from "@/components/community/post/CommentList";
import { 댓글입력칸 } from "@/components/community/post/CommentBar";

export default function PostDetail() {
  const { 묻기, 화면: 확인화면 } = use확인();
  const { 보이기, 화면: 알림화면 } = use알림();
  const { postId } = useParams<{ postId: string }>();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { isLoggedIn } = useAuthStore();
  const [following, setFollowing] = useState<boolean | null>(null);
  const commentInputRef = useRef<HTMLTextAreaElement>(null);
  const [신고중, set신고중] = useState(false);
  const [크게볼사진, set크게볼사진] = useState<string | null>(null);

  const 글열쇠 = ["post", postId];
  const { data: post, isLoading: postLoading, isError: 못받음, error: 실패사유, refetch: 다시받기 } = useQuery<any>({
    queryKey: 글열쇠,
    queryFn: () => communityApi.getPost(Number(postId)),
    staleTime: 60_000,
  });

  const [commentSort, setCommentSort] = useState<댓글순서>("latest");
  const commentsKey = ["post-comments", Number(postId), commentSort];
  const { data: comments = [], isLoading: commentsLoading, refetch: refetchComments } = useQuery<댓글자료[]>({
    queryKey: commentsKey,
    queryFn: () => communityApi.getComments(Number(postId), commentSort),
    enabled: !!postId,
    staleTime: 30_000,
  });

  // post 로컬 상태 (낙관적 업데이트용)
  const [localPost, setLocalPost] = useState<any>(null);
  const activePost = localPost ?? post;
  /* 탭 제목 — 글 제목(없으면 본문 앞부분). 지운 글·못 받은 글은 '글' */
  use문서제목(activePost ? (String(activePost.title || "").trim()
    || String(activePost.body || "").replace(/\s+/g, " ").trim().slice(0, 30) || "글") : null);

  const handleLike = async () => {
    if (!isLoggedIn) { navigate("/login"); return; }
    if (!activePost) return;
    const newLiked = !activePost.liked;
    const newCount = newLiked ? activePost.like_count + 1 : activePost.like_count - 1;
    setLocalPost((p: any) => ({ ...(p ?? activePost), liked: newLiked, like_count: newCount }));
    try {
      /* 서버가 알려준 것으로 맞춘다. 먼저 뒤집어 놓은 값은 "내가 알고 있던
         상태" 를 기준으로 한 추측이고, 서버는 토글이라 그 추측이 틀리면
         반대로 움직인다 — 맞춰 놓지 않으면 다음 클릭이 또 어긋난다 */
      const r: any = await communityApi.togglePostLike(activePost.id);
      if (r && typeof r.liked === "boolean") {
        setLocalPost((p: any) => ({ ...(p ?? activePost), liked: r.liked, like_count: r.like_count ?? newCount }));
      }
    }
    catch { setLocalPost((p: any) => ({ ...(p ?? activePost), liked: !newLiked, like_count: activePost.like_count })); }
  };

  const handleVote = async (optionIndex: number) => {
    if (!isLoggedIn) { navigate("/login"); return; }
    if (!activePost?.poll) return;
    const prevPoll = activePost.poll;
    const newCounts = [...prevPoll.counts];
    if (prevPoll.my_vote !== null) newCounts[prevPoll.my_vote] = Math.max(0, newCounts[prevPoll.my_vote] - 1);
    newCounts[optionIndex] = (newCounts[optionIndex] ?? 0) + 1;
    const newTotal = prevPoll.my_vote === null ? prevPoll.total + 1 : prevPoll.total;
    setLocalPost((p: any) => ({
      ...(p ?? activePost),
      poll: { ...prevPoll, counts: newCounts, total: newTotal, my_vote: optionIndex },
    }));
    try {
      const result = await communityApi.votePoll(activePost.id, optionIndex);
      setLocalPost((p: any) => ({
        ...(p ?? activePost),
        poll: { ...prevPoll, counts: result.counts, total: result.total, my_vote: result.my_vote },
      }));
    } catch {
      setLocalPost((p: any) => ({ ...(p ?? activePost), poll: prevPoll }));
    }
  };

  const handleFollow = async () => {
    if (!isLoggedIn) { navigate("/login"); return; }
    if (!activePost) return;
    const prev = following ?? activePost.is_following ?? false;
    setFollowing(!prev);
    try {
      const result = await communityApi.toggleFollow(activePost.user_id);
      setFollowing(result.followed);
    } catch {
      setFollowing(prev);
    }
  };

  const handleShare = async () => {
    if (!activePost) return;
    const 알림 = 공유알림(await 글공유(글주소(activePost.id), activePost.title || undefined));
    if (알림) 보이기(알림.글, 알림.종류);
  };
  const handleCopy = async () => {
    if (!activePost) return;
    const 알림 = 공유알림(await 링크복사(글주소(activePost.id)));
    if (알림) 보이기(알림.글, 알림.종류);
  };

  const [isEditing, setIsEditing] = useState(false);
  const 고쳤다 = (바뀐것: 고친글) => {
    setLocalPost((p: any) => ({ ...(p ?? activePost), ...바뀐것 }));
    qc.setQueryData(글열쇠, (old: any) => old ? { ...old, ...바뀐것 } : old);
    setIsEditing(false);
  };

  const handleDelete = () => {
    if (!activePost) return;
    묻기({
      title: "글을 삭제할까요?",
      message: "지운 글은 되돌릴 수 없습니다. 달린 댓글도 함께 사라집니다.",
      대상: (activePost.title || activePost.body || "(내용 없음)").slice(0, 40),
      onConfirm: async () => {
        try {
          await communityApi.deletePost(activePost.market, activePost.symbol, activePost.id);
          navigate(-1);
        } catch { 보이기("삭제하지 못했습니다", "error"); }
      },
    });
  };

  if (postLoading) {
    /* 글 한 편의 모양을 미리 잡아 둔다. 예전에는 동그라미만 돌다가
       제목·본문·댓글이 한꺼번에 튀어나와 읽던 자리가 밀렸다 */
    return <PostSkeleton />;
  }

  /* '못 불러왔다' 와 '없는 글' 은 다르다. 아래 !activePost 는 지워진 글에도
     걸리는데, 예전에는 조회가 실패해도 똑같이 "찾을 수 없습니다" 가 떴다.
     지워진 글은 다시 눌러도 소용없지만 실패는 한 번이면 되는 일이다 */
  if (못받음) {
    return <못불러옴 사유={실패사유} 다시={() => 다시받기()} />;
  }

  if (!activePost) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] gap-3">
        <p className="text-text-muted text-sm">게시글을 찾을 수 없습니다</p>
        <Button onClick={() => navigate(-1)} variant="link" className="text-xs">돌아가기</Button>
      </div>
    );
  }

  const isFollowing = following ?? activePost.is_following ?? false;
  const 글메뉴항목: 메뉴항목[] = [
    ...(activePost.is_mine ? [{ 이름: "수정", 아이콘: Pencil, 누르면: () => setIsEditing(true) }] : []),
    { 이름: "링크 복사", 아이콘: Link2, 누르면: handleCopy },
    ...(activePost.is_mine
      ? [{ 이름: "삭제", 아이콘: Trash2, 위험: true, 누르면: handleDelete }]
      : isLoggedIn ? [{ 이름: "신고", 아이콘: Flag, 위험: true, 누르면: () => set신고중(true) }] : []),
  ];

  return (
    <>
    <div className="min-h-screen flex flex-col">
      {/* 상단 헤더 — ← 와 ⋯ 만 */}
      <div className="sticky top-0 z-20 bg-bg-card/90 backdrop-blur-md border-b border-border">
        <div className="max-w-2xl mx-auto px-3 sm:px-4 h-12 flex items-center gap-2">
          <button aria-label="뒤로" onClick={() => navigate(-1)}
            className="p-1.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors -ml-1">
            <ArrowLeft size={20} />
          </button>
          <span className="text-sm font-semibold text-text-primary truncate flex-1">게시글</span>
          <글메뉴 항목들={글메뉴항목} 이름="글 메뉴" 크기={20} className="mr-0.5" />
        </div>
      </div>

      {/* 본문 — 아래에 댓글 입력칸이 붙어 있으니 그만큼 비워 둔다 */}
      <div className="flex-1 pb-6">
        <div className="max-w-2xl mx-auto px-3 sm:px-4 py-4 sm:py-6 flex flex-col gap-5">

          <글작성자 글={activePost} isLoggedIn={isLoggedIn} 팔로잉={isFollowing} 팔로우하기={handleFollow} />

          {isEditing
            ? <글고치기 글={activePost} 닫기={() => setIsEditing(false)} 고쳤다={고쳤다} 보이기={보이기} />
            : <글내용 글={activePost} 투표하기={handleVote} 사진크게={set크게볼사진} />}

          <글단추줄 글={activePost} 좋아요={handleLike} 공유하기={handleShare}
            댓글쓰러={() => commentInputRef.current?.focus()} />

          <댓글목록 글={activePost} comments={comments} 받는중={commentsLoading}
            순서={commentSort} 순서바꾸기={setCommentSort} commentsKey={commentsKey} />
        </div>
      </div>

      <댓글입력칸 글={activePost} 입력칸={commentInputRef} commentsKey={commentsKey} 댓글다시받기={refetchComments}
        댓글수바꾸기={(수) => setLocalPost((p: any) => ({ ...(p ?? activePost), comment_count: 수 }))} />
    </div>
    {신고중 && (
      <신고창 무엇="글" 대상={(activePost.title || activePost.body || "").slice(0, 60)} 닫기={() => set신고중(false)}
        보내기={(사유) => 신고보내기(() => communityApi.reportPost(activePost.id, 사유), "글", 보이기)} />
    )}
    {크게볼사진 && <사진보기 주소={크게볼사진} 닫기={() => set크게볼사진(null)} />}
    {확인화면}
    {알림화면}
    </>
  );
}
