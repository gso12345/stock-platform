/** 배지 — 등락, 시장(KR·US·ETF), 색 이름표. */
import React from "react";
import { 가린글 } from "@/hooks/useMoney";
import { useSettingsStore } from "@/store/settingsStore";
import { 시장글 } from "@/utils/etf";
import { cn } from "./classNames";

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
