/** 탭 — 알약형(Tabs), 밑줄형(UnderlineTabs), 칩(ChipTabs). */
import React from "react";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { cn } from "./classNames";

export type TabItem = {
  id: string;
  label: string;
  /** 왼쪽 아이콘 (lucide 컴포넌트) */
  icon?: React.ComponentType<{ size?: number | string; className?: string }>;
  /** 라벨 옆 작은 개수 */
  count?: number;
};

/** 라벨 옆 개수 — 천 단위로 끊는다('1,054') */
const 개수글 = (n: number) => n.toLocaleString("ko-KR");

/** 알약형 탭 — 화면 안에서 큰 구획을 바꿀 때 (국내/해외, 전체/국내/해외/ETF)
 *
 * 예전에는 이 마크업이 페이지마다 그대로 복붙돼 있었다. 공용 컴포넌트가
 * 있었지만 아이콘·개수·너비를 지원하지 않아 아무도 쓰지 않았다. 지금은
 * 대시보드·퀀트·뉴스·전략·피드·관심종목·포트폴리오·관리자가 모두 이걸 쓴다.
 *
 * 아직 안 옮긴 곳이 있다 — 드래그로 순서를 바꾸는 폴더·포트폴리오 탭,
 * 배지가 겹쳐 붙는 관리자 상단 탭, 카드 헤더에 닫기 버튼과 한 줄로 놓인
 * 피드 작성기 탭. 탭 자체보다 거기 붙은 동작이 본체라, 억지로 끼워 넣으면
 * 이 컴포넌트가 그 사정을 전부 떠안게 된다. */
export function Tabs({
  tabs, active, onChange, onHover,
  fill = true, size = "sm", tone = "solid", className, ariaLabel, idPrefix,
}: {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
  /** 마우스를 올렸을 때 (미리 불러오기용). 없으면 아무 일도 하지 않는다 */
  onHover?: (id: string) => void;
  /** 남는 공간을 나눠 가질지 (false 면 내용 너비) */
  fill?: boolean;
  /** 크기. 화면 전체를 나누는 탭은 sm, 카드 안 서브탭은 md 를 쓰던 관례가
   *  있어 둘 다 지원한다. xs 는 좁은 줄에 탭이 예닐곱 개씩 들어가는 곳
   *  (포트폴리오 자산유형 필터) 용으로, 넓히면 가로 스크롤만 길어진다 */
  size?: "xs" | "sm" | "md";
  /** 강조 정도.
   *  solid  화면의 주된 구획을 바꾸는 탭 — 선택된 것이 파랗게 채워진다
   *  subtle 목록에 거는 보조 필터 — 한 화면에 여러 개가 있어도 서로 다투지 않게
   *         선택된 것만 카드색으로 떠오른다. 관리자 화면처럼 필터가 많은 곳용 */
  tone?: "solid" | "subtle";
  className?: string;
  ariaLabel?: string;
  /** 탭과 **내용**을 이어 주는 이름표의 앞머리.
   *
   *  role="tab" 만 있고 내용 쪽에 role="tabpanel" 이 없으면, 화면을
   *  소리로 듣는 사람은 탭을 눌렀을 때 무엇이 바뀌었는지 알 수 없다.
   *  둘을 이으려면 탭에 id 가 있어야 한다.
   *
   *  **선택형으로 둔다.** 이 부품은 스무 곳 넘게 쓰이고, 한 화면에 탭
   *  묶음이 둘 있으면 같은 id 가 두 번 생긴다(같은 문서에 같은 id 가
   *  둘이면 이어 주기가 오히려 망가진다). 이름표를 주는 곳만 켠다. */
  idPrefix?: string;
}) {
  const subtle = tone === "subtle";
  return (
    <div role="tablist" aria-label={ariaLabel}
      className={cn(
        "flex",
        /* 새 디자인(A. 맑음) — 회색 홈 안에서 고른 칸만 흰 알약으로 떠오른다(파랗게 채우지 않는다).
           홈은 테두리 없이 바탕색 한 단계, 고른 칸은 그보다 밝게(bg-raised: 밝은 화면 흰색).
           주된 구획(solid)은 홈이 한 단계 더 진하고(bg-hover) 고른 칸에 그림자, 보조 필터(subtle)는 옅은 홈(bg-elevated)에
           그림자 없이 — 한 줄에 필터가 여럿인 관리자 화면에서도 무엇이 주된 구획인지 보인다 */
        /* 예전 디자인(classic:) — 테두리 두른 홈, 주된 구획은 고른 칸이 파랗게 채워진다 */
        subtle ? "gap-0.5 p-0.5 bg-bg-elevated rounded-lg classic:border classic:border-border"
               : "gap-0.5 p-1 bg-bg-hover rounded-xl classic:bg-bg-card classic:border classic:border-border",
        className,
      )}>
      {tabs.map((t) => {
        const on = active === t.id;
        const Icon = t.icon;
        return (
          <button key={t.id} role="tab" aria-selected={on}
            id={idPrefix ? `${idPrefix}-tab-${t.id}` : undefined}
            aria-controls={idPrefix ? `${idPrefix}-panel` : undefined}
            onClick={() => onChange(t.id)}
            onMouseEnter={onHover ? () => onHover(t.id) : undefined}
            className={cn(
              "flex items-center justify-center gap-1.5 font-semibold transition-all whitespace-nowrap",
              subtle || size === "xs" ? "px-2.5 py-1" : "px-4 py-1.5",
              subtle ? "rounded-lg" : "rounded-lg",
              /* 세 크기가 서로 달라야 한다. px 를 토큰으로 바꾸면서
                 xs(11px)와 sm 이 같은 text-xs 가 되어 버렸다 —
                 xs 는 자산유형 필터 7개용이라 sm 과 같아지면 탭 줄이
                 넓어져 모바일에서 가로 스크롤이 길어진다 */
              size === "md" ? "text-sm" : size === "xs" ? "text-2xs" : "text-xs",
              fill && "flex-1",
              /* 고른 칸 — 밝은 화면은 흰 알약·먹색 글자, 다크는 파랗게 물든 알약(index.css --select-*) */
              on ? cn("bg-select-pill text-select-ink", subtle ? "classic:bg-bg-card classic:shadow-card"
                                                              : "shadow-card classic:bg-accent-blue classic:text-white classic:shadow")
                 : "text-text-secondary hover:text-text-primary classic:text-text-muted",
            )}
          >
            {Icon && <Icon size={11} className="flex-shrink-0" />}
            {t.label}
            {t.count != null && <span className="text-2xs opacity-70">{개수글(t.count)}</span>}
          </button>
        );
      })}
    </div>
  );
}

