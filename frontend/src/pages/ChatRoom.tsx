/**
 * 대화방 — 1:1 메시지(사용자: "상대방이랑 채팅도 할 수 있도록 해줘").
 *
 *   · 말풍선 — 내 것은 오른쪽 파랑, 상대 것은 왼쪽(묶음 첫 줄에 아바타). 같은 사람이 같은 분에 연달아 보낸 것은
 *     묶어서 시각은 끝에만. 날이 바뀌면 가운데 날짜 줄. 상대가 읽은 내 마지막 메시지 아래에 '읽음'
 *   · 입력칸은 화면 아래 — 휴대폰은 아래 탭을 숨기고 그 자리에, 자판이 올라오면 자판 바로 위(글 상세의 댓글칸과 같다)
 *     PC 는 Enter 로 보내고 Shift+Enter 로 줄을 바꾼다. 휴대폰 자판의 Enter 는 줄바꿈 — 보내기는 단추로.
 *     한글을 조합하는 중의 Enter 는 글자를 끝내는 것이라 보내지 않는다(안 그러면 마지막 글자가 한 번 더 간다)
 *   · 보내면 바로 말풍선을 그리고(보내는 중) 서버가 받으면 시각을 단다. 못 보내면 '못 보냄' — 눌러서 다시 보내기
 *   · 새 메시지는 화면이 보이는 동안 묻는다 — 오가는 중이면 3초, 조용하면 차츰 10초까지. 30초마다 최근 것을 통째로
 *     다시 받아 상대가 지운 것·가려진 것도 열린 화면에 반영한다. 메시지 푸시가 오면 바로 묻는다
 *   · 바닥에 붙어 있으면 새 메시지를 따라 내려가고, 위로 올려 보던 중이면 '새 메시지 ↓' 만 띄운다
 *   · 맨 위로 올리면 이전 메시지를 더 받고, 보던 자리를 지킨다
 *   · 말풍선을 누르면 복사 · 삭제(내 것) · 신고(받은 것). 위 ⋯ 에 프로필 · 차단 · 나가기
 *
 * 다듬은 것(사용자: "메시지 개선할 거 있으면 개선해줘") —
 *   · 안 읽은 것이 있으면 '여기부터 안 읽은 메시지' 줄을 긋고, 안 읽은 것이 한 화면을 넘으면 그 줄부터 보인다
 *     (전에는 바닥으로만 가서, 안 읽은 서른 개 중 끝의 몇 개만 보고 앞의 것을 지나쳤다)
 *   · 대화 끝의 내 메시지를 상대가 아직 안 읽었으면 '전송됨'
 *   · 한 화면 넘게 위로 올라가 있으면 오른쪽 아래에 '맨 아래로' 동그라미
 *   · 쓰던 글은 방마다 남는다 — 뒤로 갔다 와도 입력칸에 그대로(utils/chatDraft)
 *   · 휴대폰은 앱 머리(검색·종)를 숨기고 이 방의 위 띠 하나만 — 두 띠가 쌓여 대화 칸이 좁았다(Layout)
 *
 * 나눈 자리 — 받고 보내는 일은 hooks/chat/, 그림은 components/dm/
 */
import { useCallback, useMemo, useRef } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { LogIn, MessageCircle } from "lucide-react";
import { dmApi, dm열쇠, type 대화상대 } from "@/api/dm";
import { useAuthStore } from "@/store/authStore";
import 신고창, { 신고보내기 } from "@/components/community/ReportModal";
import { 대화방머리 } from "@/components/dm/ChatHeader";
import { 메시지목록 } from "@/components/dm/MessageList";
import { 대화입력칸 } from "@/components/dm/ChatComposer";
import { 빈화면, 못불러옴 } from "@/components/ui";
import { use말풍선할일 } from "@/hooks/chat/useBubbleActions";
import { use대화방메뉴 } from "@/hooks/chat/useChatMenu";
import { use대화메시지 } from "@/hooks/chat/useChatMessages";
import { use대화스크롤 } from "@/hooks/chat/useChatScroll";
import { use확인, use알림 } from "@/hooks/useDialogs";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { use자판높이 } from "@/hooks/useSheet";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 대화줄들 } from "@/utils/chatTime";
import { 응답코드 } from "@/utils/errors";

export default function ChatRoom() {
  const { threadId } = useParams<{ threadId: string }>();
  // 방을 옮기면 처음부터 — 앞 방의 메시지·번호가 남지 않게
  return <대화방화면 key={threadId} 방번호={Number(threadId)} />;
}

