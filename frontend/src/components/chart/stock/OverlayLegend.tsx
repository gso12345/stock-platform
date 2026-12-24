/** 겹침 범례 — 본 차트에 얹은 선마다 이름표 하나. 누르면 그 선만 숨겼다 다시 보인다. */
import type { 겹침항목 } from "./overlays";

export function 겹침범례({ 항목들, 숨긴겹침, 바꾸기 }: { 항목들: 겹침항목[]; 숨긴겹침: ReadonlySet<string>; 바꾸기: (열쇠: string) => void }) {
  return (
    <div role="group" aria-label="차트에 얹은 선" className="flex flex-wrap gap-1 flex-1 overflow-hidden">
      {항목들.map(({ 열쇠, 이름, 색, 점선 }) => {
        const 켬 = !숨긴겹침.has(열쇠);
        return (
          <button key={열쇠} type="button" aria-pressed={켬} onClick={() => 바꾸기(열쇠)}
            title={켬 ? `눌러서 ${이름} 숨기기` : `눌러서 ${이름} 보이기`}
            className={`pointer-events-auto flex items-center gap-1 px-1.5 py-0.5 rounded text-2xs font-semibold
                        bg-bg-card/70 backdrop-blur-sm transition-colors hover:text-text-primary ${
                          켬 ? "text-text-secondary" : "text-text-dim line-through"}`}
          >
            {/* 색 견본 — 차트의 그 선과 같은 색·같은 결(EMA·VWAP 는 점선). 숨기면 흐리게 */}
            <svg aria-hidden="true" width="12" height="4" className={`flex-shrink-0 ${켬 ? "" : "opacity-40"}`}>
              <line x1="0" y1="2" x2="12" y2="2" stroke={색} strokeWidth="2" strokeDasharray={점선 ? "3 2" : undefined}/>
            </svg>
            {이름}
          </button>
        );
      })}
    </div>
  );
}
