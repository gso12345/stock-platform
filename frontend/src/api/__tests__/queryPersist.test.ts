/**
 * 지난번에 받아 둔 것을 남겼다가 다음에 바로 보여 주기.
 *
 * 이 기능은 잘못 만들면 세 가지로 사람을 다치게 한다 —
 *
 *   1) 남의 것을 보여 준다. 공용 기기에서 앞사람의 자산·관심종목이
 *      다음 사람 화면에 뜬다.
 *   2) 옛날 값이 눌러앉는다. 되살리면서 '방금 받았다' 로 표시하면
 *      react-query 가 신선하다고 보고 새로 안 받아 온다.
 *   3) 사흘 전 코스피가 잠깐 떴다 바뀐다. 빈 화면보다 나쁘다 —
 *      그 값을 보고 판단할 수도 있다.
 *
 * 아래 검사는 그 셋을 하나씩 막는다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { QueryClient } from "@tanstack/react-query";
import {
  담을만한가, 골라담기, 되살릴것, 되살리기, 저장하기, 붙이기,
  최대나이, 최대바이트, 항목최대바이트, 남길것들, 사람칸_모두지우기, 이름목록최대나이, 남길나이,
  피드인가,
} from "@/api/queryPersist";

const 지금 = 1_800_000_000_000;

function 항목(key: unknown[], data: unknown, t = 지금, status = "success") {
  return { queryKey: key, state: { data, dataUpdatedAt: t, status } };
}

beforeEach(() => {
  localStorage.clear();
});

describe("무엇을 남기나 — 누가 보느냐와 무관한 것만", () => {
  it.each(남길것들.map((k) => [k]))("%s 는 남긴다", (이름) => {
    expect(담을만한가([이름, "아무거나"])).toBe(true);
  });

  it.each([
    ["portfolio-items"], ["portfolio-history"], ["portfolio-news"],
    ["watchlist-items"], ["notifications-unread"], ["feed"], ["my-profile"],
    ["dividend-calendar"], ["stock-detail"],
  ])("%s 는 안 남긴다 — 로그인한 사람의 것이거나 남의 것이 될 수 있다", (이름) => {
    expect(담을만한가([이름, 1])).toBe(false);
  });

  it("이름표가 배열이 아니면 안 남긴다", () => {
    expect(담을만한가("dashboard-kr")).toBe(false);
    expect(담을만한가(null)).toBe(false);
    expect(담을만한가([])).toBe(false);
  });

  it("첫 칸만 본다 — 뒤 칸에 허용 이름이 있다고 통과시키지 않는다", () => {
    expect(담을만한가(["portfolio-items", "dashboard-kr"])).toBe(false);
  });
});

describe("골라담기", () => {
  it("허용된 것만 담는다", () => {
    const 담김 = 골라담기([
      항목(["dashboard-kr"], { a: 1 }),
      항목(["portfolio-items"], { 내자산: 1 }),
      항목(["news", "kr", "latest"], [1, 2]),
    ], 지금);
    expect(담김.map((x) => x.k[0])).toEqual(["dashboard-kr", "news"]);
  });

  it("실패한 조회는 안 담는다", () => {
    /* 되살려 봐야 화면에 아무것도 못 그리면서 '이미 받았다' 로 표시돼
       새로 받는 것만 늦춘다 */
    expect(골라담기([항목(["dashboard-kr"], undefined, 지금, "error")], 지금)).toHaveLength(0);
    expect(골라담기([항목(["dashboard-kr"], null, 지금, "success")], 지금)).toHaveLength(0);
  });

  it("받은 시각이 없으면 안 담는다 — 언제 것인지 모르면 되살릴 수 없다", () => {
    expect(골라담기([항목(["dashboard-kr"], { a: 1 }, 0)], 지금)).toHaveLength(0);
  });

  it("여섯 시간이 지난 것은 안 담는다", () => {
    expect(골라담기([항목(["dashboard-kr"], { a: 1 }, 지금 - 최대나이 - 1)], 지금)).toHaveLength(0);
    expect(골라담기([항목(["dashboard-kr"], { a: 1 }, 지금 - 최대나이 + 1000)], 지금)).toHaveLength(1);
  });

  it("혼자 너무 큰 항목은 뺀다", () => {
    const 큰것 = "x".repeat(항목최대바이트 + 100);
    const 담김 = 골라담기([
      항목(["news", "kr"], 큰것),
      항목(["dashboard-kr"], { a: 1 }),
    ], 지금);
    expect(담김.map((x) => x.k[0])).toEqual(["dashboard-kr"]);
  });

  it("다 합쳐 상한을 넘으면 거기서 멈춘다", () => {
    /* localStorage 는 보통 5MB 다. 넘치면 setItem 이 통째로 실패해서
       아무것도 안 남는다 — 하나도 못 남기느니 앞의 것만 남긴다 */
    const 한덩이 = "y".repeat(항목최대바이트 - 200);
    const 넣을것 = Array.from({ length: 10 }, (_, i) => 항목(["news", `k${i}`], 한덩이));
    const 담김 = 골라담기(넣을것, 지금);
    const 크기 = JSON.stringify(담김).length;
    expect(크기).toBeLessThanOrEqual(최대바이트);
    expect(담김.length).toBeGreaterThan(0);
    expect(담김.length).toBeLessThan(10);
  });

  it("JSON 으로 못 만드는 값은 조용히 넘어간다", () => {
    const 돌고도는것: Record<string, unknown> = {};
    돌고도는것.자기 = 돌고도는것;
    const 담김 = 골라담기([
      항목(["dashboard-kr"], 돌고도는것),
      항목(["dashboard-us"], { b: 2 }),
    ], 지금);
    expect(담김.map((x) => x.k[0])).toEqual(["dashboard-us"]);
  });
});

