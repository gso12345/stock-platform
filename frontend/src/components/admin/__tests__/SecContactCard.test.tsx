/**
 * SEC 연락 이메일 카드 — 관리자 화면 › 시스템.
 *
 * SEC 는 연락받을 이메일이 없는 앱을 막는다. Render 환경변수로만 넣을 수 있어 투자 대가 메뉴가 비어 있었다
 * (사용자: "다른 방법 없어"). 여기서 넣고, 서버는 SEC 에 시험해 본 뒤 저장한다. 이메일은 가려서만 보인다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { SEC연락처 } from "@/components/admin/adminApi";

const get = vi.fn();
const set = vi.fn();
const clear = vi.fn();
vi.mock("@/components/admin/adminApi", () => ({
  adminApi: {
    getSecContact: (...a: any[]) => get(...a),
    setSecContact: (...a: any[]) => set(...a),
    clearSecContact: (...a: any[]) => clear(...a),
  },
}));

import SecContactCard from "../SecContactCard";

const 대가 = { loaded: 0, total: 21, refreshing: false, failed: true, needs_contact: true,
             reason: "HTTP 403 · 신고 안 된 자동화 도구라며 막음", at: null };
const 없음: SEC연락처 = { source: "none", masked: null, gurus: 대가, frames_error: "" };
const 넣음: SEC연락처 = { source: "admin", masked: "my••••@gmail.com",
                         gurus: { ...대가, failed: false, needs_contact: false, reason: "", refreshing: true },
                         frames_error: "" };

function 그리기() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><SecContactCard /></QueryClientProvider>);
}

beforeEach(() => {
  get.mockReset();
  set.mockReset();
  clear.mockReset();
});

describe("SEC 연락 이메일 카드", () => {
  it("없으면 왜 비었는지 알리고, 넣으면 SEC 에 확인한 결과를 보인다", async () => {
    get.mockResolvedValue(없음);
    set.mockResolvedValue({ ...넣음, checked: true, check_reason: "" });
    그리기();
    expect(await screen.findByText(/아직 없어요 — 그래서 투자 대가 메뉴가 비어 있어요/)).toBeInTheDocument();
    expect(screen.getByText(/21명 중 0명 받음 · 마지막 실패: HTTP 403/)).toBeInTheDocument();
    const 저장 = screen.getByRole("button", { name: "저장" });
    expect(저장).toBeDisabled();
    await userEvent.type(screen.getByLabelText("SEC 연락 이메일 주소"), "  mytest@gmail.com ");
    await userEvent.click(저장);
    expect(set).toHaveBeenCalledWith("mytest@gmail.com");
    expect(await screen.findByText(/SEC 가 받아 줬어요/)).toBeInTheDocument();
    expect(screen.getByText("my••••@gmail.com")).toBeInTheDocument();
    expect(screen.getByText(/지금 받는 중/)).toBeInTheDocument();
    expect(screen.queryByLabelText("SEC 연락 이메일 주소")).toBeNull();      // 넣었으면 입력칸은 '바꾸기' 를 눌러야
  });

  it("서버가 막은 까닭을 그대로 보인다", async () => {
    get.mockResolvedValue(없음);
    set.mockRejectedValue({ response: { status: 400, data: { detail: "SEC 가 이 이메일을 받아 주지 않았어요 — 다른 이메일로 해 주세요" } } });
    그리기();
    await userEvent.type(await screen.findByLabelText("SEC 연락 이메일 주소"), "x@gmail.com");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    expect(await screen.findByText(/받아 주지 않았어요/)).toBeInTheDocument();
  });

  it("넣은 것은 가려서 보이고, 지우기는 한 번 더 묻는다", async () => {
    get.mockResolvedValue({ ...넣음, gurus: { ...넣음.gurus!, refreshing: false, loaded: 21 } });
    clear.mockResolvedValue(없음);
    그리기();
    expect(await screen.findByText("my••••@gmail.com")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "지우기" }));
    expect(screen.getByText("SEC 연락 이메일을 지울까요?")).toBeInTheDocument();
    expect(clear).not.toHaveBeenCalled();
    const 단추들 = screen.getAllByRole("button", { name: "지우기" });
    await userEvent.click(단추들[단추들.length - 1]);
    expect(clear).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/아직 없어요/)).toBeInTheDocument();
  });

  it("Render 환경변수로 넣었으면 그것이 이긴다고만", async () => {
    get.mockResolvedValue({ ...없음, source: "env" });
    그리기();
    expect(await screen.findByText(/Render 환경변수\(SEC_USER_AGENT\)로 들어가 있어요/)).toBeInTheDocument();
    expect(screen.queryByLabelText("SEC 연락 이메일 주소")).toBeNull();
  });
});
