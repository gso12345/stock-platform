/**
 * 계정 보안 — 비밀번호 변경과 다른 기기 로그아웃. 둘 다 새 토큰만 갈아 끼우고, 받아 둔 데이터는 버리지 않는다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

let 나: any;
const 보낸것: { url: string; body: any }[] = [];
let 답: () => Promise<any>;
vi.mock("@/api/client", async (원본) => ({
  ...(await 원본<any>()),
  default: {
    get: () => Promise.resolve({ data: 나 }),
    post: (url: string, body: any) => { 보낸것.push({ url, body }); return 답(); },
  },
}));

import 계정보안 from "../account/AccountSecurity";
import { useAuthStore } from "@/store/authStore";

const 그리기 = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
    <계정보안 />
  </QueryClientProvider>,
);
const 적기 = (이름: string, 값: string) => fireEvent.change(screen.getByLabelText(이름), { target: { value: 값 } });

beforeEach(() => {
  보낸것.length = 0;
  나 = { id: 1, username: "me", oauth_provider: null };
  답 = () => Promise.resolve({ data: { access_token: "새토큰" } });
  useAuthStore.setState({ token: "옛토큰", userId: 1, username: "me", isLoggedIn: true, isAdmin: false });
});

describe("비밀번호 변경", () => {
  const 열고적기 = async (새것 = "N3w-passw0rd", 한번더 = 새것) => {
    그리기();
    fireEvent.click(await screen.findByRole("button", { name: "비밀번호 변경" }));
    적기("지금 비밀번호", "Passw0rd!");
    적기("새 비밀번호", 새것);
    적기("새 비밀번호 확인", 한번더);
    fireEvent.click(screen.getByRole("button", { name: "바꾸기" }));
  };

  it("바꾸면 새 토큰을 끼우고 칸을 닫는다", async () => {
    await 열고적기();
    expect(await screen.findByText(/비밀번호를 바꿨어요/)).toBeInTheDocument();
    expect(보낸것).toEqual([{ url: "/auth/password",
      body: { current_password: "Passw0rd!", new_password: "N3w-passw0rd" } }]);
    expect(useAuthStore.getState()).toMatchObject({ token: "새토큰", userId: 1, isLoggedIn: true });
    expect(screen.queryByLabelText("새 비밀번호")).toBeNull();
  });

  it("규칙에 안 맞거나 서로 다르면 보내지 않는다", async () => {
    await 열고적기("onlyletters");
    expect(screen.getByRole("alert").textContent).toMatch(/영문자, 숫자, 특수문자/);
    적기("새 비밀번호", "N3w-passw0rd");
    fireEvent.click(screen.getByRole("button", { name: "바꾸기" }));
    expect(screen.getByRole("alert").textContent).toMatch(/서로 달라요/);
    expect(보낸것).toHaveLength(0);
  });

  it("서버가 거절하면 이유를 보여 주고 토큰을 그대로 둔다", async () => {
    답 = () => Promise.reject({ response: { status: 400, data: { detail: "지금 비밀번호가 맞지 않습니다" } } });
    await 열고적기();
    expect(await screen.findByText("지금 비밀번호가 맞지 않습니다")).toBeInTheDocument();
    expect(useAuthStore.getState().token).toBe("옛토큰");
  });

  it("소셜 계정에는 비밀번호 단추가 없다", async () => {
    나 = { id: 2, username: "k", oauth_provider: "kakao" };
    그리기();
    expect(screen.getByRole("button", { name: "다른 기기 로그아웃" })).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByRole("button", { name: "비밀번호 변경" })).toBeNull();
  });
});

describe("다른 기기 로그아웃", () => {
  const 누르기 = () => {
    그리기();
    fireEvent.click(screen.getByRole("button", { name: "다른 기기 로그아웃" }));
    fireEvent.click(screen.getByRole("button", { name: "로그아웃" }));
  };

  it("한 번 묻고, 되면 새 토큰을 끼운다", async () => {
    누르기();
    expect(await screen.findByText(/모두 로그아웃했어요/)).toBeInTheDocument();
    expect(보낸것.map((x) => x.url)).toEqual(["/auth/logout-others"]);
    await waitFor(() => expect(useAuthStore.getState().token).toBe("새토큰"));
  });

  it("안 되면 창을 닫고 알려 준다", async () => {
    답 = () => Promise.reject({ response: { status: 500, data: {} } });
    누르기();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "로그아웃" })).toBeNull();
    expect(useAuthStore.getState().token).toBe("옛토큰");
  });
});