describe("되살릴것", () => {
  it("담긴 게 배열이 아니면 아무것도 안 준다", () => {
    expect(되살릴것(null)).toEqual([]);
    expect(되살릴것({ a: 1 })).toEqual([]);
    expect(되살릴것("깨진값")).toEqual([]);
  });

  it("허용 목록에 없는 것이 섞여 있으면 그것만 뺀다", () => {
    /* localStorage 는 사용자가 직접 고칠 수 있다. 담을 때만 거르고
       되살릴 때 안 거르면, 손으로 넣은 값이 그대로 캐시에 들어간다 */
    const 쓸것 = 되살릴것([
      { k: ["dashboard-kr"], d: { a: 1 }, t: 지금 },
      { k: ["portfolio-items"], d: { 내자산: 1 }, t: 지금 },
    ], 지금);
    expect(쓸것).toHaveLength(1);
    expect(쓸것[0].k[0]).toBe("dashboard-kr");
  });

  it("오래된 것은 되살리지 않는다", () => {
    const 쓸것 = 되살릴것([{ k: ["dashboard-kr"], d: { a: 1 }, t: 지금 - 최대나이 - 1 }], 지금);
    expect(쓸것).toEqual([]);
  });

  it("모양이 깨진 줄은 건너뛴다", () => {
    const 쓸것 = 되살릴것([
      null, 3, { k: "문자열", d: 1, t: 지금 }, { k: ["news"], t: 지금 },
      { k: ["news", "kr"], d: [1], t: 지금 },
    ], 지금);
    expect(쓸것).toHaveLength(1);
  });
});

