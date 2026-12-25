/** 글 목록의 끝 — 끝에 닿기 조금 전에 다음 쪽을 받는다. 피드와 내 글 모아 보기가 쓴다. */
import { useEffect, useRef } from "react";
import { Loader2 } from "lucide-react";

export default function 목록끝({ 더있나, 받는중, 못받음, 더받기, 글수 }: {
  더있나: boolean;
  받는중: boolean;
  /** 다음 쪽을 받다가 실패했다 — 저절로는 더 묻지 않고, 누르면 다시 받는다 */
  못받음: boolean;
  더받기: () => void;
  /** 전체 글 수 — 다 봤을 때 알려 준다 */
  글수: number;
}) {
  const 끝표시 = useRef<HTMLDivElement>(null);
  const 받기 = useRef(더받기);
  useEffect(() => { 받기.current = 더받기; });

  /* 600px 앞에서 미리 — 끝까지 내려와 기다리지 않게. 한 쪽을 받고 나면 다시 살펴, 짧은 글뿐이어서 끝이 아직
     보이면 이어 받는다 */
  useEffect(() => {
    const el = 끝표시.current;
    if (!el || !더있나 || 받는중 || 못받음 || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((보임) => {
      if (보임.some((e) => e.isIntersecting)) 받기.current();
    }, { rootMargin: "600px 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [더있나, 받는중, 못받음]);

  return (
    <div ref={끝표시} className="flex flex-col items-center gap-2 py-3">
      {받는중 ? (
        <span role="status" className="flex items-center gap-1.5 text-xs text-text-dim">
          <Loader2 size={14} className="animate-spin" />더 불러오는 중
        </span>
      ) : 더있나 ? (
        /* 저절로 붙지만, 화면 읽기·키보드로 쓰는 사람이 직접 누를 수 있게 남긴다 */
        <>
          {못받음 && <p role="alert" className="text-xs text-text-muted">더 불러오지 못했어요</p>}
          <button type="button" onClick={더받기}
            className="text-xs font-semibold text-text-muted hover:text-text-primary px-3 py-1.5 rounded-full border border-border">
            {못받음 ? "다시 시도" : "더 보기"}
          </button>
        </>
      ) : (
        <p className="text-2xs text-text-dim">글 {글수.toLocaleString()}개를 모두 봤어요</p>
      )}
    </div>
  );
}
