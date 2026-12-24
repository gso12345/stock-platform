/** 대화방 말풍선 하나와, 눌렀을 때 그 아래 펼쳐지는 할 일 단추. */
import { useEffect, useRef } from "react";
import type { LucideIcon } from "lucide-react";
import type { 대화상대 } from "@/api/dm";
import Avatar from "@/components/community/Avatar";
import { cn } from "@/components/ui";
import { 말풍선시각, type 대화줄 } from "@/utils/chatTime";


/** 말풍선 한 줄 — 눌러서 할 일(복사·삭제·신고)을 펼친다 */
export function 말풍선({ 줄, 상대, 열림, 누름, children }: {
  줄: Extract<대화줄, { 종류: "메시지" }>;
  상대?: 대화상대;
  열림: boolean;
  누름: () => void;
  children: React.ReactNode;
}) {
  const { m, 묶음첫, 묶음끝, 읽음, 전송됨 } = 줄;
  const 할일줄 = useRef<HTMLDivElement>(null);
  /* 펼친 할 일 줄이 입력칸 뒤에 숨으면 그만큼 올린다 — 맨 아래 말풍선을 누르면 줄이 입력칸 뒤에 생겼다.
     scrollIntoView 는 입력칸(화면에 고정)을 모르고, scroll-margin 을 줘도 크롬은 '이미 화면 안' 이라며 움직이지
     않았다(브라우저에서 재 보고 알았다). 입력칸 위끝을 직접 재서 넘친 만큼 내린다 */
  useEffect(() => {
    const 줄 = 할일줄.current;
    const 본문 = 줄?.closest("main");
    if (!열림 || !줄 || !본문) return;
    const 칸 = document.querySelector("[data-dm-composer]");
    const 한계 = (칸 ? 칸.getBoundingClientRect().top : 본문.getBoundingClientRect().bottom) - 8;
    const 넘침 = 줄.getBoundingClientRect().bottom - 한계;
    if (넘침 > 0) 본문.scrollBy?.({ top: 넘침, behavior: "smooth" });
  }, [열림]);
  const 가림 = m.deleted || m.blinded;
  const 글 = m.deleted ? "삭제된 메시지예요" : m.blinded ? "운영 정책으로 가려진 메시지예요" : m.body;
  const 곁글 = m.상태 === "보내는중" ? "보내는 중"
    : m.상태 === "실패" ? "못 보냄"
    : 묶음끝 ? 말풍선시각(m.created_at) : "";
  return (
    <div data-dm-message={m.mine ? "mine" : "theirs"}
      className={cn("flex flex-col", m.mine ? "items-end" : "items-start", 묶음첫 ? "mt-3" : "mt-1")}>
      <div className={cn("flex items-end gap-1.5 max-w-[85%] sm:max-w-[75%]", m.mine && "flex-row-reverse")}>
        {!m.mine && (
          묶음첫 && 상대
            ? <span className="self-start shrink-0"><Avatar username={상대.name} colorIndex={상대.avatar_color} avatarUrl={상대.avatar_url} size="base" /></span>
            : <span aria-hidden className="w-7 shrink-0" />
        )}
        <button type="button" onClick={누름} aria-expanded={열림}
          className={cn(
            "min-w-0 px-3.5 py-2 rounded-2xl text-left text-sm leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere] transition-opacity",
            가림 ? "italic text-text-dim border border-dashed border-border bg-transparent"
              : m.mine ? "bg-accent-blue text-white"
              : "bg-bg-elevated text-text-primary border border-border-subtle",
            !가림 && m.mine && 묶음끝 && "rounded-br-sm",
            !가림 && !m.mine && 묶음첫 && "rounded-tl-sm",
            m.상태 === "보내는중" && "opacity-60",
            m.상태 === "실패" && "ring-1 ring-accent-red/60",
          )}>
          {글}
        </button>
        {곁글 && (
          <span className={cn("shrink-0 pb-0.5 text-2xs whitespace-nowrap",
            m.상태 === "실패" ? "text-accent-red font-semibold" : "text-text-dim")}>
            {곁글}
          </span>
        )}
      </div>
      {읽음 && <span className="mt-0.5 mr-1 text-2xs font-semibold text-accent-blue">읽음</span>}
      {전송됨 && <span className="mt-0.5 mr-1 text-2xs text-text-dim">전송됨</span>}
      {열림 && (
        <div ref={할일줄} role="group" aria-label="메시지 할 일"
          className={cn("mt-1.5 flex flex-wrap gap-1.5", m.mine ? "justify-end" : "justify-start pl-9")}>
          {children}
        </div>
      )}
    </div>
  );
}

/** 말풍선 아래의 할 일 단추 */
export function 작은단추({ 아이콘, 위험, onClick, children }: {
  아이콘: LucideIcon; 위험?: boolean; onClick: () => void; children: React.ReactNode;
}) {
  return (
    <button type="button" onClick={onClick}
      className={cn("flex items-center gap-1 px-2.5 py-1 rounded-full border text-2xs font-semibold transition-colors",
        위험 ? "border-accent-red/30 text-accent-red hover:bg-accent-red/10"
             : "border-border text-text-secondary hover:border-accent-blue/40 hover:text-accent-blue")}>
      <아이콘 size={11} /> {children}
    </button>
  );
}
