/**
 * 그래프가 아직 없을 때의 자리 — 불러오는 중 · 그릴 값이 없음. 모든 그래프가 같은 모양을 쓴다.
 *
 * 예전엔 화면마다 달랐다 — 돌아가는 동그라미(재무·투자의견·수급), 회색 상자(흐름·자산 흐름·백테스트), '데이터 없음'·
 * '수급 데이터가 없어요'·'이 기간에 그릴 값이 없어요' 같은 다른 말. 동그라미는 그래프 높이를 몰라 값이 오면 아래가
 * 통째로 밀렸다. 이제 그래프와 같은 높이의 자리를 잡고, 비면 무엇이 왜 없는지 한 문장으로 말한다.
 * 못 받았을 때(오류)는 다시 시도 단추가 있는 공용 '못불러옴' 을 쓴다.
 */
import type { ReactNode } from "react";

/** 불러오는 중 — 그래프와 같은 높이의 옅은 상자(아래가 밀리지 않는다) */
export function 차트자리({ 높이 }: { 높이: number }) {
  return (
    <div
      role="status"
      aria-label="그래프 불러오는 중"
      style={{ height: 높이 }}
      className="w-full rounded-lg bg-bg-elevated animate-pulse"
    />
  );
}

/** 그릴 값이 없음 — 그래프 높이에 가운데 한 문장(무엇이 왜 없는지), 필요하면 아래 한 줄 */
export function 차트빈자리({ 높이, 글, 아래 }: { 높이: number; 글: ReactNode; 아래?: ReactNode }) {
  return (
    <div style={{ height: 높이 }} className="flex flex-col items-center justify-center gap-1 px-4 text-center">
      <p className="text-sm text-text-secondary">{글}</p>
      {아래 && <p className="text-2xs text-text-muted">{아래}</p>}
    </div>
  );
}