/** 밑줄형 탭 — 화면을 크게 나눌 때(내 자산 | 관심종목).
 *
 * 상자·배경 없이 글자와 밑줄만 둔다. 그 아래에서 같은 목록을 나눠 보는 것(폴더·포트폴리오)은 칩 탭
 * (ChipTabs)이라 한 단계 아래로 구분된다. 예전에는 둘이 똑같은 상자 탭이라 위아래 두 줄 중 어느 쪽이 큰
 * 구분인지 안 보였다(사용자: "내 자산에 여기도 같은게 있으니 보기 안좋아"). 넘치면 옆으로 넘기고 끝을 흐린다.
 *
 * 끝 — 같은 줄 오른쪽 끝에 붙일 단추(피드의 검색·글쓰기). 탭과 한 줄에 두고 밑줄도 함께 긋는다 — 단추 줄을
 * 따로 두면 위쪽이 한 줄 더 늘어난다. */
export function UnderlineTabs({ tabs, active, onChange, className, ariaLabel, onHover, 끝, idPrefix }: {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
  className?: string;
  ariaLabel?: string;
  /** 마우스를 올렸을 때(미리 받기용) */
  onHover?: (id: string) => void;
  끝?: React.ReactNode;
  /** 탭과 내용(role="tabpanel")을 잇는 이름표의 앞머리 — Tabs 와 같다. 주는 곳만 켠다 */
  idPrefix?: string;
}) {
  const [줄, 흐림] = use끝흐림<HTMLDivElement>();
  const 탭줄 = (
    <div ref={줄} role="tablist" aria-label={ariaLabel}
      className={cn("flex gap-5 overflow-x-auto scrollbar-hide", 흐림,
        끝 ? "flex-1 min-w-0" : cn("border-b border-border", className))}>
      {tabs.map((t) => {
        const on = active === t.id;
        const Icon = t.icon;
        return (
          <button key={t.id} type="button" role="tab" aria-selected={on} onClick={() => onChange(t.id)}
            id={idPrefix ? `${idPrefix}-tab-${t.id}` : undefined}
            aria-controls={idPrefix ? `${idPrefix}-panel` : undefined}
            onMouseEnter={onHover ? () => onHover(t.id) : undefined}
            className={cn(
              "flex items-center gap-1.5 flex-shrink-0 whitespace-nowrap pt-1 pb-2.5 text-md font-bold border-b-2 -mb-px transition-colors",
              /* 고른 탭 글자 — 밝은 화면은 먹색, 다크는 파랑(--select-ink) */
              on ? "border-accent-blue text-select-ink"
                 : "border-transparent text-text-muted hover:text-text-secondary",
            )}
          >
            {Icon && <Icon size={16} className={cn("flex-shrink-0", on && "text-accent-blue")} />}
            {t.label}
            {t.count != null && <span className="text-2xs opacity-70">{개수글(t.count)}</span>}
          </button>
        );
      })}
    </div>
  );
  if (!끝) return 탭줄;
  /* 밑줄은 바깥 줄이 긋는다 — 탭과 끝 단추가 한 줄 위에 선다. items-end: 탭 밑줄이 그 선에 붙는다 */
  return (
    <div className={cn("flex items-end gap-1 border-b border-border", className)}>
      {탭줄}
      <div className="flex items-center gap-0.5 flex-shrink-0 pb-1">{끝}</div>
    </div>
  );
}

