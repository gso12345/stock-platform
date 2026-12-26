/**
 * 종목 상세 점검의 성능 조각 — 공개 조회에 토큰 안 붙이기, 디스크에 쓸 때 고르기, 오래 숨긴 탭의 실시간 연결 닫기.
 */
import { describe, it, expect, vi, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { 토큰붙일까, 공개조회길 } from "@/api/client";
import { 다시쓸까 } from "@/api/queryPersist";
import { use오래숨김 } from "@/hooks/useWebSocket";

describe("토큰붙일까 — 공개 조회엔 Authorization 을 안 붙인다(사전 확인 OPTIONS 가 안 나가게)", () => {
  it.each([
    "/stocks/KR/005930/detail", "/stocks/US/AAPL/ohlcv?period=1y&interval=1d", "/stocks/US/AAPL/analyst",
    "/stocks/KR/005930/financials", "/stocks/ETF/SPY/holdings", "/dashboard/indices",
    "/gurus", "/gurus/buffett", "/gurus/holders/BRK-B",
  ])("GET %s — 안 붙인다", (길) => {
    expect(토큰붙일까("get", 길)).toBe(false);
    expect(토큰붙일까(undefined, 길)).toBe(false);
  });
  it.each([
    "/stocks/KR/005930/quant-score",   // 내 가중치를 본다
    "/community/KR/005930/posts",      // 내 좋아요
    "/portfolio/items", "/auth/me", "/watchlist/items",
    "/gurus/follows",                  // 내가 알림을 켠 대가
  ])("GET %s — 붙인다", (길) => {
    expect(토큰붙일까("get", 길)).toBe(true);
  });
  it("GET 이 아니면 붙인다 — 내 종목을 가진 대가를 묻는 것만 빼고(누구의 종목인지 서버가 알 까닭이 없다)", () => {
    expect(토큰붙일까("post", "/stocks/KR/005930/detail")).toBe(true);
    expect(토큰붙일까("put", "/gurus/buffett/follow")).toBe(true);
    expect(토큰붙일까("delete", "/gurus/buffett/follow")).toBe(true);
    expect(토큰붙일까("post", "/gurus/stocks")).toBe(false);
  });
  it("방식 글자의 크기는 안 가린다 — 'GET' 으로 적혀 와도 같다", () => {
    expect(토큰붙일까("GET", "/stocks/KR/005930/detail")).toBe(false);
    expect(토큰붙일까("Get", "/dashboard/indices")).toBe(false);
    expect(토큰붙일까("POST", "/stocks/KR/005930/detail")).toBe(true);
  });
  it("비슷한 이름에 속지 않는다", () => {
    expect(공개조회길.test("/stocks/KR/005930/details")).toBe(false);
    expect(공개조회길.test("/stocks/KR/005930/detail/x")).toBe(false);
    expect(공개조회길.test("/gurus/buffett/follow")).toBe(false);
    expect(공개조회길.test("/gurusx")).toBe(false);
  });
});

describe("다시쓸까 — 담는 열쇠의 값이 새로 왔을 때만 디스크에 쓴다", () => {
  const 이벤트 = (type: string, action?: string, key: unknown[] = ["stock-detail", "KR", "005930"]) =>
    ({ type, action: action ? { type: action } : undefined, query: { queryKey: key } });
  it("관찰자 붙기·옵션 맞추기·받기 시작은 안 쓴다(예전엔 그릴 때마다 3초 뒤 1MB 를 문자열로)", () => {
    expect(다시쓸까(이벤트("observerOptionsUpdated"))).toBe(false);
    expect(다시쓸까(이벤트("observerAdded"))).toBe(false);
    expect(다시쓸까(이벤트("updated", "fetch"))).toBe(false);
  });
  it("담는 열쇠라도 실패·무효화는 안 쓴다 — 새 값이 온 게 아니다", () => {
    expect(다시쓸까(이벤트("updated", "error", ["dashboard-kr"]))).toBe(false);
    expect(다시쓸까(이벤트("updated", "invalidate", ["dashboard-kr"]))).toBe(false);
    expect(다시쓸까(이벤트("updated", "fetch", ["dashboard-kr"]))).toBe(false);
  });
  it("값이 왔어도 담지 않는 열쇠면 안 쓴다(종목 상세는 담지 않는다)", () => {
    expect(다시쓸까(이벤트("updated", "success", ["stock-detail", "KR", "005930"]))).toBe(false);
    expect(다시쓸까(이벤트("updated", "success", ["아무도-안-담는-열쇠"]))).toBe(false);
  });
  it("담는 열쇠의 값이 왔으면 쓴다 — 공용 칸·사람 칸 둘 다", () => {
    expect(다시쓸까(이벤트("updated", "success", ["dashboard-kr"]))).toBe(true);
    expect(다시쓸까(이벤트("updated", "success", ["watchlist-items"]))).toBe(true);
  });
});

describe("use오래숨김 — 1분 넘게 숨긴 탭이면 실시간 연결을 닫는다", () => {
  afterEach(() => { vi.useRealTimers(); });
  const 보임 = (v: "visible" | "hidden") => {
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => v });
    document.dispatchEvent(new Event("visibilitychange"));
  };
  it("잠깐 숨긴 것은 그대로, 1분이 지나면 숨김, 돌아오면 바로 풀린다", () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => use오래숨김(60_000));
    expect(result.current).toBe(false);
    act(() => 보임("hidden"));
    act(() => { vi.advanceTimersByTime(59_000); });
    expect(result.current).toBe(false);
    act(() => { vi.advanceTimersByTime(2_000); });
    expect(result.current).toBe(true);
    act(() => 보임("visible"));
    expect(result.current).toBe(false);
  });
  it("1분 안에 돌아오면 숨김이 되지 않는다", () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => use오래숨김(60_000));
    act(() => 보임("hidden"));
    act(() => { vi.advanceTimersByTime(30_000); });
    act(() => 보임("visible"));
    act(() => { vi.advanceTimersByTime(60_000); });
    expect(result.current).toBe(false);
  });
});