describe("되살리기 — 캐시에 실제로 넣는다", () => {
  function 새캐시() {
    return new QueryClient({ defaultOptions: { queries: { retry: false } } });
  }

  it("담아 둔 값을 그대로 꺼내 놓는다", () => {
    localStorage.setItem("qcache_v1", JSON.stringify([
      { k: ["dashboard-kr"], d: { kospi: { value: 2600 } }, t: 지금 - 1000 },
    ]));
    const qc = 새캐시();
    expect(되살리기(qc, 지금)).toBe(1);
    expect(qc.getQueryData(["dashboard-kr"])).toEqual({ kospi: { value: 2600 } });
  });

  it("'받은 시각' 을 그때 값 그대로 넣는다", () => {
    /* 여기가 핵심이다. 지금 시각을 넣으면 react-query 가 신선하다고
       보고(staleTime 5분) 새로 안 받아 온다 — 옛날 값이 눌러앉는다 */
    const 받은때 = 지금 - 60_000;
    localStorage.setItem("qcache_v1", JSON.stringify([
      { k: ["dashboard-kr"], d: { a: 1 }, t: 받은때 },
    ]));
    const qc = 새캐시();
    되살리기(qc, 지금);
    const 상태 = qc.getQueryCache().find({ queryKey: ["dashboard-kr"] })?.state;
    expect(상태?.dataUpdatedAt).toBe(받은때);
  });

  it("담긴 게 없거나 깨져 있어도 안 터진다", () => {
    const qc = 새캐시();
    expect(되살리기(qc, 지금)).toBe(0);
    localStorage.setItem("qcache_v1", "{깨진 JSON");
    expect(되살리기(qc, 지금)).toBe(0);
  });

  it("localStorage 를 못 읽어도 안 터진다", () => {
    const 원래 = Storage.prototype.getItem;
    Storage.prototype.getItem = () => { throw new Error("사생활 보호 모드"); };
    try {
      expect(되살리기(새캐시(), 지금)).toBe(0);
    } finally {
      Storage.prototype.getItem = 원래;
    }
  });
});

describe("저장하기", () => {
  it("캐시에 있는 것 중 남길 것만 쓴다", () => {
    const qc = new QueryClient();
    qc.setQueryData(["dashboard-kr"], { a: 1 }, { updatedAt: 지금 });
    qc.setQueryData(["portfolio-items"], [{ 내자산: 1 }], { updatedAt: 지금 });
    저장하기(qc, 지금);
    const 글 = localStorage.getItem("qcache_v1")!;
    expect(글).toContain("dashboard-kr");
    expect(글).not.toContain("portfolio-items");
  });

  it("남길 게 하나도 없으면 자리를 비운다", () => {
    /* 안 지우면 로그아웃한 뒤에도 지난 값이 계속 남는다 */
    localStorage.setItem("qcache_v1", JSON.stringify([{ k: ["dashboard-kr"], d: 1, t: 지금 }]));
    저장하기(new QueryClient(), 지금);
    expect(localStorage.getItem("qcache_v1")).toBeNull();
  });

  it("용량이 넘쳐도 안 터진다", () => {
    const 원래 = Storage.prototype.setItem;
    Storage.prototype.setItem = () => { throw new Error("QuotaExceededError"); };
    try {
      const qc = new QueryClient();
      qc.setQueryData(["dashboard-kr"], { a: 1 }, { updatedAt: 지금 });
      expect(() => 저장하기(qc, 지금)).not.toThrow();
    } finally {
      Storage.prototype.setItem = 원래;
    }
  });
});

