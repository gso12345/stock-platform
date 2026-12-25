/** 지난 시간을 사람 말로(timeAgo) — 한 벌만 두고 모든 화면이 같이 쓴다. */
import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import { timeAgo } from "../formatters";

describe("timeAgo", () => {
  it("날짜가 없으면 'NaN분 전' 대신 빈 글", () => {
    expect(timeAgo("")).toBe("");
    expect(timeAgo(null)).toBe("");
    expect(timeAgo(undefined)).toBe("");
    expect(timeAgo("어제")).toBe("");          // 못 읽는 값도 막는다
  });

  it("지난 시간을 사람 말로 적는다", () => {
    const 전 = (분: number) => new Date(Date.now() - 분 * 60_000).toISOString();
    expect(timeAgo(전(0))).toBe("방금 전");
    expect(timeAgo(전(5))).toBe("5분 전");
    expect(timeAgo(전(60 * 3))).toBe("3시간 전");
    expect(timeAgo(전(60 * 24 * 2))).toBe("2일 전");
    expect(timeAgo(전(60 * 24 * 40))).toMatch(/월|\d/);   // 30일 넘으면 날짜
  });

  it("복사본이 한 벌도 없다", () => {
    const 뿌리 = path.resolve(__dirname, "../..");
    const 파일들 = fs.readdirSync(뿌리, { recursive: true, encoding: "utf-8" })
      .filter((f) => /\.tsx?$/.test(f) && !f.includes("__tests__"));
    const 정의한곳 = 파일들.filter((f) => /function timeAgo\s*\(/.test(fs.readFileSync(path.join(뿌리, f), "utf-8")));
    expect(정의한곳).toEqual([path.join("utils", "formatters.ts")]);
  });
});
