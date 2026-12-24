/** 말풍선을 눌러 하는 일 — 복사 · 삭제(내 것) · 못 보낸 것 버리기 · 신고(받은 것). */
import { useState, type Dispatch, type SetStateAction } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { dmApi, dm열쇠 } from "@/api/dm";
import type { use확인, use알림 } from "@/hooks/useDialogs";
import type { 표시메시지 } from "@/utils/chatTime";

export function use말풍선할일(
  set메시지들: Dispatch<SetStateAction<표시메시지[]>>,
  확인묻기: ReturnType<typeof use확인>["묻기"],
  보이기: ReturnType<typeof use알림>["보이기"],
) {
  const qc = useQueryClient();
  /** 할 일을 펼친 말풍선 */
  const [고른것, set고른것] = useState<string | null>(null);
  const [신고할, set신고할] = useState<표시메시지 | null>(null);

  const 복사 = async (m: 표시메시지) => {
    set고른것(null);
    try {
      await navigator.clipboard.writeText(m.body ?? "");
      보이기("복사했어요", "success");
    } catch {
      보이기("복사하지 못했어요", "error");
    }
  };

  const 지우기 = (m: 표시메시지) => 확인묻기({
    title: "메시지를 지울까요?",
    message: "상대 화면에서도 '삭제된 메시지예요' 로 바뀌어요.",
    대상: (m.body ?? "").slice(0, 60),
    확인글: "삭제",
    onConfirm: async () => {
      try {
        await dmApi.deleteMessage(m.id);
        set메시지들((v) => v.map((x) => (x.id === m.id ? { ...x, deleted: true, body: null } : x)));
        set고른것(null);
        qc.invalidateQueries({ queryKey: dm열쇠.목록 });
      } catch {
        보이기("지우지 못했어요", "error");
      }
    },
  });

  const 버리기 = (m: 표시메시지) => {
    set메시지들((v) => v.filter((x) => x.임시 !== m.임시));
    set고른것(null);
  };

  return { 고른것, set고른것, 신고할, set신고할, 복사, 지우기, 버리기 };
}

export type 말풍선할일 = ReturnType<typeof use말풍선할일>;
