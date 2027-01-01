import { useEffect } from "react";
import { useLocation } from "react-router-dom";

/**
 * 이 화면의 본디 주소를 검색 엔진에 알린다(<link rel="canonical">) — 화면을 옮길 때마다 바꿔 적는다.
 *
 * index.html 에 첫 화면의 주소를 적어 두었더니 종목·대가·뉴스까지 모두 '첫 화면의 사본' 이라고 알리고 있었다. 그러면
 * 검색에는 첫 화면만 나온다.
 *
 * 사이트 주소는 지금 열린 주소가 아니라 빌드할 때 적힌 것(meta site-url)을 쓴다 — 옛 주소로 열어도 새 주소를 알려야
 * 검색 결과가 둘로 갈리지 않는다. '?tab=…' 같은 뒷부분은 같은 화면이라 뺀다.
 */
export function use본디주소() {
  const { pathname } = useLocation();
  useEffect(() => {
    const 사이트 = document.querySelector('meta[name="site-url"]')?.getAttribute("content") ?? "";
    if (!/^https?:\/\//.test(사이트)) return;
    let 태그 = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
    if (!태그) {
      태그 = document.createElement("link");
      태그.rel = "canonical";
      document.head.appendChild(태그);
    }
    태그.href = 사이트 + (pathname.replace(/\/+$/, "") || "/");
  }, [pathname]);
}
