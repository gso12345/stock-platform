/**
 * 글 화면과 댓글 창 — 피드와 같은 부품으로 그린다.
 *   · 위 띠는 ← 뿐, 종목은 작성자 밑 이름 칩으로('005930' 칩을 뺐다)
 *   · 수정·삭제·링크 복사·신고는 ⋯ 메뉴로(깃발 아이콘·댓글마다 붙은 '신고' 글자 없음)
 *   · 댓글 입력칸은 화면 아래에 붙는다(11번). 옆 아바타는 내 닉네임으로(예전에는 아이디 첫 글자 'P')
 *   · 목록에서 눌러 왔으면 받아 둔 글을 곧바로 보여 준다 — 서버를 기다리는 동안 빈 화면이 없다
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route, Link } from "react-router-dom";

const 로그인 = { 됨: true };
vi.mock("@/store/authStore", () => ({
  useAuthStore: (sel?: any) => {
    const s = { isLoggedIn: 로그인.됨, userId: 로그인.됨 ? 1 : null, username: "pcview" };
    return sel ? sel(s) : s;
  },
}));
vi.mock("@/hooks/useMyProfile", () => ({
  useMyProfile: () => ({ displayName: "피씨뷰", avatarColor: 1, avatarUrl: null, userId: 1 }),
}));

const 지금 = new Date().toISOString();
const 댓글 = (o: any) => ({ parent_id: null, avatar_color: 0, like_count: 0, liked: false, created_at: 지금, is_mine: false, replies: [], ...o });
const 가짜 = vi.hoisted(() => ({
  getPost: vi.fn(), getComments: vi.fn(), reportPost: vi.fn(), reportComment: vi.fn(), createComment: vi.fn(),
  updateComment: vi.fn(), deleteComment: vi.fn(), updatePost: vi.fn(), deletePost: vi.fn(), togglePostLike: vi.fn(),
  toggleCommentLike: vi.fn(), toggleFollow: vi.fn(),
}));
vi.mock("@/api/stocks", async (원본가져오기) => {
  const 원본 = await 원본가져오기<any>();
  return { ...원본, communityApi: { ...(원본.communityApi ?? {}), ...가짜 } };
});

import PostDetail from "../PostDetail";
import 글목록 from "@/components/community/post/PostList";
import { 글열쇠 } from "@/components/community/post/postCache";
import { 댓글열쇠 } from "@/components/community/post/useComments";
import type { 글자료, 댓글자료 } from "@/components/community/types";

const 기본글 = (o: Partial<글자료> = {}): 글자료 => ({
  id: 6, symbol: "005930", market: "KR", name: "삼성전자", user_id: 2, username: "주식고수", avatar_color: 0,
  title: "삼성전자 3분기 실적 리뷰", body: "영업이익이 컨센서스를 웃돌았습니다.", images: [], poll: null, tags: [],
  portfolio: null, like_count: 3, comment_count: 2, view_count: 1, liked: false, created_at: 지금,
  is_mine: false, is_following: false, ...o,
});
const 서버답 = (status: number, detail?: string) =>
  Object.assign(new Error(`HTTP ${status}`), { response: { status, data: detail ? { detail } : {} } });
const 새qc = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

function 상세그리기(qc = 새qc(), 길 = ["/post/6"]) {
  return { qc, ...render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={길}>
        <Link to="/post/7">다음 글로</Link>
        <Routes>
          <Route path="/post/:postId" element={<PostDetail />} />
          <Route path="/feed" element={<p>피드 화면</p>} />
          <Route path="/login" element={<p>로그인 화면</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  ) };
}

beforeEach(() => {
  로그인.됨 = true;
  Object.values(가짜).forEach((f) => { f.mockReset(); f.mockResolvedValue({}); });
  가짜.getPost.mockImplementation((id: number) => Promise.resolve(기본글({ id })));
  가짜.getComments.mockResolvedValue([
    댓글({ id: 10, user_id: 3, username: "배당러버", content: "HBM 비중이 크네요" }),
    댓글({ id: 11, user_id: 1, username: "피씨뷰", content: "내 댓글", is_mine: true }),
  ]);
});

const 메뉴열기 = async (이름: string, 몇번째 = 0) => {
  const u = userEvent.setup();
  await u.click((await screen.findAllByRole("button", { name: 이름 }))[몇번째]);
  return { u, 항목: screen.getAllByRole("menuitem").map((m) => m.textContent) };
};
/** 그 글자가 적힌 댓글 한 줄 */
const 댓글줄 = (글: string) => screen.getByText(글).closest("[data-comment-id]") as HTMLElement;
const 댓글글들 = () => [...document.querySelectorAll("[data-comment-id]")]
  .map((el) => el.querySelector("p.whitespace-pre-wrap")?.textContent);
