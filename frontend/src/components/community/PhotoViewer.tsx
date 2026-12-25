/**
 * 사진 크게 보기 — 검은 화면 가득, 두 손가락으로 키우고, 옆으로 넘기고, 아래로 밀거나 X 로 닫는다(사용자가 고른 9번).
 *
 *   · 두 손가락 — 1~4배로 키운다. 키운 채 한 손가락으로 끌면 옮긴다
 *   · 두 번 누르기 — 2.5배 ↔ 원래대로
 *   · 원래 크기에서 옆으로 밀기 — 다음·이전 사진(PC 는 화살표 단추와 ← → 키)
 *   · 원래 크기에서 아래로 밀기 — 시트와 같은 기준(hooks/useSheet 의 닫을까)으로 닫는다
 *   · 바깥(검은 곳)·X·Esc — 닫는다
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { 닫을까 } from "@/hooks/useSheet";

export const 최대배율 = 4;
const 두번배율 = 2.5;
/** 옆으로 이만큼(px) 밀면 다음 사진. 빠르게 튕기면 절반만 밀어도 */
export const 넘길거리 = 60;

type 점 = { x: number; y: number };
const 거리 = (a: 점, b: 점) => Math.hypot(a.x - b.x, a.y - b.y);
export const 배율맞추기 = (v: number) => Math.min(최대배율, Math.max(1, v));

