/** 설정 창 — 안드로이드 앱(android/) 안에서만 보이는 것. 브라우저에는 위젯을 놓을 길이 없으니 보이면 안 된다 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import SettingsModal from "../SettingsModal";
import PushSettings from "@/components/community/PushSettings";
import { 방향안내 } from "@/utils/screenOrientation";

const 창 = window as unknown as { StockApp?: { postMessage: (글: string) => void } };
const 감싸기 = (것: React.ReactNode) => render(
  <QueryClientProvider client={new QueryClient()}><MemoryRouter>{것}</MemoryRouter></QueryClientProvider>,
);
afterEach(() => { delete 창.StockApp; });

describe("앱 안의 설정", () => {
  it("브라우저에서는 위젯 칸이 없다", () => {
    감싸기(<SettingsModal onClose={() => {}} />);
    expect(screen.queryByText("홈 화면 위젯")).not.toBeInTheDocument();
  });

  it("앱에서는 위젯 추가를 누르면 앱에 부탁한다", async () => {
    const postMessage = vi.fn();
    창.StockApp = { postMessage };
    감싸기(<SettingsModal onClose={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "관심종목·지수 위젯 추가" }));
    expect(postMessage).toHaveBeenCalledWith(JSON.stringify({ type: "pin" }));
  });

  it("앱에서는 '이 브라우저' 가 아니라 앱 이야기를 한다", async () => {
    감싸기(<PushSettings />);
    expect(await screen.findByText(/^이 브라우저는 휴대폰 알림을/)).toBeInTheDocument();
    창.StockApp = { postMessage: vi.fn() };
    감싸기(<PushSettings />);
    expect(await screen.findByText(/^앱에서는 아직 휴대폰 알림을/)).toBeInTheDocument();
  });

  it("앱은 전체 화면이 아니어도 고정되므로 그 이야기를 하지 않는다", () => {
    expect(방향안내("된다", "system", "따름", false, true)).toBe("휴대폰의 자동 회전 설정을 따라요.");
  });
});
