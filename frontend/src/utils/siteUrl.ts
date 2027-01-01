/**
 * 이 사이트의 바깥 주소와, 그 주소가 들어가는 것들 — index.html 의 머리(제목·설명·공유 미리보기), robots.txt, sitemap.xml.
 *
 * index.html 에 주소를 직접 적어 두었더니 지금 쓰지 않는 주소가 남아, 검색 엔진과 공유 미리보기가 남의 사이트를
 * 가리켰다. 그래서 빌드할 때 넣는다(vite.config.ts). 이 파일이 vite.config.ts 밖에 있는 까닭은 utils/apiPreconnect.ts 와
 * 같다 — 검사가 불러 볼 수 있게. vite.config.ts 는 '@/' 를 모르므로 여기서 부르는 것은 상대 경로로 적는다.
 */
import { 앱이름, 앱이름한글 } from "../constants/appName";
import { 검색화면, 화면제목, type 검색화면꼴 } from "../constants/searchPages";

type 환경 = Record<string, string | undefined>;

/**
 * VITE_SITE_URL(직접 정함) → VERCEL_PROJECT_PRODUCTION_URL(버셀이 빌드 때 알려 준다. https:// 없이 온다).
 *
 * 둘 다 없으면 빈 글이고, 그때는 주소가 들어가는 것(본디 주소 · 사이트맵)을 만들지 않는다. 예전처럼 적어 둔 주소로 메우면
 * 사이트를 옮긴 뒤에도 옛 주소를 본디 주소라고 알려, 새 사이트가 검색에 안 나온다.
 */
export function 사이트주소(env: 환경): string {
  for (const 값 of [env.VITE_SITE_URL, env.VERCEL_PROJECT_PRODUCTION_URL]) {
    if (!값) continue;
    try {
      return new URL(/^https?:\/\//.test(값) ? 값 : `https://${값}`).origin;
    } catch {
      /* 주소 모양이 아니면 다음 것을 본다 */
    }
  }
  return "";
}

const 화면들: 검색화면꼴[] = Object.values(검색화면);

const 글로 = (글: string): string =>
  글.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/**
 * index.html 의 빈칸(__이름__)을 그 화면의 것으로 채운다.
 *
 * 첫 화면의 것은 index.html 이 되는데, 그 파일은 목록에 없는 모든 주소(종목, 대가 한 사람 …)에도 나간다. 그래서 첫 화면에는
 * '이 화면의 본디 주소'(canonical·og:url)를 적지 않는다 — 적으면 종목 화면까지 모두 첫 화면의 사본이라고 알리게 된다.
 * 그 화면들의 본디 주소는 화면이 뜬 뒤 hooks/useCanonicalUrl.ts 가 적는다.
 */
export function 머리채우기(html: string, 주소: string, 화면: 검색화면꼴 = 검색화면.home): string {
  const 이주소 = `${주소}${화면.길}`;
  const 빈칸들: [string, string][] = [
    ["<!-- __PAGE_URL__ -->", !주소 || 화면.길 === "/" ? ""
      : `<link rel="canonical" href="${이주소}" />\n    <meta property="og:url" content="${이주소}" />`],
    ["__PAGE_TITLE__", 글로(화면제목(화면.이름))],
    ["__PAGE_DESCRIPTION__", 글로(화면.설명)],
    ["__PAGE_LINKS__", 화면들.map((x) => `<li><a href="${x.길}">${글로(x.이름)}</a></li>`).join("")],
    ["__APP_NAME_KO__", 앱이름한글],
    ["__APP_NAME__", 앱이름],
    ["__SITE_URL__", 주소],
  ];
  return 빈칸들.reduce((글, [빈칸, 값]) => 글.split(빈칸).join(값), html);
}

/** 빌드가 만들 HTML — [파일 이름, 내용]. 목록의 화면마다 하나씩이고 첫 화면이 index.html 이다 */
export const 화면파일들 = (틀: string, 주소: string): [string, string][] =>
  화면들.map((화면) => [`${화면.길.slice(1)}/index.html`.replace(/^\//, ""), 머리채우기(틀, 주소, 화면)]);

/**
 * 검색 로봇이 들어오지 않을 곳 — 로그인해야 보이는 화면과, 회원이 올린 것(피드·글·프로필).
 * 처리방침에 회원의 글과 공개 포트폴리오는 '다른 이용자에게' 보인다고만 적었으므로 검색 결과에는 안 나오게 둔다.
 * 피드까지 검색에 나오게 하려면 처리방침 3번을 먼저 고치고 마지막 세 줄을 지운다.
 */
const 막을곳 = [
  "/login", "/register", "/oauth/", "/mypage", "/portfolio", "/watchlist", "/quant", "/strategies",
  "/messages", "/notifications", "/more",
  "/feed",
  "/post/",
  "/profile/",
];

export const robots글 = (주소: string): string =>
  `User-agent: *\n${막을곳.map((길) => `Disallow: ${길}\n`).join("")}Allow: /\n`
  + (주소 ? `\nSitemap: ${주소}/sitemap.xml\n` : "");

export const sitemap글 = (주소: string): string => [
  '<?xml version="1.0" encoding="UTF-8"?>',
  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ...화면들.map(({ 길, 바뀜, 무게 }) =>
    `  <url>\n    <loc>${주소}${길}</loc>\n    <changefreq>${바뀜}</changefreq>\n    <priority>${무게}</priority>\n  </url>`),
  "</urlset>",
  "",
].join("\n");
