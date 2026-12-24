/** 차트 탭 맨 아래의 회사 소개 — 업종과 긴 설명(접어 두고 '더보기'). */
import { ChevronDown } from "lucide-react";
import type { StockDetail as 종목상세 } from "@/types";

export function 기업정보({ d, 펼침, set펼침 }: { d: 종목상세; 펼침: boolean; set펼침: (f: (v: boolean) => boolean) => void }) {
  return (
    <div className="rounded-xl p-4 border border-border bg-bg-card">
      {d.sector && <div className="flex flex-col gap-0.5 mb-3"><span className="text-xs text-text-muted">섹터 · 산업</span><span className="text-base text-text-primary">{d.sector}{d.industry ? ` > ${d.industry}` : ""}</span></div>}
      {d.description && (
        <>
          <p className={`text-sm text-text-muted leading-relaxed ${펼침 ? "" : "line-clamp-4"}`}>{d.description}</p>
          {d.description.length > 160 && (
            <button onClick={() => set펼침((v) => !v)} aria-expanded={펼침}
              className="tap-y mt-2 inline-flex items-center gap-1 text-xs font-semibold text-text-muted hover:text-accent-blue">
              {펼침 ? "접기" : "더보기"}
              <ChevronDown size={13} className={`transition-transform ${펼침 ? "rotate-180" : ""}`} />
            </button>
          )}
        </>
      )}
    </div>
  );
}
