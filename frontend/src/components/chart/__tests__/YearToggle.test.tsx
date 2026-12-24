/**
 * 그래프 아래 연도를 눌러 빼고 넣기 — 사용자: "재무제표에서 그래프에 있는 연표 누르면 삭제 추가 가능".
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, within, act, renderHook } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import 해토글, { use뺀해, 보이는해, 두줄글 } from "../YearToggle";

const 그리기 = (덧: Partial<Parameters<typeof 해토글>[0]> = {}) => {
  const 바꾸기 = vi.fn(), 모두넣기 = vi.fn();
  const r = render(<해토글 해들={["2023", "2024", "2025"]} 뺀해={[]} 바꾸기={바꾸기} 모두넣기={모두넣기}
    글={(y) => y} 안쪽={{ 왼쪽: 50, 오른쪽: 12 }} {...덧} />);
  return { ...r, 바꾸기, 모두넣기 };
};

describe("해토글", () => {
  it("막대 밑 연도가 단추다 — 막대가 서는 자리(세로축 옆)에 같은 폭으로", async () => {
    const { 바꾸기 } = 그리기();
    const 줄 = screen.getByTestId("해줄");
    expect(줄.style.paddingLeft).toBe("50px");
    expect(줄.style.paddingRight).toBe("12px");
    const 단추들 = within(줄).getAllByRole("button");
    expect(단추들.map((b) => b.textContent)).toEqual(["2023", "2024", "2025"]);
    for (const b of 단추들) {
      expect(b).toHaveAttribute("aria-pressed", "true");
      expect(b.className).toMatch(/\bflex-1\b/);
    }
    await userEvent.click(단추들[1]);
    expect(바꾸기).toHaveBeenCalledWith("2024");
    expect(screen.queryByTestId("뺀해줄")).toBeNull();
  });

  it("뺀 해는 아랫줄에 가운데 줄로 남고 누르면 다시 들어온다 — 둘 이상이면 '모두 넣기'", async () => {
    const { 바꾸기, unmount } = 그리기({ 해들: ["2024", "2025"], 뺀해: ["2023"] });
    const 줄 = screen.getByTestId("뺀해줄");
    const 단추 = within(줄).getByRole("button", { name: "2023" });
    expect(단추).toHaveAttribute("aria-pressed", "false");
    expect(within(단추).getByText("2023").className).toContain("line-through");
    expect(within(줄).queryByRole("button", { name: "모두 넣기" })).toBeNull();
    await userEvent.click(단추);
    expect(바꾸기).toHaveBeenCalledWith("2023");
    unmount();
    const { 모두넣기 } = 그리기({ 해들: ["2025"], 뺀해: ["2023", "2024"] });
    await userEvent.click(screen.getByRole("button", { name: "모두 넣기" }));
    expect(모두넣기).toHaveBeenCalled();
  });

  it("하나는 남긴다 — 마지막 해는 눌리지 않는다", () => {
    그리기({ 해들: ["2025"], 뺀해: ["2024"] });
    expect(screen.getByRole("button", { name: "2025" })).toBeDisabled();
  });

  it("휴대폰에서 분기 여덟 개는 두 줄로('2024-12' → 2024 / 12월), 다섯 개나 PC 는 한 줄", () => {
    const 여덟 = ["2023-12", "2024-03", "2024-06", "2024-09", "2024-12", "2025-03", "2025-06", "2025-09"];
    const { unmount } = 그리기({ 해들: 여덟, 좁음: true });
    const 단추 = screen.getByRole("button", { name: "2024-12" });
    expect(단추.textContent).toBe("202412월");
    expect(단추.querySelector("span.block")?.textContent).toBe("12월");
    unmount();
    const 다시 = 그리기({ 해들: 여덟 });
    expect(screen.getByRole("button", { name: "2024-12" }).textContent).toBe("2024-12");
    다시.unmount();
    그리기({ 해들: 여덟.slice(3), 좁음: true });
    expect(screen.getByRole("button", { name: "2024-12" }).textContent).toBe("2024-12");
  });

  it("두줄글 — 분기·예상 해·연도", () => {
    expect(두줄글("2024 Q4")).toEqual(["2024", "Q4"]);
    expect(두줄글("2026E")).toEqual(["2026", "E"]);
    expect(두줄글("2025")).toEqual(["2025", ""]);
  });
});

describe("보이는해", () => {
  const 자료 = ["2023", "2024", "2025"].map((period) => ({ period }));
  it("뺀 해의 줄을 걷어 내고 무엇을 뺐는지 알린다", () => {
    expect(보이는해(자료, "period", ["2024", "1999"])).toEqual({ 남은: [자료[0], 자료[2]], 뺀해: ["2024"] });
  });
  it("뺀 것이 있는 해를 다 가리면 다 보인다(빈 그래프가 되지 않게)", () => {
    expect(보이는해(자료, "period", ["2023", "2024", "2025"])).toEqual({ 남은: 자료, 뺀해: [] });
  });
});

describe("use뺀해", () => {
  it("종목마다 따로, 다시 열어도(앱을 켜 둔 동안) 그대로", () => {
    const 첫 = renderHook(() => use뺀해("KR:시험1:annual"));
    act(() => 첫.result.current[1]("2023"));
    act(() => 첫.result.current[1]("2021"));
    expect(첫.result.current[0]).toEqual(["2023", "2021"]);
    첫.unmount();
    expect(renderHook(() => use뺀해("KR:시험1:annual")).result.current[0]).toEqual(["2023", "2021"]);
    expect(renderHook(() => use뺀해("KR:시험2:annual")).result.current[0]).toEqual([]);
    const 다시 = renderHook(() => use뺀해("KR:시험1:annual"));
    act(() => 다시.result.current[1]("2023"));
    expect(다시.result.current[0]).toEqual(["2021"]);
    act(() => 다시.result.current[2]());
    expect(다시.result.current[0]).toEqual([]);
  });
});
