/**
 * 글쓰기 · 종목 토론 · 글 고치기가 같이 쓰는 칸.
 *
 * 투표 칸과 태그 칸은 세 화면이 똑같은 것을 한 벌씩 따로 갖고 있었다. 한 벌로 합쳤으니 여기서 한 번만 지킨다 —
 * 이 칸이 틀리면 세 화면이 한꺼번에 틀린다.
 */
import { act, render, renderHook, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import api from "@/api/client";
import { use투표 } from "@/hooks/community/usePoll";
import { use종목태그, 태그최대 } from "@/hooks/community/useStockTags";
import { 투표칸 } from "../PollFields";
import { 태그상자 } from "../TagFields";
import { 깨워서올리기 } from "../wakeServer";

afterEach(() => { vi.restoreAllMocks(); vi.useRealTimers(); });

describe("투표", () => {
  it("칸을 열고 질문과 선택지 둘을 적어야 보낼 것이 생긴다", () => {
    const { result } = renderHook(() => use투표());
    expect(result.current.보낼것).toBeNull();
    act(() => { result.current.set질문(" 살까요? "); result.current.set선택지(["산다", " 만다 ", "  "]); });
    expect(result.current.보낼것, "칸이 닫혀 있으면 적은 것이 있어도 안 보낸다").toBeNull();
    act(() => { result.current.set열림(true); });
    expect(result.current.보낼것).toEqual({ question: "살까요?", options: ["산다", " 만다 "] });
    act(() => { result.current.set선택지(["산다", " "]); });
    expect(result.current.보낼것, "선택지가 하나뿐이면 투표가 아니다").toBeNull();
  });

  it("비우면 칸도 닫히고 적은 것도 사라진다", () => {
    const { result } = renderHook(() => use투표());
    act(() => { result.current.set열림(true); result.current.set질문("질문"); result.current.set선택지(["가", "나", "다"]); });
    act(() => { result.current.비우기(); });
    expect(result.current).toMatchObject({ 열림: false, 질문: "", 선택지: ["", ""] });
  });

  it("선택지는 둘에서 넷까지", async () => {
    const u = userEvent.setup();
    function 화면() { const 투표 = use투표(); return <투표칸 투표={투표} />; }
    render(<화면 />);
    expect(screen.queryByRole("button", { name: /^선택지 \d 빼기$/ }), "둘일 때는 못 뺀다").toBeNull();
    await u.click(screen.getByRole("button", { name: "+ 옵션 추가" }));
    await u.click(screen.getByRole("button", { name: "+ 옵션 추가" }));
    expect(screen.getAllByPlaceholderText(/^선택지 \d$/)).toHaveLength(4);
    expect(screen.queryByRole("button", { name: "+ 옵션 추가" }), "넷이면 더 못 넣는다").toBeNull();
    await u.type(screen.getByPlaceholderText("선택지 2"), "둘째");
    await u.click(screen.getByRole("button", { name: "선택지 1 빼기" }));
    expect(screen.getAllByPlaceholderText(/^선택지 \d$/)).toHaveLength(3);
    expect(screen.getByPlaceholderText("선택지 1"), "뺀 자리로 다음 것이 당겨진다").toHaveValue("둘째");
  });
});

describe("종목 태그", () => {
  beforeEach(() => {
    vi.spyOn(api, "get").mockResolvedValue({
      data: { results: [{ symbol: "005930", market: "KR", name: "삼성전자" }, { symbol: "AAPL", market: "US", name: "애플" }] },
    } as any);
  });

  it("찾아서 누르면 붙고, 국내 종목은 이름으로 보인다", async () => {
    const u = userEvent.setup();
    function 화면() { const 태그 = use종목태그(); return <태그상자 태그={태그} 닫기={() => {}} />; }
    render(<화면 />);
    await u.type(screen.getByPlaceholderText(/종목명 또는 심볼/), "삼성");
    await u.click(await screen.findByRole("button", { name: /005930/ }));
    expect(screen.getByText("#삼성전자")).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/종목명 또는 심볼/), "붙인 다음에는 찾던 말을 비운다").toHaveValue("");
    expect(screen.queryByRole("button", { name: /AAPL/ }), "찾은 목록도 닫힌다").toBeNull();
    await u.click(screen.getByRole("button", { name: "005930 태그 빼기" }));
    expect(screen.queryByText("#삼성전자")).toBeNull();
  });

  it("같은 것은 두 번 안 붙고, 다섯을 넘지 않는다", () => {
    const { result } = renderHook(() => use종목태그([{ symbol: "A", market: "US" }]));
    act(() => { result.current.붙이기({ symbol: "A", market: "US", name: "에이" }); });
    expect(result.current.태그들).toHaveLength(1);
    for (const s of ["B", "C", "D", "E", "F"]) act(() => { result.current.붙이기({ symbol: s, market: "US" }); });
    expect(result.current.태그들.map((t) => t.symbol)).toEqual(["A", "B", "C", "D", "E"]);
    expect(태그최대).toBe(5);
  });

  it("다 차면 찾는 칸이 사라진다", () => {
    function 화면() {
      const 태그 = use종목태그(["A", "B", "C", "D", "E"].map((symbol) => ({ symbol, market: "US" })));
      return <태그상자 태그={태그} 닫기={() => {}} />;
    }
    render(<화면 />);
    expect(screen.queryByPlaceholderText(/종목명 또는 심볼/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "C 태그 빼기" }));
    expect(screen.getByPlaceholderText(/종목명 또는 심볼/)).toBeInTheDocument();
  });
});

describe("잠든 서버를 깨워 가며 올리기", () => {
  beforeEach(() => { vi.useFakeTimers(); vi.stubGlobal("fetch", vi.fn(async () => new Response())); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it("서버가 답한 오류(로그인·형식)는 다시 해 보지 않는다", async () => {
    const 올리기 = vi.fn(async () => { throw { response: { status: 422 } }; });
    await expect(깨워서올리기(올리기, () => {})).rejects.toMatchObject({ response: { status: 422 } });
    expect(올리기).toHaveBeenCalledTimes(1);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("답이 없으면 서버를 깨우고 기다렸다가 다시 올린다", async () => {
    const 올리기 = vi.fn<() => Promise<unknown>>().mockRejectedValueOnce(new Error("Network Error")).mockResolvedValueOnce({});
    const 알린글: (string | null)[] = [];
    const 끝 = 깨워서올리기(올리기, (글) => 알린글.push(글));
    await vi.advanceTimersByTimeAsync(20_000);
    await 끝;
    expect(올리기).toHaveBeenCalledTimes(2);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(알린글).toEqual(["서버를 깨우는 중...", "서버 연결 중... (20초 후 재시도)", null]);
  });

  it("세 번 다시 해도 안 되면 그만둔다", async () => {
    const 올리기 = vi.fn(async () => { throw new Error("Network Error"); });
    const 끝 = 깨워서올리기(올리기, () => {});
    const 결과 = expect(끝).rejects.toThrow("network");
    await vi.advanceTimersByTimeAsync(60_000);
    await 결과;
    expect(올리기).toHaveBeenCalledTimes(4);
  });
});
