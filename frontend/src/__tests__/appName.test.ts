/** 서비스 이름 — 한 곳(constants/appName.ts)에서 바꾸면 어디에도 옛 이름이 남지 않게 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import { 앱이름 } from "@/constants/appName";

const 뿌리 = path.resolve(__dirname, "../../..");
const 읽기 = (길: string) => fs.readFileSync(path.join(뿌리, 길), "utf-8");
const 화면코드 = import.meta.glob(["../**/*.ts", "../**/*.tsx", "!../**/__tests__/**"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;

describe("이름이 어디서나 같다", () => {
  it("홈 화면에 설치한 앱", () => {
    const 앱 = JSON.parse(읽기("frontend/public/manifest.json"));
    expect(앱.short_name).toBe(앱이름);
    expect(앱.name.startsWith(`${앱이름} — `)).toBe(true);
  });

  it("안드로이드 앱", () => {
    expect(읽기("android/gradle.properties")).toMatch(new RegExp(`^app\\.name=${앱이름}$`, "m"));
  });

  it("서버가 미국 SEC 에 밝히는 이름", () => {
    expect(읽기("backend/app/services/fundamentals/sec_frames.py")).toMatch(new RegExp(`^앱이름 = "${앱이름}"`, "m"));
  });

  it("그림을 그리는 스크립트는 이름을 적어 두지 않고 가져온다", () => {
    const 글 = 읽기("frontend/scripts/make-app-images.mjs");
    expect(글).toContain("src/constants/appName.ts");
    expect(글).not.toMatch(new RegExp(`>${앱이름}<`));
  });
});

it("화면 코드에 이름을 직접 적지 않는다 — 적으면 이름을 바꿀 때 거기만 남는다", () => {
  // 옛 이름도 함께 본다. 안드로이드 앱이 붙이는 이름표(StockPlatformApp/…)는 서버가 방문자를 가리는 표라 그대로 둔다
  const 적은곳 = Object.entries(화면코드)
    .filter(([길]) => !/constants\/(appName|updateLog)\.ts$/.test(길))
    .filter(([, 글]) => new RegExp(`\\b(${앱이름}|StockPlatform)\\b`).test(글.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, "")))
    .map(([길]) => 길);
  expect(Object.keys(화면코드).length).toBeGreaterThan(200);
  expect(적은곳).toEqual([]);
});
