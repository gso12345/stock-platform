/**
 * 글을 열었다가 뒤로 오면 보던 자리로 — 피드와 '내 글' 에서만.
 *
 * 높이가 아니라 **글**을 기억한다: 그사이 위에 새 글이 붙어도 보던 글이 그 자리에 있어야 한다.
 * jsdom 은 자리를 재지 못하므로 글마다 높이 100 이 차례로 쌓인 것으로 흉내 낸다.
 */
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useRef } from "react";
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate, type NavigateFunction } from "react-router-dom";
import { use떠날때고름, use보던자리 } from "../useKeptPosition";

const 글높이 = 100;
let 글들: number[] = [];
let 준비 = true;
let 가기: NavigateFunction;

function 목록() {
  const 칸 = useRef<HTMLDivElement>(null);
  const 앞고름 = use떠날때고름<string>();
  use보던자리(칸, "좋아요순", 준비 && 글들.length > 0);
  return (
    <div ref={칸}>
      <p>고름 {앞고름 ?? "없음"}</p>
      {준비 && 글들.map((id) => <article key={id} data-post-id={id} />)}
    </div>
  );
}
const 길잡이 = () => { 가기 = useNavigate(); return null; };
const 그리기 = () => render(
  <MemoryRouter initialEntries={["/feed"]}>
    <길잡이 />
    <main>
      <Routes>
        <Route path="/feed" element={<목록 />} />
        <Route path="/post" element={<p>글 화면</p>} />
      </Routes>
    </main>
  </MemoryRouter>,
);
const 본문 = () => document.querySelector("main")!;
const 옮기기 = (길: string | number) => act(async () => { void (가기 as (to: string | number) => void)(길); await new Promise((r) => setTimeout(r)); });

beforeEach(() => {
  글들 = [5, 4, 3, 2, 1];
  준비 = true;
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    const 번호 = this.dataset.postId;
    const 위 = 번호 ? 글들.indexOf(Number(번호)) * 글높이 - 본문().scrollTop : 0;
    return { top: 위, bottom: 위 + 글높이 } as DOMRect;
  });
});
afterEach(() => vi.restoreAllMocks());

it("글을 열었다가 뒤로 오면 보던 자리와 골라 둔 것이 그대로다", async () => {
  그리기();
  expect(screen.getByText("고름 없음")).toBeInTheDocument();
  본문().scrollTop = 230;                     // 3번 글이 위에서 30 만큼 가려져 있다
  await 옮기기("/post");
  본문().scrollTop = 0;                       // 글 화면은 맨 위부터
  await 옮기기(-1);
  expect(screen.getByText("고름 좋아요순")).toBeInTheDocument();
  expect(본문().scrollTop).toBe(230);
});

it("그사이 위에 새 글이 붙어도 보던 글이 제자리다", async () => {
  그리기();
  본문().scrollTop = 230;
  await 옮기기("/post");
  글들 = [7, 6, 5, 4, 3, 2, 1];
  await 옮기기(-1);
  expect(본문().scrollTop).toBe(230 + 2 * 글높이);
});

it("보던 글이 지워졌으면 그대로 둔다(오류 없이)", async () => {
  그리기();
  본문().scrollTop = 230;
  await 옮기기("/post");
  본문().scrollTop = 0;
  글들 = [5, 4, 2, 1];
  await 옮기기(-1);
  expect(본문().scrollTop).toBe(0);
});

it("메뉴로 새로 들어오면 맨 위 — 앞 화면에서 내려가 있던 만큼 내려간 채로 열리지도 않는다", async () => {
  그리기();
  본문().scrollTop = 230;
  await 옮기기("/post");
  본문().scrollTop = 400;
  await 옮기기("/feed");
  expect(screen.getByText("고름 없음")).toBeInTheDocument();
  expect(본문().scrollTop).toBe(0);
});
