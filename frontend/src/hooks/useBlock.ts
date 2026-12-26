/** 차단 · 차단 풀기 — 프로필과 대화방의 ⋯ , '차단한 사람' 창이 같은 일을 한다(서버 community/blocks.py · dm.py). */
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { dmApi, dm열쇠 } from "@/api/dm";
import { 그사람글빼기, 글모두다시 } from "@/components/community/post/postCache";
import type { use확인, use알림 } from "@/hooks/useDialogs";
import { 요청실패말 } from "@/utils/errors";

/** 막거나 풀면 달라지는 것 — 대화방, 서로의 팔로우, 그 사람이 남긴 알림, 그 사람의 글과 댓글 */
export function 차단뒤에(qc: QueryClient): void {
  for (const 첫칸 of [dm열쇠.차단[0], "dmThread", "userPublicProfile", "userFollowers", "userFollowing",
    "notiList", "notiPage", "notiUnread"]) qc.invalidateQueries({ queryKey: [첫칸] });
  글모두다시(qc);
}

export function use차단(
  확인묻기: ReturnType<typeof use확인>["묻기"],
  보이기: ReturnType<typeof use알림>["보이기"],
) {
  const qc = useQueryClient();
  return {
    차단하기: (번호: number, 이름: string) => 확인묻기({
      title: `${이름}님을 차단할까요?`,
      message: "이 사람의 글과 댓글이 보이지 않고, 서로 메시지를 보낼 수 없어요. 상대에게는 알리지 않아요. "
        + "메시지 목록의 '차단한 사람' 에서 풀 수 있어요.",
      확인글: "차단",
      onConfirm: async () => {
        try {
          await dmApi.block(번호);
          그사람글빼기(qc, 번호);
          차단뒤에(qc);
          보이기("차단했어요", "success");
        } catch (e) {
          보이기(요청실패말(e, "차단하지 못했어요"), "error");
        }
      },
    }),
    차단풀기: async (번호: number) => {
      try {
        await dmApi.unblock(번호);
        차단뒤에(qc);
        보이기("차단을 풀었어요", "success");
      } catch (e) {
        보이기(요청실패말(e, "차단을 풀지 못했어요"), "error");
      }
    },
  };
}
