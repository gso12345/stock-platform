/** Esc 로 닫기. 닫기 를 안 주면(보내는 중이거나 위에 다른 창이 떠 있으면) 아무 일도 안 한다. */
import { useEffect } from "react";

export function use이스케이프(닫기: (() => void) | undefined) {
  useEffect(() => {
    if (!닫기) return;
    const 키 = (e: KeyboardEvent) => { if (e.key === "Escape") 닫기(); };
    window.addEventListener("keydown", 키);
    return () => window.removeEventListener("keydown", 키);
  }, [닫기]);
}
