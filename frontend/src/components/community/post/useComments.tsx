/**
 * 글 하나의 댓글 — 받기와 하는 일(쓰기·고치기·지우기·좋아요·신고).
 *
 * 글 화면과 댓글 창이 같은 자료와 같은 일을 쓴다. 따로 둘 때는 창에서 쓴 댓글이 글 화면에 한참 안 보였고, 고치기와
 * 인기순은 한쪽에만 있었다. 글의 댓글 수는 여기서 받아 둔 모든 자리(피드·종목 토론·글)에 함께 맞춘다.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { communityApi } from "@/api/stocks";
import 신고창, { 신고보내기 } from "@/components/community/ReportModal";
import { use확인, use알림 } from "@/hooks/useDialogs";
import { useMyProfile } from "@/hooks/useMyProfile";
import { useAuthStore } from "@/store/authStore";
import { 요청실패말 } from "@/utils/errors";
import { 켜고끄기 } from "@/utils/lastPress";
import type { 댓글자료 } from "../types";
import { 글모두고치기 } from "./postCache";

export const 댓글열쇠 = (글번호: number | string) => ["post-comments", Number(글번호)];

/** 답글까지 센 수 */
export const 댓글수 = (목록: readonly 댓글자료[]) => 목록.reduce((수, c) => 수 + 1 + c.replies.length, 0);

const 댓글찾기 = (목록: readonly 댓글자료[] | undefined, id: number) =>
  목록?.flatMap((c) => [c, ...c.replies]).find((c) => c.id === id);

/** 댓글(답글 포함) 하나를 고친다. 바꾸기가 null 을 주면 뺀다 */
export function 댓글고치기(목록: 댓글자료[], id: number, 바꾸기: (c: 댓글자료) => 댓글자료 | null): 댓글자료[] {
  return 목록.flatMap((c) => {
    if (c.id === id) return 바꾸기(c) ?? [];
    return c.replies.some((r) => r.id === id) ? { ...c, replies: 댓글고치기(c.replies, id, 바꾸기) } : c;
  });
}

/** 댓글 하나를 맨 끝에 넣는다 — 답글이면 그 댓글 아래에. 이미 있으면 그대로 둔다 */
export function 댓글넣기(목록: 댓글자료[], 새것: 댓글자료): 댓글자료[] {
  if (목록.some((c) => c.id === 새것.id || c.replies.some((r) => r.id === 새것.id))) return 목록;
  if (새것.parent_id === null) return [...목록, 새것];
  return 목록.map((c) => (c.id === 새것.parent_id ? { ...c, replies: [...c.replies, 새것] } : c));
}

export interface 댓글일 {
  /** 답할댓글 — 그 댓글(답글이어도 된다)에 단다. 실패하면 던진다: 쓴 글은 입력칸이 되살린다 */
  쓰기: (글: string, 답할댓글?: 댓글자료) => Promise<void>;
  고치기: (댓글: 댓글자료, 글: string) => Promise<void>;
  지우기: (댓글: 댓글자료) => void;
  좋아요: (댓글: 댓글자료) => void;
  신고: (댓글: 댓글자료) => void;
}

const 빈목록: 댓글자료[] = [];

