/**
 * 관리자 권한 — 관리자만 추려 보고, 상세에서 내린다. 내리기 전에 한 번 묻고, 못 내리면 까닭을 보여 준다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

vi.mock("@/components/admin/adminApi", async (원본) => {
  const 진짜 = await 원본<any>();
  return { ...진짜, adminApi: { ...진짜.adminApi, getUsers: vi.fn(), getUserDetail: vi.fn(), revokeAdmin: vi.fn() } };
});

import { UserDetailModal, UsersTab } from "@/components/admin/UsersTab";
import { adminApi } from "@/components/admin/adminApi";
import { useAuthStore } from "@/store/authStore";

const api = vi.mocked(adminApi);
const 사람 = (더 = {}) => ({
  id: 7, username: "boss", nickname: null, is_active: true, is_admin: true, is_community_banned: false,
  created_at: "2026-10-01T00:00:00", watchlist: [], portfolios: [], ...더,
});
const 감싸기 = (안: (qc: QueryClient) => JSX.Element) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter>{안(qc)}</MemoryRouter></QueryClientProvider>);
};
const 상세 = () => 감싸기((qc) => <UserDetailModal userId={7} onClose={() => {}} qc={qc} />);

beforeEach(() => {
  vi.clearAllMocks();
  useAuthStore.setState({ userId: 1, isLoggedIn: true, isAdmin: true });
  api.getUserDetail.mockResolvedValue(사람());
  api.revokeAdmin.mockResolvedValue({ ok: true });
});

describe("관리자 권한 내리기", () => {
  it("한 번 묻고 내린다", async () => {
    상세();
    fireEvent.click(await screen.findByRole("button", { name: "관리자 권한 내리기" }));
    expect(api.revokeAdmin).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "내리기" }));
    await waitFor(() => expect(api.revokeAdmin).toHaveBeenCalledWith(7));
  });

  it("서버가 못 내린다고 하면 그 까닭을 보여 준다", async () => {
    api.revokeAdmin.mockRejectedValue({ response: { status: 400, data: { detail: "서버 설정에 적힌 관리자예요" } } });
    상세();
    fireEvent.click(await screen.findByRole("button", { name: "관리자 권한 내리기" }));
    fireEvent.click(screen.getByRole("button", { name: "내리기" }));
    expect((await screen.findByRole("alert")).textContent).toBe("서버 설정에 적힌 관리자예요");
  });

  it("나 자신과 보통 회원에게는 단추가 없다", async () => {
    useAuthStore.setState({ userId: 7 });
    const { unmount } = 상세();
    await screen.findAllByText("boss");
    expect(screen.queryByRole("button", { name: "관리자 권한 내리기" })).toBeNull();
    unmount();
    useAuthStore.setState({ userId: 1 });
    api.getUserDetail.mockResolvedValue(사람({ is_admin: false }));
    상세();
    await screen.findAllByText("boss");
    expect(screen.queryByRole("button", { name: "관리자 권한 내리기" })).toBeNull();
  });
});

it("회원 목록에서 관리자만 추린다", async () => {
  api.getUsers.mockResolvedValue({ users: [], total: 0, page: 1, pages: 1 });
  감싸기((qc) => <UsersTab qc={qc} />);
  await waitFor(() => expect(api.getUsers).toHaveBeenCalled());
  fireEvent.click(screen.getByText("관리자"));
  await waitFor(() => expect(JSON.stringify(api.getUsers.mock.lastCall)).toContain('"admin"'));
});
