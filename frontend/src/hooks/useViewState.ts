/**
 * 보던 것을 주소에 적어 둔다 — 고른 탭·거르기·정렬은 ?…= 로, 주소에 넣을 것까지는 아닌 것(펼친 줄 수)은 그 기록의
 * 상태(history state)로. 다른 화면을 보고 뒤로 와도 보던 그대로다. 고칠 때마다 기록이 쌓이지는 않는다(replace) —
 * 뒤로 가기 한 번이면 앞 화면으로 간다.
 *
 *   const { 값, 상태, 고치기 } = use보던것<{ 보일수?: number }>();
 *   고치기({ show: "new" }, { 보일수: undefined });      // 빈 글("")은 주소에서 지운다
 *
 * 고치기는 늘 지금 주소에서 고친다 — 조금 뒤에 적는 것(찾는 말)이 그 사이에 바뀐 다른 값을 되돌리지 않는다.
 */
import { useCallback, useLayoutEffect, useRef } from "react";
import { useLocation, useSearchParams } from "react-router-dom";

export function use보던것<T extends object = Record<string, never>>() {
  const [값, 적기] = useSearchParams();
  const { state } = useLocation();
  const 상태 = (state ?? {}) as Partial<T>;
  const 지금 = useRef({ 값, 상태, 적기 });
  useLayoutEffect(() => { 지금.current = { 값, 상태, 적기 }; });

  const 고치기 = useCallback((고칠값: Record<string, string>, 고칠상태?: Partial<T>) => {
    const 새값 = new URLSearchParams(지금.current.값);
    for (const [이름, 글] of Object.entries(고칠값)) {
      if (글) 새값.set(이름, 글); else 새값.delete(이름);
    }
    const 새상태 = { ...지금.current.상태, ...고칠상태 };
    지금.current = { ...지금.current, 값: 새값, 상태: 새상태 };
    지금.current.적기(새값, { replace: true, state: 새상태 });
  }, []);
  return { 값, 상태, 고치기 };
}
