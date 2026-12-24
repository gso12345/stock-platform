/** 글에 붙이는 투표 — 칸이 열렸는지, 질문과 선택지. 글쓰기·종목 게시판·글 고치기가 같이 쓴다. */
import { useState } from "react";
import { POLL_OPTION_MIN_COUNT } from "@/constants/community";

const 빈선택지 = ["", ""];

export function use투표() {
  const [열림, set열림] = useState(false);
  const [질문, set질문] = useState("");
  const [선택지, set선택지] = useState<string[]>(빈선택지);

  const 적은것 = 선택지.filter((o) => o.trim());
  /** 서버에 보낼 것 — 칸이 열려 있고 질문과 선택지 두 개 이상을 적었을 때만 */
  const 보낼것 = 열림 && 질문.trim() && 적은것.length >= POLL_OPTION_MIN_COUNT
    ? { question: 질문.trim(), options: 적은것 }
    : null;

  const 비우기 = () => { set열림(false); set질문(""); set선택지(빈선택지); };

  return { 열림, set열림, 질문, set질문, 선택지, set선택지, 보낼것, 비우기 };
}
export type 투표상태 = ReturnType<typeof use투표>;
