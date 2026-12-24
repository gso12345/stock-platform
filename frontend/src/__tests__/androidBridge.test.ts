/**
 * 안드로이드 앱의 다리(android/app/src/main/assets/bridge.js)가 이 사이트와 맞는지.
 *
 * 다리는 사이트 밖(앱)에 들어 있어서, 사이트에서 저장 이름이나 주소를 바꾸면 아무도 모르게 끊긴다 — 위젯이 '로그인하면
 * 관심종목이 보여요' 만 보이거나, 표를 내려받아도 아무 일이 없다. 그래서 사이트의 진짜 코드를 불러 맞대어 본다.
 */
import fs from "fs";
import path from "path";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { useAuthStore } from "@/store/authStore";
import { useSettingsStore } from "@/store/settingsStore";
import { csv내려받기 } from "@/utils/csv";
import { 글공유, 링크복사 } from "@/utils/share";
import { 서버원문 } from "@/test/serverSource";

const 다리 = fs.readFileSync(path.resolve(__dirname, "../../../android/app/src/main/assets/bridge.js"), "utf-8")
  .split("__SERVER__").join("https://api.example.com");
const 다리넣기 = () => new Function(다리)();

const 넘긴것: { type: string; [칸: string]: unknown }[] = [];
const 창 = window as unknown as { StockApp?: { postMessage: (글: string) => void }; __stockApp?: { go: (길: string) => void } };
const 마지막 = (type: string) => 넘긴것.filter((m) => m.type === type).pop();

