/** 글에 붙인 사진 — 한 장은 넓게, 여러 장은 바둑판으로(글 화면에서는 차례로 모두). 누르면 크게 본다(PhotoViewer). */
import { useState } from "react";
import { 사진주소 } from "@/components/community/Avatar";
import { cn } from "@/components/ui";

/** 받아 본 사진의 가로÷세로 — 되돌아왔을 때 사진이 오기 전부터 제 높이를 잡아, 보던 자리가 밀리지 않게 */
const 본비율 = new Map<string, number>();

export default function 글사진들({ 주소들, 크게, 통째 = false, 펼침 = false }: {
  주소들: readonly string[] | null | undefined;
  크게: (주소들: string[], 몇번째: number) => void;
  /** 글을 연 화면 — 한 장이면 자르지 않고 다 보여 준다. 목록에서는 높이를 맞춰 자른다 */
  통째?: boolean;
  /** 여러 장이어도 바둑판으로 자르지 않고 차례로 놓는다 */
  펼침?: boolean;
}) {
  const [못받음, set못받음] = useState<readonly string[]>([]);
  const [, 다시그리기] = useState(0);
  const 사진들 = (주소들 ?? []).flatMap((u) => 사진주소(u) ?? []).filter((u) => !못받음.includes(u));
  if (사진들.length === 0) return null;

  const 그림 = (주소: string, i: number, 모양: string, 비율?: number) => (
    <button key={주소} type="button" aria-label={사진들.length > 1 ? `사진 ${i + 1} 크게 보기` : "사진 크게 보기"}
      onClick={() => 크게(사진들, i)} className="block w-full h-full overflow-hidden bg-bg-elevated">
      <img src={주소} alt="첨부 사진" loading="lazy" decoding="async" className={cn("w-full", 모양)}
        style={비율 ? { aspectRatio: 비율 } : undefined}
        onLoad={(e) => {
          const { naturalWidth: w, naturalHeight: h } = e.currentTarget;
          if (!w || !h || 본비율.has(주소)) return;
          본비율.set(주소, w / h);
          다시그리기((n) => n + 1);
        }}
        onError={() => set못받음((앞) => [...앞, 주소])} />
    </button>
  );

  if (사진들.length === 1 || 펼침) {
    return (
      <div className="flex flex-col gap-2">
        {사진들.map((주소, i) => (
          <div key={주소} className="overflow-hidden rounded-xl border border-border/60">
            {그림(주소, i, 통째 ? "max-h-[70vh] object-contain" : "max-h-80 object-cover", 본비율.get(주소) ?? 4 / 3)}
          </div>
        ))}
      </div>
    );
  }
  return (
    <div className="grid grid-cols-2 gap-0.5 overflow-hidden rounded-xl border border-border/60">
      {사진들.map((주소, i) => (
        // 세 장이면 첫 장이 왼쪽 두 칸을 쓴다
        <div key={주소} className={cn("aspect-square", 사진들.length === 3 && i === 0 && "row-span-2 aspect-auto")}>
          {그림(주소, i, "h-full object-cover")}
        </div>
      ))}
    </div>
  );
}
