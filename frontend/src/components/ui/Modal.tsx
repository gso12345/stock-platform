/** 창 — 가운데 팝업. '시트' 를 켜면 휴대폰에서 아래에서 올라온다. */
import React from "react";
import { use끌어닫기, use자판높이 } from "@/hooks/useSheet";
import { use좁은화면 } from "@/hooks/useWideScreen";
import { cn } from "./classNames";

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
