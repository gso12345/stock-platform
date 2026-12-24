/** 대화방의 메시지 — 처음 받기, 새 것 묻기, 읽음 알리기, 이전 것 더 받기, 보내기. */
import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { dmApi, dm열쇠, type 대화방줄 } from "@/api/dm";
import { DM_MAX } from "@/constants/community";
import { use메시지푸시, 대화알림닫기 } from "@/hooks/useDmPush";
import { 메시지합치기, 바뀐것있나, 안읽은첫번호, type 표시메시지 } from "@/utils/chatTime";
import { 응답코드 } from "@/utils/errors";

/** 새 메시지를 묻는 간격 — 오가는 중이면 자주, 조용하면 차츰 늘린다. 실패하면 더 늘린다 */
export const 묻기간격 = { 처음: 3_000, 최대: 10_000, 실패최대: 30_000 } as const;
/** 이만큼마다 최근 것을 통째로 다시 받는다 — 상대가 지운 것·가려진 것을 열린 화면에도 */
export const 다시받기간격 = 30_000;

/** 그린 직후 스크롤 — 처음(안 읽은 줄 또는 바닥) · 바닥 · 새 것 붙임 · 이전 것을 위에 붙인 뒤 보던 자리 */
export type 그림할일 = { 종류: "처음" } | { 종류: "바닥" } | { 종류: "추가" } | { 종류: "보정"; 높이: number; 위치: number };

/**
 * @param 열수있음 로그인했고 방 번호가 맞다 — 아니면 묻지 않는다
 * @param 스크롤러 스크롤하는 본문 — 이전 것을 위에 붙이기 전에 보던 자리를 잰다
 */