const 받은목록 = (qc: QueryClient) => qc.getQueryData<댓글자료[]>(댓글열쇠(6))!;

describe("글 화면 — 위 띠와 종목", () => {
  it("코드 칩이 없고, 종목은 이름으로 — 메뉴는 글에 붙어 있다", async () => {
    상세그리기();
    expect(await screen.findByRole("link", { name: "삼성전자" })).toHaveAttribute("href", "/stocks/KR/005930");
    expect(screen.queryByText("005930")).toBeNull();
    expect(screen.getByRole("button", { name: "뒤로" })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "글 메뉴" })).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 2, name: "삼성전자 3분기 실적 리뷰" })).toBeInTheDocument();
  });

  it("포트폴리오 글은 '포트폴리오'", async () => {
    가짜.getPost.mockResolvedValue(기본글({ portfolio: [{ symbol: "005930", market: "KR", name: "삼성전자", weight: 1 }] }));
    상세그리기();
    expect(await screen.findByText("포트폴리오")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "삼성전자" })).toBeNull();
  });

  it("링크로 바로 들어왔으면 뒤로는 피드로 간다", async () => {
    상세그리기();
    await userEvent.click(screen.getByRole("button", { name: "뒤로" }));
    expect(await screen.findByText("피드 화면")).toBeInTheDocument();
  });
});

