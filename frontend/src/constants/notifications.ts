/**
 * 알림 종류 — 서버(_NOTI_KINDS)와 같은 여섯 가지여야 한다.
 *
 * 종(NotificationBell)과 설정 화면이 같은 목록·같은 문구를 쓰도록 한곳에 모은다.
 * 따로 두면 한쪽에만 종류를 추가했을 때 설정에서 끌 수 없는 알림이 생긴다.
 */
import { Heart, MessageSquare, CornerDownRight, UserPlus, Bell, Send, Crown } from "lucide-react";

export type NotificationKind =
  | "comment" | "reply" | "post_like" | "comment_like" | "follow"
  /** 1:1 메시지 — 알림 목록에는 안 쌓이고(메시지 아이콘이 따로 센다) 휴대폰 알림만 간다 */
  | "dm"
  /** 걸어 둔 가격에 닿았을 때. 사람이 한 일이 아니라 actor 가 없다 */
  | "price_alert"
  /** 팔로우한 투자 대가의 새 13F 공시 — symbol 이 대가 id(market 'GURU'). actor 가 없다 */
  | "guru_filing";

export interface KindMeta {
  /** 알림 목록에 쓰는 문구 — 앞에 보낸 사람 이름이 붙는다 */
  text: string;
  /** 설정 화면에 쓰는 짧은 이름 */
  label: string;
  /** 설정 화면의 보조 설명 */
  desc: string;
  Icon: typeof Heart;
  cls: string;
}

export const KIND_META: Record<NotificationKind, KindMeta> = {
  comment: {
    text: "님이 회원님의 글에 댓글을 남겼습니다",
    label: "내 글의 댓글",
    desc: "내가 쓴 글에 댓글이 달릴 때",
    Icon: MessageSquare, cls: "text-accent-blue",
  },
  reply: {
    text: "님이 회원님의 댓글에 답글을 남겼습니다",
    label: "내 댓글의 답글",
    desc: "내가 쓴 댓글에 답글이 달릴 때",
    Icon: CornerDownRight, cls: "text-accent-blue",
  },
  post_like: {
    text: "님이 회원님의 글을 좋아합니다",
    label: "글 좋아요",
    desc: "내가 쓴 글이 좋아요를 받을 때",
    Icon: Heart, cls: "text-accent-red",
  },
  comment_like: {
    text: "님이 회원님의 댓글을 좋아합니다",
    label: "댓글 좋아요",
    desc: "내가 쓴 댓글이 좋아요를 받을 때",
    Icon: Heart, cls: "text-accent-red",
  },
  follow: {
    text: "님이 회원님을 팔로우했습니다",
    label: "새 팔로워",
    desc: "누군가 나를 팔로우할 때",
    Icon: UserPlus, cls: "text-accent-green",
  },
  dm: {
    text: "님이 메시지를 보냈습니다",
    label: "메시지",
    desc: "누군가 나에게 메시지를 보낼 때(휴대폰 알림)",
    Icon: Send, cls: "text-accent-blue",
  },
  price_alert: {
    /* 이것만 앞에 사람 이름이 안 붙는다. 사람이 한 일이 아니기 때문이다 —
       목록에서 actor 가 없으면 이름을 안 그리고 preview 만 보여준다. */
    text: "",
    label: "가격 알림",
    desc: "걸어 둔 가격에 닿았을 때",
    Icon: Bell, cls: "text-accent-orange",
  },
  guru_filing: {
    /* 가격 알림처럼 사람이 한 일이 아니다 — 이름 없이 '투자 대가 새 공시' 와 내용(누가·몇 분기·사고판 수)만 */
    text: "",
    label: "투자 대가 새 공시",
    desc: "팔로우한 투자 대가가 새 13F 공시를 냈을 때",
    Icon: Crown, cls: "text-accent-yellow",
  },
};

/** 이름 뒤에 붙는 글 — 묶인 좋아요는 "님 외 12명이 …". 휴대폰 알림(backend push_service)과 같은 말이다 */
export function 알림글(kind: NotificationKind, 사람수 = 1): string {
  const 글 = (KIND_META[kind] ?? KIND_META.comment).text;
  return 사람수 > 1 ? 글.replace("님이", `님 외 ${사람수 - 1}명이`) : 글;
}

/** 설정 화면에 보여줄 순서 */
export const NOTIFICATION_KINDS: NotificationKind[] = [
  "comment", "reply", "post_like", "comment_like", "follow", "dm",
];
/* 가격 알림은 설정 목록에 안 넣는다 — 끄고 켜는 것이 알림마다 따로
   있어서(종목 상세의 알림 버튼), 여기서 통째로 끄면 어느 쪽이 이기는지
   헷갈린다. 투자 대가 새 공시도 같다 — 대가 화면의 알림 단추로 켜고 끈다. */

/** 알림이 가리키는 화면 — 목록과 설정이 같은 규칙을 쓰도록 여기에 둔다 */
export function notificationHref(n: {
  kind: string; post_id: number | null; actor_id: number | null; symbol?: string | null; market?: string | null;
}) {
  if (n.kind === "price_alert") {
    return n.symbol && n.market ? `/stocks/${n.market}/${encodeURIComponent(n.symbol)}` : null;
  }
  if (n.kind === "guru_filing") return n.symbol ? `/gurus/${encodeURIComponent(n.symbol)}` : "/gurus";
  if (n.kind === "follow") return n.actor_id ? `/profile/${n.actor_id}` : null;
  return n.post_id ? `/post/${n.post_id}` : null;
}
