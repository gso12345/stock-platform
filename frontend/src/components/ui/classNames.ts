/** 클래스 이름 — 합치기(cn)와 입력칸이 같이 쓰는 모양. */
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** 클래스 이름 합치기 — 조건부 이름을 받고, 겹치는 Tailwind 이름은 뒤의 것만 남긴다 */
export function cn(...i: ClassValue[]) { return twMerge(clsx(i)); }

/* ── 폼 입력창 공통 스타일 ──
   내 자산·관심종목의 각 모달이 동일한 문자열을 복사해 쓰던 것을 상수화 */
export const INPUT_CLASS =
  "w-full bg-bg-primary border border-border rounded-lg px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent-blue transition-colors";
