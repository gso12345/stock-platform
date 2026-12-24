/**
 * 관리자 대시보드 — 토큰 서명 키가 어디서 왔나.
 *
 * SECRET_KEY 환경변수가 없으면 서버는 DATABASE_URL 에서 서명 키를 만든다. 그 주소를 아는 사람은 관리자 토큰까지
 * 위조할 수 있고, DB 비밀번호를 바꾸면 모두의 로그인이 조용히 풀린다. 그런데 이 사실은 서버 로그에만 적혀 있어
 * 아무도 못 봤다. 서버가 /admin/system 에 jwt_key_source("env" | "db" | "derived")·secret_key_from_env 를 실어 주고,
 * 대시보드의 시스템 상태 칸이 그것을 보인다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

vi.mock("@/components/admin/adminApi", () => ({
  adminApi: {
    getStats: vi.fn(() => Promise.resolve({})),
    getPopular: vi.fn(() => Promise.resolve([])),
    getSignups: vi.fn(() => Promise.resolve([])),
    getVisitorTrend: vi.fn(() => Promise.resolve([])),
    getSystem: vi.fn(),
    getSearchTrends: vi.fn(() => Promise.resolve([])),
    getUsageStats: vi.fn(() => Promise.resolve([])),
    clearCache: vi.fn(),
  },
}));

import { DashboardTab, 서명키표시 } from "@/components/admin/DashboardTab";
import { adminApi } from "@/components/admin/adminApi";

beforeEach(() => vi.clearAllMocks());

describe("서명키표시 — 네 갈래", () => {
  it("derived — DATABASE_URL 에서 만든 키는 빨갛게, 할 일(SECRET_KEY 넣기)까지", () => {
    render(<서명키표시 출처="derived" 환경변수={false} />);
    const 글 = screen.getByText(/DATABASE_URL 에서 만든 키/);
    expect(글).toHaveTextContent("DATABASE_URL 에서 만든 키 — Render 에 SECRET_KEY 를 넣어 주세요");
    expect(글.className).toMatch(/text-accent-red/);
    expect(글.className).toMatch(/font-semibold/);
  });

  it("env — 환경변수에서 온 키는 평범한 글자색", () => {
    render(<서명키표시 출처="env" 환경변수 />);
    const 글 = screen.getByText("환경변수(SECRET_KEY)");
    expect(글.className).toMatch(/text-text-primary/);
    expect(글.className).not.toMatch(/accent-red/);
  });

  it("db — DB 에 담아 둔 키. 환경변수가 없으면 그것도 덧붙인다", () => {
    const { unmount } = render(<서명키표시 출처="db" 환경변수={false} />);
    const 글 = screen.getByText(/DB 에 담아 둔 키/);
    expect(글).toHaveTextContent("DB 에 담아 둔 키 · SECRET_KEY 환경변수 없음");
    expect(글.className).not.toMatch(/accent-red/);
    unmount();
    /* 환경변수가 있거나(true) 모르면(undefined) 덧붙이지 않는다 */
    const 다시 = render(<서명키표시 출처="db" 환경변수 />);
    expect(screen.getByText("DB 에 담아 둔 키")).toBeInTheDocument();
    expect(screen.queryByText(/환경변수 없음/)).toBeNull();
    다시.unmount();
    render(<서명키표시 출처="db" />);
    expect(screen.queryByText(/환경변수 없음/)).toBeNull();
  });

  it("모르면(예전 서버·아직 못 받음) — 줄표", () => {
    const { container, unmount } = render(<서명키표시 />);
    expect(container).toHaveTextContent("—");
    expect(container.querySelector(".text-text-muted")).not.toBeNull();
    unmount();
    const 다른것 = render(<서명키표시 출처="뭔가새것" />);
    expect(다른것.container).toHaveTextContent("—");
  });
});

describe("대시보드의 시스템 상태에 실제로 붙어 있다", () => {
  function 그리기() {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <MemoryRouter><DashboardTab qc={qc} /></MemoryRouter>
      </QueryClientProvider>,
    );
  }

  it("'토큰 서명 키' 줄 — 서버 시각 줄보다 앞", async () => {
    vi.mocked(adminApi.getSystem).mockResolvedValue({
      db_ok: true, cache_size: 3, server_time: "2026-12-11T01:02:03Z",
      jwt_key_source: "derived", secret_key_from_env: false,
    });
    const { container } = 그리기();
    const 경고 = await screen.findByText(/DATABASE_URL 에서 만든 키/);
    const 이름 = screen.getByText("토큰 서명 키");
    expect(이름.querySelector("svg")).not.toBeNull();   // 다른 줄처럼 아이콘이 붙는다
    expect(경고.closest(".py-2")).toBe(이름.closest(".py-2"));
    const 글 = container.textContent ?? "";
    expect(글.indexOf("토큰 서명 키")).toBeLessThan(글.indexOf("서버 시각 (UTC)"));
  });

  it("환경변수에서 온 키면 빨간 글이 없다", async () => {
    vi.mocked(adminApi.getSystem).mockResolvedValue({ db_ok: true, jwt_key_source: "env", secret_key_from_env: true });
    그리기();
    expect(await screen.findByText("환경변수(SECRET_KEY)")).toBeInTheDocument();
    expect(screen.queryByText(/DATABASE_URL 에서 만든 키/)).toBeNull();
  });
});
