/**
 * 지수 상세 — 간단한 흐름 차트(사용자: "대시보드 지수도 간단한 차트가 가능하도록 만들어줘").
 *
 * 예전엔 대시보드에서 지수를 누르면 캔들만 나왔다. '얼마나 올랐나' 를 알려면 첫 봉과 끝 봉을 눈으로 찾아 암산해야
 * 했다. 이제 종목 상세처럼 기본은 흐름(기간 칩 · 기간 수익 · 최고·최저)이고, '자세히' 를 누르면 원래 캔들이 나온다.
 * 고른 것은 이 기기에 남고 종목 상세와 같은 칸을 쓴다.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Routes, Route } from "react-router-dom";

vi.mock("@/components/chart/StockChart", () => ({
  default: (p: { 포인트?: boolean }) => <div data-testid="캔들" data-point={String(!!p.포인트)} />,
}));
vi.mock("@/api/stocks", () => ({
  dashboardApi: {
    getIndexDetail: vi.fn(() => Promise.resolve({ index: "KOSPI", name: "코스피", value: 6296.72, change: 10, change_rate: 0.16 })),
    getIndexOHLCV: vi.fn(),
  },
}));

import IndexDetail from "../IndexDetail";
import { dashboardApi } from "@/api/stocks";

/** 오늘로부터 며칠 전 */
const 날 = (며칠전: number) => {
  const d = new Date();
  d.setDate(d.getDate() - 며칠전);
  return d.toISOString().slice(0, 10);
};
const 봉 = (date: string, close: number) => ({ date, open: close, high: close, low: close, close, volume: 1 });

function 띄우기(이름 = "KOSPI") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[`/index/${이름}`]}>
        <Routes><Route path="/index/:name" element={<IndexDetail />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const 물음들 = () => vi.mocked(dashboardApi.getIndexOHLCV).mock.calls.map(([n, p, i]) => `${n}:${p}:${i}`);

beforeEach(() => {
  localStorage.clear();
  vi.mocked(dashboardApi.getIndexOHLCV).mockReset();
  vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation(() =>
    Promise.resolve([봉(날(60), 5000), 봉(날(30), 5500), 봉(날(1), 6296.72)]) as never);
});

describe("지수 상세 — 기본은 흐름", () => {
  it("기간 수익을 크게 적고, 값은 포인트로(원·달러가 아니다)", async () => {
    띄우기();
    const 수익 = await screen.findByTestId("기간수익");
    expect(수익).toHaveTextContent("+25.93%");
    // 수익 옆의 끝값 — 위 현재값 카드에도 같은 수가 있어 흐름 카드 안에서 본다
    expect(within(수익.parentElement!).getByText("6,296.72")).toBeInTheDocument();
    expect(screen.queryByText(/6,297원|\$6,296/)).toBeNull();
    expect(screen.queryByTestId("캔들")).toBeNull();
  });

  it("처음에는 3개월 일봉만 묻는다 — 캔들의 전체 일봉(max)은 안 묻는다", async () => {
    띄우기();
    await screen.findByTestId("흐름그림");
    expect(물음들()).toEqual(["KOSPI:3mo:1d"]);
  });

  it("지수 칩 — 1일(분봉)은 없다. 3년은 5년을 받아 자르고, 10년·전체는 주·월봉", async () => {
    띄우기();
    await screen.findByTestId("흐름그림");
    expect(screen.queryByRole("button", { name: "1일" })).toBeNull();
    for (const [칩, 기대] of [["3년", "KOSPI:5y:1d"], ["10년", "KOSPI:10y:1wk"], ["전체", "KOSPI:max:1mo"], ["1년", "KOSPI:1y:1d"], ["1개월", "KOSPI:1mo:1d"]] as const) {
      await userEvent.click(screen.getByRole("button", { name: 칩 }));
      await waitFor(() => expect(물음들()).toContain(기대));
    }
  });

  it("주봉 날짜에 시각이 붙지 않는다 — 분봉으로 셈하지 않는다", async () => {
    vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation((_n, p) => Promise.resolve(
      p === "10y" ? [봉(`${날(400)}T00:00:00`, 100), 봉(`${날(3)}T00:00:00`, 120)] : [봉(날(60), 1), 봉(날(1), 2)]) as never);
    /* 분봉으로 셈하면 날이 'YYYY-MM-DDT00:00:00' 으로 남아 가로 눈금이 전부 '00:00' 이 된다 */
    const 월일 = (d: string) => { const [, m, dd] = d.split("-"); return `${Number(m)}/${Number(dd)}`; };
    const 눈금 = () => Array.from(screen.getByTestId("흐름그림").querySelectorAll("text")).map((t) => t.textContent);
    띄우기();
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "10년" }));
    await waitFor(() => expect(눈금()).toEqual([월일(날(400)), 월일(날(3))]));
    expect(눈금().join(" ")).not.toContain("00:00");
  });

  it("흐름에서는 캔들 요약(기간 시작·기간 최고)을 안 그린다", async () => {
    띄우기();
    await screen.findByTestId("흐름그림");
    expect(screen.queryByText("기간 시작")).toBeNull();
  });
});

