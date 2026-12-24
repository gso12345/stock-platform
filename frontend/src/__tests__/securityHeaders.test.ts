/**
 * 보안 머리 — 배포 설정(vercel.json)의 CSP 등과, index.html 의 인라인 스크립트가 CSP 해시에 다 실려 있는지.
 *
 * 인라인 스크립트를 한 글자라도 고치면 해시가 바뀌어 브라우저가 그 스크립트를 막는다(테마·글꼴이 안 붙는다).
 * 고칠 때 vercel.json 을 같이 고치라고 여기서 맞대 본다.
 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import crypto from "crypto";

const 루트 = path.resolve(__dirname, "../../..");
const 읽기 = (p: string) => fs.readFileSync(path.join(루트, p), "utf-8");
const 머리들 = (p: string) => {
  const v = JSON.parse(읽기(p)) as { headers?: { source: string; headers: { key: string; value: string }[] }[] };
  const 묶음 = v.headers?.find((g) => g.source === "/(.*)");
  return Object.fromEntries((묶음?.headers ?? []).map((h) => [h.key.toLowerCase(), h.value]));
};
const 실행스크립트 = () => [...읽기("frontend/index.html").matchAll(/<script(?![^>]*\bsrc=)([^>]*)>([\s\S]*?)<\/script>/g)]
  .filter((m) => !/ld\+json/.test(m[1]))
  .map((m) => m[2]);
const 해시 = (s: string) => `'sha256-${crypto.createHash("sha256").update(s, "utf8").digest("base64")}'`;

describe("배포 설정(루트 vercel.json)에 보안 머리가 있다", () => {
  const 머리 = 머리들("vercel.json");
  it("CSP — 남의 스크립트·플러그인·다른 사이트 안에 띄우기를 막는다", () => {
    const csp = 머리["content-security-policy"] ?? "";
    expect(csp).toMatch(/default-src 'self'/);
    expect(csp).toMatch(/object-src 'none'/);
    expect(csp).toMatch(/frame-ancestors 'none'/);
    expect(csp).toMatch(/base-uri 'self'/);
    // 스크립트에 'unsafe-inline'·'unsafe-eval' 을 열지 않는다
    const 스크립트 = csp.split(";").find((x) => x.trim().startsWith("script-src")) ?? "";
    expect(스크립트).not.toMatch(/unsafe-inline|unsafe-eval/);
    // API(https)·실시간(wss)은 열려 있어야 한다 — 화면과 서버의 주소가 다르다
    expect(csp).toMatch(/connect-src[^;]*https:[^;]*wss:/);
  });
  it("그 밖의 머리", () => {
    expect(머리["x-content-type-options"]).toBe("nosniff");
    expect(머리["x-frame-options"]).toBe("DENY");
    expect(머리["referrer-policy"]).toBe("strict-origin-when-cross-origin");
    expect(머리["permissions-policy"]).toMatch(/camera=\(\)/);
  });
  it("frontend/vercel.json 도 같은 CSP", () => {
    expect(머리들("frontend/vercel.json")["content-security-policy"]).toBe(머리["content-security-policy"]);
  });
});

describe("index.html 의 인라인 스크립트가 CSP 에 다 실려 있다", () => {
  it("실행되는 인라인 스크립트마다 해시가 script-src 에 있다", () => {
    const csp = 머리들("vercel.json")["content-security-policy"] ?? "";
    const 스크립트들 = 실행스크립트();
    expect(스크립트들.length).toBeGreaterThan(0);
    for (const s of 스크립트들) expect(csp).toContain(해시(s));
  });
  it("속성 안의 스크립트(onload= 등)는 없다 — 해시로 허용할 수 없다", () => {
    expect(읽기("frontend/index.html")).not.toMatch(/\son[a-z]+\s*=\s*["']/i);
  });
});