describe("붙이기 — 몰아서 쓴다", () => {
  it("캐시가 여러 번 바뀌어도 한 번만 쓴다", () => {
    /* 대시보드 하나 여는 동안 캐시 이벤트가 수십 번 난다. 그때마다
       JSON.stringify 를 하면 그 자체가 화면을 버벅이게 한다 */
    vi.useFakeTimers();
    const qc = new QueryClient();
    const 쓴횟수 = vi.spyOn(Storage.prototype, "setItem");
    const 떼기 = 붙이기(qc, 1000);
    try {
      for (let i = 0; i < 20; i++) {
        qc.setQueryData(["dashboard-kr"], { a: i }, { updatedAt: Date.now() });
      }
      expect(쓴횟수).not.toHaveBeenCalled();
      vi.advanceTimersByTime(1001);
      expect(쓴횟수).toHaveBeenCalledTimes(1);
    } finally {
      떼기();
      쓴횟수.mockRestore();
      vi.useRealTimers();
    }
  });

  it("화면을 떠날 때 한 번 더 쓴다", () => {
    /* 뜸 들이는 동안 탭을 닫으면 방금 받은 것이 통째로 안 남는다 */
    vi.useFakeTimers();
    const qc = new QueryClient();
    const 떼기 = 붙이기(qc, 10_000);
    try {
      qc.setQueryData(["dashboard-kr"], { a: 1 }, { updatedAt: Date.now() });
      localStorage.clear();
      Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
      document.dispatchEvent(new Event("visibilitychange"));
      expect(localStorage.getItem("qcache_v1")).toContain("dashboard-kr");
    } finally {
      떼기();
      Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
      vi.useRealTimers();
    }
  });

  it("떼면 더 이상 안 쓴다", () => {
    vi.useFakeTimers();
    const qc = new QueryClient();
    붙이기(qc, 1000)();
    const 쓴횟수 = vi.spyOn(Storage.prototype, "setItem");
    try {
      qc.setQueryData(["dashboard-kr"], { a: 1 }, { updatedAt: Date.now() });
      vi.advanceTimersByTime(5000);
      expect(쓴횟수).not.toHaveBeenCalled();
    } finally {
      쓴횟수.mockRestore();
      vi.useRealTimers();
    }
  });
});