describe("글 화면 — 바로 뜬다", () => {
  const 목록에담기 = (글: 글자료) => {
    const qc = 새qc();
    qc.setQueryData(["feed", "latest", "ALL", "all", ""], { pages: [{ items: [글, 기본글({ id: 9 })], total: 2, page: 1 }], pageParams: [1] });
    return qc;
  };

  it("목록에서 눌러 왔으면 서버를 기다리지 않고 보여 주고, 새 값이 오면 바꾼다", async () => {
    let 답하기: (v: any) => void = () => {};
    가짜.getPost.mockImplementation(() => new Promise((r) => { 답하기 = r; }));
    상세그리기(목록에담기(기본글({ images: ["/community/posts/6/images/ab"] })));
    expect(screen.getByText("영업이익이 컨센서스를 웃돌았습니다.")).toBeInTheDocument();       // 첫 그림부터
    expect(screen.getByRole("img", { name: "첨부 사진" })).toBeInTheDocument();
    expect(가짜.getPost).toHaveBeenCalledTimes(1);
    await act(async () => { 답하기(기본글({ like_count: 8 })); });
    expect(await screen.findByRole("button", { name: "좋아요 8" })).toBeInTheDocument();
  });

  it("새로 받기에 실패해도 받아 둔 글은 그대로 보인다", async () => {
    가짜.getPost.mockRejectedValue(서버답(500));
    상세그리기(목록에담기(기본글()));
    await waitFor(() => expect(가짜.getPost).toHaveBeenCalled());
    await act(async () => { await Promise.resolve(); });
    expect(screen.getByText("영업이익이 컨센서스를 웃돌았습니다.")).toBeInTheDocument();
  });

  it("그사이 지워졌거나 가려진 글이면 그렇다고 말하고, 받아 둔 목록에서도 뺀다", async () => {
    가짜.getPost.mockRejectedValue(서버답(404, "게시글을 찾을 수 없습니다"));
    const { qc } = 상세그리기(목록에담기(기본글()));
    expect(await screen.findByText("게시글을 찾을 수 없습니다")).toBeInTheDocument();
    expect(screen.queryByText("영업이익이 컨센서스를 웃돌았습니다.")).toBeNull();
    const 목록 = qc.getQueryData<any>(["feed", "latest", "ALL", "all", ""]).pages[0];
    expect(목록.items.map((p: 글자료) => p.id)).toEqual([9]);
    expect(목록.total).toBe(1);
  });

  it("받아 둔 것도 없이 실패하면 다시 받을 수 있다", async () => {
    가짜.getPost.mockRejectedValueOnce(서버답(500));
    상세그리기();
    await userEvent.click(await screen.findByRole("button", { name: /다시/ }));
    expect(await screen.findByText("영업이익이 컨센서스를 웃돌았습니다.")).toBeInTheDocument();
  });

  it("좋아요를 누른 뒤 다른 글로 넘어가면 그 글이 보인다 — 쓰다 만 댓글도 따라가지 않는다", async () => {
    가짜.getPost.mockImplementation((id: number) => Promise.resolve(기본글({ id, title: `${id}번 글` })));
    가짜.togglePostLike.mockResolvedValue({ liked: true, like_count: 4 });
    const u = userEvent.setup();
    상세그리기();
    await screen.findByText("6번 글");
    await u.click(screen.getByRole("button", { name: "좋아요 3" }));
    await screen.findByRole("button", { name: "좋아요 4" });
    await u.type(screen.getByRole("textbox", { name: "댓글 쓰기" }), "여섯 번째 글에 쓰던 말");
    await u.click(screen.getByRole("link", { name: "다음 글로" }));
    expect(await screen.findByText("7번 글")).toBeInTheDocument();
    expect(screen.queryByText("6번 글")).toBeNull();
    expect(screen.getByRole("button", { name: "좋아요 3" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("textbox", { name: "댓글 쓰기" })).toHaveValue("");
  });
});

describe("글 화면 — ⋯ 메뉴", () => {
  const 고치기 = async (새글: string) => {
    가짜.getPost.mockResolvedValue(기본글({ is_mine: true, user_id: 1 }));
    const { qc } = 상세그리기();
    const { u, 항목 } = await 메뉴열기("글 메뉴");
    expect(항목).toEqual(["수정", "링크 복사", "삭제"]);
    await u.click(screen.getByRole("menuitem", { name: "수정" }));
    const 칸 = await screen.findByRole("textbox", { name: "내용 고치기" });
    expect(칸).toHaveValue("영업이익이 컨센서스를 웃돌았습니다.");
    await u.clear(칸);
    await u.type(칸, 새글);
    await u.click(within(screen.getByRole("dialog", { name: "글 고치기" })).getByRole("button", { name: "저장" }));
    return qc;
  };

  it("내 글 — 고쳐서 저장하면 화면과 받아 둔 글이 함께 바뀐다", async () => {
    가짜.updatePost.mockResolvedValue(기본글({ is_mine: true, user_id: 1, body: "고친 글" }));
    const qc = await 고치기("고친 글");
    expect(await screen.findByText("고친 글")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "내용 고치기" })).toBeNull();
    /* 예전에는 받아 둔 글이 아니라 다른 이름표에 넣었다 — 나갔다가 바로 다시 들어오면 고치기 전 글이 보였다 */
    expect(qc.getQueryData(글열쇠(6))).toMatchObject({ body: "고친 글" });
  });

  it("저장에 실패하면 알리고, 고치던 글은 그대로 남는다", async () => {
    가짜.updatePost.mockRejectedValue(서버답(500));
    await 고치기("날리면 아까운 글");
    expect(await screen.findByRole("alert")).toHaveTextContent("고친 글을 저장하지 못했어요");
    expect(screen.getByRole("textbox", { name: "내용 고치기" })).toHaveValue("날리면 아까운 글");
  });

  it("삭제 — 서버가 지운 뒤에 떠난다. 못 지웠으면 그 자리에서 알린다", async () => {
    가짜.getPost.mockResolvedValue(기본글({ is_mine: true, user_id: 1 }));
    가짜.deletePost.mockRejectedValueOnce(서버답(500));
    상세그리기();
    for (const 됨 of [false, true]) {
      const { u } = await 메뉴열기("글 메뉴");
      await u.click(screen.getByRole("menuitem", { name: "삭제" }));
      await u.click(screen.getByRole("button", { name: "삭제" }));
      if (!됨) {
        expect(await screen.findByText("글을 지우지 못했어요")).toBeInTheDocument();
        expect(screen.getByText("영업이익이 컨센서스를 웃돌았습니다.")).toBeInTheDocument();
      }
    }
    expect(await screen.findByText("피드 화면")).toBeInTheDocument();
    expect(가짜.deletePost).toHaveBeenLastCalledWith("KR", "005930", 6);
  });

  it("남의 글 — 링크 복사·신고. 깃발 아이콘은 없다", async () => {
    상세그리기();
    await screen.findByRole("link", { name: "삼성전자" });
    expect(screen.queryByRole("button", { name: "이 글 신고하기" })).toBeNull();
    const { u, 항목 } = await 메뉴열기("글 메뉴");
    expect(항목).toEqual(["링크 복사", "신고"]);
    await u.click(screen.getByRole("menuitem", { name: "신고" }));
    await u.click(screen.getByRole("radio", { name: "허위 정보" }));
    await u.click(screen.getByRole("button", { name: "신고" }));
    await waitFor(() => expect(가짜.reportPost).toHaveBeenCalledWith(6, "허위 정보"));
  });

  it("팔로우 — 바로 켜지고, 막힌 사람이면 되돌리고 까닭을 알린다", async () => {
    가짜.toggleFollow.mockResolvedValueOnce({ followed: true }).mockRejectedValueOnce(서버답(403, "팔로우할 수 없어요"));
    const u = userEvent.setup();
    상세그리기();
    await u.click(await screen.findByRole("button", { name: "팔로우" }));
    await u.click(await screen.findByRole("button", { name: "팔로잉" }));
    expect(await screen.findByText("팔로우할 수 없어요")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "팔로잉" })).toBeInTheDocument();
    expect(가짜.toggleFollow).toHaveBeenCalledWith(2);
  });
});

