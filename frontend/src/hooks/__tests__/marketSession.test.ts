/**
 * 장이 열려 있는가 — 그 나라 시각으로 센다.
 *
 * 미국을 예전엔 늘 UTC−4(서머타임)로 셈해, 11월~3월에는 한 시간씩 어긋났다 — 개장 직후 30분을 '장전' 으로, 마감 뒤
 * 한 시간을 '장중' 으로 보였다. 요일도 UTC 로 세면 금요일 저녁(뉴욕)이 토요일이 된다.
 */
import { describe, it, expect } from "vitest";
import { marketSession, overallSession } from "@/hooks/useLivePrices";

const 때 = (iso: string) => new Date(iso);

describe("미국 — 뉴욕 시각", () => {
  it("겨울(EST, UTC−5) 09:35 는 장중, 09:25 는 장전", () => {
    expect(marketSession("US", 때("2026-01-15T14:35:00Z"))).toBe("regular");
    expect(marketSession("US", 때("2026-01-15T14:25:00Z"))).toBe("pre");
  });

  it("여름(EDT, UTC−4) 09:35 는 장중", () => {
    expect(marketSession("US", 때("2026-07-15T13:35:00Z"))).toBe("regular");
    expect(marketSession("US", 때("2026-07-15T13:25:00Z"))).toBe("pre");
  });

  it("겨울 16:05 는 장마감 뒤, 20:05 는 닫힘", () => {
    expect(marketSession("US", 때("2026-01-15T20:55:00Z"))).toBe("regular");   // 15:55
    expect(marketSession("US", 때("2026-01-15T21:05:00Z"))).toBe("after");     // 16:05
    expect(marketSession("US", 때("2026-01-16T00:55:00Z"))).toBe("after");     // 19:55
    expect(marketSession("US", 때("2026-01-16T01:05:00Z"))).toBe("closed");    // 20:05
    expect(marketSession("US", 때("2026-01-15T08:55:00Z"))).toBe("closed");    // 03:55
    expect(marketSession("US", 때("2026-01-15T09:05:00Z"))).toBe("pre");       // 04:05
  });

  it("경계 시각 — 04:00 장전 시작 · 09:30 개장 · 16:00 마감 · 20:00 닫힘(겨울)", () => {
    expect(marketSession("US", 때("2026-01-15T08:59:00Z"))).toBe("closed");    // 03:59
    expect(marketSession("US", 때("2026-01-15T09:00:00Z"))).toBe("pre");       // 04:00
    expect(marketSession("US", 때("2026-01-15T14:29:00Z"))).toBe("pre");       // 09:29
    expect(marketSession("US", 때("2026-01-15T14:30:00Z"))).toBe("regular");   // 09:30
    expect(marketSession("US", 때("2026-01-15T20:59:00Z"))).toBe("regular");   // 15:59
    expect(marketSession("US", 때("2026-01-15T21:00:00Z"))).toBe("after");     // 16:00
    expect(marketSession("US", 때("2026-01-16T00:59:00Z"))).toBe("after");     // 19:59
    expect(marketSession("US", 때("2026-01-16T01:00:00Z"))).toBe("closed");    // 20:00
  });

  it("서머타임이 바뀌는 날도 맞다(2026-03-08 시작, 11-01 끝)", () => {
    expect(marketSession("US", 때("2026-03-09T13:35:00Z"))).toBe("regular");   // 월 09:35 EDT
    expect(marketSession("US", 때("2026-03-06T13:35:00Z"))).toBe("pre");       // 금 08:35 EST
    expect(marketSession("US", 때("2026-11-02T14:35:00Z"))).toBe("regular");   // 월 09:35 EST
  });

  it("요일도 뉴욕 기준 — UTC 로는 토요일이어도 뉴욕은 금요일 저녁", () => {
    expect(marketSession("US", 때("2026-12-05T00:30:00Z"))).toBe("after");     // 금 19:30 EST
    expect(marketSession("US", 때("2026-12-05T15:00:00Z"))).toBe("closed");    // 토 10:00
    expect(marketSession("US", 때("2026-12-06T15:00:00Z"))).toBe("closed");    // 일 10:00
  });

  it("시장 이름이 소문자여도, 비어 있어도 미국으로 본다", () => {
    expect(marketSession("us", 때("2026-01-15T14:35:00Z"))).toBe("regular");
    expect(marketSession("", 때("2026-01-15T14:35:00Z"))).toBe("regular");
  });
});

describe("국내 — 서울 시각", () => {
  it("09:00 ~ 15:30 장중, 18:00 까지 장 뒤", () => {
    expect(marketSession("KR", 때("2026-12-07T23:59:00Z"))).toBe("closed");    // 화 08:59
    expect(marketSession("KR", 때("2026-12-08T00:00:00Z"))).toBe("regular");   // 화 09:00
    expect(marketSession("KR", 때("2026-12-08T06:29:00Z"))).toBe("regular");   // 15:29
    expect(marketSession("KR", 때("2026-12-08T06:30:00Z"))).toBe("after");     // 15:30
    expect(marketSession("KR", 때("2026-12-08T08:59:00Z"))).toBe("after");     // 17:59
    expect(marketSession("KR", 때("2026-12-08T09:00:00Z"))).toBe("closed");    // 18:00
  });

  it("요일도 서울 기준 — UTC 로는 금요일이어도 서울은 토요일", () => {
    expect(marketSession("KR", 때("2026-12-11T15:30:00Z"))).toBe("closed");    // 토 00:30
    expect(marketSession("KR", 때("2026-12-12T01:00:00Z"))).toBe("closed");    // 토 10:00
    expect(marketSession("KR", 때("2026-12-13T01:00:00Z"))).toBe("closed");    // 일 10:00
    expect(marketSession("kr", 때("2026-12-14T01:00:00Z"))).toBe("regular");   // 월 10:00
  });
});

describe("여럿이면 하나라도 열려 있으면 열린 것", () => {
  it("국내 장중 + 미국 닫힘 → 장중", () => {
    expect(overallSession(["KR", "US"], 때("2026-12-08T01:00:00Z"))).toBe("regular");
  });
  it("모두 닫혀 있으면 닫힘", () => {
    expect(overallSession(["KR", "US"], 때("2026-12-12T15:00:00Z"))).toBe("closed");
    expect(overallSession([], 때("2026-12-08T01:00:00Z"))).toBe("closed");
  });
});