describe("사람 칸 — 로그인한 그 사람의 목록만", () => {
  const 로그인 = (id: number | null) => {
    if (id == null) localStorage.removeItem("stkplt_auth");
    else localStorage.setItem("stkplt_auth", JSON.stringify({ state: { userId: id, isLoggedIn: true } }));
  };
  const 새캐시 = () => new QueryClient();

  beforeEach(() => localStorage.clear());

  it("내 자산·관심종목은 그 사람 칸에 남고, 공용 칸에는 안 남는다", () => {
    로그인(7);
    const qc = 새캐시();
    qc.setQueryData(["portfolio-items-all"], [{ symbol: "005930" }], { updatedAt: 지금 - 1000 });
    qc.setQueryData(["dashboard-kr", "시가총액"], { a: 1 }, { updatedAt: 지금 - 1000 });
    저장하기(qc, 지금);
    expect(localStorage.getItem("qcache_v1")).not.toContain("portfolio-items-all");
    expect(localStorage.getItem("qcache_v1:u7")).toContain("portfolio-items-all");
    expect(localStorage.getItem("qcache_v1:u7")).not.toContain("dashboard-kr");
  });

  it("계좌·폴더 이름 목록은 한 달까지 남겨 되살린다 — 오랜만에 열어도 이름부터 보이게", () => {
    /* 여섯 시간이 지나면 다 버렸더니, 오랜만에 내 자산을 열면 계좌 이름 대신 '+ 포트폴리오' 만 떴다 */
    expect(이름목록최대나이).toBe(30 * 24 * 60 * 60 * 1000);
    expect(남길나이(["portfolios"])).toBe(이름목록최대나이);
    expect(남길나이(["watchlist-folders"])).toBe(이름목록최대나이);
    expect(남길나이(["portfolio-items-all"])).toBe(최대나이);
    expect(남길나이("portfolios")).toBe(최대나이);
    expect(남길나이(null)).toBe(최대나이);                      // 이름표가 이상해도 터지지 않는다
    로그인(7);
    const 열흘전 = 지금 - 10 * 24 * 60 * 60 * 1000;
    const 앞 = 새캐시();
    앞.setQueryData(["portfolios"], [{ id: 1, name: "KB" }], { updatedAt: 열흘전 });
    앞.setQueryData(["watchlist-folders"], [{ id: 3, name: "반도체" }], { updatedAt: 열흘전 });
    앞.setQueryData(["portfolio-items-all"], [{ symbol: "005930" }], { updatedAt: 열흘전 });
    저장하기(앞, 지금);
    const 뒤 = 새캐시();
    되살리기(뒤, 지금);
    expect(뒤.getQueryData(["portfolios"])).toEqual([{ id: 1, name: "KB" }]);
    expect(뒤.getQueryData(["watchlist-folders"])).toEqual([{ id: 3, name: "반도체" }]);
    expect(뒤.getQueryData(["portfolio-items-all"])).toBeUndefined();   // 종목·숫자는 여섯 시간 그대로
    // 되살린 것은 받은 지 오래라 곧바로 새로 받는다
    expect(뒤.getQueryState(["portfolios"])!.dataUpdatedAt).toBe(열흘전);
  });

  it("이름 목록도 한 달이 지나면 버린다", () => {
    로그인(7);
    const 앞 = 새캐시();
    앞.setQueryData(["portfolios"], [{ id: 1, name: "KB" }], { updatedAt: 지금 - 이름목록최대나이 - 1 });
    저장하기(앞, 지금);
    expect(localStorage.getItem("qcache_v1:u7")).toBeNull();
    expect(되살릴것([{ k: ["portfolios"], d: [1], t: 지금 - 이름목록최대나이 - 1 }], 지금, () => true)).toHaveLength(0);
    expect(되살릴것([{ k: ["portfolios"], d: [1], t: 지금 - 이름목록최대나이 + 1 }], 지금, () => true)).toHaveLength(1);
  });

  it("다시 열면 그 사람 것만 되살린다", () => {
    로그인(7);
    const 앞 = 새캐시();
    앞.setQueryData(["watchlist-items"], [{ symbol: "AAPL" }], { updatedAt: 지금 - 1000 });
    저장하기(앞, 지금);

    const 같은사람 = 새캐시();
    되살리기(같은사람, 지금);
    expect(같은사람.getQueryData(["watchlist-items"])).toEqual([{ symbol: "AAPL" }]);
    // 받은 시각은 그때 그대로 — 열자마자 새로 받는다
    expect(같은사람.getQueryState(["watchlist-items"])?.dataUpdatedAt).toBe(지금 - 1000);

    로그인(8);
    const 다른사람 = 새캐시();
    되살리기(다른사람, 지금);
    expect(다른사람.getQueryData(["watchlist-items"])).toBeUndefined();

    로그인(null);
    const 손님 = 새캐시();
    되살리기(손님, 지금);
    expect(손님.getQueryData(["watchlist-items"])).toBeUndefined();
  });

  it("시세는 사람 칸에도 안 남긴다 — 몇 시간 전 가격을 지금 값처럼 보이면 안 된다", () => {
    로그인(7);
    const qc = 새캐시();
    qc.setQueryData(["portfolio-prices", "KR:005930"], [{ price: 1 }], { updatedAt: 지금 - 1000 });
    qc.setQueryData(["watchlist-prices", "AAPL"], [{ price: 1 }], { updatedAt: 지금 - 1000 });
    저장하기(qc, 지금);
    expect(localStorage.getItem("qcache_v1:u7")).toBeNull();
  });

  it("로그아웃하면 인증 정보가 빈 채로 남는다 — 그때도 사람 칸에 쓰지 않는다", () => {
    localStorage.setItem("stkplt_auth", JSON.stringify({ state: { userId: null, isLoggedIn: false } }));
    const qc = 새캐시();
    qc.setQueryData(["portfolio-items-all"], [{ symbol: "005930" }], { updatedAt: 지금 - 1000 });
    저장하기(qc, 지금);
    expect(Object.keys(localStorage).filter((k) => k.startsWith("qcache_v1:u"))).toEqual([]);
  });

  it("로그아웃 상태면 사람 칸에 쓰지 않는다", () => {
    로그인(null);
    const qc = 새캐시();
    qc.setQueryData(["portfolio-items-all"], [{ symbol: "005930" }], { updatedAt: 지금 - 1000 });
    저장하기(qc, 지금);
    expect(Object.keys(localStorage).filter((k) => k.startsWith("qcache_v1:u"))).toEqual([]);
  });

  it("사람이 바뀌면 사람 칸을 전부 지운다", () => {
    localStorage.setItem("qcache_v1:u7", "[]");
    localStorage.setItem("qcache_v1:u8", "[]");
    localStorage.setItem("qcache_v1", "[]");
    사람칸_모두지우기();
    expect(Object.keys(localStorage).sort()).toEqual(["qcache_v1"]);
  });

  it("로그인·로그아웃·인증 만료 때 지운다", async () => {
    const qc원문 = (await import("../queryClient.ts?raw")).default as string;
    const 함수 = qc원문.slice(qc원문.indexOf("export function 사용자바뀜"));
    expect(함수.slice(0, 400)).toMatch(/사람칸_모두지우기\(\);/);
    // 인증 만료 — 서버가 401 을 주면 그 사람 칸이 정말 없어진다
    localStorage.setItem("stkplt_auth", JSON.stringify({ state: { userId: 7, token: "t" } }));
    localStorage.setItem("qcache_v1:u7", "{}");
    window.history.pushState({}, "", "/login");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 401 })));
    const api = (await import("../client")).default;
    await expect(api.get("/portfolio")).rejects.toMatchObject({ response: { status: 401 } });
    vi.unstubAllGlobals();
    expect(localStorage.getItem("qcache_v1:u7")).toBeNull();
    expect(localStorage.getItem("stkplt_auth")).toBeNull();
  });
});

