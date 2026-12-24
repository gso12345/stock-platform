/**
 * 해외 종목 한글 이름 — "해외종목들 회사이름 모두 한국어로 나오도록 해줘"
 *
 * 종목 상세 머리는 한글 이름 아래에 영문 이름(있을 때만)을 작게 쓴다. 티커는 그 아래 줄(시장 배지 옆)에
 * 이미 있어 다시 쓰지 않는다 — 처음엔 한글 이름 아래에 티커를 또 써서 폰에서 'CRWD' 가 두 번 보였다.
 * 띄어쓰기 없는 긴 한글 이름은 낱말 안에서도 꺾는다 — 폰에서 '크라우드스트라이크' 의 끝이 잘려 보였다.
 * (화면은 브라우저로 띄워 PC·폰 폭으로 찍어 확인했다. 여기서는 그 모양이 되돌아가지 않게 못 박는다)
 */
import { describe, it, expect } from "vitest";
import { 화면원문 } from "@/test/screenSource";

const 원문 = 화면원문("pages/StockDetail.tsx");

const 머리 = (() => {
  const 시작 = 원문.indexOf("<h1 ");
  return 원문.slice(시작, 원문.indexOf("</h1>", 시작) + 400);
})();

describe("종목 상세 머리 — 해외 종목 한글 이름", () => {
  it("한글 이름 아래에는 영문 이름만 — 티커를 두 번 쓰지 않는다", () => {
    expect(머리).toMatch(/\{영문이름 && \(/);
    expect(머리).not.toMatch(/\{sym\}/);
  });

  it("영문 이름은 해외 종목에서 한글 이름과 다를 때만", () => {
    expect(원문).toMatch(/const 영문이름 = !isKR && d\?\.name_en && d\.name_en !== 이름 \? d\.name_en : null;/);
  });

  it("띄어쓰기 없는 긴 이름도 끝이 잘리지 않게 낱말 안에서 꺾는다", () => {
    expect(머리).toMatch(/<h1 className="[^"]*break-keep \[overflow-wrap:anywhere\]/);
  });
});