/** 칩 모양 탭 하나의 모양 — 공모주 증권사 칩(고른칩)과 같다. 끌어서 순서를 바꾸는 줄(관심종목 폴더·내 자산
 *  포트폴리오)은 단추를 직접 그리므로 모양만 따로 내 준다 */
export function 칩탭모양(켜짐: boolean): string {
  return cn(
    "flex items-center gap-1 flex-shrink-0 whitespace-nowrap rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors",
    켜짐 ? "bg-accent-blue/10 border-accent-blue/40 text-accent-blue classic:bg-accent-blue/15 classic:border-accent-blue"
         : "bg-bg-card border-border text-text-secondary hover:text-text-primary hover:border-border-light classic:bg-bg-elevated classic:hover:border-accent-blue/50",
  );
}

/** 칩 이름을 아직 모를 때(처음 받는 중) 그 자리 — '+ 포트폴리오' 처럼 없는 것으로 보이지 않게 회색 칩을 둔다 */
export function 칩자리표시({ 개수 = 3 }: { 개수?: number }) {
  return (
    <>
      {Array.from({ length: 개수 }, (_, i) => (
        <span key={i} aria-hidden data-chip-skeleton=""
          className="h-7 w-14 flex-shrink-0 rounded-lg border border-border bg-bg-hover classic:bg-bg-elevated animate-pulse" />
      ))}
      <span className="sr-only">불러오는 중</span>
    </>
  );
}

/** 칩 탭 줄 — 많으면 옆으로 넘긴다(끝 흐림은 use끝흐림 으로 따로 붙인다) */
export const 칩줄모양 = "flex items-center gap-1.5 overflow-x-auto scrollbar-hide";

/** 칩 모양 탭 — 같은 목록을 나눠 볼 때(관심종목 폴더·퀀트 목록). 위의 밑줄 탭(화면 나누기)보다 한 단계 아래 */
export function ChipTabs({ tabs, active, onChange, className, ariaLabel, onHover, idPrefix, 칸수 }: {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
  className?: string;
  ariaLabel?: string;
  /** 마우스를 올렸을 때(미리 받기용) */
  onHover?: (id: string) => void;
  /** 탭과 내용(role="tabpanel")을 잇는 이름표의 앞머리 — Tabs 와 같다. 주는 곳만 켠다 */
  idPrefix?: string;
  /** 휴대폰에서 세 칸씩 여러 줄로 — 칩이 여섯이면 한 줄에 다 안 들어가 옆으로 밀어야 보인다(투자 대가의 여섯 목록).
   *  넓은 화면은 한 줄 */
  칸수?: 3;
}) {
  const [줄, 흐림] = use끝흐림<HTMLDivElement>();
  return (
    <div ref={줄} role="tablist" aria-label={ariaLabel} className={cn(칩줄모양, 칸수 && "grid grid-cols-3 sm:flex", 흐림, className)}>
      {tabs.map((t) => {
        const on = active === t.id;
        const Icon = t.icon;
        return (
          <button key={t.id} type="button" role="tab" aria-selected={on} onClick={() => onChange(t.id)}
            id={idPrefix ? `${idPrefix}-tab-${t.id}` : undefined}
            aria-controls={idPrefix ? `${idPrefix}-panel` : undefined}
            onMouseEnter={onHover ? () => onHover(t.id) : undefined}
            className={cn(칩탭모양(on), 칸수 && "justify-center")}>
            {Icon && <Icon size={13} className="flex-shrink-0" />}
            {t.label}
            {t.count != null && <span className="num text-2xs opacity-70">{개수글(t.count)}</span>}
          </button>
        );
      })}
    </div>
  );
}
