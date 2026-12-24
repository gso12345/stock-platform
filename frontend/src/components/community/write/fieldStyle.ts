/** 투표 칸·태그 칸의 모양 — 놓이는 자리의 바탕에 따라 상자와 입력칸의 색을 서로 바꾼다. */

/** 흐린판 = 흰 카드 위에 흐린 상자(글쓰기·종목 게시판), 흰판 = 흐린 상자 안에 흰 상자(글 고치기) */
export type 바탕종류 = "흐린판" | "흰판";

export const 상자모양 = (바탕: 바탕종류) =>
  `rounded-xl p-3 flex flex-col gap-2 ${바탕 === "흐린판" ? "bg-bg-elevated" : "bg-bg-card border border-border/50"}`;

export const 입력모양 = (바탕: 바탕종류) =>
  "px-2.5 py-1.5 border border-border rounded-lg text-xs text-text-primary placeholder:text-text-dim " +
  `focus:outline-none focus:border-accent-blue/50 ${바탕 === "흐린판" ? "bg-bg-card" : "bg-bg-elevated"}`;
