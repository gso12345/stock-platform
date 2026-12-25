/**
 * 알림 목록 — 헤더의 종과 전체 알림 화면이 같은 목록을 쓴다.
 *
 * 따로 만들면 한쪽 문구·동작만 고쳐져 두 화면이 갈라진다.
 */
import { useNavigate } from "react-router-dom";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { communityApi } from "@/api/stocks";
import Avatar from "@/components/community/Avatar";
import { KIND_META, notificationHref, 알림글, type NotificationKind } from "@/constants/notifications";
import { timeAgo } from "@/utils/formatters";

export interface NotificationItem {
  id: number;
  kind: NotificationKind;
  post_id: number | null;
  comment_id: number | null;
  preview: string | null;
  is_read: boolean;
  created_at: string;
  /** 이 줄에 묶인 사람 수 — 같은 글의 좋아요는 한 줄로 온다. 나머지는 늘 1 */
  count?: number;
  /** 묶인 줄이면 가장 최근에 누른 사람 */
  actor_id: number | null;
  actor_name: string;
  actor_color: number;
  actor_avatar: string | null;
  /** 가격 알림만 채워진다 — 눌렀을 때 갈 종목 */
  symbol?: string | null;
  market?: string | null;
}

/**
 * 알림 목록 캐시에서 한 줄의 읽음 표시만 바꾼다.
 *
 * 목록이 두 모양으로 담긴다 — 종(notiList)은 배열, 전체 화면(notiPage)은
 * {items:[...]} 다. 한쪽만 고치면 종에서 읽은 것이 전체 화면에서는
 * 안 읽은 채로 남는다.
 */
export function 표시하기<T>(prev: T, id: number, 읽음: boolean): T {
  const 바꾸기 = (arr: NotificationItem[]) =>
    arr.map((n) => (n.id === id ? { ...n, is_read: 읽음 } : n));
  if (Array.isArray(prev)) return 바꾸기(prev as NotificationItem[]) as unknown as T;
  const o = prev as { items?: NotificationItem[] } | undefined;
  if (o && Array.isArray(o.items)) return { ...o, items: 바꾸기(o.items) } as unknown as T;
  return prev;
}

/**
 * 목록에서 한 줄을 뺀다.
 *
 * 커뮤니티 댓글이 이미 이렇게 한다 — 지우면 목록에서 곧바로 빠지고
 * 서버는 뒤따라간다. 알림만 서버를 기다렸다 목록을 통째로 다시 받았다.
 * 왕복이 둘이라 누르고 나서 한참을 그 줄이 그대로 남아 있었고,
 * 안 지워진 줄 알고 한 번 더 누르게 된다.
 */
export function 빼기<T>(prev: T, id: number): T {
  const 빼내 = (arr: NotificationItem[]) => arr.filter((n) => n.id !== id);
  if (Array.isArray(prev)) return 빼내(prev as NotificationItem[]) as unknown as T;
  const o = prev as { items?: NotificationItem[]; total?: number } | undefined;
  if (o && Array.isArray(o.items)) {
    const 남은것 = 빼내(o.items);
    /* total 이 있으면 같이 줄인다. 안 줄이면 '3건' 이라 적힌 밑에
       두 줄만 남는다 */
    return {
      ...o,
      items: 남은것,
      ...(typeof o.total === "number"
        ? { total: Math.max(0, o.total - (o.items.length - 남은것.length)) }
        : {}),
    } as unknown as T;
  }
  return prev;
}

/** 읽은 줄만 뺀다. '읽은 알림 정리' 가 쓴다 */
export function 읽은것빼기<T>(prev: T): T {
  const 빼내 = (arr: NotificationItem[]) => arr.filter((n) => !n.is_read);
  if (Array.isArray(prev)) return 빼내(prev as NotificationItem[]) as unknown as T;
  const o = prev as { items?: NotificationItem[]; total?: number } | undefined;
  if (o && Array.isArray(o.items)) {
    const 남은것 = 빼내(o.items);
    return {
      ...o,
      items: 남은것,
      ...(typeof o.total === "number"
        ? { total: Math.max(0, o.total - (o.items.length - 남은것.length)) }
        : {}),
    } as unknown as T;
  }
  return prev;
}

/** 목록 전체를 읽음으로. '모두 읽음' 이 쓴다 */
export function 모두읽음<T>(prev: T): T {
  const 다 = (arr: NotificationItem[]) => arr.map((n) => (n.is_read ? n : { ...n, is_read: true }));
  if (Array.isArray(prev)) return 다(prev as NotificationItem[]) as unknown as T;
  const o = prev as { items?: NotificationItem[] } | undefined;
  if (o && Array.isArray(o.items)) return { ...o, items: 다(o.items) } as unknown as T;
  return prev;
}

/** 받아 둔 알림 목록을 모두 고친다 — 종(notiList)과 전체 화면의 쪽들(notiPage 1, 2 …). 되돌리는 함수를 돌려준다.
 *  받은 때는 그대로 둔다: 고친 순간을 새로 받은 때로 치면, 오래된 목록이 새것 대접을 받아 새 알림이 안 보인다 */
export function 알림모두고치기(qc: QueryClient, 고치기: <T>(목록: T) => T): () => void {
  const 앞 = ["notiList", "notiPage"].flatMap((첫칸) => qc.getQueryCache().findAll({ queryKey: [첫칸] }))
    .map((q) => ({ 열쇠: q.queryKey, 자료: q.state.data, 때: { updatedAt: q.state.dataUpdatedAt } }));
  for (const { 열쇠, 자료, 때 } of 앞) qc.setQueryData(열쇠, 고치기(자료), 때);
  return () => {
    for (const { 열쇠, 자료, 때 } of 앞) {
      qc.setQueryData(열쇠, 자료, 때);
      qc.invalidateQueries({ queryKey: 열쇠, exact: true });      // 그사이 다른 줄을 지웠을 수 있다 — 서버의 것으로 맞춘다
    }
  };
}