export function use대화메시지({ 방번호, 열수있음, 스크롤러, 보이기 }: {
  방번호: number;
  열수있음: boolean;
  스크롤러: () => HTMLElement | null;
  보이기: (글: string, 종류?: "success" | "error") => void;
}) {
  const qc = useQueryClient();
  const [메시지들, set메시지들] = useState<표시메시지[]>([]);
  const [더있음, set더있음] = useState(false);
  const [상대읽음, set상대읽음] = useState(0);
  const [처음, set처음] = useState<"받는중" | "됨" | "실패">("받는중");
  const [처음오류, set처음오류] = useState<unknown>(null);
  const [다시시도, set다시시도] = useState(0);
  const [이전받는중, set이전받는중] = useState(false);
  /** 방을 열 때 안 읽은 첫 메시지 — 그 앞에 줄을 긋는다. 방에 있는 동안은 그대로 둔다 */
  const [안읽은첫, set안읽은첫] = useState<number | null>(null);

  /** 서버에서 받은 가장 큰 번호 — '이 다음 것' 을 묻는다. 내가 보낸 것으로는 올리지 않는다(그 사이 상대 것을 건너뛴다) */
  const 마지막번호 = useRef(0);
  const 간격 = useRef<number>(묻기간격.처음);
  const 묻는중 = useRef(false);
  const 이전받는참 = useRef(false);
  const 마지막전체 = useRef(Date.now());
  const 읽음보냄 = useRef(0);
  /** 메시지를 바꿀 때 남기는 '그린 직후 할 스크롤' — useChatScroll 이 본다 */
  const 할일 = useRef<그림할일 | null>(null);
  const 임시순번 = useRef(0);
  const 메시지참조 = useRef<표시메시지[]>([]);
  메시지참조.current = 메시지들;

  // ── 처음 받기 ─────────────────────────────────────────────
  useEffect(() => {
    if (!열수있음) return;
    let 끝 = false;
    set처음("받는중");
    dmApi.getMessages(방번호).then((r) => {
      if (끝) return;
      할일.current = { 종류: "처음" };
      set메시지들(r.items);
      set더있음(r.has_more);
      set상대읽음(r.other_read_id);
      // 서버는 안 읽은 것을 다 담아 준다(그 앞 다섯 줄과 함께) — 읽음을 보내기 전의 '내가 읽은 곳' 으로 줄을 정한다
      set안읽은첫(안읽은첫번호(r.items, r.my_read_id));
      마지막번호.current = r.items.length ? r.items[r.items.length - 1].id : 0;
      마지막전체.current = Date.now();
      set처음("됨");
    }).catch((e) => {
      if (끝) return;
      set처음오류(e);
      set처음("실패");
    });
    return () => { 끝 = true; };
  }, [방번호, 열수있음, 다시시도]);

  // ── 새 것 묻기 ────────────────────────────────────────────
  const 새로묻기 = useCallback(async () => {
    if (묻는중.current) return;
    묻는중.current = true;
    try {
      let 받은수 = 0;
      if (Date.now() - 마지막전체.current >= 다시받기간격) {
        /* 최근 것을 통째로 — 이미 받은 번호까지만 합친다. 새 번호는 아래 '다음 것' 이 차례대로 받는다
           (여기서 번호를 올리면, 30개보다 많이 쌓였을 때 그 사이를 건너뛴다) */
        const r = await dmApi.getMessages(방번호);
        마지막전체.current = Date.now();
        set상대읽음(r.other_read_id);
        const 받은것 = r.items.filter((m) => m.id <= 마지막번호.current);
        if (바뀐것있나(메시지참조.current, 받은것)) set메시지들((v) => 메시지합치기(v, 받은것));
      }
      for (let 번 = 0; 번 < 5; 번++) {
        const r = await dmApi.getMessages(방번호, { after_id: 마지막번호.current });
        set상대읽음(r.other_read_id);
        if (r.items.length) {
          마지막번호.current = r.items[r.items.length - 1].id;
          if (바뀐것있나(메시지참조.current, r.items)) {
            받은수 += r.items.length;
            할일.current = { 종류: "추가" };
            set메시지들((v) => 메시지합치기(v, r.items));
          }
        }
        if (!r.has_more) break;
      }
      간격.current = 받은수 > 0 ? 묻기간격.처음 : Math.min(Math.round(간격.current * 1.5), 묻기간격.최대);
    } catch {
      간격.current = Math.min(간격.current * 2, 묻기간격.실패최대);
    } finally {
      묻는중.current = false;
    }
  }, [방번호]);

  // ── 읽음 ──────────────────────────────────────────────────
  const 읽음알리기 = useCallback(() => {
    if (document.visibilityState === "hidden") return;
    let 상대최신 = 0;
    let 끝번호 = 0;
    for (const m of 메시지참조.current) {
      if (m.id <= 0) continue;
      끝번호 = Math.max(끝번호, m.id);
      if (!m.mine) 상대최신 = Math.max(상대최신, m.id);
    }
    if (상대최신 <= 읽음보냄.current) return;
    읽음보냄.current = 끝번호;
    // 목록의 수를 먼저 지운다 — 뒤로 가서 목록을 볼 때 서버를 기다리지 않게
    qc.setQueryData<{ items: 대화방줄[] }>(dm열쇠.목록, (v) =>
      v && { ...v, items: v.items.map((t) => (t.id === 방번호 ? { ...t, unread: 0 } : t)) });
    dmApi.markRead(방번호, 끝번호)
      .then(() => {
        qc.invalidateQueries({ queryKey: dm열쇠.안읽음 });
        qc.invalidateQueries({ queryKey: dm열쇠.목록 });
      })
      .catch(() => { 읽음보냄.current = 0; });
    void 대화알림닫기(방번호);
  }, [방번호, qc]);

  useEffect(() => { if (처음 === "됨") 읽음알리기(); }, [메시지들, 처음, 읽음알리기]);

  // ── 묻기 돌리기 — 화면이 보이는 동안만 ─────────────────────
  useEffect(() => {
    if (처음 !== "됨") return;
    let 끝 = false;
    let 시계: ReturnType<typeof setTimeout> | undefined;
    const 돌기 = async () => {
      if (끝) return;
      if (document.visibilityState !== "hidden") await 새로묻기();
      if (!끝) 시계 = setTimeout(돌기, 간격.current);
    };
    시계 = setTimeout(돌기, 간격.current);
    const 보임 = () => {
      if (document.visibilityState !== "visible") return;
      간격.current = 묻기간격.처음;
      void 새로묻기().then(읽음알리기);
    };
    document.addEventListener("visibilitychange", 보임);
    return () => {
      끝 = true;
      if (시계) clearTimeout(시계);
      document.removeEventListener("visibilitychange", 보임);
    };
  }, [처음, 새로묻기, 읽음알리기]);

  use메시지푸시((번호) => {
    if (처음 !== "됨" || (번호 != null && 번호 !== 방번호)) return;
    간격.current = 묻기간격.처음;
    void 새로묻기();
  });

  // ── 이전 메시지 ───────────────────────────────────────────
  const 이전받기 = useCallback(async () => {
    const 첫 = 메시지참조.current.find((m) => m.id > 0);
    if (이전받는참.current || !첫) return;
    이전받는참.current = true;
    set이전받는중(true);
    try {
      const r = await dmApi.getMessages(방번호, { before_id: 첫.id });
      const el = 스크롤러();
      할일.current = el ? { 종류: "보정", 높이: el.scrollHeight, 위치: el.scrollTop } : null;
      set메시지들((v) => 메시지합치기(v, r.items));
      set더있음(r.has_more);
    } catch {
      보이기("이전 메시지를 불러오지 못했어요", "error");
    } finally {
      이전받는참.current = false;
      set이전받는중(false);
    }
  }, [방번호, 스크롤러, 보이기]);

  // ── 보내기 ────────────────────────────────────────────────
  const 보내기 = useCallback(async (글: string, 다시?: 표시메시지) => {
    const 본문 = 글.trim();
    if (!본문 || 본문.length > DM_MAX) return;
    const 임시 = 다시?.임시 ?? `t${--임시순번.current}`;
    할일.current = { 종류: "바닥" };
    if (다시) {
      set메시지들((v) => v.map((m) => (m.임시 === 임시 ? { ...m, 상태: "보내는중" } : m)));
    } else {
      set메시지들((v) => [...v, {
        id: 임시순번.current, mine: true, body: 본문, deleted: false, blinded: false,
        created_at: new Date().toISOString(), 상태: "보내는중", 임시,
      }]);
    }
    try {
      const m = await dmApi.send(방번호, 본문);
      set메시지들((v) => 메시지합치기(v.filter((x) => x.임시 !== 임시), [m]));
      간격.current = 묻기간격.처음;
      qc.invalidateQueries({ queryKey: dm열쇠.목록 });
    } catch (e) {
      set메시지들((v) => v.map((x) => (x.임시 === 임시 ? { ...x, 상태: "실패" } : x)));
      const 코드 = 응답코드(e);
      if (코드 === 403) {
        보이기("메시지를 보낼 수 없어요", "error");
        qc.invalidateQueries({ queryKey: dm열쇠.방(방번호) });
      } else if (코드 === 429) {
        보이기("너무 빨리 보내고 있어요. 잠시 뒤 다시 보내 주세요", "error");
      } else {
        보이기("보내지 못했어요. 말풍선을 눌러 다시 보낼 수 있어요", "error");
      }
    }
  }, [방번호, qc, 보이기]);

  const 다시받기 = useCallback(() => set다시시도((n) => n + 1), []);

  return {
    메시지들, set메시지들, 더있음, 상대읽음, 안읽은첫, 처음, 처음오류, 다시받기, 이전받는중, 이전받기, 보내기, 할일,
  };
}

export type 대화메시지 = ReturnType<typeof use대화메시지>;
