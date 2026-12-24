/** 단추 — 글자 단추(Button), 지우기 단추, 여럿 중 하나를 고르는 칩. */
import React from "react";
import { Trash2 } from "lucide-react";
import { cn } from "./classNames";

/** 눌러서 무언가를 하는 버튼.
 *
 *  화면에 <button> 이 407곳인데 이걸 쓰는 곳은 16곳뿐이었다(4%).
 *  나머지는 각자 padding·radius·색·disabled 를 다시 썼고, 그래서
 *  같은 뜻의 버튼이 화면마다 조금씩 다르게 생겼다.
 *
 *  다 옮기지는 않는다. 407곳 중
 *    166곳  글자+패딩+둥글기 — 여기가 이 부품이 맡을 자리
 *    126곳  아이콘만 — 모양이 완전히 다르다(정사각 패딩)
 *    106곳  맨 글자 링크형 — 패딩도 배경도 없다
 *      9곳  알약/탭 — 공용 Tabs 가 따로 있다
 *  각각 다른 것이라, 억지로 하나로 묶으면 className 으로 다 덮어쓰게 되고
 *  결국 부품을 안 쓴 것과 같아진다. 대신 뒤 세 가지에 맞는 모양을
 *  variant 로 더해, 옮길 수 있는 것부터 옮긴다.
 *
 *  선택된 상태(고른 탭, 켠 필터)처럼 조건부 색이 필요한 버튼은
 *  그대로 둔다 — 네 가지 variant 로 표현되지 않는다. */
export function Button({
  children, variant = "primary", size = "md", 꽉차게, className, ...p
}: {
  children: React.ReactNode;
  variant?: "primary" | "secondary" | "ghost" | "danger" | "link";
  size?: "sm" | "md" | "lg" | "icon";
  /** 모달 바닥처럼 가로를 나눠 쓰는 자리 */
  꽉차게?: boolean;
} & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const vMap = {
    primary:   "bg-accent-blue hover:bg-accent-blue/90 text-white",
    /* 새 디자인(A. 맑음) — 보조 단추는 테두리 없는 회색 칸, 지우기 단추는 옅은 빨강 칸. 예전 디자인(classic:)은
       둘 다 테두리를 두른다 */
    secondary: "bg-bg-hover text-text-primary hover:bg-border-light " +
               "classic:bg-bg-elevated classic:border classic:border-border classic:hover:bg-bg-elevated classic:hover:border-accent-blue",
    ghost:     "text-text-secondary hover:text-text-primary hover:bg-bg-elevated classic:text-text-muted",
    danger:    "bg-accent-red/10 text-accent-red hover:bg-accent-red/15 " +
               "classic:bg-accent-red/20 classic:border classic:border-accent-red/30 classic:hover:bg-accent-red/30",
    // 패딩도 배경도 없는 맨 글자 — 본문 안에 섞여 있는 '더 보기' 같은 것
    link:      "text-accent-blue hover:underline",
  };
  const sMap = {
    sm:   "px-3 py-1 text-xs",
    md:   "px-4 py-2 text-sm",
    lg:   "px-6 py-2.5 text-sm",
    // 아이콘 하나만 들어가는 정사각 자리
    icon: "p-1.5",
  };
  return (
    <button
      {...p}
      className={cn(
        "transition-colors disabled:opacity-40 disabled:cursor-not-allowed",
        // link 는 본문 글 사이에 섞이는 자리라 굵게 하지 않는다.
        // 굵히면 옮겨 온 자리마다 글자가 두꺼워져 티가 난다
        variant === "link" ? "" : "font-semibold rounded-lg",
        vMap[variant],
        variant === "link" ? "" : sMap[size],
        꽉차게 && "flex-1",
        className,
      )}
    >
      {children}
    </button>
  );
}

