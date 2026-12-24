/** 글쓰기의 도구줄 — 사진 · 투표 · 태그와 글자 수. 휴대폰은 화면 맨 아래(자판이 올라오면 자판 바로 위), PC 는 글 끝에
 *  붙어 따라 내려온다. */
import { useRef, type ChangeEvent } from "react";
import { BarChart2, Hash, Image as ImageIcon } from "lucide-react";
import { cn } from "@/components/ui";
import { BODY_MAX } from "@/constants/community";
import { use자판높이 } from "@/hooks/useSheet";
import { use넓은화면 } from "@/hooks/useWideScreen";

const 도구단추 = (켜짐: boolean) => cn(
  "flex items-center gap-1.5 px-3 py-2 rounded-full text-xs font-semibold transition-colors",
  켜짐 ? "text-accent-blue bg-accent-blue/10" : "text-text-muted hover:text-text-primary hover:bg-bg-elevated",
);

export function 글도구줄({ 사진있음, 투표열림, 태그있음, 글자수, 사진고름, 투표누름, 태그누름 }: {
  사진있음: boolean;
  투표열림: boolean;
  태그있음: boolean;
  글자수: number;
  사진고름: (e: ChangeEvent<HTMLInputElement>) => void;
  투표누름: () => void;
  태그누름: () => void;
}) {
  const 파일칸 = useRef<HTMLInputElement>(null);
  const 넓음 = use넓은화면();
  const 자판 = use자판높이(!넓음);
  return (
    <>
      {/* 휴대폰 — 도구줄(fixed)에 가리지 않게 글 아래를 그만큼 비운다 */}
      {!넓음 && <div aria-hidden className="h-20" />}

      <div
        className={cn("z-30 bg-bg-card/95 backdrop-blur-md border-t border-border",
          넓음 ? "sticky bottom-0 mt-4" : "fixed inset-x-0")}
        style={넓음 ? undefined : { bottom: 자판, paddingBottom: 자판 > 0 ? undefined : "env(safe-area-inset-bottom)" }}>
        <div className="max-w-2xl mx-auto px-3 md:px-1 py-1.5 flex items-center gap-1">
          <input ref={파일칸} type="file" accept="image/*" className="hidden" onChange={사진고름} />
          <button onClick={() => 파일칸.current?.click()} title="사진 첨부" aria-label="사진 첨부" className={도구단추(사진있음)}>
            <ImageIcon size={16} />사진
          </button>
          <button onClick={투표누름} title="투표 만들기" aria-label="투표 만들기" className={도구단추(투표열림)}>
            <BarChart2 size={16} />투표
          </button>
          <button onClick={태그누름} title="종목 태그" className={도구단추(태그있음)}>
            <Hash size={16} />태그
          </button>
          <span className={cn("ml-auto pr-1 text-2xs num", 글자수 > BODY_MAX * 0.9 ? "text-accent-red" : "text-text-dim")}>
            {글자수}/{BODY_MAX}
          </span>
        </div>
      </div>
    </>
  );
}
