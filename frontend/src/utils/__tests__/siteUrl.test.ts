/** 사이트 주소와 검색·공유 미리보기 — 나가는 것이 지금 사이트와 그 화면을 가리키는지 */
import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import { robots글, sitemap글, 머리채우기, 사이트주소, 화면파일들 } from "@/utils/siteUrl";
import { 검색화면, 화면제목 } from "@/constants/searchPages";
import { 앱이름, 앱이름한글 } from "@/constants/appName";

const 뿌리 = path.resolve(__dirname, "../../..");
const html = fs.readFileSync(path.join(뿌리, "index.html"), "utf-8");
const 글로읽기 = (글: string) => new DOMParser().parseFromString(글, "text/html");
const 메타 = (문서: Document, 이름: string) =>
  문서.querySelector(`meta[name="${이름}"], meta[property="${이름}"]`)?.getAttribute("content") ?? null;
const 만든것 = new Map(화면파일들(html, "https://a.com"));

describe("사이트 주소 고르기", () => {
  it("직접 정한 것 → 버셀이 알려 준 것. 둘 다 없으면 모른다고 한다", () => {
    expect(사이트주소({ VITE_SITE_URL: "https://a.com/경로", VERCEL_PROJECT_PRODUCTION_URL: "b.com" })).toBe("https://a.com");
    expect(사이트주소({ VERCEL_PROJECT_PRODUCTION_URL: "b.vercel.app" })).toBe("https://b.vercel.app");
    expect(사이트주소({})).toBe("");
    expect(사이트주소({ VITE_SITE_URL: "http://", VERCEL_PROJECT_PRODUCTION_URL: "" })).toBe("");
  });

  it("모르면 본디 주소도 사이트맵도 알리지 않는다 — 옛 주소를 알리면 새 사이트가 검색에 안 나온다", () => {
    for (const [파일, 글] of 화면파일들(html, "")) {
      const 문서 = 글로읽기(글);
      expect(문서.querySelector('link[rel="canonical"]'), 파일).toBeNull();
      expect(메타(문서, "og:url"), 파일).toBeNull();
      expect(메타(문서, "site-url"), 파일).toBe("");      // 화면이 뜬 뒤 적는 쪽(use본디주소)도 이것을 보고 그만둔다
      expect(글.match(/__[A-Z_]+__/g), 파일).toBeNull();
    }
    expect(robots글("")).not.toContain("Sitemap");
  });
});

describe("index.html 의 머리", () => {
  it("주소도 이름도 직접 적지 않는다 — 빌드할 때 넣고, 빈칸은 하나도 남지 않는다", () => {
    expect(html).not.toMatch(/https:\/\/[a-z-]+\.vercel\.app/);
    expect(html.replace(/<!--[\s\S]*?-->/g, "")).not.toContain(앱이름);
    for (const [파일, 글] of 만든것) expect(글.match(/__[A-Z_]+__/g), 파일).toBeNull();
    expect(만든것.get("index.html")).toContain('content="https://a.com/og-image.png"');
  });

  it("개발 서버가 쓰는 것(머리채우기의 기본)은 첫 화면 것과 같다", () => {
    expect(머리채우기(html, "https://a.com")).toBe(만든것.get("index.html"));
  });

  it("미리보기 그림이 실제로 있다", () => {
    const 이름들 = [...html.matchAll(/__SITE_URL__\/([\w.-]+\.(?:png|jpg))/g)].map((m) => m[1]);
    expect(이름들.length).toBeGreaterThan(0);
    for (const n of 이름들) expect(fs.existsSync(path.join(뿌리, "public", n)), n).toBe(true);
  });

  it("검색 결과에 주소 대신 보일 이름을 첫 화면에 적는다 — 영어 이름, 한글 이름", () => {
    const 문서 = 글로읽기(만든것.get("index.html")!);
    const 자료 = [...문서.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent!));
    const 사이트 = 자료.find((x) => x["@type"] === "WebSite");
    expect(사이트).toMatchObject({ name: 앱이름, url: "https://a.com/" });
    expect(사이트.alternateName).toContain(앱이름한글);
    // 한글로 찾는 사람이 많다 — 제목과 설명에도 둘 다 있다
    for (const 글 of [문서.title, 메타(문서, "description")]) {
      expect(글).toContain(앱이름);
      expect(글).toContain(앱이름한글);
    }
  });
});

