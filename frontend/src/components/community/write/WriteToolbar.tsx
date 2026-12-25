/** 글쓰기의 도구들 — 사진 · 투표 · 태그와 글자 수. 글쓰기 화면·종목 토론·글 고치기가 같이 쓴다. */
import { useRef } from "react";
import { BarChart2, Hash, Image as ImageIcon, type LucideIcon } from "lucide-react";
import { cn } from "@/components/ui";
import { BODY_MAX } from "@/constants/community";
import type { 사진칸 } from "@/hooks/community/usePhotos";
import { use자판높이 } from "@/hooks/useSheet";
import { use넓은화면 } from "@/hooks/useWideScreen";

export interface 도구값 {
  사진: 사진칸;
  /** 사진을 못 붙인 까닭. 잘 붙었으면 null */
  사진결과: (까닭: string | null) => void;
  /** 이미 투표가 붙은 글을 고칠 때는 주지 않는다 — 투표는 못 바꾼다 */
  투표?: { 켜짐: boolean; 누르면: () => void };
  태그: { 켜짐: boolean; 누르면: () => void };
  글자수: number;
}

export function 글도구들({ 사진, 사진결과, 투표, 태그, 글자수, 작게 = false }: 도구값 & {
  /** 좁은 칸 — 글자 없이 그림만 */
  작게?: boolean;
}) {
  const 파일칸 = useRef<HTMLInputElement>(null);
  const 단추 = (그림: LucideIcon, 글: string, 이름: string, 켜짐: boolean, 누르면: () => void, 막힘 = false) => {
    const 그림모양 = 그림;
    return (
      <button type="button" onClick={누르면} disabled={막힘} title={이름} aria-label={이름}
        className={cn("flex items-center gap-1.5 rounded-full text-xs font-semibold transition-colors disabled:opacity-40",
          작게 ? "p-2" : "px-3 py-2",
          켜짐 ? "text-accent-blue bg-accent-blue/10" : "text-text-muted hover:text-text-primary hover:bg-bg-elevated")}>
        <그림모양 size={16} />{!작게 && 글}
      </button>
    );
  };
  return (
    <div className="flex-1 min-w-0 flex items-center gap-1">
      <input ref={파일칸} type="file" accept="image/*" multiple className="hidden" aria-label="붙일 사진"
        onChange={async (e) => {
          const 파일들 = [...(e.target.files ?? [])];
          e.target.value = "";                     // 같은 사진을 뺐다가 다시 고를 수 있게
          if (파일들.length > 0) 사진결과(await 사진.붙이기(파일들));
        }} />
      {단추(ImageIcon, "사진", "사진 첨부", 사진.사진들.length > 0, () => 파일칸.current?.click(), 사진.가득 || 사진.줄이는중)}
      {투표 && 단추(BarChart2, "투표", "투표 만들기", 투표.켜짐, 투표.누르면)}
      {단추(Hash, "태그", "종목 태그", 태그.켜짐, 태그.누르면)}
      <span className={cn("ml-auto pr-1 text-2xs num", 글자수 > BODY_MAX * 0.9 ? "text-accent-red" : "text-text-dim")}>
        {글자수}/{BODY_MAX}
      </span>
    </div>
  );
}

/** 글쓰기 화면의 도구줄 — 휴대폰은 화면 맨 아래(자판이 올라오면 자판 바로 위), PC 는 글 끝에 붙어 따라 내려온다 */
export function 글도구줄(값: 도구값) {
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
        <div className="max-w-2xl mx-auto px-3 md:px-1 py-1.5 flex">
          <글도구들 {...값} />
        </div>
      </div>
    </>
  );
}