describe("안드로이드 앱의 다리", () => {
  beforeAll(() => {
    URL.createObjectURL = () => `blob:${location.origin}/${Math.random()}`;
    URL.revokeObjectURL = () => {};
    (globalThis as { ScreenOrientation?: unknown }).ScreenOrientation = class {};
    document.elementsFromPoint = () => [document.body, document.documentElement];
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: () => Promise.reject(new Error("Write permission denied.")) } });

    다리넣기();                                         // 브라우저에서는 아무것도 바꾸지 않는다
    expect(navigator.share).toBeUndefined();
    expect(창.__stockApp).toBeUndefined();

    창.StockApp = { postMessage: (글) => 넘긴것.push(JSON.parse(글)) };
    다리넣기();
  });
  afterEach(() => {
    넘긴것.length = 0;
    useAuthStore.getState().logout();
    vi.unstubAllGlobals();
  });

  it("글 공유는 기기의 공유 창으로 간다", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    expect(await 글공유(`${location.origin}/post/7`, "제목")).toBe("공유");
    expect(마지막("share")).toEqual({ type: "share", title: "제목", text: "", url: `${location.origin}/post/7` });
  });

  it("복사는 앱이 한다 — 옛 휴대폰의 앱 속 화면은 사이트의 복사를 거절한다", async () => {
    expect(await 링크복사("https://example.com/post/7")).toBe("복사");
    expect(마지막("copy")).toEqual({ type: "copy", text: "https://example.com/post/7" });
  });

  it("표 내려받기는 내용째 앱에 넘긴다 — 사이트가 주소를 바로 지워도", async () => {
    csv내려받기("종목.csv", [["이름", "가격"], ["삼성전자", 81200]]);
    await vi.waitFor(() => expect(마지막("save")).toBeTruthy());
    const { name, mime, data } = 마지막("save") as unknown as { name: string; mime: string; data: string };
    expect(name).toBe("종목.csv");
    expect(mime).toBe("text/csv;charset=utf-8;");
    expect(Buffer.from(data, "base64").toString("utf-8")).toContain("삼성전자,81200");
  });

  it("그냥 링크는 건드리지 않는다", () => {
    const a = document.createElement("a");
    a.href = "#여기";
    const 눌렸나 = vi.fn();
    a.addEventListener("click", 눌렸나);
    document.body.append(a);
    a.click();
    expect(눌렸나).toHaveBeenCalled();
    expect(마지막("save")).toBeUndefined();
    a.remove();
  });

  it("화면 방향 고정·풀기를 넘긴다", async () => {
    const 방향 = new (globalThis as unknown as { ScreenOrientation: new () => { lock: (o: string) => Promise<void>; unlock: () => void } }).ScreenOrientation();
    await 방향.lock("landscape");
    expect(마지막("orientation")).toEqual({ type: "orientation", value: "landscape" });
    방향.unlock();
    expect(마지막("orientation")).toEqual({ type: "orientation", value: "any" });
  });

  const 나가기 = () => {
    vi.spyOn(document, "hidden", "get").mockReturnValueOnce(true);
    document.dispatchEvent(new Event("visibilitychange"));
  };

  it("앱을 나갈 때 관심종목의 이름과 폴더를 위젯에 준다 — 토큰은 주지 않는다", async () => {
    const 부른것: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (주소: string, 옵션: { headers: Record<string, string> }) => {
      부른것.push(주소);
      expect(옵션.headers.Authorization).toBe("Bearer 비밀토큰");
      return {
        ok: true,
        json: async () => 주소.endsWith("/folders") ? [{ id: 3, name: "반도체", position: 0, count: 1 }]
          : [{ id: 9, symbol: "005930", market: "KR", name: "삼성전자", memo: "나만 보는 메모", folder_id: 3, folder_name: "반도체", added_at: "" }],
      };
    }));
    useAuthStore.getState().login("비밀토큰", 1, "user");
    useSettingsStore.getState().setColorScheme("green-red");
    나가기();
    await vi.waitFor(() => expect(마지막("watchlist")).toBeTruthy());
    expect(마지막("watchlist")).toEqual({
      type: "watchlist", colors: "green-red", folders: [{ id: 3, name: "반도체" }],
      items: [{ symbol: "005930", market: "KR", name: "삼성전자", folder: 3 }],
    });
    expect(JSON.stringify(넘긴것)).not.toMatch(/비밀토큰|나만 보는 메모/);
    expect(부른것.sort()).toEqual(["https://api.example.com/api/v1/watchlist/folders", "https://api.example.com/api/v1/watchlist/items"]);
  });

  it("로그아웃했으면 위젯의 목록을 비우라고 한다", async () => {
    useAuthStore.getState().login("비밀토큰", 1, "user");
    useAuthStore.getState().logout();
    나가기();
    await vi.waitFor(() => expect(마지막("watchlist")).toBeTruthy());
    expect(마지막("watchlist")?.items).toBeNull();
  });

  it("서버가 답하지 않으면 전의 목록을 지우지 않는다", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false, status: 401 })));
    useAuthStore.getState().login("비밀토큰", 1, "user");
    나가기();
    await new Promise((r) => setTimeout(r, 20));
    expect(fetch).toHaveBeenCalled();
    expect(마지막("watchlist")).toBeUndefined();
  });

  it("위젯에서 들어오면 새로 열지 않고 화면만 옮긴다", () => {
    const 옮김 = vi.fn();
    window.addEventListener("popstate", 옮김);
    창.__stockApp!.go("/stocks/KR/005930?tab=news");
    expect(location.pathname + location.search).toBe("/stocks/KR/005930?tab=news");
    창.__stockApp!.go("/stocks/KR/005930?tab=news");          // 이미 거기면 그대로
    expect(옮김).toHaveBeenCalledTimes(1);
    window.removeEventListener("popstate", 옮김);
    history.replaceState(null, "", "/");
  });

  it("위젯이 부르는 서버 주소가 그대로 있다(로그인 없이)", () => {
    const 위젯 = fs.readFileSync(path.resolve(__dirname, "../../../android/app/src/main/kotlin/kr/stockplatform/app/widget/QuoteJob.kt"), "utf-8");
    expect([...위젯.matchAll(/"(\/(?:dashboard|watchlist)\/[a-z]+)/g)].map((m) => m[1])).toEqual(["/dashboard/indices", "/dashboard/exchange", "/watchlist/prices"]);
    const 대시보드 = 서버원문("app/api/routes/dashboard");
    expect(대시보드).toContain('@router.get("/indices")');
    expect(대시보드).toContain('@router.get("/exchange")');
    const 관심 = 서버원문("app/api/routes/watchlist");
    for (const 길 of ["/prices", "/folders", "/items"]) expect(관심).toContain(`@router.get("${길}"`);
    expect(관심).toMatch(/len\(raw_syms\) > 50/);         // Quotes.한번에
  });
});

describe("링크를 앱으로 여는 글(assetlinks.json)", () => {
  it("앱의 고유 이름과 맞는다 — 어긋나면 사이트 링크가 앱으로 안 열린다", () => {
    const 읽기 = (길: string) => fs.readFileSync(path.resolve(__dirname, "../../..", 길), "utf-8");
    const 고유이름 = /^app\.id=(.+)$/m.exec(읽기("android/gradle.properties"))![1].trim();
    const [글] = JSON.parse(읽기("frontend/public/.well-known/assetlinks.json"));
    expect(글.relation).toEqual(["delegate_permission/common.handle_all_urls"]);
    expect(글.target.package_name).toBe(고유이름);
    for (const 지문 of 글.target.sha256_cert_fingerprints) expect(지문).toMatch(/^([0-9A-F]{2}:){31}[0-9A-F]{2}$/);
  });
});
