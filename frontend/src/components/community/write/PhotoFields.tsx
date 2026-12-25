/** 붙인 사진 미리보기 — 고른 차례대로 작게, 하나씩 뺄 수 있다. */
import { X } from "lucide-react";
import { 사진주소 } from "@/components/community/Avatar";
import { InlineSpinner } from "@/components/ui";
import type { 사진칸 } from "@/hooks/community/usePhotos";

export function 붙인사진({ 사진 }: { 사진: 사진칸 }) {
  const { 사진들, 빼기, 줄이는중 } = 사진;
  if (사진들.length === 0 && !줄이는중) return null;
  return (
    <ul aria-label="붙인 사진" className="flex flex-wrap gap-2">
      {사진들.map((주소, i) => (
        <li key={주소} className="relative w-20 h-20">
          <img src={사진주소(주소) ?? ""} alt={`붙인 사진 ${i + 1}`} className="w-full h-full object-cover rounded-xl border border-border/60" />
          <button type="button" aria-label={`사진 ${i + 1} 빼기`} onClick={() => 빼기(i)}
            className="absolute -top-1.5 -right-1.5 p-1 rounded-full bg-black/70 text-white hover:bg-black transition-colors">
            <X size={11} />
          </button>
        </li>
      ))}
      {줄이는중 && (
        <li role="status" aria-label="사진 붙이는 중"
          className="w-20 h-20 rounded-xl border border-dashed border-border flex items-center justify-center">
          <InlineSpinner />
        </li>
      )}
    </ul>
  );
}
