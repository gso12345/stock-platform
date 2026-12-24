/**
 * 시험에서 백테스트 탭으로 가는 길 — 단일 종목·유니버스·팩터는 '종목 전략' 탭 안의 칩이다(사용자: "단일종목 유니버스
 * 팩터 합칠 수 있으면 합쳐주고"). 칩이 아직 안 보이면(자산배분을 보는 중) '종목 전략' 부터 누른다.
 */
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

export type 백테스트탭이름 = "자산배분" | "종목 전략" | "단일 종목" | "유니버스" | "팩터";

export async function 탭으로(이름: 백테스트탭이름): Promise<void> {
  if (이름 !== "자산배분" && 이름 !== "종목 전략" && !screen.queryByRole("tab", { name: 이름 })) {
    await userEvent.click(screen.getByRole("tab", { name: "종목 전략" }));
  }
  await userEvent.click(screen.getByRole("tab", { name: 이름 }));
}

/** 바깥 탭 칸(자산배분 · 종목 전략) — 안에 결과 칩의 칸들도 있어 role 로는 하나를 못 집는다 */
export const 바깥칸 = (): HTMLElement => document.getElementById("bt-panel")!;
