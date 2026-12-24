/** 종목 태그 칸 — 상자로 여닫는 것(종목 게시판·글 고치기)과 늘 보이는 것(글쓰기). */
import type { RefObject } from "react";
import { X } from "lucide-react";
import { cn } from "@/components/ui";
import { 태그최대, type 종목태그, type 종목태그칸 } from "@/hooks/community/useStockTags";
import { 상자모양, 입력모양, type 바탕종류 } from "./fieldStyle";

/** 국내 종목은 코드 대신 이름으로 */
const 태그글 = (t: 종목태그) => (t.market === "KR" && t.name ? t.name : t.symbol);

/** 찾은 종목 — 입력칸 바로 아래에 뜬다. 누르면 붙는다 */
function 찾은종목({ 찾은것, 붙이기 }: { 찾은것: 종목태그[]; 붙이기: (t: 종목태그) => void }) {
  if (찾은것.length === 0) return null;
  return (
    <div className="absolute z-10 w-full mt-1 bg-bg-card border border-border rounded-xl shadow-float max-h-36 overflow-y-auto">
      {찾은것.map((r, idx) => (
        <button
          key={idx}
          onClick={() => 붙이기(r)}
          className="w-full flex items-center gap-2 px-3 py-2 text-xs hover:bg-bg-elevated transition-colors text-left"
        >
          <span className="font-semibold text-text-primary">{r.symbol}</span>
          <span className="text-text-dim">{r.name || r.market}</span>
        </button>
      ))}
    </div>
  );
}

export function 태그상자({ 태그, 닫기, 바탕 = "흐린판" }: { 태그: 종목태그칸; 닫기: () => void; 바탕?: 바탕종류 }) {
  const { 태그들, 붙이기, 떼기, 찾는말, set찾는말, 찾은것 } = 태그;
  return (
    <div className={상자모양(바탕)}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-text-primary">종목 태그</span>
        <button aria-label="태그 검색 닫기" onClick={() => { 닫기(); set찾는말(""); }} className="text-text-dim hover:text-accent-red transition-colors"><X size={13} /></button>
      </div>
      {태그들.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {태그들.map((t) => (
            <span key={`${t.market}:${t.symbol}`} className="flex items-center gap-1 text-2xs px-1.5 py-0.5 rounded bg-accent-blue/15 text-accent-blue">
              #{태그글(t)}
              <button aria-label={`${t.symbol} 태그 빼기`} onClick={() => 떼기(t.symbol)}><X size={11} /></button>
            </span>
          ))}
        </div>
      )}
      {태그들.length < 태그최대 && (
        <div className="relative">
          <input value={찾는말} onChange={(e) => set찾는말(e.target.value)}
            placeholder="종목명 또는 심볼 검색..."
            className={cn("w-full", 입력모양(바탕))} />
          <찾은종목 찾은것={찾은것} 붙이기={붙이기} />
        </div>
      )}
    </div>
  );
}

/** 글쓰기의 태그 칸 — 예전에는 # 버튼 뒤에 숨어 있어서 아무도 못 찾았다. 그래서 칸은 늘 보이고, 아래 도구줄의
 *  '태그' 는 이 칸으로 데려다 준다 */
export function 태그줄({ 태그, 입력칸 }: { 태그: 종목태그칸; 입력칸: RefObject<HTMLInputElement> }) {
  const { 태그들, 붙이기, 떼기, 찾는말, set찾는말, 찾은것 } = 태그;
  return (
    <div className="flex flex-col gap-1.5 pt-1">
      {태그들.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {태그들.map((t) => (
            <span key={`${t.market}:${t.symbol}`} className="flex items-center gap-1 text-xs pl-2 pr-1 py-0.5 rounded-full bg-accent-blue/15 text-accent-blue font-semibold">
              #{태그글(t)}
              <button onClick={() => 떼기(t.symbol)} aria-label={`${t.symbol} 태그 빼기`}
                className="p-0.5 rounded-full hover:bg-accent-blue/20">
                <X size={11} />
              </button>
            </span>
          ))}
        </div>
      )}
      {태그들.length < 태그최대 ? (
        <div className="relative">
          <label htmlFor="태그검색" className="sr-only">태그</label>
          <input
            id="태그검색"
            ref={입력칸}
            value={찾는말}
            onChange={(e) => set찾는말(e.target.value)}
            placeholder={`# 종목 태그 추가 (최대 ${태그최대}개)`}
            className="w-full bg-transparent py-1 text-sm text-text-primary placeholder:text-text-dim focus:outline-none border-b border-dashed border-border focus:border-accent-blue/50"
          />
          <찾은종목 찾은것={찾은것} 붙이기={붙이기} />
        </div>
      ) : (
        <p className="text-2xs text-text-dim">태그는 {태그최대}개까지 붙일 수 있습니다</p>
      )}
    </div>
  );
}
