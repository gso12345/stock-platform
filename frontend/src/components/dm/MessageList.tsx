/** 대화방의 메시지들 — 이전 것 더 받기, 날짜·안 읽은 줄, 말풍선과 그 할 일. 짧은 대화는 입력칸 쪽(아래)에 붙는다 */
import { useEffect, useRef } from "react";
import { Copy, Flag, RotateCw, Trash2 } from "lucide-react";
import type { 대화상대 } from "@/api/dm";
import Avatar from "@/components/community/Avatar";
import { cn } from "@/components/ui";
import type { 말풍선할일 } from "@/hooks/chat/useBubbleActions";
import type { 대화메시지 } from "@/hooks/chat/useChatMessages";
import type { 대화줄 } from "@/utils/chatTime";
import { 말풍선, 작은단추 } from "./ChatBubble";

export function 메시지목록({ 대화, 줄들, 상대, 할일, 스크롤러 }: {
  대화: 대화메시지;
  줄들: 대화줄[];
  상대?: 대화상대;
  할일: 말풍선할일;
  스크롤러: () => HTMLElement | null;
}) {
  const { 더있음, 처음, 이전받는중, 이전받기, 보내기 } = 대화;
  const { 고른것, set고른것, set신고할, 복사, 지우기, 버리기 } = 할일;
  const 위끝 = useRef<HTMLButtonElement>(null);

  /* 맨 위 '이전 메시지 보기' 가 보이면 저절로 — 대화가 짧아 화면이 안 차면 곧바로 더 받는다 */
  useEffect(() => {
    const 단추 = 위끝.current;
    if (!단추 || !더있음 || 처음 !== "됨" || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((들) => { if (들.some((x) => x.isIntersecting)) void 이전받기(); },
      { root: 스크롤러(), rootMargin: "200px 0px 0px 0px" });
    io.observe(단추);
    return () => io.disconnect();
  }, [더있음, 처음, 이전받기, 스크롤러]);

  return (
    <div className="flex-1 flex flex-col justify-end">
      <div className="w-full max-w-2xl mx-auto px-2 sm:px-4 pt-2 pb-4">
        {더있음 && (
          <div className="flex justify-center py-2">
            <button ref={위끝} type="button" onClick={() => void 이전받기()} disabled={이전받는중}
              className="px-3 py-1.5 rounded-full text-xs text-text-muted hover:text-accent-blue hover:bg-bg-elevated transition-colors disabled:opacity-50">
              {이전받는중 ? "불러오는 중…" : "이전 메시지 보기"}
            </button>
          </div>
        )}
        {처음 === "받는중" ? (
          <div aria-busy="true" aria-label="메시지를 불러오는 중" className="flex flex-col gap-2 py-4">
            {[0, 1, 2].map((i) => (
              <div key={i} className={cn("h-9 rounded-2xl bg-bg-elevated animate-pulse",
                i % 2 ? "self-end w-1/2" : "self-start w-2/3")} />
            ))}
          </div>
        ) : 줄들.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-10 text-center">
            {상대 && <Avatar username={상대.name} colorIndex={상대.avatar_color} avatarUrl={상대.avatar_url} size="xl" />}
            <p className="text-sm font-semibold text-text-primary">{상대?.name ?? ""}</p>
            <p className="text-xs text-text-muted break-keep">아직 나눈 메시지가 없어요. 먼저 인사를 건네 보세요</p>
          </div>
        ) : (
          <div role="log" aria-live="polite" aria-label={`${상대?.name ?? "상대"}님과의 대화`} className="flex flex-col">
            {줄들.map((줄) => 줄.종류 === "날짜" ? (
              <div key={줄.key} className="flex justify-center my-3">
                <span className="px-3 py-1 rounded-full bg-bg-elevated text-2xs text-text-muted">{줄.글}</span>
              </div>
            ) : 줄.종류 === "안읽음" ? (
              <div key={줄.key} data-dm-unread-line="" className="flex items-center gap-2 my-3 px-1">
                <span aria-hidden className="flex-1 h-px bg-accent-blue/30" />
                <span className="text-2xs font-semibold text-accent-blue">여기부터 안 읽은 메시지</span>
                <span aria-hidden className="flex-1 h-px bg-accent-blue/30" />
              </div>
            ) : (
              <말풍선 key={줄.key} 줄={줄} 상대={상대} 열림={고른것 === 줄.key}
                누름={() => set고른것((k) => (k === 줄.key ? null : 줄.key))}>
                {줄.m.상태 === "실패" ? (
                  <>
                    <작은단추 아이콘={RotateCw} onClick={() => { set고른것(null); void 보내기(줄.m.body ?? "", 줄.m); }}>다시 보내기</작은단추>
                    <작은단추 아이콘={Trash2} 위험 onClick={() => 버리기(줄.m)}>지우기</작은단추>
                  </>
                ) : (
                  <>
                    {!줄.m.deleted && !줄.m.blinded && 줄.m.body && (
                      <작은단추 아이콘={Copy} onClick={() => void 복사(줄.m)}>복사</작은단추>
                    )}
                    {줄.m.mine && 줄.m.id > 0 && !줄.m.deleted && (
                      <작은단추 아이콘={Trash2} 위험 onClick={() => 지우기(줄.m)}>삭제</작은단추>
                    )}
                    {!줄.m.mine && 줄.m.id > 0 && !줄.m.deleted && !줄.m.blinded && (
                      <작은단추 아이콘={Flag} 위험 onClick={() => { set고른것(null); set신고할(줄.m); }}>신고</작은단추>
                    )}
                  </>
                )}
              </말풍선>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
