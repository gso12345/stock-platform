/** 사이트 주소 — 공유 미리보기·검색 엔진에 나가는 주소가 지금 사이트를 가리키는지 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import { 기본사이트주소, robots글, sitemap글, 사이트주소, 주소넣기 } from "@/utils/siteUrl";

const 뿌리 = path.resolve(__dirname, "../../..");
const html = fs.readFileSync(path.join(뿌리, "index.html"), "utf-8");

describe("사이트 주소 고르기", () => {
  it("직접 정한 것 → 버셀이 알려 준 것 → 기본", () => {
    expect(사이트주소({ VITE_SITE_URL: "https://a.com/경로", VERCEL_PROJECT_PRODUCTION_URL: "b.com" })).toBe("https://a.com");
    expect(사이트주소({ VERCEL_PROJECT_PRODUCTION_URL: "b.vercel.app" })).toBe("https://b.vercel.app");
    expect(사이트주소({})).toBe(기본사이트주소);
    expect(사이트주소({ VITE_SITE_URL: "http://", VERCEL_PROJECT_PRODUCTION_URL: "" })).toBe(기본사이트주소);
  });
});

describe("나가는 글", () => {
  it("index.html 에 주소를 직접 적지 않는다 — 빌드할 때 넣는다", () => {
    expect(html).not.toMatch(/https:\/\/[a-z-]+\.vercel\.app/);
    const 넣은것 = 주소넣기(html, "https://a.com");
    expect(넣은것).not.toContain('"__SITE_URL__');
    expect(넣은것).toContain('<link rel="canonical" href="https://a.com" />');
    expect(넣은것).toContain('content="https://a.com/og-image.png"');
  });

  it("미리보기 그림이 실제로 있다", () => {
    const 이름들 = [...html.matchAll(/__SITE_URL__\/([\w.-]+\.(?:png|jpg))/g)].map((m) => m[1]);
    expect(이름들.length).toBeGreaterThan(0);
    for (const n of 이름들) expect(fs.existsSync(path.join(뿌리, "public", n)), n).toBe(true);
  });

  it("robots.txt·sitemap.xml", () => {
    expect(robots글("https://a.com")).toContain("Sitemap: https://a.com/sitemap.xml");
    const xml = new DOMParser().parseFromString(sitemap글("https://a.com"), "application/xml");
    const 주소들 = [...xml.getElementsByTagName("loc")].map((e) => e.textContent);
    expect(주소들).toContain("https://a.com/");
    expect(주소들.every((u) => u!.startsWith("https://a.com/"))).toBe(true);
  });
});
