/**
 * 이 사이트의 바깥 주소 — 공유 미리보기(og:url·og:image)와 검색 엔진(canonical·robots.txt·sitemap.xml)에 들어간다.
 *
 * index.html 에 주소를 직접 적어 두었더니 지금 쓰지 않는 주소가 남아, 검색 엔진과 공유 미리보기가 남의 사이트를
 * 가리켰다. 그래서 빌드할 때 넣는다(vite.config.ts). 이 파일이 vite.config.ts 밖에 있는 까닭은 utils/apiPreconnect.ts 와
 * 같다 — 검사가 불러 볼 수 있게.
 */
type 환경 = Record<string, string | undefined>;

/** 아래 둘 다 없을 때 — 지금 운영 중인 주소 */
export const 기본사이트주소 = "https://stock-platform-one.vercel.app";

/** VITE_SITE_URL(직접 정함) → VERCEL_PROJECT_PRODUCTION_URL(버셀이 빌드 때 알려 준다. https:// 없이 온다) → 기본 */
export function 사이트주소(env: 환경): string {
  for (const 값 of [env.VITE_SITE_URL, env.VERCEL_PROJECT_PRODUCTION_URL]) {
    if (!값) continue;
    try {
      return new URL(/^https?:\/\//.test(값) ? 값 : `https://${값}`).origin;
    } catch {
      /* 주소 모양이 아니면 다음 것을 본다 */
    }
  }
  return 기본사이트주소;
}

/** index.html 의 __SITE_URL__ 자리를 채운다 */
export const 주소넣기 = (html: string, 주소: string): string => html.split("__SITE_URL__").join(주소);

export const robots글 = (주소: string): string => `User-agent: *\nAllow: /\n\nSitemap: ${주소}/sitemap.xml\n`;

const 화면들 = [
  { 길: "/", 바뀜: "hourly", 무게: "1.0" },
  { 길: "/screening", 바뀜: "daily", 무게: "0.9" },
  { 길: "/backtest", 바뀜: "daily", 무게: "0.9" },
  { 길: "/watchlist", 바뀜: "daily", 무게: "0.8" },
];

export const sitemap글 = (주소: string): string => [
  '<?xml version="1.0" encoding="UTF-8"?>',
  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ...화면들.map(({ 길, 바뀜, 무게 }) =>
    `  <url>\n    <loc>${주소}${길}</loc>\n    <changefreq>${바뀜}</changefreq>\n    <priority>${무게}</priority>\n  </url>`),
  "</urlset>",
  "",
].join("\n");
