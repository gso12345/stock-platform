/**
 * 글에 하는 일 — 좋아요 · 저장 · 투표 · 팔로우 · 고치기 · 지우기 · 신고 · 공유 · 링크 복사 · 사진 크게 보기.
 *
 * 피드·글 상세·댓글 창·종목 토론·내 글 모아 보기가 이 훅 하나를 쓴다. 화면마다 따로 있을 때는 한 곳에서 누른 좋아요가
 * 다른 화면에 안 보이거나, 화면마다 실패했을 때 하는 일이 달랐다.
 *
 *   · 누른 즉시 받아 둔 모든 자리에서 바뀌고(postCache 의 글모두고치기), 서버가 답한 값으로 맞춘다. 실패하면 되돌리고 알린다
 *   · 돌려주는 '일' 은 늘 같은 객체다 — 글 줄(PostRow)이 memo 라, 매번 새로 만들면 글 수십 개가 다시 그려진다
 *   · '창들' 은 이 일들이 여는 창(확인·신고·사진·고치기)과 알림이다. 화면 끝에 한 번 그려 둔다
 */
import { lazy, Suspense, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { communityApi } from "@/api/stocks";
import 사진보기 from "@/components/community/PhotoViewer";
import 신고창, { 신고보내기 } from "@/components/community/ReportModal";
import { 종목이름 } from "@/components/community/StockChips";
import { use확인, use알림 } from "@/hooks/useDialogs";
import { useAuthStore } from "@/store/authStore";
import { 요청실패말, 응답코드 } from "@/utils/errors";
import { 켜고끄기 } from "@/utils/lastPress";
import { 글공유, 글주소, 링크복사, 공유알림 } from "@/utils/share";
import type { 글자료 } from "../types";
import { 글모두고치기, 내글열쇠, 받던것멈추기, 받아둔글, 글열쇠 } from "./postCache";

/* 고치기 창은 누를 때 받는다 — 사진·투표·태그 칸까지 딸려 와, 피드가 처음 받는 양을 키우지 않게 */
const 글고치기창 = lazy(() => import("./PostEditor"));

/** 확인창·신고 창에 보여 줄 한 줄. 제목이 없으면 본문 앞머리 */
export function 글요약(p: { title?: string; body?: string }): string {
  const t = (p.title || p.body || "").replace(/\s+/g, " ").trim();
  return t.length > 40 ? t.slice(0, 40) + "…" : (t || "(내용 없음)");
}

export interface 글일 {
  좋아요: (글: 글자료) => void;
  저장: (글: 글자료) => void;
  투표: (글: 글자료, 몇번째: number) => void;
  팔로우: (글: 글자료) => void;
  고치기: (글: 글자료) => void;
  지우기: (글: 글자료) => void;
  신고: (글: 글자료) => void;
  공유: (글: 글자료) => void;
  복사: (글: 글자료) => void;
  사진: (주소들: string[], 몇번째: number) => void;
}

export function use글일({ 지운뒤, 서버먼저 = false }: {
  /** 글이 목록에서 빠진 뒤 화면이 할 일 — 열어 둔 댓글 창을 닫거나, 글 화면이면 뒤로 간다 */
  지운뒤?: (id: number) => void;
  /** 글 화면 — 서버가 지운 뒤에 떠난다(실패하면 그 자리에서 알린다). 목록은 먼저 빼고 서버가 뒤따른다 */
  서버먼저?: boolean;
} = {}) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { isLoggedIn: 로그인 } = useAuthStore();
  const { 묻기, 화면: 확인화면 } = use확인();
  const { 보이기, 화면: 알림화면 } = use알림();
  const [신고할글, set신고할글] = useState<글자료 | null>(null);
  const [고칠글, set고칠글] = useState<글자료 | null>(null);
  const [사진, set사진] = useState<{ 주소들: string[]; 몇번째: number } | null>(null);
  const 지운뒤에 = useRef(지운뒤);
  지운뒤에.current = 지운뒤;

  const 일 = useMemo<글일>(() => {
    const 로그인뒤 = <A extends unknown[]>(할일: (...a: A) => unknown) => (...a: A) => {
      if (로그인) void 할일(...a);
      else navigate("/login");
    };
    const 실패 = (e: unknown, 말: string) => 보이기(요청실패말(e, 말), "error");
    /** 내 글 모아 보기는 다음에 열 때 새로 받게만 해 둔다 — 지금 보고 있는 목록에서 줄이 갑자기 사라지지 않게 */
    const 내글다시 = (종류: string) => qc.invalidateQueries({ queryKey: 내글열쇠(종류), refetchType: "none" });

    const 좋아요 = async (글: 글자료) => {
      const 다시받기 = await 받던것멈추기(qc, 글.id);
      const { liked, like_count } = 받아둔글(qc, 글.id) ?? 글;
      try {
        await 켜고끄기(`like:${글.id}`, !liked, {
          앞: { liked, like_count },
          뒤: { liked: !liked, like_count: Math.max(0, like_count + (liked ? -1 : 1)) },
          보내기: async (켜기) => {
            const r = await communityApi.togglePostLike(글.id, 켜기);
            return typeof r?.liked === "boolean" ? { liked: r.liked, like_count: r.like_count } : null;
          },
          두기: (값) => { 글모두고치기(qc, 글.id, (p) => ({ ...p, ...값 })); },
        });
        내글다시("likes");
      } catch (e) {
        실패(e, "좋아요를 누르지 못했어요");
      } finally {
        다시받기();
      }
    };

    const 저장 = async (글: 글자료) => {
      const 앞 = !!(받아둔글(qc, 글.id) ?? 글).saved;
      try {
        await 켜고끄기(`save:${글.id}`, !앞, {
          앞, 뒤: !앞,
          보내기: async (켜기) => {
            const r = await communityApi.savePost(글.id, 켜기);
            return typeof r?.saved === "boolean" ? r.saved : null;
          },
          두기: (saved) => { 글모두고치기(qc, 글.id, (p) => ({ ...p, saved })); },
        });
        내글다시("saved");
      } catch (e) {
        실패(e, "저장하지 못했어요");
      }
    };

    const 투표 = async (글: 글자료, 몇번째: number) => {
      const 앞 = (받아둔글(qc, 글.id) ?? 글).poll;
      if (!앞 || 앞.my_vote === 몇번째) return;
      const counts = 앞.options.map((_, i) => (앞.counts[i] ?? 0) + (i === 몇번째 ? 1 : 0) - (i === 앞.my_vote ? 1 : 0));
      글모두고치기(qc, 글.id, (p) => (p.poll
        ? { ...p, poll: { ...p.poll, counts, total: 앞.my_vote === null ? 앞.total + 1 : 앞.total, my_vote: 몇번째 } } : p));
      try {
        const r = await communityApi.votePoll(글.id, 몇번째);
        글모두고치기(qc, 글.id, (p) => (p.poll
          ? { ...p, poll: { ...p.poll, counts: r.counts, total: r.total, my_vote: r.my_vote } } : p));
      } catch (e) {
        글모두고치기(qc, 글.id, (p) => (p.poll ? { ...p, poll: 앞 } : p));
        실패(e, "투표하지 못했어요");
      }
    };

    const 팔로우 = async (글: 글자료) => {
      const 앞 = !!(받아둔글(qc, 글.id) ?? 글).is_following;
      const 두기 = (켜짐: boolean) =>
        글모두고치기(qc, 글.id, (p) => (p.is_following === undefined ? p : { ...p, is_following: 켜짐 }));
      두기(!앞);
      try {
        const r = await communityApi.toggleFollow(글.user_id);
        두기(typeof r?.followed === "boolean" ? r.followed : !앞);
        qc.invalidateQueries({ queryKey: ["userPublicProfile", 글.user_id] });
        // 팔로잉 피드가 달라졌다 — 다음에 열 때 새로 받는다
        qc.invalidateQueries({ queryKey: ["feed"], predicate: (q) => q.queryKey[3] === "following", refetchType: "none" });
      } catch (e) {
        두기(앞);
        실패(e, "팔로우하지 못했어요");
      }
    };

    const 지우기 = (글: 글자료) => 묻기({
      title: "글을 삭제할까요?",
      message: "지운 글은 되돌릴 수 없습니다. 달린 댓글도 함께 사라집니다.",
      대상: `${종목이름(글.name, 글.symbol)} · ${글요약(글)}`,
      onConfirm: async () => {
        /* 다른 기기에서 이미 지운 글(404)은 지워진 것이다 — '못 지웠어요' 라며 되살리지 않는다 */
        const 보내기 = () => communityApi.deletePost(글.market, 글.symbol, 글.id)
          .catch((e) => { if (응답코드(e) !== 404) throw e; });
        const 빼기 = () => {
          const 되돌리기 = 글모두고치기(qc, 글.id, () => null);
          qc.invalidateQueries({ queryKey: 글열쇠(글.id), refetchType: "none" });
          지운뒤에.current?.(글.id);
          return 되돌리기;
        };
        if (서버먼저) {
          try {
            await 보내기();
          } catch (e) {
            실패(e, "글을 지우지 못했어요");
            return;
          }
          빼기();
          return;
        }
        // 목록에서는 먼저 뺀다 — 서버를 기다리는 동안 지운 글이 그대로 남아 있지 않게
        const 되돌리기 = 빼기();
        보내기().catch((e) => { 되돌리기(); 실패(e, "글을 지우지 못했어요"); });
      },
    });

    const 알리기 = (결과: Awaited<ReturnType<typeof 글공유>>) => {
      const 알림 = 공유알림(결과);
      if (알림) 보이기(알림.글, 알림.종류);
    };
    return {
      좋아요: 로그인뒤(좋아요),
      저장: 로그인뒤(저장),
      투표: 로그인뒤(투표),
      팔로우: 로그인뒤(팔로우),
      신고: 로그인뒤(set신고할글),
      고치기: set고칠글,
      지우기,
      공유: async (글) => 알리기(await 글공유(글주소(글.id), 글.title || `${종목이름(글.name, 글.symbol)} 이야기`)),
      복사: async (글) => 알리기(await 링크복사(글주소(글.id))),
      사진: (주소들, 몇번째) => set사진({ 주소들, 몇번째 }),
    };
  }, [qc, navigate, 로그인, 서버먼저, 묻기, 보이기]);

  const 창들 = (
    <>
      {확인화면}
      {신고할글 && (
        <신고창 무엇="글" 대상={글요약(신고할글)} 닫기={() => set신고할글(null)}
          보내기={(사유) => 신고보내기(() => communityApi.reportPost(신고할글.id, 사유), "글", 보이기)} />
      )}
      {사진 && <사진보기 주소들={사진.주소들} 처음={사진.몇번째} 닫기={() => set사진(null)} />}
      {고칠글 && (
        <Suspense fallback={null}>
          <글고치기창 글={고칠글} 닫기={() => set고칠글(null)} 고쳤다={(새글) => {
            // 서버가 고친 글을 목록과 같은 모양으로 준다 — 받아 둔 자리마다 바꿔 끼운다
            글모두고치기(qc, 새글.id, (p) => ({ ...p, ...새글 }));
            set고칠글(null);
            보이기("고쳤어요", "success");
          }} />
        </Suspense>
      )}
      {알림화면}
    </>
  );
  return { 일, 창들, 창열림: !!(확인화면 || 신고할글 || 사진 || 고칠글) };
}
