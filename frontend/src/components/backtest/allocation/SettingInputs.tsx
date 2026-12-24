/** 자산배분 설정의 작은 칸 — 고르기, 퍼센트 치는 칸, 자산 한 줄. */
import { useEffect, useState } from "react";
import { 지움단추 } from "@/components/ui";
import type { 배분자산 } from "@/api/stocks";

/** 이름표가 붙은 고르기 칸.
 *
 *  여덟 개가 같은 모양이라 하나로 묶었다. 그냥 <select> 만 늘어놓으면
 *  화면이 좁아질 때 무엇을 고르는 칸인지 알 수 없어진다 — 이름표를
 *  **위에** 붙여야 폰에서도 짝이 안 어긋난다.
 *
 *  htmlFor 로 잇는다. aria-label 만 붙이면 눈으로 보는 이름표와
 *  읽어 주는 이름이 따로 놀 수 있다. */
export function 고르기({ 이름, 값, 바꾸기, 것들 }: {
  이름: string; 값: string;
  바꾸기: (v: string) => void;
  것들: { value: string; label: string }[];
}) {
  const id = `bt-${이름.replace(/\s/g, "")}`;
  return (
    <div className="flex flex-col gap-1 min-w-0">
      <label htmlFor={id} className="text-xs text-text-muted">{이름}</label>
      <select
        id={id}
        className="w-full bg-bg-elevated border border-border rounded-xl px-3 py-2.5 text-sm text-text-primary focus:outline-none focus:border-accent-blue"
        value={값}
        onChange={(e) => 바꾸기(e.target.value)}
      >
        {것들.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </div>
  );
}

/** 퍼센트를 직접 치는 칸 — 거래비용·현금이자·무위험수익률이 같이 쓴다.
 *
 *  ── 왜 글자를 따로 들고 있나 ────────────────────────────────
 *
 *  숫자만 들고 있으면 **'0.05' 를 칠 수가 없다.**
 *
 *  '0' 을 치는 순간 Number('0') === 0 이고, 0 을 빈칸으로 그리면
 *  방금 친 글자가 사라진다. '0' 을 남겨 둬도 다음 '.' 이 숫자로는
 *  0 이라 화면이 '0' 으로 되돌아가고, 소수점을 영영 못 찍는다.
 *  (그렇게 짰다가 '0.037' 을 쳤더니 '37' 이 됐다.)
 *
 *  그래서 **치는 동안에는 글자 그대로** 들고, 숫자는 그때그때 올려
 *  보낸다. 밖에서 값이 바뀌면(빠른 버튼, 저장한 실험 불러오기)
 *  그때만 글자를 맞춰 준다.
 *
 *  세 칸이 똑같은 고장을 안고 있으므로 한 부품으로 만든다 — 베껴
 *  두면 한 곳만 고치고 나머지는 그대로 남는다. */
export function 퍼센트칸({ id, 이름, 값, 바꾸기, 최대 = 5, 설명 }: {
  id: string; 이름: string; 값: number; 바꾸기: (v: number) => void;
  최대?: number; 설명?: string;
}) {
  const [글, set글] = useState(값 ? String(값) : "");

  /* 밖에서 바뀐 것만 따라간다. 내가 친 글자까지 덮으면 도로 같은
     고장이 난다 — 숫자로 같으면 손대지 않는다. */
  useEffect(() => {
    if ((Number(글) || 0) !== 값) set글(값 ? String(값) : "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [값]);

  return (
    <div className="flex flex-col gap-1 min-w-0">
      <label htmlFor={id} className="text-xs text-text-muted">{이름}</label>
      <div className="flex items-center gap-1 bg-bg-elevated border border-border rounded-xl px-3 min-w-0">
        <input
          id={id} type="text" inputMode="decimal" placeholder="0"
          className="flex-1 min-w-0 bg-transparent py-2.5 text-sm text-text-primary focus:outline-none"
          value={글}
          onChange={(e) => {
            /* 숫자와 소수점만 받는다. type="number" 를 쓰면 브라우저마다
               중간 상태('0.')를 빈 문자열로 주는 곳이 있어 같은 고장이 난다 */
            const 다음 = e.target.value.replace(/[^\d.]/g, "").slice(0, 6);
            set글(다음);
            const n = Number(다음);
            바꾸기(Number.isFinite(n) ? Math.min(n, 최대) : 0);
          }}
        />
        <span className="text-sm text-text-muted flex-shrink-0">%</span>
      </div>
      {설명 && <span className="text-2xs text-text-dim break-keep">{설명}</span>}
    </div>
  );
}

/** 자산 한 줄 — 이름·비중·지우기 */
export function 자산줄({ 자산, 비중, onWeight, onRemove }: {
  자산: 배분자산; 비중: number;
  onWeight: (v: number) => void; onRemove: () => void;
}) {
  return (
    <div className="flex items-center gap-2 px-3 py-2 rounded-xl border border-border bg-bg-elevated">
      <div className="flex flex-col min-w-0 flex-1">
        <span className="text-sm font-medium text-text-primary truncate">
          {자산.name || 자산.symbol}
        </span>
        <span className="text-2xs text-text-dim">{자산.symbol} · {자산.market}</span>
      </div>
      <div className="flex items-center gap-1 flex-shrink-0">
        <input
          type="number" min={0} max={100} inputMode="decimal"
          aria-label={`${자산.name || 자산.symbol} 비중 (%)`}
          className="w-16 bg-bg-primary border border-border rounded-lg px-2 py-1 text-sm text-right text-text-primary focus:outline-none focus:border-accent-blue"
          value={비중}
          onChange={(e) => onWeight(Number(e.target.value))}
        />
        <span className="text-xs text-text-muted">%</span>
      </div>
      <지움단추 ariaLabel={`${자산.name || 자산.symbol} 빼기`} onClick={onRemove} />
    </div>
  );
}
