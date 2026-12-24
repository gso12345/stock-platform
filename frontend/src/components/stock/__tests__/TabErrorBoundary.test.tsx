/**
 * 탭 경계 — 탭 하나가 고장 나도 종목 상세 전체가 하얘지지 않는다. 배포로 조각을 못 받은 것은 새로고침으로.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/utils/reportError", () => ({ 오류보내기: vi.fn() }));
import { 오류보내기 } from "@/utils/reportError";
import 탭경계, { 조각실패인가 } from "@/components/stock/TabErrorBoundary";

let 터질까 = true;
function 고장({ 글 = "그리다 터짐" }: { 글?: string }) {
  if (터질까) throw new Error(글);
  return <p>멀쩡</p>;
}

beforeEach(() => {
  터질까 = true;
  vi.mocked(오류보내기).mockClear();
  vi.spyOn(console, "error").mockImplementation(() => {});
});

describe("조각실패인가", () => {
  it.each([
    "Failed to fetch dynamically imported module: /assets/x.js",
    "Importing a module script failed.",
    "Loading chunk 12 failed.",
    "ChunkLoadError: x",
    "error loading dynamically imported module",
  ])("%s → 조각 실패", (m) => expect(조각실패인가(new Error(m))).toBe(true));
  it("보통 오류는 아니다", () => {
    expect(조각실패인가(new Error("Cannot read properties of undefined"))).toBe(false);
  });
});

describe("탭경계", () => {
  it("터지면 탭 자리만 막고 알린다 — 다시 시도로 되살린다", async () => {
    render(<탭경계 열쇠="a"><고장 /></탭경계>);
    expect(screen.getByRole("alert")).toHaveTextContent("이 탭을 그리지 못했어요");
    expect(오류보내기).toHaveBeenCalled();
    터질까 = false;
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(screen.getByText("멀쩡")).toBeInTheDocument();
  });

  it("조각 실패는 새로고침을 권하고 오류함에 안 보낸다", () => {
    render(<탭경계 열쇠="a"><고장 글="Loading chunk 3 failed." /></탭경계>);
    expect(screen.getByRole("alert")).toHaveTextContent("이 탭을 불러오지 못했어요");
    expect(screen.getByRole("button", { name: "새로고침" })).toBeInTheDocument();
    expect(오류보내기).not.toHaveBeenCalled();
  });

  it("다른 탭·종목으로 옮기면(열쇠가 바뀌면) 지난 오류를 풀어 준다", () => {
    const { rerender } = render(<탭경계 열쇠="a"><고장 /></탭경계>);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    터질까 = false;
    rerender(<탭경계 열쇠="b"><고장 /></탭경계>);
    expect(screen.getByText("멀쩡")).toBeInTheDocument();
  });
});
