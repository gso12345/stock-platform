/** 대화방의 스크롤 — 바닥 따라가기, 자판이 올라올 때 같이 올리기, 이전 것을 위에 붙인 뒤 보던 자리 지키기. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { 표시메시지 } from "@/utils/chatTime";
import type { 그림할일 } from "./useChatMessages";

/** 바닥에서 이만큼 안이면 '바닥에 붙어 있다' — 새 메시지가 오면 따라 내려간다 */
const 바닥여유 = 80;

/**
 * @param 스크롤러 스크롤하는 본문(Layout 의 main)
 * @param 자판     휴대폰 자판의 높이(PC 는 0)
 * @param 할일     메시지를 바꾼 쪽이 남긴 '그린 직후 할 스크롤' — 한 번 하고 비운다
 */
export function use대화스크롤({ 틀, 스크롤러, 자판, 메시지들, 할일 }: {
  틀: RefObject<HTMLDivElement>;
  스크롤러: () => HTMLElement | null;
  자판: number;
  메시지들: 표시메시지[];
  할일: { current: 그림할일 | null };
}) {
  const [새것있음, set새것있음] = useState(false);
  /** 바닥에서 한 화면 넘게 올라가 있다 — '맨 아래로' 를 띄운다 */
  const [멀리, set멀리] = useState(false);
  const 바닥붙음 = useRef(true);

  const 바닥으로 = useCallback((부드럽게 = false) => {
    const el = 스크롤러();
    if (!el) return;
    try {
      el.scrollTo({ top: el.scrollHeight, behavior: 부드럽게 ? "smooth" : "auto" });
    } catch {
      el.scrollTop = el.scrollHeight;
    }
    바닥붙음.current = true;
    set새것있음(false);
    set멀리(false);
  }, [스크롤러]);

  /* 스크롤할 때마다 — 바닥에 붙었나, 한 화면 넘게 올라갔나. '맨 아래로' 는 위로 올릴 때만 새로 띄운다 —
     눌러서 부드럽게 내려가는 동안 아직 멀다며 다시 떴다 사라지지 않게 */
  const 앞스크롤 = useRef(0);
  useEffect(() => {
    const el = 스크롤러();
    if (!el) return;
    const 볼때 = () => {
      const 남은 = el.scrollHeight - el.scrollTop - el.clientHeight;
      const 올림 = el.scrollTop < 앞스크롤.current;
      앞스크롤.current = el.scrollTop;
      바닥붙음.current = 남은 < 바닥여유;
      if (바닥붙음.current) set새것있음(false);
      set멀리((v) => 남은 > el.clientHeight && (v || 올림));
    };
    el.addEventListener("scroll", 볼때, { passive: true });
    return () => el.removeEventListener("scroll", 볼때);
  }, [스크롤러]);

  /* 자판이 올라오면(휴대폰) 대화도 그만큼 올린다(사용자: "메시지를 입력할 때 키보드에 가려서 화면이 안보여").
     입력칸만 자판 위로 올라가고 대화는 제자리라, 마지막 메시지들이 자판 뒤에 숨었다. 아래 여백을 자판만큼 늘리고
     (아래 '자판 자리') 늘어난 만큼 내려서, 보던 아래쪽 — 대개 마지막 메시지 — 이 입력칸 바로 위에 그대로 보이게
     한다. 자판이 내려가면 거꾸로. 아이폰이 화면을 밀어 올리면(offsetTop) 자판 높이가 그만큼 작게 재여 같이 맞는다 */
  const 앞자판 = useRef(0);
  useLayoutEffect(() => {
    const 차이 = 자판 - 앞자판.current;
    앞자판.current = 자판;
    if (!차이) return;
    const el = 스크롤러();
    if (el) el.scrollTop += 차이;
  }, [자판, 스크롤러]);

  /* 그린 직후 — 처음이면 안 읽은 줄이나 바닥으로, 이전 것을 위에 붙였으면 보던 자리 그대로, 새 것이 왔으면
     따라가거나 알리기 */
  useLayoutEffect(() => {
    const 이번 = 할일.current;
    할일.current = null;
    if (!이번) return;
    const el = 스크롤러();
    if (!el) return;
    if (이번.종류 === "처음") {
      /* 안 읽은 것이 한 화면을 넘으면 '여기부터 안 읽은 메시지' 줄을 위 띠 바로 아래에 둔다 — 바닥으로 가면
         끝의 몇 개만 보고 앞의 것을 지나친다. 한 화면에 다 들어가면 바닥으로(줄도 같이 보인다) */
      const 줄 = 틀.current?.querySelector<HTMLElement>("[data-dm-unread-line]");
      const 머리 = 틀.current?.querySelector<HTMLElement>("[data-dm-header]")?.offsetHeight ?? 0;
      const 자리 = 줄 ? el.scrollTop + 줄.getBoundingClientRect().top - el.getBoundingClientRect().top - 머리 - 8 : 0;
      if (줄 && 자리 < el.scrollHeight - el.clientHeight) {
        el.scrollTop = Math.max(0, 자리);
        const 남은 = el.scrollHeight - el.scrollTop - el.clientHeight;
        바닥붙음.current = 남은 < 바닥여유;
        set멀리(남은 > el.clientHeight);
      } else {
        바닥으로(false);
      }
    }
    else if (이번.종류 === "바닥") 바닥으로(false);
    else if (이번.종류 === "보정") el.scrollTop = 이번.위치 + (el.scrollHeight - 이번.높이);
    else if (바닥붙음.current) 바닥으로(true);
    else set새것있음(true);
  }, [메시지들, 스크롤러, 바닥으로, 틀, 할일]);

  return { 바닥으로, 새것있음, 멀리 };
}
