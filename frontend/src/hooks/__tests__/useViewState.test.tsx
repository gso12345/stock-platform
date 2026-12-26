/**
 * 보던 것을 주소에 적기(use보던것) — 투자 대가 화면들이 쓴다. 고치기는 기록을 쌓지 않고, 늘 지금 주소에서 고친다.
 */
import { describe, it, expect } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { use보던것 } from "../useViewState";

let 도구: ReturnType<typeof use보던것<{ 줄수: number; 다른것: string }>>;
let 가기: ReturnType<typeof useNavigate>;
function 화면() {
  도구 = use보던것<{ 줄수: number; 다른것: string }>();
  가기 = useNavigate();
  const { pathname, search } = useLocation();
  return <p data-testid="주소">{pathname + search} {JSON.stringify(도구.상태)}</p>;
}
const 지금 = () => screen.getByTestId("주소").textContent;
const 그리기 = (기록: string[]) =>
  render(<MemoryRouter initialEntries={기록} initialIndex={기록.length - 1}><화면 /></MemoryRouter>);

describe("use보던것", () => {
  it("적은 것만 고치고 빈 글은 지운다 — 다른 값과 상태는 그대로", () => {
    그리기(["/gurus/buffett?view=flow&sort=name"]);
    act(() => 도구.고치기({ show: "new", sort: "" }, { 줄수: 250 }));
    expect(지금()).toBe('/gurus/buffett?view=flow&show=new {"줄수":250}');
    act(() => 도구.고치기({ q: "애플" }, { 다른것: "가" }));
    expect(도구.값.get("q")).toBe("애플");
    expect(도구.상태).toEqual({ 줄수: 250, 다른것: "가" });
    act(() => 도구.고치기({}, { 줄수: undefined }));
    expect(도구.상태.줄수).toBeUndefined();
    expect(도구.상태.다른것).toBe("가");
  });

  it("조금 뒤에 적는 것이 그 사이에 바뀐 값을 되돌리지 않는다 — 한 번에 두 번 고쳐도", () => {
    그리기(["/gurus/buffett"]);
    const 옛고치기 = 도구.고치기;                    // 찾는 말을 칠 때 잡아 둔 것(0.3초 뒤에 부른다)
    act(() => 도구.고치기({ show: "sold" }));
    act(() => 옛고치기({ q: "a" }));
    expect(지금()).toMatch(/^\/gurus\/buffett\?show=sold&q=a /);
    act(() => { 도구.고치기({ sort: "name" }); 도구.고치기({ view: "flow" }); });
    expect(지금()).toMatch(/^\/gurus\/buffett\?show=sold&q=a&sort=name&view=flow /);
  });

  it("기록을 쌓지 않는다 — 여러 번 고쳐도 뒤로 한 번이면 앞 화면", () => {
    그리기(["/gurus", "/gurus/buffett"]);
    act(() => 도구.고치기({ show: "new" }));
    act(() => 도구.고치기({ show: "sold" }));
    act(() => 가기(-1));
    expect(지금()).toBe("/gurus {}");
  });
});
