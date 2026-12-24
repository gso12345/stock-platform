/** 카드와 화면 안 묶음의 제목. */
import React from "react";
import { cn } from "./classNames";

export function Card({ children, className, onClick, ariaLabel }: {
  children: React.ReactNode; className?: string; onClick?: () => void; ariaLabel?: string;
}) {
  /* onClick 이 있으면 버튼처럼 동작해야 한다.
     예전에는 그냥 <div onClick> 이라 마우스로만 누를 수 있었다 — 대시보드의
     지수 카드를 키보드로는 열 수 없었고, 스크린리더는 누를 수 있는지조차
     알 수 없었다. Card 는 거의 모든 화면이 쓰므로 여기서 고치면 함께 좋아진다. */
  const clickable = typeof onClick === "function";
  return (
    <div
      onClick={onClick}
      role={clickable ? "button" : undefined}
      tabIndex={clickable ? 0 : undefined}
      aria-label={clickable ? ariaLabel : undefined}
      onKeyDown={clickable ? (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onClick!(); }
      } : undefined}
      className={cn(
        "bg-bg-card border border-border rounded-xl",
        !className?.includes("p-0") && "p-4",
        clickable && "cursor-pointer hover:border-accent-blue/40 transition-colors " +
          "focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-blue/60",
        className,
      )}
    >{children}</div>
  );
}

/** 화면 안 묶음(지수·환율·재무 …)의 제목 — 종목 상세·퀀트·대시보드가 같은 모양을 쓴다. 예전엔 대시보드만
 *  9.6px 흐린 대문자, 스크리닝은 또 다른 모양이었다(점검). 화면의 제목 차례에 맞춰 h2·h3 를 고른다 */
export function SectionTitle({ children, as = "h3", className }: {
  children: React.ReactNode;
  as?: "h2" | "h3";
  className?: string;
}) {
  const Tag = as;
  /* 새 디자인(A. 맑음) — 흐린 작은 대문자 대신 진하고 큰 제목(카드 위 '거래대금 상위' 처럼). 내용보다 제목이 먼저 읽힌다 */
  return <Tag className={cn("text-lg font-bold tracking-tight text-text-primary mb-2",
    "classic:text-sm classic:text-text-muted classic:uppercase classic:tracking-widest", className)}>{children}</Tag>;
}
