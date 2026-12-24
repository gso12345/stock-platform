/**
 * 화면원문(src/test/screenSource.ts)이 조각을 빠뜨리지 않는가.
 *
 * 규칙을 지키는 시험들은 화면의 코드 글을 읽는다. 화면을 나누면서 조각 목록에 안 적으면 그 시험들은 옮겨 간 코드를 못 보고도
 * 계속 통과한다. 목록에 적힌 것이 정말 있는지, 화면이 정말 쓰는지를 여기서 본다.
 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import { 조각들, 조각파일, 화면원문 } from "@/test/screenSource";

const 뿌리 = path.resolve(__dirname, "../..");
const 읽기 = (f: string) => fs.readFileSync(path.join(뿌리, f), "utf-8");

/** 이 파일이 가져오는 우리 파일들(src/ 기준) */
function 가져오는것(f: string): string[] {
  return [...읽기(f).matchAll(/(?:from\s+|import\()"((?:@\/|\.{1,2}\/)[^"]+)"/g)].flatMap((m) => {
    const 길 = m[1].startsWith("@/") ? m[1].slice(2) : path.posix.join(path.posix.dirname(f), m[1]);
    const 있는것 = [`${길}.ts`, `${길}.tsx`, `${길}/index.ts`, `${길}/index.tsx`].find((k) => fs.existsSync(path.join(뿌리, k)));
    return 있는것 ? [있는것] : [];
  });
}

describe.each(Object.entries(조각들))("%s", (화면, 조각) => {
  const 파일들 = 조각.flatMap(조각파일);

  it("조각을 모두 화면이 쓴다 — 바로 가져오거나 다른 조각을 거쳐서", () => {
    const 닿는것 = new Set([화면]);
    const 차례 = [화면];
    while (차례.length) {
      for (const f of 가져오는것(차례.pop()!)) {
        if (닿는것.has(f) || !파일들.includes(f)) continue;
        닿는것.add(f);
        차례.push(f);
      }
    }
    expect(파일들.filter((f) => !닿는것.has(f))).toEqual([]);
  });

  it("화면의 글과 조각의 글이 모두 들어 있다", () => {
    const 글 = 화면원문(화면);
    for (const f of [화면, ...파일들]) expect(글).toContain(읽기(f));
  });
});
