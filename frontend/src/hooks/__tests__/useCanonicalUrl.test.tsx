/** 본디 주소(canonical) — 예전엔 어느 화면이든 첫 화면의 주소라, 검색 엔진에 모두 첫 화면의 사본이라고 알리고 있었다 */
import { describe, it, expect, beforeEach } from "vitest";
import { act, render } from "@testing-library/react";
import { MemoryRouter, useNavigate, type NavigateFunction } from "react-router-dom";
import { use본디주소 } from "@/hooks/useCanonicalUrl";

let 가기: NavigateFunction;
function 화면() {
  use본디주소();
  가기 = useNavigate();
  return null;
}
const 열기 = (주소: string) => render(<MemoryRouter initialEntries={[주소]}><화면 /></MemoryRouter>);
const 적힌것 = () => [...document.querySelectorAll('link[rel="canonical"]')].map((t) => t.getAttribute("href"));

beforeEach(() => {
  document.head.innerHTML = '<meta name="site-url" content="https://a.com" />';
});

describe("use본디주소", () => {
  it("화면을 옮길 때마다 그 화면의 주소로 바꿔 적는다 — 태그는 늘 하나", () => {
    열기("/stocks/US/NVDA?tab=news");
    expect(적힌것()).toEqual(["https://a.com/stocks/US/NVDA"]);
    act(() => { 가기("/gurus/buffett"); });
    expect(적힌것()).toEqual(["https://a.com/gurus/buffett"]);
    act(() => { 가기("/"); });
    expect(적힌것()).toEqual(["https://a.com/"]);
  });

  it("빌드할 때 적힌 것이 있으면 그 태그를 쓴다. 끝의 '/' 는 뗀다", () => {
    document.head.insertAdjacentHTML("beforeend", '<link rel="canonical" href="https://a.com/gurus" />');
    열기("/gurus/");
    expect(적힌것()).toEqual(["https://a.com/gurus"]);
  });

  it("지금 열린 주소가 아니라 공식 주소를 적는다(옛 주소로 열어도) — 모르면 적지 않는다", () => {
    expect(window.location.origin).not.toBe("https://a.com");
    열기("/news");
    expect(적힌것()).toEqual(["https://a.com/news"]);
    document.head.innerHTML = '<meta name="site-url" content="__SITE_URL__" />';
    열기("/ipo");
    expect(적힌것()).toEqual([]);
  });
});
