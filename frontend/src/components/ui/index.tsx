import React from "react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { useSettingsStore } from "@/store/settingsStore";
import { 가린글 } from "@/hooks/useMoney";
import { 용어사전 } from "@/constants/terms";
import type { LucideIcon } from "lucide-react";
import { AlertTriangle, Trash2 } from "lucide-react";
import { 사람말로 } from "@/api/queryError";
import { use좁은화면 } from "@/hooks/useWideScreen";
import { use끌어닫기, use자판높이 } from "@/hooks/useSheet";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { 시장글 } from "@/utils/etf";

export function cn(...i: ClassValue[]) { return twMerge(clsx(i)); }

/* ── Card ──────────────────────────────────────────────── */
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

/* ── 등락 배지 (설정의 색상 테마 적용) ───────────────────── */
export function ChangeBadge({ value, suffix = "%", className, 금액, 통화, 내돈 }: {
  value: number; suffix?: string; className?: string;
  /** 얼마가 오르내렸는지. 주면 % 앞에 같이 적는다.
   *  퍼센트만 보면 '3% 올랐다'는 알아도 그게 300원인지 3만원인지 모른다.
   *  값이 없는 종목(현금·시세 미수신)도 있어 있을 때만 붙인다. */
  금액?: number | null;
  /** 'KRW' 면 ₩, 아니면 $. 소수 자리도 통화에 맞춘다 */
  통화?: string;
  /** 이 금액이 '내 돈' 인가 — 평가손익처럼 내 자산 규모가 드러나는 값.
   *
   *  금액 가리기를 켜면 이런 값만 가린다. 같은 배지가 종목 상세에서는
   *  '한 주가 오늘 얼마 움직였나' 를 그리는데, 그건 남들도 다 아는
   *  값이라 가릴 이유가 없다. 비율(%)은 어느 쪽이든 그대로 둔다. */
  내돈?: boolean;
}) {
  const colorScheme = useSettingsStore((s) => s.colorScheme);
  const 가림 = useSettingsStore((s) => s.금액가리기) && 내돈 === true;
  const pos = value >= 0;
  /* 보합 — 적는 자리(소수 둘째)에서 0 이고 금액도 0·없음이면 오름이 아니다. 예전엔 0 을 '+0.00%' 오름 색으로
     칠해, 대시보드 지수 카드(회색 0.00%) 옆 순위 줄은 빨간 '+0.00%' 였다(점검). 손익 색(usePnlColors)도 0 은 회색이다 */
  const 보합 = Number(value.toFixed(2)) === 0 && (금액 == null || !Number.isFinite(금액) || 금액 === 0);
  const color = 보합 ? "text-text-muted" : pos
    ? (colorScheme === "red-blue" ? "text-accent-red"  : "text-accent-green")
    : (colorScheme === "red-blue" ? "text-accent-blue" : "text-accent-red");
  /* 금액은 통화 기호 없이 숫자만 쓴다.
     '+₩900 +1.22%' 는 기호가 둘(₩, %)이라 눈이 걸린다. 어차피 바로 옆에
     현재가가 통화와 함께 있으므로, 여기서는 '+900 (+1.22%)' 로 짧게 둔다. */
  const 원화 = 통화 !== "USD";
  const 금액글 = 금액 == null || !Number.isFinite(금액) ? null
    : 가림 ? 가린글
    : `${금액 >= 0 ? "+" : "-"}${원화
        ? Math.round(Math.abs(금액)).toLocaleString("ko-KR")
        : Math.abs(금액).toFixed(2)}`;
  const 비율글 = 보합 ? `0.00${suffix}` : `${pos ? "+" : ""}${value.toFixed(2)}${suffix}`;
  return (
    <span className={cn("font-mono font-semibold num", color, className)}>
      {금액글 ? `${금액글} (${비율글})` : 비율글}
    </span>
  );
}