describe("댓글 목록", () => {
  it("댓글마다 ⋯ — 남의 댓글은 신고, 내 댓글은 수정·삭제", async () => {
    상세그리기();
    await screen.findByText("HBM 비중이 크네요");
    expect(screen.queryByRole("button", { name: /^신고$/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "삭제" })).toBeNull();
    const { u, 항목 } = await 메뉴열기("댓글 메뉴", 0);
    expect(항목).toEqual(["신고"]);
    await u.keyboard("{Escape}");
    expect((await 메뉴열기("댓글 메뉴", 1)).항목).toEqual(["수정", "삭제"]);
  });

  it("인기순 — 고른 때의 차례를 지킨다(좋아요를 누르는 동안 줄이 달아나지 않는다)", async () => {
    가짜.getComments.mockResolvedValue([
      댓글({ id: 1, username: "가", content: "하나", like_count: 1 }),
      댓글({ id: 2, username: "나", content: "둘", like_count: 5 }),
      댓글({ id: 3, username: "다", content: "셋", like_count: 4 }),
    ]);
    가짜.toggleCommentLike.mockResolvedValue({ liked: true, like_count: 99 });
    const u = userEvent.setup();
    상세그리기();
    await screen.findByText("하나");
    expect(댓글글들()).toEqual(["하나", "둘", "셋"]);
    await u.click(screen.getByRole("button", { name: "인기순" }));
    expect(댓글글들()).toEqual(["둘", "셋", "하나"]);
    await u.click(within(댓글줄("하나")).getByRole("button", { name: "좋아요 1" }));
    await within(댓글줄("하나")).findByRole("button", { name: "좋아요 99" });
    expect(댓글글들()).toEqual(["둘", "셋", "하나"]);
    expect(가짜.toggleCommentLike).toHaveBeenCalledWith(1, true);
    await u.click(screen.getByRole("button", { name: "등록순" }));
    expect(댓글글들()).toEqual(["하나", "둘", "셋"]);
  });

  it("내 댓글 고치기 — 저장하면 그 자리에서 바뀌고, 지우면 달린 답글까지 빠진다", async () => {
    가짜.getComments.mockResolvedValue([
      댓글({ id: 11, user_id: 1, username: "피씨뷰", content: "내 댓글", is_mine: true, replies: [댓글({ id: 12, parent_id: 11, username: "나", content: "달린 답글" })] }),
      댓글({ id: 13, username: "다", content: "남는 댓글" }),
    ]);
    상세그리기();
    await screen.findByText("내 댓글");
    const { u } = await 메뉴열기("댓글 메뉴", 0);
    await u.click(screen.getByRole("menuitem", { name: "수정" }));
    const 칸 = screen.getByRole("textbox", { name: "댓글 고치기" });
    expect(칸).toHaveFocus();
    await u.clear(칸);
    await u.type(칸, "고친 댓글");
    await u.click(within(칸.closest("[data-comment-id]") as HTMLElement).getByRole("button", { name: "저장" }));
    expect(await screen.findByText("고친 댓글")).toBeInTheDocument();
    expect(가짜.updateComment).toHaveBeenCalledWith(11, "고친 댓글");

    await u.click(screen.getAllByRole("button", { name: "댓글 메뉴" })[0]);
    await u.click(screen.getByRole("menuitem", { name: "삭제" }));
    expect(screen.getByText(/달린 답글도 함께 사라집니다/)).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "삭제" }));
    await waitFor(() => expect(댓글글들()).toEqual(["남는 댓글"]));
  });

  it("댓글을 못 받으면 다시 받을 수 있다", async () => {
    가짜.getComments.mockRejectedValueOnce(서버답(500));
    상세그리기();
    const 댓글칸 = await screen.findByRole("region", { name: "댓글" });
    await userEvent.click(await within(댓글칸).findByRole("button", { name: /다시/ }));
    expect(await screen.findByText("HBM 비중이 크네요")).toBeInTheDocument();
  });
});

