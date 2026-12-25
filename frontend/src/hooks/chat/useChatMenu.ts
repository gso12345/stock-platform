/** 대화방 위 ⋯ — 프로필 · 차단(풀기) · 나가기. */
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Ban, LogOut, User, UserX } from "lucide-react";
import { dmApi, dm열쇠, type 대화방 } from "@/api/dm";
import type { 메뉴항목 } from "@/components/community/PostMenu";
import type { use확인, use알림 } from "@/hooks/useDialogs";
import { use차단 } from "@/hooks/useBlock";
import { 초안쓰기 } from "@/utils/chatDraft";

export function use대화방메뉴(
  방번호: number, 방: 대화방 | undefined,
  확인묻기: ReturnType<typeof use확인>["묻기"],
  보이기: ReturnType<typeof use알림>["보이기"],
) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const 상대 = 방?.other;
  const { 차단하기, 차단풀기 } = use차단(확인묻기, 보이기);
  const 상대풀기 = async () => { if (상대?.id) await 차단풀기(상대.id); };

  const 나가기 = () => 확인묻기({
    title: "대화방을 나갈까요?",
    message: "지금까지 나눈 메시지가 내 목록에서 사라져요. 상대에게는 그대로 남고, 새 메시지가 오면 다시 보여요.",
    확인글: "나가기",
    onConfirm: async () => {
      try {
        await dmApi.leave(방번호);
        초안쓰기(방번호, "");   // 나간 방에 쓰던 글은 남길 곳이 없다
        qc.invalidateQueries({ queryKey: dm열쇠.목록 });
        qc.invalidateQueries({ queryKey: dm열쇠.안읽음 });
        navigate("/messages", { replace: true });
      } catch {
        보이기("나가지 못했어요", "error");
      }
    },
  });

  const 메뉴: 메뉴항목[] = 방 ? [
    ...(상대?.active && 상대.id ? [{ 이름: "프로필 보기", 아이콘: User, 누르면: () => navigate(`/profile/${상대.id}`) }] : []),
    ...(상대?.id ? [방.i_blocked
      ? { 이름: "차단 풀기", 아이콘: UserX, 누르면: () => void 상대풀기() }
      : { 이름: "차단하기", 아이콘: Ban, 위험: true, 누르면: () => 차단하기(상대.id!, 상대.name) }] : []),
    { 이름: "대화방 나가기", 아이콘: LogOut, 위험: true, 누르면: 나가기 },
  ] : [];

  return { 메뉴, 차단풀기: 상대풀기 };
}