describe("화면마다 제 머리", () => {
  it("목록의 화면마다 HTML 이 하나씩 — 제목·설명·주소가 그 화면의 것", () => {
    expect([...만든것.keys()].sort()).toEqual(
      ["backtest/index.html", "gurus/index.html", "index.html", "ipo/index.html", "news/index.html", "screening/index.html"]);
    for (const 화면 of Object.values(검색화면)) {
      const 문서 = 글로읽기(만든것.get(`${화면.길.slice(1)}/index.html`.replace(/^\//, ""))!);
      expect(문서.title).toBe(화면제목(화면.이름));
      for (const 이름 of ["og:title", "twitter:title"]) expect(메타(문서, 이름), 이름).toBe(문서.title);
      for (const 이름 of ["description", "og:description", "twitter:description"]) expect(메타(문서, 이름), 이름).toBe(화면.설명);
    }
  });

  it("본디 주소는 그 화면의 것이고, 첫 화면의 HTML 에는 없다(종목 화면에도 나가는 파일이라)", () => {
    for (const 화면 of Object.values(검색화면)) {
      const 문서 = 글로읽기(만든것.get(`${화면.길.slice(1)}/index.html`.replace(/^\//, ""))!);
      const 적힌것 = [문서.querySelector('link[rel="canonical"]')?.getAttribute("href") ?? null, 메타(문서, "og:url")];
      expect(적힌것, 화면.길).toEqual(화면.길 === "/" ? [null, null] : [`https://a.com${화면.길}`, `https://a.com${화면.길}`]);
    }
  });

  it("자바스크립트를 안 돌려도 제목·설명과 다른 화면으로 가는 길이 보인다", () => {
    const 글 = 만든것.get("gurus/index.html")!;
    const 몸 = 글.slice(글.indexOf("<body>"));
    const 안 = 글로읽기(몸.slice(몸.indexOf("<noscript>") + 10, 몸.indexOf("</noscript>")));
    expect(안.querySelector("h1")?.textContent).toBe(화면제목(검색화면.gurus.이름));
    expect([...안.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual(Object.values(검색화면).map((x) => x.길));
  });

  it("제목과 설명이 서로 다르고, 설명은 80자 안쪽이다", () => {
    const 것들 = Object.values(검색화면);
    expect(new Set(것들.map((x) => x.이름)).size).toBe(것들.length);
    expect(new Set(것들.map((x) => x.설명)).size).toBe(것들.length);
    for (const x of 것들) expect([...x.설명].length, x.길).toBeLessThanOrEqual(80);
  });

  it("목록의 주소는 모두 진짜 화면이고, 그 화면의 탭 제목도 여기 것을 쓴다", () => {
    const 길모음 = fs.readFileSync(path.join(뿌리, "src/main.tsx"), "utf-8");
    for (const [열쇠, 화면] of Object.entries(검색화면)) {
      const 부품 = 화면.길 === "/" ? 길모음.match(/<Route index element=\{<(\w+)/)?.[1]
        : 길모음.match(new RegExp(`path="${화면.길.slice(1)}" element=\\{<(\\w+)`))?.[1];
      expect(부품, 화면.길).toBeTruthy();
      expect(fs.readFileSync(path.join(뿌리, `src/pages/${부품}.tsx`), "utf-8"), 화면.길).toContain(`use문서제목(검색화면.${열쇠}.이름);`);
    }
  });
});

describe("robots.txt·sitemap.xml", () => {
  /** 검색 로봇처럼 읽는다 — 맞는 것 가운데 가장 긴 줄을 따른다(구글의 방식) */
  const 들어가도되나 = (길: string) => {
    const 줄들 = [...robots글("https://a.com").matchAll(/^(Allow|Disallow): (\S+)$/gm)].filter((m) => 길.startsWith(m[2]));
    return 줄들.sort((a, b) => b[2].length - a[2].length)[0][1] === "Allow";
  };

  it("사이트맵에는 목록의 화면만, 이 사이트 주소로", () => {
    expect(robots글("https://a.com")).toContain("Sitemap: https://a.com/sitemap.xml");
    const xml = new DOMParser().parseFromString(sitemap글("https://a.com"), "application/xml");
    const 주소들 = [...xml.getElementsByTagName("loc")].map((e) => e.textContent);
    expect(주소들).toEqual(Object.values(검색화면).map((x) => `https://a.com${x.길}`));
  });

  it("사이트맵에 적은 곳과 종목·대가 화면은 열려 있고, 로그인 화면과 회원이 올린 것은 막혀 있다", () => {
    for (const 길 of [...Object.values(검색화면).map((x) => x.길), "/stocks/KR/005930", "/gurus/buffett", "/index/KOSPI", "/terms", "/privacy"])
      expect(들어가도되나(길), 길).toBe(true);
    for (const 길 of ["/login", "/register", "/mypage", "/portfolio", "/watchlist", "/messages/3", "/notifications", "/feed", "/feed/mine",
      "/post/12", "/profile/7"]) expect(들어가도되나(길), 길).toBe(false);
  });
});