describe("댓글 쓰기 — 입력칸은 화면 아래에(11번)", () => {
  it("댓글 목록 뒤, 아래 탭 바로 위에 붙는다(휴대폰)", async () => {
    상세그리기();
    await screen.findByText("HBM 비중이 크네요");
    const 칸 = screen.getByRole("textbox", { name: "댓글 쓰기" });
    const 줄 = 칸.closest("[data-comment-bar]") as HTMLElement;
    expect(줄.className).toContain("fixed");
    expect(줄.style.bottom).toBe("calc(3.5rem + env(safe-area-inset-bottom))");
    // 댓글 목록보다 뒤에 있다 — 예전에는 목록 위에 있어 읽다가 쓰려면 다시 올라가야 했다
    expect(screen.getByText("내 댓글").compareDocumentPosition(줄) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("옆 아바타는 내 닉네임 첫 글자 — 아이디 첫 글자('P')가 아니다", async () => {
    상세그리기();
    await screen.findByText("HBM 비중이 크네요");
    const 줄 = screen.getByRole("textbox", { name: "댓글 쓰기" }).closest("[data-comment-bar]") as HTMLElement;
    expect(within(줄).getByText("피")).toBeInTheDocument();
    expect(within(줄).queryByText("P")).toBeNull();
  });

  it("쓴 댓글은 서버 답을 기다리지 않고 내 닉네임으로 먼저 얹히고, 답이 오면 제 번호를 받는다", async () => {
    let 답하기: (v: any) => void = () => {};
    가짜.createComment.mockImplementationOnce(() => new Promise((r) => { 답하기 = r; }));
    const u = userEvent.setup();
    const { qc } = 상세그리기();
    await screen.findByText("HBM 비중이 크네요");
    await u.type(screen.getByRole("textbox", { name: "댓글 쓰기" }), "좋은 분석이네요");
    await u.click(screen.getByRole("button", { name: "댓글 올리기" }));
    // 서버가 아직 답하지 않았다
    await screen.findByText("좋은 분석이네요");
    expect(가짜.createComment).toHaveBeenCalledWith(6, "좋은 분석이네요", undefined);
    expect(within(댓글줄("좋은 분석이네요")).getByRole("link", { name: "피씨뷰" })).toBeInTheDocument();
    expect(within(댓글줄("좋은 분석이네요")).queryByText("pcview")).toBeNull();
    expect(within(댓글줄("좋은 분석이네요")).queryByRole("button", { name: "댓글 메뉴" }), "번호가 없는 댓글은 아직 못 고친다").toBeNull();
    expect(screen.getByRole("textbox", { name: "댓글 쓰기" })).toHaveValue("");
    await act(async () => { 답하기(댓글({ id: 77, user_id: 1, username: "피씨뷰", content: "좋은 분석이네요", is_mine: true })); });
    await waitFor(() => expect(받은목록(qc).map((c) => c.id)).toEqual([10, 11, 77]));
    expect(가짜.getComments).toHaveBeenCalledTimes(1);           // 쓸 때마다 목록을 통째로 다시 받지 않는다
    expect(within(댓글줄("좋은 분석이네요")).getByRole("button", { name: "댓글 메뉴" })).toBeInTheDocument();
  });

  it("못 올렸으면 얹었던 것을 빼고, 쓴 글을 칸에 되살리고 까닭을 말한다", async () => {
    가짜.createComment.mockRejectedValue(서버답(403, "이 글에는 댓글을 달 수 없어요"));
    const u = userEvent.setup();
    상세그리기();
    await screen.findByText("HBM 비중이 크네요");
    await u.type(screen.getByRole("textbox", { name: "댓글 쓰기" }), "아까운 말");
    await u.click(screen.getByRole("button", { name: "댓글 올리기" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("이 글에는 댓글을 달 수 없어요");
    expect(screen.getByRole("textbox", { name: "댓글 쓰기" })).toHaveValue("아까운 말");
    expect(댓글글들()).toEqual(["HBM 비중이 크네요", "내 댓글"]);
  });

  it("500자를 넘기면 보내기 전에 알리고 단추를 막는다 — 쓴 글은 자르지 않는다", async () => {
    상세그리기();
    await screen.findByText("HBM 비중이 크네요");
    const 칸 = screen.getByRole("textbox", { name: "댓글 쓰기" });
    fireEvent.change(칸, { target: { value: "가".repeat(400) } });
    expect(screen.queryByText("400/500")).toBeNull();
    fireEvent.change(칸, { target: { value: "가".repeat(420) } });
    expect(screen.getByText("420/500")).toBeInTheDocument();
    fireEvent.change(칸, { target: { value: "가".repeat(501) } });
    expect(screen.getByRole("alert")).toHaveTextContent("댓글은 500자까지 쓸 수 있어요");
    expect(칸).toHaveValue("가".repeat(501));
    expect(screen.getByRole("button", { name: "댓글 올리기" })).toBeDisabled();
    fireEvent.keyDown(칸, { key: "Enter" });
    expect(가짜.createComment).not.toHaveBeenCalled();
  });

  it("엔터로 올린다 — Shift+엔터는 줄바꿈, 한글을 짓는 중의 엔터는 보내지 않는다", async () => {
    상세그리기();
    await screen.findByText("HBM 비중이 크네요");
    const 칸 = screen.getByRole("textbox", { name: "댓글 쓰기" });
    fireEvent.change(칸, { target: { value: "한글" } });
    fireEvent.keyDown(칸, { key: "Enter", isComposing: true });
    fireEvent.keyDown(칸, { key: "Enter", shiftKey: true });
    expect(가짜.createComment).not.toHaveBeenCalled();
    fireEvent.keyDown(칸, { key: "Enter" });
    await waitFor(() => expect(가짜.createComment).toHaveBeenCalledTimes(1));
  });

  it("답글에 단 답글은 같은 댓글 아래에 보인다 — 누구에게 하는 말인지 이름을 적어 둔다", async () => {
    가짜.getComments.mockResolvedValue([
      댓글({ id: 1, user_id: 3, username: "가", content: "하나", replies: [댓글({ id: 2, parent_id: 1, user_id: 4, username: "나", content: "답글 하나" })] }),
    ]);
    가짜.createComment.mockImplementation((_글, content) =>
      Promise.resolve(댓글({ id: 3, parent_id: 1, user_id: 1, username: "피씨뷰", content, is_mine: true })));
    const u = userEvent.setup();
    const { qc } = 상세그리기();
    await screen.findByText("답글 하나");
    await u.click(within(댓글줄("답글 하나")).getByRole("button", { name: "답글" }));
    const 칸 = screen.getByRole("textbox", { name: "답글 쓰기" });
    expect(칸).toHaveValue("@나 ");
    await u.type(칸, "맞아요");
    await u.click(screen.getByRole("button", { name: "답글 올리기" }));
    expect(await screen.findByText("@나 맞아요")).toBeInTheDocument();
    expect(가짜.createComment).toHaveBeenCalledWith(6, "@나 맞아요", 2);
    await waitFor(() => expect(받은목록(qc)[0].replies.map((r) => r.id)).toEqual([2, 3]));
    expect(screen.queryByRole("textbox", { name: "답글 쓰기" })).toBeNull();
  });

  it("로그인 전이면 쓰는 칸 대신 로그인으로 가는 단추", async () => {
    로그인.됨 = false;
    상세그리기();
    await userEvent.click(await screen.findByRole("button", { name: "로그인 후 댓글을 남겨보세요" }));
    expect(await screen.findByText("로그인 화면")).toBeInTheDocument();
  });
});

describe("글 화면 — 사진", () => {
  it("누르면 크게 본다", async () => {
    가짜.getPost.mockResolvedValue(기본글({ images: ["data:image/png;base64,AAAA"] }));
    const u = userEvent.setup();
    상세그리기();
    await u.click(await screen.findByRole("button", { name: "사진 크게 보기" }));
    expect(within(screen.getByRole("dialog", { name: "사진 크게 보기" })).getByRole("img"))
      .toHaveAttribute("src", "data:image/png;base64,AAAA");
  });

  // 바둑판으로 자르면 표·그래프의 양옆이 잘린다 — 글을 연 화면에서는 다 보여 준다
  it("여러 장이면 자르지 않고 차례로 모두 보여 준다", async () => {
    가짜.getPost.mockResolvedValue(기본글({ images: ["data:image/png;base64,AAAA", "data:image/png;base64,BBBB"] }));
    const u = userEvent.setup();
    상세그리기();
    const 둘째 = await screen.findByRole("button", { name: "사진 2 크게 보기" });
    for (const 그림 of screen.getAllByRole("img", { name: "첨부 사진" })) {
      expect(그림).toHaveClass("object-contain");
      expect(그림).not.toHaveClass("object-cover");
    }
    await u.click(둘째);
    expect(within(screen.getByRole("dialog", { name: "사진 크게 보기" })).getByRole("img"))
      .toHaveAttribute("src", "data:image/png;base64,BBBB");
  });
});

describe("댓글 창", () => {
  const 목록열쇠 = ["community", "KR", "005930", "latest"];
  /** 목록에서 댓글 단추를 눌러 창을 연다 */
  async function 창열기(글 = 기본글()) {
    const qc = 새qc();
    qc.setQueryData(목록열쇠, { items: [글], total: 1, page: 1 });
    const u = userEvent.setup();
    const 화면 = render(
      <QueryClientProvider client={qc}>
        <MemoryRouter><글목록 글들={[글]} /></MemoryRouter>
      </QueryClientProvider>,
    );
    await u.click(screen.getByRole("button", { name: /^댓글/ }));
    return { qc, u, ...화면, 창: screen.getByRole("dialog", { name: "댓글" }) };
  }
  const 목록의수 = (qc: QueryClient) => qc.getQueryData<any>(목록열쇠).items[0].comment_count;

  it("글을 통째로 보여 준다 — 사진도, 종목 이름도, ⋯ 메뉴도 목록과 같은 부품", async () => {
    const { 창 } = await 창열기(기본글({ images: ["data:image/png;base64,AAAA"] }));
    expect(within(창).getByRole("button", { name: "사진 크게 보기" })).toBeInTheDocument();
    expect(within(창).getByRole("link", { name: "삼성전자" })).toBeInTheDocument();
    expect(within(창).getByRole("heading", { level: 2, name: "삼성전자 3분기 실적 리뷰" })).toBeInTheDocument();
    expect(within(창).getByRole("button", { name: "글 메뉴" })).toBeInTheDocument();
    expect(await within(창).findByText("HBM 비중이 크네요")).toBeInTheDocument();
  });

  it("사진이 여러 장이면 창에서는 바둑판으로 — 댓글이 멀리 밀리지 않게", async () => {
    const { 창 } = await 창열기(기본글({ images: ["data:image/png;base64,AAAA", "data:image/png;base64,BBBB"] }));
    const 그림들 = within(창).getAllByRole("img", { name: "첨부 사진" });
    expect(그림들).toHaveLength(2);
    for (const 그림 of 그림들) expect(그림).toHaveClass("object-cover");
  });

  it("댓글 입력칸 옆에 내 아바타", async () => {
    const { 창 } = await 창열기();
    const 칸 = within(창).getByRole("textbox", { name: "댓글 쓰기" });
    expect(within(칸.parentElement!.parentElement!.parentElement!).getByText("피")).toBeInTheDocument();
  });

  it("댓글 수(답글 포함)가 목록과 다르면 목록에도 맞춘다", async () => {
    가짜.getComments.mockResolvedValue([
      댓글({ id: 1, username: "가", content: "하나", replies: [댓글({ id: 2, parent_id: 1, username: "나", content: "둘" })] }),
      댓글({ id: 3, username: "다", content: "셋" }),
    ]);
    const { qc } = await 창열기();
    await screen.findByText("셋");
    await waitFor(() => expect(목록의수(qc)).toBe(3));
  });

  it("달았다 지우면 목록의 수도 되돌아간다(2 → 3 → 2)", async () => {
    가짜.createComment.mockResolvedValue(댓글({ id: 12, user_id: 1, username: "피씨뷰", content: "새 댓글", is_mine: true }));
    const { qc, u } = await 창열기();
    await screen.findByText("HBM 비중이 크네요");
    await u.type(screen.getByRole("textbox", { name: "댓글 쓰기" }), "새 댓글");
    await u.click(screen.getByRole("button", { name: "댓글 올리기" }));
    await waitFor(() => expect(목록의수(qc)).toBe(3));
    await u.click(within(댓글줄("새 댓글")).getByRole("button", { name: "댓글 메뉴" }));
    await u.click(screen.getByRole("menuitem", { name: "삭제" }));
    await u.click(screen.getByRole("button", { name: "삭제" }));
    await waitFor(() => expect(목록의수(qc)).toBe(2));
  });

  it("Esc 와 닫기 단추로 닫힌다 — 위에 뜬 창이 있으면 그 창부터", async () => {
    const { u } = await 창열기(기본글({ is_mine: true, user_id: 1 }));
    await screen.findByText("HBM 비중이 크네요");
    await u.click(within(screen.getByRole("dialog", { name: "댓글" })).getByRole("button", { name: "글 메뉴" }));
    await u.click(screen.getByRole("menuitem", { name: "삭제" }));
    expect(screen.getByText("글을 삭제할까요?")).toBeInTheDocument();
    await u.keyboard("{Escape}");
    expect(screen.queryByText("글을 삭제할까요?")).toBeNull();
    expect(screen.getByRole("dialog", { name: "댓글" })).toBeInTheDocument();
    await u.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "댓글" })).toBeNull();
    await u.click(screen.getByRole("button", { name: /^댓글/ }));
    await u.click(within(screen.getByRole("dialog", { name: "댓글" })).getByRole("button", { name: "닫기" }));
    expect(screen.queryByRole("dialog", { name: "댓글" })).toBeNull();
    expect(document.body.style.overflow).not.toBe("hidden");
  });
});