describe("지수 상세 — 자세히·간단히", () => {
  it("'자세히' 를 누르면 캔들이 나오고 그때 전체 일봉을 묻는다", async () => {
    띄우기();
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "자세히" }));
    expect(await screen.findByTestId("캔들")).toBeInTheDocument();
    await waitFor(() => expect(물음들()).toContain("KOSPI:max:1d"));
    expect(screen.getByText("기간 시작")).toBeInTheDocument();
  });

  it("'간단히' 로 돌아올 수 있다", async () => {
    띄우기();
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "자세히" }));
    await screen.findByTestId("캔들");
    await userEvent.click(screen.getByRole("button", { name: "간단히" }));
    expect(await screen.findByTestId("흐름그림")).toBeInTheDocument();
    expect(screen.queryByTestId("캔들")).toBeNull();
    // 받아 둔 캔들이 남아 있어도 그 요약은 흐름에서 그리지 않는다
    expect(screen.queryByText("기간 시작")).toBeNull();
  });

  it("고른 것은 이 기기에 남는다 — 종목 상세와 같은 칸", async () => {
    const { unmount } = 띄우기();
    await screen.findByTestId("흐름그림");
    await userEvent.click(screen.getByRole("button", { name: "자세히" }));
    await screen.findByTestId("캔들");
    expect(localStorage.getItem("내자산:자세한차트")).toBe("true");
    unmount();
    띄우기("SP500");
    expect(await screen.findByTestId("캔들")).toBeInTheDocument();
  });

  it("흐름일 때 새로고침은 캔들(전체 일봉)을 받지 않는다", async () => {
    띄우기();
    await screen.findByTestId("흐름그림");
    const 앞 = 물음들().length;
    await userEvent.click(screen.getAllByRole("button", { name: "새로고침" })[0]);
    await waitFor(() => expect(물음들().length).toBeGreaterThan(앞));
    expect(물음들()).not.toContain("KOSPI:max:1d");
    expect(물음들().slice(앞).every((x) => x === "KOSPI:3mo:1d")).toBe(true);
  });
});

describe("지수 캔들 — 종목 차트와 같은 카드(사용자: \"지수차트랑 종목차트 통일해줘\")", () => {
  beforeEach(() => { localStorage.setItem("내자산:자세한차트", "true"); });

  it("머리줄이 종목과 같다 — 모양·LOG·새로고침·전체보기·간단히, 봉은 지수 것(일·주·월·년)만", async () => {
    띄우기();
    await screen.findByTestId("캔들");
    for (const 이름 of ["차트 모양·LOG", "차트 새로고침", "차트 전체보기", "간단히"]) {
      expect(screen.getByRole("button", { name: 이름 })).toBeInTheDocument();
    }
    /* 지수 값은 포인트 — 캔들 차트도 ₩·$ 를 안 붙인다(흐름 그래프의 'PT' 와 같게) */
    expect(screen.getByTestId("캔들")).toHaveAttribute("data-point", "true");
    const 봉줄 = screen.getByRole("group", { name: "봉" });
    expect(within(봉줄).getAllByRole("button").map((b) => b.textContent)).toEqual(["1일봉", "주", "월", "년"]);
    await userEvent.click(within(봉줄).getByRole("button", { name: "주" }));
    await waitFor(() => expect(물음들()).toContain("KOSPI:max:1wk"));
    expect(localStorage.getItem("내자산:지수차트봉")).toBe(JSON.stringify("1wk"));
  });

  it("모양(라인)·LOG 를 고를 수 있다 — 종목 상세와 같은 칸에 남는다", async () => {
    띄우기();
    await screen.findByTestId("캔들");
    await userEvent.click(screen.getByRole("button", { name: "차트 모양·LOG" }));
    await userEvent.click(screen.getByRole("button", { name: "라인" }));
    expect(localStorage.getItem("내자산:차트모양")).toBe(JSON.stringify("line"));
  });

  it("전체보기는 종목과 같은 창(dialog) — Esc 로 닫는다", async () => {
    띄우기();
    await screen.findByTestId("캔들");
    await userEvent.click(screen.getByRole("button", { name: "차트 전체보기" }));
    expect(screen.getByRole("dialog", { name: /차트 전체화면/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "전체화면 끄기" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("예전에 저장된 지수에 없는 봉(분봉)은 일봉으로 연다", async () => {
    localStorage.setItem("내자산:지수차트봉", JSON.stringify("5m"));
    띄우기();
    await screen.findByTestId("캔들");
    await waitFor(() => expect(물음들()).toContain("KOSPI:max:1d"));
    expect(물음들().some((x) => x.endsWith(":5m"))).toBe(false);
  });
});

describe("지수 일별 — 못 받으면", () => {
  it("'데이터 없음' 이 아니라 까닭과 다시 물을 길을 준다", async () => {
    vi.mocked(dashboardApi.getIndexOHLCV).mockImplementation(() => Promise.reject(new Error("네트워크")) as never);
    띄우기();
    await userEvent.click(await screen.findByRole("button", { name: "일별" }));
    expect(await screen.findByRole("button", { name: "다시 시도" })).toBeInTheDocument();
    expect(screen.queryByText("데이터 없음")).toBeNull();
  });
});
