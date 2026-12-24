/**
 * 종목 상세의 가격·등락이 WebSocket 으로 곧바로 바뀐다. 상세 전체 재조회는 무거워 가격만 실시간으로 덮는다.
 * 가격 줄은 PriceHeader.tsx 로 나왔고(시세가 들어올 때 그 줄만 다시 그린다), 연결돼 있으면 본체가 상세를 덜 자주 묻는다.
 * 실제 동작은 PriceHeader.test.tsx 가 본다 — 여기서는 붙어 있는 모양을 본다.
 */
import { describe, it, expect } from "vitest";
import 머리 from "../PriceHeader.tsx?raw";
import { 화면원문 } from "@/test/screenSource";

const 상세 = 화면원문("pages/StockDetail.tsx");

describe("종목 상세 실시간 시세", () => {
  it("이 종목 하나를 실시간 구독한다", () => {
    expect(머리).toMatch(/usePricesStream\(sym \? \[sym\] : \[\], \[market\]/);
  });
  it("멈춘 값(stale)이나 0 은 쓰지 않는다", () => {
    const i = 머리.indexOf("usePricesStream(sym");
    expect(머리.slice(i, i + 400)).toMatch(/p\.price > 0 && !p\.stale/);
  });
  it("가격·등락만 덮고, 다른 종목으로 옮기면 쓰지 않는다", () => {
    const i = 머리.indexOf("const 쓸실시간");
    const 구역 = 머리.slice(i, i + 400);
    expect(구역).toMatch(/실시간\.sym === sym \? 실시간 : null/);
    expect(구역).toMatch(/const price = 쓸실시간\?\.price \?\? detail\.price/);
  });
  it("시세가 들어올 때 머리만 다시 그린다 — 본체(탭·차트)는 그대로", () => {
    expect(상세).not.toMatch(/usePricesStream\(/);
    expect(머리).toMatch(/export default memo\(가격머리\)/);
  });
  it("연결돼 있으면 본체가 상세를 1분에 한 번만 묻는다", () => {
    expect(머리).toMatch(/on실시간\?\.\(status === "connected"\)/);
    expect(상세).toMatch(/on실시간=\{set실시간연결\}/);
    expect(상세).toMatch(/실시간연결 \? 60_000 : 시세주기/);
  });
});