export default function 사진보기({ 주소들, 처음 = 0, 설명 = "첨부 사진", 닫기 }: {
  주소들: readonly string[];
  /** 몇 번째 사진부터 */
  처음?: number;
  설명?: string;
  닫기: () => void;
}) {
  const 장수 = 주소들.length;
  const [몇, set몇] = useState(() => Math.min(Math.max(0, 처음), Math.max(0, 장수 - 1)));
  const [배율, set배율] = useState(1);
  const [이동, set이동] = useState<점>({ x: 0, y: 0 });
  const [내림, set내림] = useState(0);
  const [옆, set옆] = useState(0);
  const [끄는중, set끄는중] = useState(false);
  const 손가락들 = useRef(new Map<number, 점>());
  const 시작 = useRef<{ 거리: number; 배율: number; 이동: 점; 점: 점; 때: number } | null>(null);

  const 넘기기 = useCallback((칸: number) => {
    set몇((v) => Math.min(Math.max(0, v + 칸), 장수 - 1));
    set배율(1);
    set이동({ x: 0, y: 0 });
  }, [장수]);

  // Esc 로 닫고 ← → 로 넘긴다. 뒤 화면이 같이 스크롤되지 않게 한다
  useEffect(() => {
    const 키 = (e: KeyboardEvent) => {
      if (e.key === "Escape") 닫기();
      else if (e.key === "ArrowLeft") 넘기기(-1);
      else if (e.key === "ArrowRight") 넘기기(1);
    };
    window.addEventListener("keydown", 키);
    return () => window.removeEventListener("keydown", 키);
  }, [닫기, 넘기기]);
  useEffect(() => {
    const 원래 = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = 원래; };
  }, []);

  const 처음부터 = (지금: 점, 때: number) => {
    const 둘 = [...손가락들.current.values()];
    시작.current = {
      거리: 둘.length >= 2 ? 거리(둘[0], 둘[1]) : 0,
      배율, 이동, 점: 지금, 때,
    };
  };

  const 누름 = (e: React.PointerEvent) => {
    e.currentTarget.setPointerCapture?.(e.pointerId);
    손가락들.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    set끄는중(true);
    처음부터({ x: e.clientX, y: e.clientY }, performance.now());
  };

  const 움직임 = (e: React.PointerEvent) => {
    if (!손가락들.current.has(e.pointerId) || !시작.current) return;
    손가락들.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const 둘 = [...손가락들.current.values()];
    const s = 시작.current;
    if (둘.length >= 2 && s.거리 > 0) {
      set배율(배율맞추기(s.배율 * (거리(둘[0], 둘[1]) / s.거리)));
      return;
    }
    const dx = e.clientX - s.점.x;
    const dy = e.clientY - s.점.y;
    if (s.배율 > 1) set이동({ x: s.이동.x + dx, y: s.이동.y + dy });
    else if (장수 > 1 && Math.abs(dx) > Math.abs(dy)) {
      // 처음·끝 사진에서는 더 갈 곳이 없다는 뜻으로 묵직하게
      const 끝 = (dx > 0 && 몇 === 0) || (dx < 0 && 몇 === 장수 - 1);
      set옆(끝 ? dx * 0.25 : dx);
      set내림(0);
    } else {
      set내림(Math.max(0, dy));
      set옆(0);
    }
  };

  const 뗌 = (e: React.PointerEvent) => {
    if (!손가락들.current.delete(e.pointerId)) return;
    const s = 시작.current;
    if (손가락들.current.size > 0) {
      // 두 손가락 중 하나만 뗐다 — 남은 손가락으로 이어서 옮기게 지금 상태에서 다시 잰다
      const 남은 = [...손가락들.current.values()][0];
      처음부터(남은, performance.now());
      return;
    }
    set끄는중(false);
    시작.current = null;
    if (배율 <= 1.05) {                      // 거의 원래 크기면 딱 맞춘다
      set배율(1);
      set이동({ x: 0, y: 0 });
    }
    if (!s || s.배율 > 1) return;
    const 걸린 = performance.now() - s.때;
    if (옆 !== 0) {
      if (Math.abs(옆) >= (걸린 < 250 ? 넘길거리 / 2 : 넘길거리)) 넘기기(옆 > 0 ? -1 : 1);
      set옆(0);
    }
    if (내림 > 0) {
      if (닫을까(내림, 걸린)) { 닫기(); return; }
      set내림(0);
    }
  };

  const 두번 = () => {
    if (배율 > 1) { set배율(1); set이동({ x: 0, y: 0 }); }
    else set배율(두번배율);
  };

  const 넘김단추 = "hidden sm:flex absolute z-10 p-2 rounded-full bg-white/15 text-white hover:bg-white/25 transition-colors";
  return createPortal(
    <div role="dialog" aria-modal="true" aria-label="사진 크게 보기"
      className="fixed inset-0 z-[80] flex items-center justify-center modal-backdrop"
      // 아래로 밀수록 뒤가 조금씩 비친다 — 닫힌다는 걸 미리 보여 준다
      style={{ backgroundColor: `rgba(0,0,0,${1 - Math.min(내림 / 400, 0.6)})` }}
      onClick={(e) => { if (e.target === e.currentTarget) 닫기(); }}>
      <button type="button" aria-label="닫기" onClick={닫기}
        className="absolute right-3 z-10 p-2 rounded-full bg-white/15 text-white hover:bg-white/25 transition-colors"
        style={{ top: "calc(env(safe-area-inset-top) + 0.75rem)" }}>
        <X size={20} />
      </button>
      {장수 > 1 && (
        <>
          <p aria-live="polite" className="absolute left-1/2 -translate-x-1/2 z-10 px-3 py-1 rounded-full bg-black/50 text-white text-xs num"
            style={{ top: "calc(env(safe-area-inset-top) + 1rem)" }}>
            {몇 + 1} / {장수}
          </p>
          {몇 > 0 && (
            <button type="button" aria-label="이전 사진" onClick={() => 넘기기(-1)} className={`${넘김단추} left-3`}>
              <ChevronLeft size={24} />
            </button>
          )}
          {몇 < 장수 - 1 && (
            <button type="button" aria-label="다음 사진" onClick={() => 넘기기(1)} className={`${넘김단추} right-3`}>
              <ChevronRight size={24} />
            </button>
          )}
        </>
      )}
      <img key={몇} src={주소들[몇]} alt={장수 > 1 ? `${설명} ${몇 + 1}` : 설명} draggable={false}
        onPointerDown={누름} onPointerMove={움직임} onPointerUp={뗌} onPointerCancel={뗌}
        onDoubleClick={두번}
        className="max-w-full max-h-full object-contain select-none touch-none"
        style={{
          transform: `translate(${이동.x + 옆}px, ${이동.y + 내림}px) scale(${배율})`,
          transition: 끄는중 ? "none" : "transform 0.2s ease",
        }} />
    </div>,
    document.body,
  );
}