describe("피드 첫 쪽 — 열자마자 글이 보이게(사용자: 피드 글 불러오는 속도가 너무 느려)", () => {
  const 로그인 = (id: number | null) => {
    if (id == null) localStorage.removeItem("stkplt_auth");
    else localStorage.setItem("stkplt_auth", JSON.stringify({ state: { userId: id, isLoggedIn: true } }));
  };
  const 기본 = ["feed", "latest", "ALL", "all", ""];
  const 쪽 = (n: number, liked = false) => ({ total: 60, page: n, items: [{ id: n, title: `글${n}`, liked }] });
  const 세쪽 = (liked = false) => ({ pages: [쪽(1, liked), 쪽(2), 쪽(3)], pageParams: [1, 2, 3] });

  beforeEach(() => localStorage.clear());

  it("피드인가 — 검색 결과는 아니다", () => {
    expect(피드인가(기본)).toBe(true);
    expect(피드인가(["feed", "likes", "KR", "following", ""])).toBe(true);
    expect(피드인가(["feed", "latest", "ALL", "all", "삼성"])).toBe(false);
    expect(피드인가(["feed-x"])).toBe(false);
    expect(피드인가("feed")).toBe(false);
  });

  it("로그인 안 했으면 공용 칸에 첫 쪽만 남기고, 다시 열면 곧바로 보인다", () => {
    로그인(null);
    const 앞 = new QueryClient();
    앞.setQueryData(기본, 세쪽(), { updatedAt: 지금 - 1000 });
    앞.setQueryData(["feed", "latest", "ALL", "all", "삼성"], 세쪽(), { updatedAt: 지금 - 1000 });
    저장하기(앞, 지금);
    const 담김 = JSON.parse(localStorage.getItem("qcache_v1")!);
    expect(담김).toHaveLength(1);
    expect(담김[0].d).toEqual({ pages: [쪽(1)], pageParams: [1] });
    const 뒤 = new QueryClient();
    되살리기(뒤, 지금);
    expect(뒤.getQueryData(기본)).toEqual({ pages: [쪽(1)], pageParams: [1] });
    /* 받은 시각은 그때 그대로 — 열자마자 뒤에서 새로 받는다 */
    expect(뒤.getQueryState(기본)!.dataUpdatedAt).toBe(지금 - 1000);
  });

  it("로그인했으면 그 사람 칸에만 — 공용 칸에는 내 좋아요가 안 남는다", () => {
    로그인(7);
    const 앞 = new QueryClient();
    앞.setQueryData(기본, 세쪽(true), { updatedAt: 지금 - 1000 });
    저장하기(앞, 지금);
    expect(localStorage.getItem("qcache_v1") ?? "").not.toContain("feed");
    expect(JSON.parse(localStorage.getItem("qcache_v1:u7")!)[0].d.pages).toEqual([쪽(1, true)]);
    const 같은사람 = new QueryClient();
    되살리기(같은사람, 지금);
    expect(같은사람.getQueryData(기본)).toEqual({ pages: [쪽(1, true)], pageParams: [1] });
    로그인(8);
    const 다른사람 = new QueryClient();
    되살리기(다른사람, 지금);
    expect(다른사람.getQueryData(기본)).toBeUndefined();
  });

  it("공용 칸의(로그인 전) 피드는 로그인한 사람에게 안 되살린다 — 좋아요 표시가 서버와 어긋난다", () => {
    로그인(null);
    const 앞 = new QueryClient();
    앞.setQueryData(기본, 세쪽(), { updatedAt: 지금 - 1000 });
    저장하기(앞, 지금);
    로그인(7);
    const 뒤 = new QueryClient();
    되살리기(뒤, 지금);
    expect(뒤.getQueryData(기본)).toBeUndefined();
  });

  it("방금 받은 피드라도 되살리면 화면에 올리면서 새로 받는다 — 새로고침은 새 글을 보려는 것이다", () => {
    로그인(null);
    const 앞 = new QueryClient();
    앞.setQueryData(기본, 세쪽(), { updatedAt: 지금 - 1000 });
    앞.setQueryData(["news", "all"], { items: [1] }, { updatedAt: 지금 - 1000 });
    저장하기(앞, 지금);
    const 뒤 = new QueryClient();
    되살리기(뒤, 지금);
    expect(뒤.getQueryState(기본)!.isInvalidated).toBe(true);
    expect(뒤.getQueryState(["news", "all"])!.isInvalidated).toBe(false);
    /* 새로 받기 전에 또 닫아도(서버가 자고 있을 때) 남겨 둔 목록은 그대로다 */
    저장하기(뒤, 지금);
    expect(JSON.parse(localStorage.getItem("qcache_v1")!).map((x: { k: unknown[] }) => x.k[0]).sort()).toEqual(["feed", "news"]);
  });

  it("여섯 시간이 지난 피드는 안 되살린다", () => {
    로그인(null);
    localStorage.setItem("qcache_v1", JSON.stringify([{ k: 기본, d: { pages: [쪽(1)], pageParams: [1] }, t: 지금 - 최대나이 - 1 }]));
    const qc = new QueryClient();
    되살리기(qc, 지금);
    expect(qc.getQueryData(기본)).toBeUndefined();
  });
});

describe("공모주 — 누가 보든 같아 공용 칸에", () => {
  beforeEach(() => localStorage.clear());
  it("남겼다가 다시 열면 곧바로 — 받은 시각은 그때 그대로라 열자마자 새로 받는다", () => {
    const 앞 = new QueryClient();
    const 값 = { as_of: "2026-12-09T09:00:00+09:00", upcoming: [{ name: "가나바이오" }], n_records: 489, refreshing: false };
    앞.setQueryData(["ipo"], 값, { updatedAt: 지금 - 60_000 });
    저장하기(앞, 지금);
    const 뒤 = new QueryClient();
    되살리기(뒤, 지금);
    expect(뒤.getQueryData(["ipo"])).toEqual(값);
    expect(뒤.getQueryState(["ipo"])!.dataUpdatedAt).toBe(지금 - 60_000);
  });
});
