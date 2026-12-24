/**
 * 예전에 탈퇴한 계정 — 2026-12 까지는 탈퇴해도 계정만 닫고 기록을 남겼다. 관리자가 상세에서 남은 기록을 지운다.
 * 되돌릴 수 없으므로 한 번 묻고, 못 지우면 까닭을 보여 준다.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

vi.mock("@/components/admin/adminApi", async (원본) => {
  const 진짜 = await 원본<any>();
  return { ...진짜, adminApi: { ...진짜.adminApi, getUserDetail: vi.fn(), deleteUser: vi.fn() } };
});
import { UserDetailModal } from "@/components/admin/UsersTab";
import { adminApi } from "@/components/admin/adminApi";
import { useAuthStore } from "@/store/authStore";

const api = vi.mocked(adminApi);
const 단추이름 = "남은 기록 모두 지우기";
const 사람 = (더 = {}) => ({
  id: 7, username: "gone", is_active: false, is_admin: false, is_community_banned: false,
  created_at: "2026-10-01T00:00:00", withdrawn_at: "2026-11-02T03:04:05", ...더,
});
const 닫기 = vi.fn();
const 그리기 = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter>
    <UserDetailModal userId={7} onClose={닫기} qc={qc} /></MemoryRouter></QueryClientProvider>);
};

beforeEach(() => {
  vi.clearAllMocks();
  useAuthStore.setState({ userId: 1, isLoggedIn: true, isAdmin: true });
  api.getUserDetail.mockResolvedValue(사람());
  api.deleteUser.mockResolvedValue({ ok: true });
});

describe("예전에 탈퇴한 계정", () => {
  it("언제 탈퇴한 누구인지 보여 주고 한 번 물은 뒤 지우고 닫는다", async () => {
    그리기();
    fireEvent.click(await screen.findByRole("button", { name: 단추이름 }));
    expect(screen.getByText(/2026-11-02에 탈퇴한 계정입니다/)).toBeInTheDocument();
    expect(api.deleteUser).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "모두 지우기" }));
    await waitFor(() => expect(api.deleteUser).toHaveBeenCalledWith(7));
    await waitFor(() => expect(닫기).toHaveBeenCalled());
  });

  it("정지·차단 단추는 없다 — 다시 여는 일이 되지 않게", async () => {
    그리기();
    await screen.findByRole("button", { name: 단추이름 });
    expect(screen.queryByRole("button", { name: /계정 활성화|커뮤니티 차단/ })).toBeNull();
  });

  it("못 지우면 까닭을 보여 주고 그대로 둔다", async () => {
    api.deleteUser.mockRejectedValue({ response: { status: 500, data: { detail: "삭제하지 못했습니다" } } });
    그리기();
    fireEvent.click(await screen.findByRole("button", { name: 단추이름 }));
    fireEvent.click(screen.getByRole("button", { name: "모두 지우기" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(닫기).not.toHaveBeenCalled();
  });

  it("확인 창에서 취소하면 상세로 돌아온다 — 상세까지 닫히지 않는다", async () => {
    그리기();
    fireEvent.click(await screen.findByRole("button", { name: 단추이름 }));
    fireEvent.click(screen.getByRole("button", { name: "취소" }));
    expect(닫기).not.toHaveBeenCalled();
    expect(api.deleteUser).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: 단추이름 })).toBeInTheDocument();
  });

  it("쓰고 있는 계정에는 지우는 단추가 없다", async () => {
    api.getUserDetail.mockResolvedValue(사람({ is_active: true, withdrawn_at: null }));
    그리기();
    expect(await screen.findByRole("button", { name: "계정 비활성화" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: 단추이름 })).toBeNull();
  });
});