/** 아이콘만 있는 지우기 단추.
 *
 *  같은 '지우기' 인데 앱 전체에 스무 가지가 넘는 모양으로 적혀 있다 —
 *  p-1 · p-1.5 · p-2, text-dim · text-muted, 배경이 있는 것과 없는 것.
 *  나란히 놓이면 크기가 안 맞고, 손 대기 좋은 넓이도 자리마다 다르다.
 *
 *  **누르는 넓이를 p-1.5 로 맞춘다.** 아이콘이 14px 이라 p-1 이면
 *  손가락으로 누르기에 너무 좁다(폰에서 옆의 것이 눌린다).
 *
 *  ariaLabel 을 **받아야만** 쓸 수 있게 했다. 아이콘만 있는 단추는
 *  글자가 없어서, 이름이 없으면 화면을 소리로 듣는 사람에게 그냥
 *  '버튼' 이다 — 무엇을 지우는지 알 수 없다.
 */
export function 지움단추({ ariaLabel, onClick, className, size = 14, disabled }: {
  ariaLabel: string;
  onClick: (e: React.MouseEvent) => void;
  className?: string;
  size?: number;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      aria-label={ariaLabel}
      onClick={onClick}
      disabled={disabled}
      className={cn(
        "p-1.5 rounded-lg text-text-dim transition-colors flex-shrink-0",
        "hover:text-accent-red hover:bg-accent-red/10 disabled:opacity-40",
        className,
      )}
    >
      <Trash2 size={size} />
    </button>
  );
}

/** 여럿 중 하나를 고르는 칩.
 *
 *  ── 왜 부품으로 묶었나 ─────────────────────────────────────
 *
 *  백테스트 화면에만 같은 일을 하는 칩 묶음이 **여섯 벌**이었고
 *  크기가 다 달랐다 —
 *
 *    기간(1년·3년…)      py-2   text-xs
 *    금액(100만원…)      py-2   text-xs
 *    거래비용(0.1%…)     py-1.5 text-2xs   ← 혼자 작다
 *    시장(KR/US)         py-1.5 text-xs
 *    기간 프리셋(YTD…)   py-1   text-xs
 *    논리(AND/OR)        py-0.5 text-xs
 *
 *  고른 것을 파랗게 칠하는 규칙도 여섯 번 따로 적혀 있었다. 한 줄에
 *  나란히 놓으면 높이가 안 맞고, 한 곳을 고쳐도 나머지 다섯은 그대로다.
 *
 *  `작게` 는 줄이 좁은 자리(조건 만들기의 AND/OR)용이다. 두 가지까지만
 *  둔다 — 크기를 자유롭게 열어 두면 다시 여섯 가지가 된다.
 *
 *  aria-pressed 를 단다. 눌린 상태를 색으로만 알리면 화면을 소리로
 *  듣는 사람은 무엇이 골라져 있는지 알 수 없다.
 */
export function 고른칩({
  고름, onClick, children, ariaLabel, 작게 = false, 최소너비, className, disabled,
}: {
  고름: boolean;
  onClick: () => void;
  children: React.ReactNode;
  ariaLabel?: string;
  작게?: boolean;
  /** 숫자가 들쭉날쭉한 묶음에서 칸 너비를 맞출 때 (예: "4.5rem") */
  최소너비?: string;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={ariaLabel}
      aria-pressed={고름}
      style={최소너비 ? { minWidth: 최소너비 } : undefined}
      className={cn(
        /* whitespace-nowrap 이 없으면 '반영 안 함' 같은 두 마디짜리 글자가
           좁은 칩 안에서 줄바꿈되고, 그 칩 하나 때문에 같은 줄 형제들이
           전부 늘어난다 (실측 31px → 46px). 칩은 한 줄이 원칙이다. */
        "rounded-lg border font-medium transition-colors disabled:opacity-40 whitespace-nowrap",
        작게 ? "px-2.5 py-1 text-2xs" : "px-3 py-2 text-xs",
        /* 새 디자인(A. 맑음) — 고른 것은 옅은 파랑 바탕 + 파란 굵은 글자, 나머지는 흰 칸에 옅은 테두리.
           예전 디자인(classic:)은 진한 파란 테두리, 나머지는 회색 칸 */
        고름
          ? "bg-accent-blue/10 border-accent-blue/40 text-accent-blue font-semibold classic:bg-accent-blue/15 classic:border-accent-blue classic:font-medium"
          : "bg-bg-card border-border text-text-secondary hover:text-text-primary hover:border-border-light classic:bg-bg-elevated classic:hover:border-accent-blue/50",
        className,
      )}
    >
      {children}
    </button>
  );
}
