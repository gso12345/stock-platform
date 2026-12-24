/**
 * 관심종목 — 이름이 길어도 시장 배지(US)가 두 줄이 되지 않는다.
 *
 * 사용자: "관심종목 종목명이 긴거 때문에 US가 줄바꿈 처리되는 거 수정해줘". 이름과 배지가 한 줄에 서는데 배지도 줄어들 수
 * 있어서, 이름이 길면 배지가 글자 하나 폭까지 눌려 'U / S' 로 꺾였다(앱 전체가 overflow-wrap: anywhere 다).
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MarketBadge } from "@/components/ui";
import { ItemRow, 간단관심줄 } from "@/components/watchlist/ItemRow";
import { 화면원문 } from "@/test/screenSource";

const 관심화면 = 화면원문("pages/Watchlist.tsx");

const 긴이름 = "인터내셔널 비즈니스 머신즈 코퍼레이션 보통주 클래스 에이";

describe("시장 배지는 눌리지도 꺾이지도 않는다", () => {
  it.each([["US", null], ["KR", "삼성전자"], ["KR", "KODEX 200"]])("%s %s", (market, name) => {
    const { container } = render(<MarketBadge market={market} name={name} />);
    const 배지 = container.querySelector("span")!;
    expect(배지.className).toMatch(/\bflex-shrink-0\b/);
    expect(배지.className).toMatch(/\bwhitespace-nowrap\b/);
  });

  it("관심종목 줄 — 줄어드는 것은 이름(…), 배지는 그대로", () => {
    render(<ItemRow item={{ id: 1, market: "US", symbol: "IBM", name: 긴이름, price: 240 }} livePrice={null}
      onRemove={() => {}} onNavigate={() => {}} onEdit={() => {}} />);
    const 이름 = screen.getByText(긴이름);
    expect(이름.className).toMatch(/\btruncate\b/);
    expect(이름.className).not.toMatch(/\bflex-shrink-0\b/);
    expect(이름.parentElement!.contains(screen.getByText("US"))).toBe(true);
    expect(screen.getByText("US").className).toMatch(/\bflex-shrink-0\b/);
  });

  it("줄 사이 선은 아랫줄의 위에 긋는다 — 아랫줄 바탕이 덮어 세 줄에 하나꼴로 사라지지 않게", () => {
    /* 줄마다 따로 그려지는 층이라 높이가 소수면 아랫줄 바탕이 윗줄 맨 아래 1px 를 덮는다(크롬에서 9개 중 3개가 안 보였다).
       jsdom 은 그림을 그리지 않으니 어디에 긋는지로 지킨다 */
    const 감싼것 = 관심화면.match(/<div key=\{item\.id\} className="([^"]*\blist-row-lite\b[^"]*)"/)![1].split(/\s+/);
    expect(감싼것).toEqual(expect.arrayContaining(["[&+&]:border-t", "[&+&]:border-border/30"]));
    const { container } = render(<ItemRow item={{ id: 1, market: "US", symbol: "IBM", name: 긴이름, price: 240 }} livePrice={null}
      onRemove={() => {}} onNavigate={() => {}} onEdit={() => {}} />);
    expect((container.firstChild as HTMLElement).className).not.toMatch(/\bborder-b\b/);
  });

  it("최근조회·포트폴리오 탭 줄도 같다", () => {
    render(<간단관심줄 market="US" symbol="IBM" name={긴이름} price={240} change={1} change_rate={0.4} onNavigate={() => {}} />);
    for (const 배지 of screen.getAllByText("US")) expect(배지.className).toMatch(/\bwhitespace-nowrap\b/);
    expect(screen.getByText(긴이름).className).toMatch(/\btruncate\b/);
  });
});