/* ── 스피너 ────────────────────────────────────────────── */
export function LoadingSpinner({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const s = size === "sm" ? "w-5 h-5" : size === "lg" ? "w-12 h-12" : "w-8 h-8";
  return (
    <div className="flex items-center justify-center py-8">
      <div className={cn(s, "border-2 border-accent-blue border-t-transparent rounded-full animate-spin")} />
    </div>
  );
}

/* ── 인라인 스피너 ──
   여백 없이 버튼·입력창 옆에 바로 붙이는 용도 (LoadingSpinner는 py-8 여백을 가진다).
   같은 마크업이 화면마다 손으로 복사돼 있던 것을 하나로 모았다. */
export function InlineSpinner({ className }: { className?: string }) {
  return (
    <div className={cn(
      "border-2 border-accent-blue border-t-transparent rounded-full animate-spin flex-shrink-0",
      className ?? "w-4 h-4",
    )} />
  );
}

/* ── 폼 입력창 공통 스타일 ──
   내 자산·관심종목의 각 모달이 동일한 문자열을 복사해 쓰던 것을 상수화 */
export const INPUT_CLASS =
  "w-full bg-bg-primary border border-border rounded-lg px-3 py-2 text-sm text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent-blue transition-colors";

/* ── 행 스켈레톤 (목록/테이블 로딩 공통) ──────────────── */
export function RowSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex items-center gap-3 p-3 rounded-xl bg-bg-secondary border border-border/40 animate-pulse">
          <div className="w-8 h-8 rounded-full bg-bg-elevated flex-shrink-0" />
          <div className="flex-1 flex flex-col gap-1.5">
            <div className="h-3 w-1/3 rounded bg-bg-elevated" />
            <div className="h-2.5 w-1/4 rounded bg-bg-elevated" />
          </div>
          <div className="h-3 w-14 rounded bg-bg-elevated" />
        </div>
      ))}
    </div>
  );
}

/* ── 모달 (백드롭 + 패널 공용 마크업) ──────────────────────
   기본은 가운데(또는 위) 팝업이다. 시트 를 켠 창만 휴대폰(639px 이하)에서 아래에서 올라오는 시트로 — 손잡이를
   끌어내리면 닫히고, 자판이 올라오면 그 위로 올라간다(hooks/useSheet).
   예전에는 휴대폰에서 모든 창을 시트로 바꿨는데, 종목 추가·삭제 확인처럼 입력하거나 확인하는 창은 오히려 불편했다
   (사용자: "종목추가, 삭제할때 밑에서 올라오는 건 좀 불편해 팝업이 나을 거 같아"). 그래서 보고 고르는 창
   (설정·앱 설치 안내·팔로워·좋아요 목록)만 시트를 켠다. PC 는 늘 팝업이다. */
export function Modal({ children, maxWidth = "max-w-md", align = "center", padTop = "pt-16", backdropOpacity = 60, onClose, className, 시트 = false }: {
  children: React.ReactNode;
  maxWidth?: string;
  align?: "start" | "center";
  padTop?: string;
  backdropOpacity?: 60 | 70;
  onClose?: () => void;
  className?: string;
  /** 휴대폰에서 아래 시트로 띄운다 — 보고 고르는 창만 켠다(위 설명) */
  시트?: boolean;
}) {
  const 휴대폰 = use좁은화면();
  const 시트로 = 시트 && 휴대폰;
  const 자판 = use자판높이(시트로);
  const { 판, 손잡이 } = use끌어닫기(onClose);
  if (시트로) {
    return (
      <div
        className={cn(
          "fixed inset-0 z-50 flex flex-col justify-end backdrop-blur-sm modal-backdrop",
          backdropOpacity === 70 ? "bg-black/70" : "bg-black/60",
        )}
        onClick={onClose ? (e) => { if (e.target === e.currentTarget) onClose(); } : undefined}
      >
        <div ref={판} data-sheet=""
          className={cn("w-full bg-bg-card border-t border-border rounded-t-2xl shadow-modal overflow-hidden sheet-up flex flex-col", className)}
          style={{
            // 위는 조금 남겨 뒤 화면이 보이게(시트라는 걸 안다). 자판이 올라오면 그만큼 올라가고 줄어든다
            maxHeight: `calc(100dvh - 2.5rem - env(safe-area-inset-top) - ${자판}px)`,
            marginBottom: 자판 || undefined,
            paddingBottom: 자판 ? undefined : "env(safe-area-inset-bottom)",
          }}>
          {/* 손잡이 — 아래에서 올라온 시트라는 걸 알려 주고, 끌어내리면 닫힌다 */}
          <div {...손잡이} aria-hidden
            className={cn("shrink-0 flex justify-center pt-2.5 pb-1.5", onClose && "cursor-grab touch-none")}>
            <span className="w-9 h-1 rounded-full bg-border" />
          </div>
          <div className="min-h-0 flex-1 flex flex-col overflow-y-auto overscroll-contain">{children}</div>
        </div>
      </div>
    );
  }
  return (
    <div
      className={cn(
        "fixed inset-0 z-50 flex justify-center px-4 backdrop-blur-sm modal-backdrop",
        align === "start" ? `items-start ${padTop}` : "items-center",
        backdropOpacity === 70 ? "bg-black/70" : "bg-black/60",
      )}
      onClick={onClose ? (e) => { if (e.target === e.currentTarget) onClose(); } : undefined}
    >
      <div className={cn("w-full bg-bg-card border border-border rounded-2xl shadow-modal overflow-hidden modal-pop", maxWidth, className)}>
        {children}
      </div>
    </div>
  );
}

