/** 로그인·가입이 안 됐을 때 — 까닭에 맞는 말을 한다. 서버가 자다 깨느라 늦은 것을 비밀번호가 틀린 것처럼 말하지 않는다. */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

const post = vi.fn();
vi.mock("@/api/client", async (원본) => ({
  ...(await 원본<any>()),
  default: { get: () => Promise.resolve({ data: {} }), post: (...a: unknown[]) => post(...a) },
}));

import Login from "../Login";
import Register from "../Register";

const 그리기 = (화면: JSX.Element) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter>{화면}</MemoryRouter>
  </QueryClientProvider>,
);
const 적기 = (id: string, 값: string) => fireEvent.change(document.getElementById(id)!, { target: { value: 값 } });

beforeEach(() => { post.mockReset(); });
afterEach(() => { vi.restoreAllMocks(); });

describe("로그인", () => {
  it.each([
    ["서버가 말한 까닭", { response: { status: 401, data: { detail: "아이디 또는 비밀번호가 올바르지 않습니다" } } }, /올바르지 않습니다/],
    ["시간이 넘었다", { code: "ECONNABORTED", message: "timeout of 30000ms exceeded" }, /시간이 오래 걸려/],
    ["닿지 못했다", { code: "ERR_NETWORK", message: "Network Error" }, /서버에 닿지 못했어요/],
    ["까닭 없는 실패", { response: { status: 500, data: "<html>" } }, /로그인에 실패했습니다/],
  ])("%s", async (_이름, 오류, 말) => {
    post.mockRejectedValue(오류);
    그리기(<Login />);
    적기("login-username", "tester1"); 적기("login-pw", "x");
    fireEvent.submit(document.querySelector("form")!);
    expect(await screen.findByText(말)).toBeInTheDocument();
  });
});

it("가입 — 검증 오류가 목록으로 와도 화면이 터지지 않고 사람 말로 보인다", async () => {
  post.mockRejectedValue({ response: { status: 422, data: { detail: [{ loc: ["body", "username"], msg: "Value error, 아이디는 3자 이상이어야 합니다", type: "value_error" }] } } });
  그리기(<Register />);
  적기("reg-username", "ab"); 적기("reg-pw", "Passw0rd!"); 적기("reg-pw-confirm", "Passw0rd!");
  document.querySelectorAll<HTMLInputElement>("input[type=checkbox]").forEach((c) => { if (!c.checked) fireEvent.click(c); });
  fireEvent.submit(document.querySelector("form")!);
  expect(await screen.findByText(/아이디는 3자 이상/)).toBeInTheDocument();
});
