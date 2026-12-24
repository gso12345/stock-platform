/**
 * 종목 상세 뉴스 — 사용자: "종목상세탭 뉴스 너무 적게 나오는 거 같아".
 * 서버가 그림 없는 기사(구글 뉴스 검색)도 다 실어 80건까지 준다. 화면은 20건씩 펴고, 그림 없는 기사는 회색 신문 칸
 * 없이 글자로만 그린다(예전엔 그 칸이 줄줄이 이어지는 게 싫어 서버가 그런 기사를 8건까지만 실었다).
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/api/stocks", () => ({
  stocksApi: { getNews: vi.fn(), getEarnings: vi.fn() },
}));
vi.mock("@/components/stock/EtfHoldingsTab", () => ({ DisclosurePanel: () => null }));

import NewsTab, { 뉴스_한번에 } from "../NewsTab";
import { stocksApi } from "@/api/stocks";

const 기사들 = (n: number) =>
  Array.from({ length: n }, (_, i) => ({
    title: `기사 ${i + 1}`,
    link: `https://news.example.com/${i + 1}`,
    source: "연합뉴스",
    published: "2026/12/20 09:00",
    summary: "",
    image: i === 0 ? "https://img.example.com/1.jpg" : null,
  }));

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <NewsTab market="KR" symbol="005930" isKR isETF={false} 돈={{ isKR: true, 원화로: false, 환율: 1400 }} />
    </QueryClientProvider>,
  );
}

describe("종목 뉴스 — 20건씩 펴 보기", () => {
  beforeEach(() => {
    vi.mocked(stocksApi.getEarnings).mockResolvedValue(null as never);
  });

  it("처음엔 20건, '뉴스 더 보기' 를 누르면 다음 20건", async () => {
    vi.mocked(stocksApi.getNews).mockResolvedValue(기사들(45) as never);
    그리기();
    expect(await screen.findByText("기사 1")).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(뉴스_한번에);
    const 더 = screen.getByRole("button", { name: /뉴스 더 보기/ });
    expect(더.textContent).toContain("25건 더");
    await userEvent.click(더);
    expect(screen.getAllByRole("listitem")).toHaveLength(40);
    await userEvent.click(screen.getByRole("button", { name: /뉴스 더 보기/ }));
    expect(screen.getAllByRole("listitem")).toHaveLength(45);
    expect(screen.queryByRole("button", { name: /뉴스 더 보기/ }), "다 폈으면 단추가 없다").toBeNull();
  });

  it("그림 없는 기사는 빈 그림 칸 없이 글자로만", async () => {
    vi.mocked(stocksApi.getNews).mockResolvedValue(기사들(3) as never);
    const { container } = 그리기();
    await screen.findByText("기사 3");
    expect(container.querySelectorAll("li img")).toHaveLength(1);       // 그림 있는 첫 기사만
    expect(container.querySelectorAll("li svg.lucide-newspaper")).toHaveLength(0);
    expect(screen.queryByRole("button", { name: /뉴스 더 보기/ })).toBeNull();
  });

  it("정렬을 바꾸면 처음 20건부터", async () => {
    vi.mocked(stocksApi.getNews).mockResolvedValue(기사들(45) as never);
    그리기();
    await screen.findByText("기사 1");
    await userEvent.click(screen.getByRole("button", { name: /뉴스 더 보기/ }));
    expect(screen.getAllByRole("listitem")).toHaveLength(40);
    await userEvent.click(screen.getByRole("button", { name: "인기순" }));
    await screen.findByText("기사 1");
    expect(screen.getAllByRole("listitem")).toHaveLength(뉴스_한번에);
  });
});