export default function NotificationList({
  items,
  onNavigate,
  /** 손가락으로 누르는 화면에서는 행을 넉넉하게 잡는다 */
  roomy = false,
}: {
  items: NotificationItem[];
  onNavigate?: () => void;
  roomy?: boolean;
}) {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const 안읽은수줄이기 = () =>
    qc.setQueryData<{ count: number; capped: boolean } | undefined>(["notiUnread"], (prev) =>
      prev ? { ...prev, count: Math.max(0, (prev.count ?? 0) - 1) } : prev);
  /** 읽음·지우기 — 화면에서 먼저 바꾸고 서버에는 뒤에 알린다. 실패하면 되돌린다. 서버를 기다렸다 바꾸면 누르고 나서
   *  한참 그대로라 안 눌린 줄 알고 한 번 더 누른다 */
  const 먼저바꾸기 = (n: NotificationItem, 고치기: <T>(목록: T) => T, 보내기: () => Promise<unknown>) => {
    const 되돌리기 = 알림모두고치기(qc, 고치기);
    if (!n.is_read) 안읽은수줄이기();
    보내기().catch(() => {
      되돌리기();
      qc.invalidateQueries({ queryKey: ["notiUnread"] });
    });
  };

  const open = (n: NotificationItem) => {
    onNavigate?.();
    if (!n.is_read) 먼저바꾸기(n, (목록) => 표시하기(목록, n.id, true), () => communityApi.markNotificationRead(n.id));
    const href = notificationHref(n);
    if (href) navigate(href);
  };

  const 지우기 = (n: NotificationItem) =>
    먼저바꾸기(n, (목록) => 빼기(목록, n.id), () => communityApi.deleteNotification(n.id));

  return (
    <ul>
      {items.map((n) => {
        const meta = KIND_META[n.kind] ?? KIND_META.comment;
        /* 사람이 한 일이 아닌 알림(가격 알림)은 보낸 사람이 없다.
           그대로 그리면 빈 동그라미와 이름 없는 문장 — "님이 ..." 도 아닌
           그냥 빈칸 — 이 남는다. 아이콘 하나와 내용만 보여 준다. */
        const 사람이_한_일 = n.actor_id != null && !!n.actor_name;
        return (
          /* 지우기 단추가 줄 버튼 **안**에 있으면 안 된다 — 버튼 안의
             버튼은 잘못된 HTML 이고, 브라우저에 따라 바깥 버튼이 같이
             눌린다(지워 놓고 그 글로 넘어간다). 형제로 두고 겹쳐 놓는다 */
          <li key={n.id} className="relative group/noti">
            <button
              onClick={() => open(n)}
              className={`w-full flex gap-2.5 text-left border-b border-border/50 hover:bg-bg-elevated transition-colors ${
                roomy ? "px-4 py-3.5 pr-10" : "px-3 py-2.5 pr-9"
              } ${n.is_read ? "" : "bg-accent-blue/5"}`}
            >
              <div className="relative shrink-0">
                {사람이_한_일 ? (
                  <>
                    <Avatar username={n.actor_name} colorIndex={n.actor_color}
                            avatarUrl={n.actor_avatar} size={roomy ? "md" : "base"} />
                    <meta.Icon size={11}
                      className={`absolute -bottom-0.5 -right-0.5 p-[1px] rounded-full bg-bg-card ${meta.cls}`} />
                  </>
                ) : (
                  <div className={`flex items-center justify-center rounded-full bg-bg-elevated border border-border ${
                    roomy ? "w-8 h-8" : "w-7 h-7"
                  }`}>
                    <meta.Icon size={roomy ? 15 : 13} className={meta.cls} />
                  </div>
                )}
              </div>
              <div className="flex-1 min-w-0">
                {/* break-keep: 한글은 어절 단위로 끊어야 "남겼습니 / 다"처럼
                    낱말이 잘리지 않는다. 좁은 화면에서 특히 눈에 띈다 */}
                <p className="text-xs text-text-secondary leading-snug break-keep">
                  {사람이_한_일 ? (
                    <>
                      <span className="font-semibold text-text-primary">{n.actor_name}</span>
                      {알림글(n.kind, n.count)}
                    </>
                  ) : (
                    <span className="font-semibold text-text-primary">{meta.label}</span>
                  )}
                </p>
                {n.preview && (
                  <p className={`mt-0.5 line-clamp-2 break-keep ${
                    사람이_한_일 ? "text-2xs text-text-dim" : "text-xs text-text-secondary"
                  }`}>{n.preview}</p>
                )}
                <p className="mt-0.5 text-2xs text-text-dim">{timeAgo(n.created_at)}</p>
              </div>
              {!n.is_read && (
                <span className="mt-1 w-1.5 h-1.5 rounded-full bg-accent-blue shrink-0" aria-hidden />
              )}
            </button>
            {/* 손가락 화면에는 hover 가 없다. 늘 보이게 두되 흐리게 —
                opacity 로만 숨기면 눌리기는 하는데 안 보여서 더 나쁘다 */}
            <button
              onClick={() => 지우기(n)}
              aria-label="알림 지우기"
              className={`absolute top-1/2 -translate-y-1/2 p-1.5 rounded-lg text-text-dim
                          opacity-60 sm:opacity-0 sm:group-hover/noti:opacity-100 focus-visible:opacity-100
                          hover:text-accent-red hover:bg-accent-red/10 transition-all ${
                roomy ? "right-2" : "right-1.5"
              }`}
            >
              <X size={13} />
            </button>
          </li>
        );
      })}
    </ul>
  );
}