/* ── 시장 배지 (KR / US / ETF) ──
   내 자산은 이 컴포넌트를, 관심종목은 Badge + 별도 색상표를 쓰던 것을 하나로 합쳤다. */
/** 시장 배지 — 이름을 주면 국내 ETF 는 'KR' 대신 'ETF'(utils/etf 의 시장글) */
export function MarketBadge({ market, name }: { market: string; name?: string | null }) {
  const 글 = 시장글(market, name);
  const cls =
    글 === "KR"  ? "text-accent-blue bg-accent-blue/10 classic:bg-accent-blue/15 classic:border-accent-blue/30" :
    글 === "ETF" ? "text-accent-purple bg-accent-purple/10 classic:bg-accent-purple/15 classic:border-accent-purple/30" :
                   "text-accent-green bg-accent-green/10 classic:bg-accent-green/15 classic:border-accent-green/30";
  /* 새 디자인(A. 맑음) — 테두리 없이 옅은 바탕만. 테두리까지 두르면 작은 글자 둘레가 붐볐다.
     classic: 은 설정에서 예전 디자인을 고른 사람의 모양(테두리 + 조금 진한 바탕 — utils/designClasses.ts) */
  /* 눌리지도 꺾이지도 않는다 — 긴 종목명과 한 줄에 서면 배지가 글자 하나 폭까지 눌려 'U / S' 두 줄이 됐다(사용자:
     "관심종목 종목명이 긴거 때문에 US가 줄바꿈 처리되는 거 수정해줘"). 앱 전체가 overflow-wrap: anywhere 라(index.css)
     줄일 수 있는 칸은 낱말 안에서도 꺾인다. 모자라면 이름이 '…' 로 잘린다 */
  return <span className={`inline-block flex-shrink-0 whitespace-nowrap text-2xs px-1.5 py-0.5 rounded font-bold classic:border ${cls}`}>{글}</span>;
}

/* ── 묶음 제목 ─────────────────────────────────────────── */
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

