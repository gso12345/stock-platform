/**
 * 글 목록 — 글 줄들과 거기서 여는 창(댓글·확인·신고·사진·고치기)을 함께. 피드 · 종목 토론 · 내 글 모아 보기가 쓴다.
 *
 * 글을 누르면 그 글의 화면으로, 댓글 단추를 누르면 그 자리에서 댓글 창으로.
 */
import { useCallback, useState } from "react";
import { useNavigate } from "react-router-dom";
import { cn } from "@/components/ui";
import type { 글자료 } from "../types";
import 댓글창 from "./CommentPopup";
import 글줄, { 글판 } from "./PostRow";
import { use글일 } from "./usePostActions";

export default function 글목록({ 글들, 흐리게 = false, 종목숨김 }: {
  글들: 글자료[];
  /** 다른 목록으로 바꿔 앞 목록을 잠깐 보여 주는 동안만. 같은 목록을 뒤에서 새로 받을 때까지 흐리면 다 받은 글이
   *  '불러오는 중' 처럼 보인다 */
  흐리게?: boolean;
  /** 그 종목의 화면에서는 종목 이름을 되풀이하지 않는다 */
  종목숨김?: boolean;
}) {
  const navigate = useNavigate();
  const [누른글, set누른글] = useState<글자료 | null>(null);
  const { 일, 창들, 창열림 } = use글일({
    지운뒤: useCallback((id: number) => set누른글((앞) => (앞?.id === id ? null : 앞)), []),
  });
  const 열기 = useCallback((글: 글자료) => navigate(`/post/${글.id}`), [navigate]);
  /* 목록의 지금 값을 쓴다 — 창에서 누른 좋아요·투표가 곧바로 보이게. 뒤에서 목록이 바뀌어 그 글이 빠졌어도 창은 둔다 */
  const 댓글볼글 = 누른글 && (글들.find((p) => p.id === 누른글.id) ?? 누른글);

  return (
    <>
      <div className={cn(글판, "transition-opacity duration-150", 흐리게 ? "opacity-60" : "opacity-100")}>
        {글들.map((글) => (
          <글줄 key={글.id} post={글} 일={일} onOpen={열기} onComments={set누른글} 종목숨김={종목숨김} />
        ))}
      </div>
      {댓글볼글 && <댓글창 글={댓글볼글} 일={일} 위에창={창열림} 닫기={() => set누른글(null)} />}
      {창들}
    </>
  );
}