export function use댓글(글번호: number) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { isLoggedIn } = useAuthStore();
  const { 묻기, 화면: 확인화면 } = use확인();
  const { 보이기, 화면: 알림화면 } = use알림();
  const [신고할댓글, set신고할댓글] = useState<댓글자료 | null>(null);
  const 프로필 = useMyProfile();
  const 나 = useRef(프로필);
  나.current = 프로필;

  const { data, isLoading, isFetching, isError, error, refetch } = useQuery<댓글자료[]>({
    queryKey: 댓글열쇠(글번호),
    queryFn: () => communityApi.getComments(글번호),
    staleTime: 30_000,
  });

  /* 실제로 보이는 댓글 수를 글에도 맞춘다 — 창을 닫고 돌아갔는데 숫자가 그대로면 안 달린 줄 안다.
     새로 받는 중이면 기다린다(들고 있던 옛 목록의 수로 한 번 줄었다 늘었다 하지 않게) */
  useEffect(() => {
    if (!data || isFetching) return;
    const 수 = 댓글수(data);
    글모두고치기(qc, 글번호, (p) => (p.comment_count === 수 ? p : { ...p, comment_count: 수 }));
  }, [qc, 글번호, data, isFetching]);

  const 일 = useMemo<댓글일>(() => {
    const 열쇠 = 댓글열쇠(글번호);
    const 바꾸기 = (고치기: (목록: 댓글자료[]) => 댓글자료[]) =>
      qc.setQueryData<댓글자료[]>(열쇠, (앞) => 고치기(앞 ?? []));
    const 하나 = (id: number, 고치기: (c: 댓글자료) => 댓글자료 | null) => 바꾸기((목록) => 댓글고치기(목록, id, 고치기));

    return {
      쓰기: async (글, 답할댓글) => {
        // 뒤늦게 온 옛 목록이 방금 쓴 댓글을 지우지 않게. 처음 받는 중이면 멈추지 않는다 — 남의 댓글까지 안 보이게 된다
        if (qc.getQueryData(열쇠)) await qc.cancelQueries({ queryKey: 열쇠 });
        const 임시번호 = -Date.now();
        const { userId, displayName, avatarColor, avatarUrl } = 나.current;
        바꾸기((목록) => 댓글넣기(목록, {
          id: 임시번호, parent_id: 답할댓글 ? 답할댓글.parent_id ?? 답할댓글.id : null,
          user_id: userId ?? 0, username: displayName, avatar_color: avatarColor, avatar_url: avatarUrl,
          content: 글, like_count: 0, liked: false, is_mine: true, created_at: new Date().toISOString(), replies: [],
        }));
        try {
          const 받은것: 댓글자료 = await communityApi.createComment(글번호, 글, 답할댓글?.id);
          하나(임시번호, () => null);
          if (typeof 받은것?.id === "number") 바꾸기((목록) => 댓글넣기(목록, { ...받은것, replies: 받은것.replies ?? [] }));
          // 그사이 남이 단 댓글은 다음에 열 때 받는다 — 쓸 때마다 목록을 통째로 다시 받지 않는다
          qc.invalidateQueries({ queryKey: 열쇠, refetchType: typeof 받은것?.id === "number" ? "none" : "active" });
        } catch (e) {
          하나(임시번호, () => null);
          throw e;
        }
      },

      고치기: async (댓글, 글) => {
        await communityApi.updateComment(댓글.id, 글);
        하나(댓글.id, (c) => ({ ...c, content: 글 }));
      },

      지우기: (댓글) => {
        const 무엇 = 댓글.parent_id === null ? "댓글" : "답글";
        묻기({
          title: `${무엇}을 삭제할까요?`,
          message: `지운 ${무엇}은 되돌릴 수 없습니다.${무엇 === "댓글" ? " 달린 답글도 함께 사라집니다." : ""}`,
          대상: 댓글.content.slice(0, 40),
          onConfirm: async () => {
            try {
              await communityApi.deleteComment(댓글.id);
              하나(댓글.id, () => null);
            } catch (e) {
              보이기(요청실패말(e, `${무엇}을 지우지 못했어요`), "error");
            }
          },
        });
      },

      좋아요: async (댓글) => {
        if (!isLoggedIn) { navigate("/login"); return; }
        const { id, liked, like_count } = 댓글찾기(qc.getQueryData(열쇠), 댓글.id) ?? 댓글;
        try {
          await 켜고끄기(`comment:${id}`, !liked, {
            앞: { liked, like_count },
            뒤: { liked: !liked, like_count: Math.max(0, like_count + (liked ? -1 : 1)) },
            보내기: async (켜기) => {
              const r = await communityApi.toggleCommentLike(id, 켜기);
              return typeof r?.liked === "boolean" ? { liked: r.liked, like_count: r.like_count } : null;
            },
            두기: (값) => { 하나(id, (c) => ({ ...c, ...값 })); },
          });
        } catch (e) {
          보이기(요청실패말(e, "좋아요를 누르지 못했어요"), "error");
        }
      },

      신고: set신고할댓글,
    };
  }, [qc, navigate, isLoggedIn, 글번호, 묻기, 보이기]);

  const 창들 = (
    <>
      {신고할댓글 && (
        <신고창 무엇="댓글" 대상={신고할댓글.content.slice(0, 60)} 닫기={() => set신고할댓글(null)}
          보내기={(사유) => 신고보내기(() => communityApi.reportComment(신고할댓글.id, 사유), "댓글", 보이기)} />
      )}
      {확인화면}
      {알림화면}
    </>
  );

  return {
    목록: data ?? 빈목록, 받는중: isLoading, 못받음: isError && !data ? error : null, 다시: refetch,
    일, 창들, 창열림: !!(확인화면 || 신고할댓글),
  };
}