/* ── 배지 ──────────────────────────────────────────────── */
export function Badge({ children, variant = "default" }: {
  children: React.ReactNode;
  variant?: "default" | "blue" | "green" | "red" | "yellow" | "purple";
}) {
  const v: Record<string, string> = {
    default: "bg-bg-hover text-text-secondary classic:bg-bg-elevated classic:border-border classic:text-text-muted",
    blue:    "bg-accent-blue/10 text-accent-blue classic:bg-accent-blue/15 classic:border-accent-blue/30",
    green:   "bg-accent-green/10 text-accent-green classic:bg-accent-green/15 classic:border-accent-green/30",
    red:     "bg-accent-red/10 text-accent-red classic:bg-accent-red/15 classic:border-accent-red/30",
    yellow:  "bg-accent-yellow/10 text-accent-yellow classic:bg-accent-yellow/15 classic:border-accent-yellow/30",
    purple:  "bg-accent-purple/10 text-accent-purple classic:bg-accent-purple/15 classic:border-accent-purple/30",
  };
  /* 테두리 없이 옅은 바탕(새 디자인 A) — 시장 배지와 같은 모양. 예전 디자인(classic:)은 테두리 */
  return <span className={cn("text-2xs px-1.5 py-0.5 rounded font-semibold classic:border", v[variant])}>{children}</span>;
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

/* ── 탭 ────────────────────────────────────────────────── */
export type TabItem = {
  id: string;
  label: string;
  /** 왼쪽 아이콘 (lucide 컴포넌트) */
  icon?: React.ComponentType<{ size?: number | string; className?: string }>;
  /** 라벨 옆 작은 개수 */
  count?: number;
};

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
            {t.count != null && <span className="text-2xs opacity-70">{t.count}</span>}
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
            {t.count != null && <span className="text-2xs opacity-70">{t.count}</span>}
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
export function ChipTabs({ tabs, active, onChange, className, ariaLabel, onHover, idPrefix }: {
  tabs: TabItem[];
  active: string;
  onChange: (id: string) => void;
  className?: string;
  ariaLabel?: string;
  /** 마우스를 올렸을 때(미리 받기용) */
  onHover?: (id: string) => void;
  /** 탭과 내용(role="tabpanel")을 잇는 이름표의 앞머리 — Tabs 와 같다. 주는 곳만 켠다 */
  idPrefix?: string;
}) {
  const [줄, 흐림] = use끝흐림<HTMLDivElement>();
  return (
    <div ref={줄} role="tablist" aria-label={ariaLabel} className={cn(칩줄모양, 흐림, className)}>
      {tabs.map((t) => {
        const on = active === t.id;
        const Icon = t.icon;
        return (
          <button key={t.id} type="button" role="tab" aria-selected={on} onClick={() => onChange(t.id)}
            id={idPrefix ? `${idPrefix}-tab-${t.id}` : undefined}
            aria-controls={idPrefix ? `${idPrefix}-panel` : undefined}
            onMouseEnter={onHover ? () => onHover(t.id) : undefined}
            className={칩탭모양(on)}>
            {Icon && <Icon size={13} className="flex-shrink-0" />}
            {t.label}
            {t.count != null && <span className="num text-2xs opacity-70">{t.count}</span>}
          </button>
        );
      })}
    </div>
  );
}

/* ── 버튼 ──────────────────────────────────────────────── */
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

/* ── 용어 힌트 ─────────────────────────────────────────
   PER·ROE·샤프 비율 같은 이름 옆에 물음표를 두고, 누르면 한 줄 설명을 편다.

   마우스를 올리면 뜨는 방식으로 하지 않았다. 이 앱은 절반 이상이 손가락으로
   보는데, 손가락에는 '올려두기'가 없다. 눌러야 뜬다.

   설명이 없는 이름에는 물음표를 아예 안 붙인다. 그래야 StatCell 처럼 이름이
   스물다섯 가지로 들어오는 자리에 그냥 끼워도 안전하다.

   자리 잡기는 열 때 화면 좌표를 재서 고정 위치로 띄운다. 지표는 표 안이나
   가로로 넘치는 칸 안에 있어서, 부모에 붙여 놓으면 잘리거나 스크롤을 만든다. */
export function 용어힌트({ 이름, className, 글자숨김 }: {
  이름: string;
  className?: string;
  /** 물음표만 그린다. 이름이 이미 다른 버튼(예: 정렬) 안에 들어 있을 때 쓴다 —
      버튼 안에 버튼을 넣으면 눌리는 곳이 겹치고 화면 읽어주는 프로그램도 헷갈린다 */
  글자숨김?: boolean;
}) {
  const [열림, set열림] = React.useState(false);
  const [자리, set자리] = React.useState<{ top: number; left: number } | null>(null);
  const 버튼 = React.useRef<HTMLButtonElement>(null);
  const 뜻 = 용어사전[이름];

  /** 버튼 위치를 다시 재서 설명 상자를 그 아래(또는 위)에 맞춘다 */
  const 자리잡기 = React.useCallback(() => {
    const el = 버튼.current;
    if (!el) return false;
    const r = el.getBoundingClientRect();
    // 버튼이 화면 밖으로 나갔으면 붙어 있을 곳이 없다
    if (r.bottom < 0 || r.top > window.innerHeight) return false;
    const 너비 = Math.min(280, window.innerWidth - 24);
    // 좌우가 화면 밖으로 나가지 않게 가둔다
    const left = Math.max(12, Math.min(r.left, window.innerWidth - 너비 - 12));
    // 아래가 좁으면 위로 띄운다
    const 아래여유 = window.innerHeight - r.bottom;
    const top = 아래여유 < 180 ? Math.max(12, r.top - 168) : r.bottom + 8;
    set자리({ top, left });
    return true;
  }, []);

  const 열기 = React.useCallback(() => {
    if (자리잡기()) set열림(true);
  }, [자리잡기]);

  React.useEffect(() => {
    if (!열림) return;
    /* 스크롤할 때 닫지 않는다.
       처음에는 '자리가 어긋나니 닫자'로 했는데, 실제 휴대폰 폭에서 눌러 보니
       누르는 순간 화면이 살짝 밀리면서 곧바로 닫혀 아무 일도 안 일어난 것처럼
       보였다. 사용자에게는 '눌러도 안 뜨는 버튼'이다.
       닫는 대신 다시 재서 따라 움직이고, 버튼이 화면 밖으로 나갔을 때만 닫는다. */
    const 따라가기 = () => { if (!자리잡기()) set열림(false); };
    const 키 = (e: KeyboardEvent) => { if (e.key === "Escape") { set열림(false); 버튼.current?.focus(); } };
    window.addEventListener("scroll", 따라가기, true);
    window.addEventListener("resize", 따라가기);
    window.addEventListener("keydown", 키);
    return () => {
      window.removeEventListener("scroll", 따라가기, true);
      window.removeEventListener("resize", 따라가기);
      window.removeEventListener("keydown", 키);
    };
  }, [열림, 자리잡기]);

  if (!뜻) return 글자숨김 ? null : <>{이름}</>;

  return (
    <>
      <span className={cn("inline-flex items-center gap-1", className)}>
        {!글자숨김 && 이름}
        <button
          ref={버튼}
          type="button"
          onClick={(e) => { e.stopPropagation(); 열림 ? set열림(false) : 열기(); }}
          aria-expanded={열림}
          aria-label={`${이름} 설명`}
          className="inline-flex items-center justify-center w-3.5 h-3.5 rounded-full border border-current
                     text-2xs leading-none font-bold opacity-50 hover:opacity-100 focus:opacity-100
                     focus:outline-none focus:ring-1 focus:ring-accent-blue transition-opacity"
        >
          ?
        </button>
      </span>
      {열림 && 자리 && (
        <>
          {/* 바깥을 눌러도 닫히게 — 화면 전체를 덮되 보이지는 않는다 */}
          <div className="fixed inset-0 z-[60]" onClick={() => set열림(false)} />
          <div
            role="tooltip"
            style={{ top: 자리.top, left: 자리.left, width: Math.min(280, window.innerWidth - 24) }}
            className="fixed z-[61] rounded-xl border border-border bg-bg-card shadow-modal p-3
                       flex flex-col gap-1.5 text-left normal-case tracking-normal"
          >
            <p className="text-xs font-bold text-text-primary break-keep">
              {이름}{뜻.이름 && <span className="font-medium text-text-muted"> · {뜻.이름}</span>}
            </p>
            {/* 뜻만 보여준다. '얼마면 좋다'는 업종마다 기업마다 달라
                한 줄로 못 박을 수 없어 아예 넣지 않는다 */}
            <p className="text-xs text-text-secondary break-keep leading-relaxed font-normal">{뜻.뜻}</p>
          </div>
        </>
      )}
    </>
  );
}

/* ── 빈 화면 ───────────────────────────────────────────
   '아직 게시글이 없어요' 에서 끝나면 막다른 길이다. 처음 온 사람은 거기서
   뒤로 가기를 누른다. 무엇을 하면 채워지는지와, 그리로 가는 버튼까지 줘야
   비로소 안내다.

   전략저장소에 이미 이 모양이 있었다(아이콘·설명·버튼). 그걸 부품으로 꺼내
   나머지 빈 화면에도 같은 대접을 한다. */
export function 빈화면({ icon: Icon, title, hint, action, compact }: {
  /* lucide 아이콘은 forwardRef 로 감싸여 있어 좁게 잡으면 안 들어온다.
     이 자리에 오는 건 항상 lucide 아이콘이므로 그쪽 타입에 맞춘다 */
  icon: LucideIcon;
  title: string;
  /** 무엇을 하면 채워지는지 */
  hint?: string;
  /** 그리로 가는 버튼. 없으면 안내만 한다 */
  action?: { label: string; onClick: () => void };
  /** 목록 안에 끼워 넣는 작은 자리용 */
  compact?: boolean;
}) {
  return (
    <div className={cn(
      "flex flex-col items-center justify-center text-center gap-3",
      compact ? "py-8" : "py-16",
    )}>
      <div className={cn(
        "rounded-full bg-bg-elevated flex items-center justify-center",
        compact ? "w-12 h-12" : "w-16 h-16",
      )}>
        <Icon size={compact ? 20 : 28} className="text-text-muted" />
      </div>
      <div className="flex flex-col gap-1">
        <p className={cn("font-semibold text-text-primary break-keep", compact ? "text-sm" : "text-base")}>
          {title}
        </p>
        {hint && <p className="text-xs text-text-muted break-keep max-w-[18rem]">{hint}</p>}
      </div>
      {action && (
        <Button size={compact ? "sm" : "md"} onClick={action.onClick}>
          {action.label}
        </Button>
      )}
    </div>
  );
}

/* ── 못 불러왔을 때 ────────────────────────────────────
   빈 화면과 반드시 갈라야 한다.

   조회가 102곳인데 화면 안에서 실패를 알려 주는 곳이 4곳뿐이었다.
   나머지 14개 화면은 실패해도 목록이 비어 보이기만 했다. 사용자는
   "아직 아무것도 없구나" 로 읽고 그냥 나간다 — 실제로는 한 번만
   다시 누르면 됐을 일이다.

   전역 오류 토스트가 '아무 말도 없는 것' 은 막지만 그건 바닥이다.
   토스트는 몇 초 뒤 사라지고, 그 뒤로 화면에 남는 것은 여전히
   빈 목록이다. 자리 자체가 무슨 일인지 말해야 한다.

   다시 시도 버튼이 핵심이다. 이 서버는 자다 깨는 데 20~45초가
   걸려서, 실패의 상당수가 '한 번 더 누르면 되는' 것이다. */
export function 못불러옴({ 사유, 다시, compact }: {
  /** useQuery 가 준 error — 사람 말로 바꿔서 보여 준다. **글**이면 이미 사람 말(서버가 말한 까닭 등)이라 그대로 */
  사유?: unknown;
  /** refetch. 없으면 안내만 한다 */
  다시?: () => void;
  compact?: boolean;
}) {
  /* 글을 오류 객체처럼 읽으면 상태 코드가 없어 늘 '서버에 연결하지 못했습니다' 가 됐다 — 자산배분 백테스트가
     '기간이 너무 짧아요' 같은 까닭을 넘겨도 그 말로 바뀌었다. 글이면 그대로 두고, '서버가 자고 있었다면…' 도
     뺀다(까닭이 이미 할 일을 말한다 — 입력을 고치라는 말 밑에 '잠시 뒤 다시' 는 틀린 안내다) */
  const 글인가 = typeof 사유 === "string" && 사유.trim() !== "";
  const 글 = 글인가 ? (사유 as string) : (사람말로(사유) || "불러오지 못했습니다");
  return (
    <div
      role="status"
      className={cn(
        "flex flex-col items-center justify-center text-center gap-3",
        compact ? "py-8" : "py-16",
      )}
    >
      <div className={cn(
        "rounded-full bg-accent-red/10 flex items-center justify-center",
        compact ? "w-12 h-12" : "w-16 h-16",
      )}>
        <AlertTriangle size={compact ? 20 : 28} className="text-accent-red" />
      </div>
      <div className="flex flex-col gap-1">
        <p className={cn("font-semibold text-text-primary break-keep max-w-[22rem]", compact ? "text-sm" : "text-base")}>
          {글}
        </p>
        {!글인가 && (
          <p className="text-xs text-text-muted break-keep max-w-[18rem]">
            잠시 뒤 다시 시도해 보세요. 서버가 자고 있었다면 깨어나는 데
            20~45초가 걸려요.
          </p>
        )}
      </div>
      {다시 && (
        <Button size={compact ? "sm" : "md"} variant="secondary" onClick={다시}>
          다시 시도
        </Button>
      )}
    </div>
  );
}


/* ── 아래에서 올라오는 시트 ─────────────────────────────
   휴대폰에서 목록을 띄울 때 쓴다. 새 화면으로 넘어가지 않으므로 보던
   자리를 잃지 않고, 닫으면 그대로 돌아온다.

   알림창이 쓰던 마크업을 그대로 꺼냈다. 댓글도 같은 방식으로 띄우면서
   두 곳이 같은 모양이 되도록 한 곳에 모았다. */
export function 시트({ 열림, 닫기, 제목, children, 꼬리 }: {
  열림: boolean;
  닫기: () => void;
  제목?: React.ReactNode;
  children: React.ReactNode;
  /** 시트 맨 아래에 붙는 것 (댓글 입력칸 등). 목록과 함께 스크롤되지 않는다 */
  꼬리?: React.ReactNode;
}) {
  // 시트가 열린 동안 뒤 화면이 스크롤되지 않게 한다
  React.useEffect(() => {
    if (!열림) return;
    const 원래 = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const 키 = (e: KeyboardEvent) => { if (e.key === "Escape") 닫기(); };
    window.addEventListener("keydown", 키);
    return () => {
      document.body.style.overflow = 원래;
      window.removeEventListener("keydown", 키);
    };
  }, [열림, 닫기]);

  if (!열림) return null;
  return (
    <>
      <div className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm modal-backdrop"
           onClick={닫기} aria-hidden />
      <div
        role="dialog" aria-modal="true"
        className="fixed inset-x-0 bottom-0 z-50 bg-bg-card border-t border-border
                   rounded-t-2xl shadow-modal flex flex-col modal-pop"
        // 화면의 85%까지만 차지하고, 아이폰 홈 인디케이터 영역을 피한다
        style={{ maxHeight: "85vh", paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        {/* 손잡이 — 아래에서 올라온 시트라는 걸 알려준다 */}
        <div className="pt-2 pb-1 flex justify-center shrink-0">
          <span className="w-9 h-1 rounded-full bg-border" aria-hidden />
        </div>
        {제목 && (
          <div className="shrink-0 flex items-center justify-between gap-2 px-4 pb-2 border-b border-border">
            <span className="text-sm font-bold text-text-primary">{제목}</span>
            <button onClick={닫기} aria-label="닫기"
              className="p-1 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated">
              ✕
            </button>
          </div>
        )}
        <div className="flex-1 overflow-y-auto overscroll-contain">{children}</div>
        {꼬리 && <div className="shrink-0 border-t border-border">{꼬리}</div>}
      </div>
    </>
  );
}

/* ── 숫자 포맷 ─────────────────────────────────────────── */
export function formatNumber(n: number | null | undefined, digits = 0): string {
  if (n == null) return "—";
  if (Math.abs(n) >= 1e12) return (n / 1e12).toFixed(1) + "조";
  if (Math.abs(n) >= 1e8)  return (n / 1e8).toFixed(1) + "억";
  if (Math.abs(n) >= 1e4)  return (n / 1e4).toFixed(1) + "만";
  return n.toLocaleString("ko-KR", { maximumFractionDigits: digits });
}

export { ErrorToast } from "./Toast";
export { Toast } from "./Toast";
export { default as ConfirmDialog } from "./ConfirmDialog";
export { default as NameDialog } from "./NameDialog";