function 대화방화면({ 방번호 }: { 방번호: number }) {
  const isLoggedIn = useAuthStore((s) => s.isLoggedIn);
  const navigate = useNavigate();
  const 넓음 = use넓은화면();
  const 자판 = use자판높이(!넓음);
  const { 묻기: 확인묻기, 화면: 확인화면 } = use확인();
  const { 보이기, 화면: 알림화면 } = use알림();
  const 옳은번호 = Number.isInteger(방번호) && 방번호 > 0;

  const 방질의 = useQuery({
    queryKey: dm열쇠.방(방번호),
    queryFn: () => dmApi.getThread(방번호),
    enabled: isLoggedIn && 옳은번호,
    staleTime: 30_000,
  });
  const 방 = 방질의.data;
  const 상대: 대화상대 | undefined = 방?.other;
  /* 탭 제목 — 아래의 로그인·없는 방 갈림보다 먼저(훅은 늘 같은 차례로) */
  use문서제목(상대 ? `${상대.name}님과의 메시지` : "메시지");

  const 틀 = useRef<HTMLDivElement>(null);
  /** 스크롤하는 곳 — 본문(Layout 의 main) */
  const 스크롤러 = useCallback((): HTMLElement | null =>
    (틀.current?.closest("main") as HTMLElement | null) ?? (document.scrollingElement as HTMLElement | null), []);
  const 대화 = use대화메시지({ 방번호, 열수있음: isLoggedIn && 옳은번호, 스크롤러, 보이기 });
  const { 메시지들, 상대읽음, 안읽은첫, 더있음, 처음, 처음오류 } = 대화;
  const { 바닥으로, 새것있음, 멀리 } = use대화스크롤({ 틀, 스크롤러, 자판, 메시지들, 할일: 대화.할일 });
  const 할일 = use말풍선할일(대화.set메시지들, 확인묻기, 보이기);
  const { 신고할, set신고할 } = 할일;
  const { 메뉴, 차단풀기 } = use대화방메뉴(방번호, 방, 확인묻기, 보이기);

  const 줄들 = useMemo(() => 대화줄들(메시지들, 상대읽음, { 안읽은첫, 앞에더있음: 더있음 }),
    [메시지들, 상대읽음, 안읽은첫, 더있음]);
  const 막힘글 = !방 || 방.can_send ? null
    : 방.i_blocked ? "차단한 상대예요. 차단을 풀면 다시 메시지를 주고받을 수 있어요."
    : !방.other.active ? "탈퇴했거나 이용이 멈춘 사용자라 메시지를 보낼 수 없어요."
    : "지금은 이 상대에게 메시지를 보낼 수 없어요.";

  // ── 그리기 ────────────────────────────────────────────────
  if (!isLoggedIn) {
    return (
      <빈화면 icon={LogIn} title="로그인하면 메시지를 볼 수 있어요"
        action={{ label: "로그인", onClick: () => navigate("/login") }} />
    );
  }
  const 없음 = !옳은번호 || 응답코드(방질의.error) === 404 || 응답코드(처음오류) === 404;
  if (없음) {
    return (
      <빈화면 icon={MessageCircle} title="대화를 찾을 수 없어요" hint="나간 대화방이거나 없는 주소예요"
        action={{ label: "메시지 목록으로", onClick: () => navigate("/messages", { replace: true }) }} />
    );
  }
  if (처음 === "실패") {
    return <못불러옴 사유={처음오류} 다시={() => { 대화.다시받기(); void 방질의.refetch(); }} />;
  }

  return (
    <>
      {/* 스크롤 고정(overflow-anchor)을 끈다 — 크롬은 내용이 바뀌면 보이던 말풍선을 제자리에 두려고 스크롤을 옮긴다.
          말풍선의 할 일 줄을 펼치면 아래로 붙은 대화가 위로 밀리고, 크롬이 그만큼 스크롤을 올려 펼친 줄이 입력칸
          뒤로 숨었다(브라우저에서 재 보고 알았다). 자리는 이 화면이 직접 잡는다(바닥 따라가기·이전 메시지 보정) */}
      {/* 앱 틀의 안쪽 여백(p-3·md:p-5)을 걷어 위 띠와 입력칸이 화면 끝까지 닿는다 — 휴대폰은 앱 머리를 숨기고 이
          띠가 맨 위에 붙는다(Layout). PC 는 입력칸이 본문 바닥에 붙는다(전에는 여백만큼 떠 있었다) */}
      <div ref={틀} className="min-h-screen flex flex-col [overflow-anchor:none] -mx-3 -my-3 md:-mx-5 md:-my-5">
        <대화방머리 상대={상대} 메뉴={메뉴} />

        <메시지목록 대화={대화} 줄들={줄들} 상대={상대} 할일={할일} 스크롤러={스크롤러} />

        <대화입력칸 방번호={방번호} 넓음={넓음} 자판={자판}
          막힘글={막힘글} 차단함={방?.i_blocked} 차단풀기={차단풀기} 보내기={대화.보내기}
          새것있음={새것있음} 멀리={멀리} 바닥으로={바닥으로} />
        {/* 휴대폰 — 입력칸(fixed)에 마지막 메시지가 가리지 않게. 자판이 올라오면 그 높이만큼 더(자판 자리) */}
        {!넓음 && (
          <div aria-hidden data-dm-bottom-space="" className="h-16"
            style={자판 > 0 ? { height: `calc(4rem + ${자판}px)` } : undefined} />
        )}
      </div>

      {신고할 && (
        <신고창 무엇="메시지" 대상={(신고할.body ?? "").slice(0, 60)} 닫기={() => set신고할(null)}
          보내기={(사유) => 신고보내기(() => dmApi.report(신고할.id, 사유), "메시지", 보이기)} />
      )}
      {확인화면}
      {알림화면}
    </>
  );
}
