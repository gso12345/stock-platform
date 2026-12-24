/** 가입 — 만 14세 이상과 약관 동의를 확인한 뒤에만 보낸다. 소셜 가입도 같다. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

const post = vi.fn();
vi.mock("@/api/client", async (원본) => ({
  ...(await 원본<any>()),
  default: {
    get: () => Promise.resolve({ data: { providers: ["google"] } }),
    post: (...a: unknown[]) => post(...a),
  },
}));

import Register from "../Register";
import Login from "../Login";
import { API_BASE } from "@/api/client";

const 그리기 = (화면 = <Register />, 주소 = "/register") => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter initialEntries={[주소]}>{화면}</MemoryRouter>
  </QueryClientProvider>,
);
const 나이 = () => screen.getByRole("checkbox", { name: /만 14세 이상/ });
const 약관 = () => screen.getByRole("checkbox", { name: /이용약관/ });
const 적기 = () => {
  for (const [id, 값] of [["reg-username", "tester1"], ["reg-pw", "Passw0rd!"], ["reg-pw-confirm", "Passw0rd!"]]) {
    fireEvent.change(document.getElementById(id)!, { target: { value: 값 } });
  }
};
const 보내기 = () => fireEvent.submit(document.querySelector("form")!);

beforeEach(() => {
  post.mockReset();
  post.mockResolvedValue({ data: { access_token: "t", user_id: 1, username: "tester1", is_admin: false } });
});

describe("가입 확인란", () => {
  it("둘 다 처음엔 꺼져 있고, 하나라도 빠지면 보내지 않는다", () => {
    그리기();
    expect(나이()).not.toBeChecked();
    expect(약관()).not.toBeChecked();
    적기();
    보내기();
    expect(screen.getByText(/만 14세 이상 확인란에 표시해 주세요/)).toBeInTheDocument();
    fireEvent.click(나이());
    보내기();
    expect(screen.getByText(/개인정보처리방침에 동의해 주세요/)).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  it("둘 다 표시하면 그렇다고 서버에 함께 보낸다", async () => {
    그리기();
    적기();
    fireEvent.click(나이());
    fireEvent.click(약관());
    보내기();
    await waitFor(() => expect(post).toHaveBeenCalled());
    expect(post.mock.calls[0]).toEqual(["/auth/register",
      { username: "tester1", password: "Passw0rd!", over_14: true, agree_terms: true }]);
  });
});

describe("소셜 가입", () => {
  it("표시하기 전에는 넘어가지 않고 까닭을 말한다, 표시하면 넘어간다", async () => {
    그리기();
    fireEvent.click(await screen.findByRole("button", { name: /Google/ }));
    expect(screen.queryByText(/준비중/)).toBeNull();
    expect(screen.getByText(/만 14세 이상 확인란에 표시해 주세요/)).toBeInTheDocument();
    fireEvent.click(나이());
    fireEvent.click(약관());
    expect(await screen.findByRole("link", { name: /Google/ })).toHaveAttribute(
      "href", `${API_BASE}/auth/oauth/google/login?agree=1`);
  });

  it("로그인 화면에서 눌렀는데 처음 온 사람이면 이리로 와서 무엇을 할지 안다", async () => {
    그리기(<Register />, "/register?oauth_error=need_agree");
    expect(screen.getByRole("status")).toHaveTextContent("아래 두 칸에 표시하고 소셜 단추를 다시 눌러 주세요");
  });

  it("로그인 화면의 단추는 묻지 않고 바로 넘어간다", async () => {
    그리기(<Login />, "/login");
    expect(await screen.findByRole("link", { name: /Google/ })).toHaveAttribute(
      "href", `${API_BASE}/auth/oauth/google/login`);
  });
});
