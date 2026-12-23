/**
 * ETF 보유비중 탭 — 사용자: "종목상세탭 ETF 보유비중 정보 안불러오는 종목이 있어".
 *
 * 서버가 국내 ETF 를 네이버에서 받게 바뀌면서 화면이 지킬 것:
 *   1) 구성종목을 누르면 서버가 알려 준 시장(market)으로 간다 — 국내 ETF 가 담은 미국 주식(엔비디아)을
 *      /stocks/KR/NVDA 로 열면 없는 화면이다. market 이 없는 예전 응답만 ETF 시장으로 짐작한다
 *   2) 갈 곳이 없는 것(현금)은 누를 수 없다
 *   3) 영문이 섞인 국내 코드(0193W0)도 국내 ETF 로 안내한다 — 숫자만 보던 때는 '공개되지 않습니다' 라고 했다
 *   4) 어디서 받았는지(출처)와 비어 있는 이유를 보여 준다
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";

const 상태 = vi.hoisted(() => ({ 응답: null as any, 실패: false, 공시: vi.fn() }));

vi.mock("@/api/stocks", () => ({
  stocksApi: {
    getEtfHoldings: vi.fn(() => (상태.실패 ? Promise.reject(new Error("429")) : Promise.resolve(상태.응답))),
  },
}));
/* 공시 칸은 api(client)로 직접 묻는다 — 나머지 내보내기는 그대로 둔다 */
vi.mock("@/api/client", async (원본) => ({ ...(await 원본<any>()), default: { get: (...a: unknown[]) => 상태.공시(...a) } }));

import { EtfHoldingsTab, DisclosurePanel, ETF비중보기들, 국내코드꼴, 기준일 } from "@/components/stock/EtfHoldingsTab";
import { stocksApi } from "@/api/stocks";

/** 표(상위 보유종목) 안에서 찾는다 — 위의 원그래프 목록에도 같은 이름이 있다 */
async function 표안(글: string) {
  return within(await screen.findByRole("table")).getByText(글);
}

function 지금주소() {
  return <p data-testid="주소">{useLocation().pathname}</p>;
}

function 그리기(symbol: string, market: "KR" | "US" | "ETF") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/etf"]}>
        <Routes>
          <Route path="/etf" element={<EtfHoldingsTab symbol={symbol} market={market as never} />} />
          {/* 어디로 가든 주소를 보인다 — 엉뚱한 주소(/stocks/KR/)로 가도 '안 갔다' 로 보이지 않게 */}
          <Route path="*" element={<지금주소 />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const 국내ETF응답 = {
  holdings: [
    { symbol: "005930", name: "삼성전자", pct: 24.69, value: 0, market: "KR" },
    { symbol: "NVDA", name: "엔비디아", pct: 9.12, value: 0, market: "US" },
    { symbol: "", name: "원화예금", pct: 1.5, value: 0, market: null },
  ],
  sector_weights: [],
  source: "네이버 증권",
};

beforeEach(() => {
  상태.응답 = null;
  상태.실패 = false;
  vi.mocked(stocksApi.getEtfHoldings).mockClear();
});

describe("구성종목을 누르면", () => {
  it("국내 ETF 가 담은 미국 주식은 미국 화면으로 — 서버가 알려 준 시장", async () => {
    상태.응답 = 국내ETF응답;
    그리기("0193W0", "KR");
    await userEvent.click(await 표안("엔비디아"));
    expect(screen.getByTestId("주소")).toHaveTextContent("/stocks/US/NVDA");
  });

  it("국내 주식은 국내 화면으로", async () => {
    상태.응답 = 국내ETF응답;
    그리기("0193W0", "KR");
    await userEvent.click(await 표안("삼성전자"));
    expect(screen.getByTestId("주소")).toHaveTextContent("/stocks/KR/005930");
  });

  it("갈 곳이 없는 것(현금)은 누를 수 없다", async () => {
    상태.응답 = 국내ETF응답;
    그리기("0193W0", "KR");
    const 줄 = (await 표안("원화예금")).closest("tr")!;
    expect(줄.className).not.toContain("cursor-pointer");
    await userEvent.click(줄);
    expect(screen.queryByTestId("주소")).toBeNull();
  });

  it("market 이 없는 예전 응답은 ETF 시장으로 짐작한다", async () => {
    상태.응답 = { holdings: [{ symbol: "AAPL", name: "Apple", pct: 7, value: 0 }], sector_weights: [] };
    그리기("QQQ", "ETF");
    await userEvent.click(await 표안("Apple"));
    expect(screen.getByTestId("주소")).toHaveTextContent("/stocks/US/AAPL");
  });

  it("market 이 없는 예전 응답 — 국내 ETF 면 국내로", async () => {
    상태.응답 = { holdings: [{ symbol: "000660", name: "SK하이닉스", pct: 10, value: 0 }], sector_weights: [] };
    그리기("069500", "KR");
    await userEvent.click(await 표안("SK하이닉스"));
    expect(screen.getByTestId("주소")).toHaveTextContent("/stocks/KR/000660");
  });
});

describe("출처와 빈 이유", () => {
  it("몇 종목인지와 어디서 받았는지 — 전체 개수를 모르는데 비중 합이 모자라면 '상위 N종목'", async () => {
    /* 사용자: "QQQ … 기타에 종목이 더 많을텐데" — 'N종목' 만 적으면 ETF 가 그것만 담은 줄 안다 */
    상태.응답 = 국내ETF응답;
    그리기("069500", "KR");
    expect(await screen.findByText("상위 3종목 · 네이버 증권")).toBeInTheDocument();
  });

  it("전체 개수를 모르는데 비중 합이 100% 언저리면 그냥 'N종목'", async () => {
    상태.응답 = { holdings: [
      { symbol: "AAPL", name: "애플", pct: 60, value: 0, market: "US" },
      { symbol: "MSFT", name: "마이크로소프트", pct: 39.5, value: 0, market: "US" },
    ], sector_weights: [], source: "네이버 증권" };
    그리기("QQQ", "ETF");
    expect(await screen.findByText("2종목 · 네이버 증권")).toBeInTheDocument();
  });

  it("전체가 더 많으면 '전체 N개 중' 과 기준일 — '3종목' 만 적으면 ETF 가 3종목만 담은 줄 안다", async () => {
    const 올해 = new Date().getFullYear();
    상태.응답 = { ...국내ETF응답, total: 504, as_of: `${올해}-10-31` };
    그리기("360750", "KR");
    expect(await screen.findByText("전체 504개 중 3개 · 네이버 증권 · 10.31 기준")).toBeInTheDocument();
  });

  it("전체 개수가 보이는 것보다 많지 않으면 종목 수만", async () => {
    상태.응답 = { ...국내ETF응답, total: 3 };
    그리기("069500", "KR");
    expect(await screen.findByText("3종목 · 네이버 증권")).toBeInTheDocument();
  });

  it("출처가 없으면 종목 수만", async () => {
    상태.응답 = { holdings: [{ symbol: "AAPL", name: "Apple", pct: 7, value: 0, market: "US" }], sector_weights: [] };
    그리기("QQQ", "ETF");
    expect(await screen.findByText("상위 1종목")).toBeInTheDocument();
  });

  it("영문이 섞인 국내 코드도 국내 ETF 로 안내하고 서버가 준 이유를 보인다", async () => {
    상태.응답 = { holdings: [], sector_weights: [], reason: "네이버 증권에 공개된 구성종목이 없습니다" };
    그리기("0193W0", "KR");
    expect(await screen.findByText("국내 ETF 구성종목은 네이버 증권에서 가져와요")).toBeInTheDocument();
    expect(screen.getByText("네이버 증권에 공개된 구성종목이 없습니다")).toBeInTheDocument();
    expect(screen.queryByText(/공개하지 않는 ETF/)).toBeNull();
  });

  it("미국 ETF 가 비면 '공개하지 않거나 아직 못 받았다'", async () => {
    상태.응답 = { holdings: [], sector_weights: [], reason: "구성종목을 받지 못했습니다" };
    그리기("GLD", "ETF");
    expect(await screen.findByText("구성종목을 공개하지 않는 ETF 이거나 아직 받지 못했어요")).toBeInTheDocument();
    expect(screen.getByText("구성종목을 받지 못했습니다")).toBeInTheDocument();
  });

  it("요청 자체가 실패하면 '다시 시도' — 누르면 다시 묻고, 되면 목록", async () => {
    상태.실패 = true;
    그리기("SPY", "ETF");
    /* 탭이 한 번 더 묻는다(retry: 1, 1초 뒤) — 그 뒤에 실패로. 예전엔 '불러올 수 없습니다' 로 끝나 다시 누를 데가 없었다 */
    const 단추 = await screen.findByRole("button", { name: "다시 시도" }, { timeout: 4000 });
    expect(stocksApi.getEtfHoldings).toHaveBeenCalledTimes(2);
    상태.실패 = false;
    상태.응답 = 국내ETF응답;
    await userEvent.click(단추);
    expect(await screen.findByText("상위 3종목 · 네이버 증권")).toBeInTheDocument();
    expect(stocksApi.getEtfHoldings).toHaveBeenCalledTimes(3);
  });

  it("섹터 비중만 있어도 보여 준다", async () => {
    상태.응답 = { holdings: [], sector_weights: [{ sector: "technology", pct: 51.2 }] };
    그리기("XLK", "ETF");
    expect(await screen.findByText("기술")).toBeInTheDocument();
    expect(screen.getByText("51.2%")).toBeInTheDocument();
  });
});

describe("기준일", () => {
  const 오늘 = new Date(2026, 10, 5);
  it("올해면 월.일, 아니면 해까지", () => {
    expect(기준일("2026-10-31", 오늘)).toBe("10.31");
    expect(기준일("2025-12-31", 오늘)).toBe("25.12.31");
  });
  it("꼴이 다르면 그대로", () => {
    expect(기준일("10월 말", 오늘)).toBe("10월 말");
    expect(기준일("2026-1-5", 오늘)).toBe("2026-1-5");
  });
});

describe("국내 코드 꼴", () => {
  it.each(["069500", "0193W0", "0193w0", "00680K", "069500.KS", "0193W0.KQ"])("%s 는 국내", (s) => {
    expect(국내코드꼴.test(s)).toBe(true);
  });
  it.each(["SPY", "BRK-B", "69500", "0193W0X", "A12345", "069500.T"])("%s 는 국내가 아니다", (s) => {
    expect(국내코드꼴.test(s)).toBe(false);
  });
});

describe("키보드로도 연다", () => {
  /* 예전엔 줄을 마우스로만 눌렀다 — 탭 키로는 닿지도 않았다 */
  it("갈 곳이 있는 줄은 링크 — 탭으로 닿고 Enter 로 연다", async () => {
    상태.응답 = 국내ETF응답;
    그리기("0193W0", "KR");
    const 줄 = (await 표안("엔비디아")).closest("tr")!;
    expect(줄).toHaveAttribute("role", "link");
    expect(줄).toHaveAttribute("tabIndex", "0");
    줄.focus();
    await userEvent.keyboard("{Enter}");
    expect(screen.getByTestId("주소")).toHaveTextContent("/stocks/US/NVDA");
  });

  it("Space 로도 연다", async () => {
    상태.응답 = 국내ETF응답;
    그리기("0193W0", "KR");
    const 줄 = (await 표안("삼성전자")).closest("tr")!;
    줄.focus();
    await userEvent.keyboard(" ");
    expect(screen.getByTestId("주소")).toHaveTextContent("/stocks/KR/005930");
  });

  it("갈 곳이 없는 줄(현금)·종목 꼴이 아닌 기호는 링크가 아니다 — 탭으로도 안 닿는다", async () => {
    상태.응답 = { holdings: [...국내ETF응답.holdings, { symbol: "BRK B", name: "이상한기호", pct: 1, value: 0, market: "US" }], sector_weights: [] };
    그리기("0193W0", "KR");
    for (const 이름 of ["원화예금", "이상한기호"]) {
      const 줄 = (await 표안(이름)).closest("tr")!;
      expect(줄).not.toHaveAttribute("role");
      expect(줄).not.toHaveAttribute("tabIndex");
      줄.focus();
      await userEvent.keyboard("{Enter}");
      await userEvent.click(줄);
    }
    expect(screen.queryByTestId("주소")).toBeNull();
  });

  it("비중 숫자는 글자색 — 막대만 색", async () => {
    상태.응답 = { ...국내ETF응답, sector_weights: [{ sector: "technology", pct: 51.2 }] };
    그리기("0193W0", "KR");
    expect((await screen.findByText("24.69%")).className).toMatch(/text-text-primary/);
    expect(screen.getByText("24.69%").className).not.toMatch(/accent-/);
    // 섹터 비중은 원그래프의 '섹터별' 에 있다
    await userEvent.click(screen.getByRole("button", { name: "섹터별" }));
    expect(screen.getByText("51.2%").className).toMatch(/text-text-primary/);
  });

  it("묶음 이름은 제목(h2)", async () => {
    상태.응답 = { ...국내ETF응답, sector_weights: [{ sector: "technology", pct: 51.2 }] };
    그리기("0193W0", "KR");
    expect(await screen.findByRole("heading", { level: 2, name: "상위 보유종목" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "구성 비중" })).toBeInTheDocument();
  });

  it("받는 동안엔 줄 자리", () => {
    vi.mocked(stocksApi.getEtfHoldings).mockReturnValueOnce(new Promise(() => {}) as never);
    그리기("SPY", "ETF");
    expect(screen.getByRole("status", { name: "보유비중 불러오는 중" })).toBeInTheDocument();
  });
});

describe("최근 공시", () => {
  function 공시그리기() {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(<QueryClientProvider client={qc}><DisclosurePanel symbol="005930" /></QueryClientProvider>);
  }

  it("없으면 '최근 공시가 없어요' — API 키 이야기는 하지 않는다", async () => {
    상태.공시.mockResolvedValue({ data: [] });
    공시그리기();
    expect(await screen.findByText("최근 공시가 없어요")).toBeInTheDocument();
    expect(screen.queryByText(/OpenDART|API 키/)).toBeNull();
  });

  it("낸 곳을 모르면(네이버) 날짜만 — 앞에 빈 점이 남지 않는다. 누르면 그 공시 본문", async () => {
    상태.공시.mockResolvedValue({ data: [
      { title: "타법인주식및출자증권취득결정", reporter: "", date: "20261209",
        url: "https://m.stock.naver.com/domestic/stock/005930/notice/218716522" },
      { title: "주요사항보고서", reporter: "삼성전자", date: "20261201", url: "https://dart.fss.or.kr/x" },
    ] });
    공시그리기();
    const 줄 = await screen.findByRole("link", { name: /타법인주식및출자증권취득결정/ });
    expect(줄).toHaveAttribute("href", "https://m.stock.naver.com/domestic/stock/005930/notice/218716522");
    expect(within(줄).getByText("2026년 12월 09일")).toBeInTheDocument();
    expect(screen.getByText("삼성전자 · 2026년 12월 01일")).toBeInTheDocument();
  });

  it("못 받으면 다시 시도 — 누르면 다시 묻는다", async () => {
    상태.공시.mockRejectedValueOnce({ response: { status: 500 } }).mockResolvedValue({ data: [
      { title: "주요사항보고서", reporter: "삼성전자", date: "20261201", url: "https://dart.fss.or.kr/x" },
    ] });
    공시그리기();
    await userEvent.click(await screen.findByRole("button", { name: "다시 시도" }));
    expect(await screen.findByText("주요사항보고서")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "최근 공시" })).toBeInTheDocument();
  });
});

describe("구성 비중 원그래프 — 내 자산 비중과 같은 꼴", () => {
  /* 사용자: "종목상세탭 ETF 보유비중 … 원그래프가 없어서 보기 불편한거 같아 — 다른 메뉴와 통일된 그래프로" */
  it("종목별 — 상위 종목과 목록에 없는 나머지('그 밖 N종목')까지, 몫은 ETF 전체의 몫", async () => {
    상태.응답 = { ...국내ETF응답, total: 504 };
    그리기("0193W0", "KR");
    const 목록 = await screen.findByRole("list", { name: "종목별 비중 목록" });
    expect(within(목록).getByRole("link", { name: /엔비디아/ })).toHaveAttribute("href", "/stocks/US/NVDA");
    expect(within(목록).getByText("24.7%")).toBeInTheDocument();
    // 3종목 합 35.31% — 나머지 64.69% 는 501종목
    expect(within(목록).getByText("그 밖 501종목")).toBeInTheDocument();
    expect(within(목록).getByText("64.7%")).toBeInTheDocument();
    // 화면 읽기 — 색을 받은 조각부터(기타는 늘 끝)
    expect(await screen.findByRole("img", { name: "종목별 비중 원 그래프 — 삼성전자 24.7%, 엔비디아 9.1%, 원화예금 1.5% 외 1" }))
      .toBeInTheDocument();
  });

  it("전체 개수를 모르면(QQQ — 상위 10종목만 온다) '그 밖' 에 개수를 달지 않는다", async () => {
    /* 사용자: "QQQ종목상세탭 기타에 종목이 더 많은텐데 3종목이라고 나와" — 접힌 3줄만 셌다 */
    const 열 = Array.from({ length: 10 }, (_, i) => ({
      symbol: `S${i}`, name: `종목${i}`, pct: 8 - i * 0.6, value: 0, market: "US",
    }));
    상태.응답 = { holdings: 열, sector_weights: [], source: "네이버 증권", as_of: "2026-11-30" };
    그리기("QQQ", "ETF");
    const 목록 = await screen.findByRole("list", { name: "종목별 비중 목록" });
    expect(within(목록).getByText("그 밖")).toBeInTheDocument();
    expect(within(목록).queryByText(/그 밖 \d/)).toBeNull();
    // 표 머리도 — 'ETF 가 10종목만 담았다' 로 읽히지 않게
    expect(screen.getByText(/^상위 10종목 · 네이버 증권/)).toBeInTheDocument();
  });

  it("남은것 — 전체 개수를 알면 개수, 모르면 '모름'", () => {
    const 열 = [{ symbol: "A", name: "A", pct: 30 }, { symbol: "B", name: "B", pct: 20 }] as never[];
    expect(ETF비중보기들(열, [], 504, () => null)[0].남은것).toEqual({ value: 50, 개수: 502 });
    expect(ETF비중보기들(열, [], undefined, () => null)[0].남은것).toEqual({ value: 50, 개수모름: true });
    // 전체가 보이는 것과 같으면 나머지는 현금 따위 — 모른다고 하지 않는다
    expect(ETF비중보기들(열, [], 2, () => null)[0].남은것).toEqual({ value: 50, 개수모름: false });
  });

  it("섹터별로 바꿔 본다 — 섹터를 원으로 그렸으면 같은 막대 카드를 또 두지 않는다", async () => {
    상태.응답 = { ...국내ETF응답, sector_weights: [{ sector: "technology", pct: 60 }, { sector: "energy", pct: 40 }] };
    그리기("0193W0", "KR");
    await userEvent.click(await screen.findByRole("button", { name: "섹터별" }));
    const 목록 = screen.getByRole("list", { name: "섹터별 비중 목록" });
    expect(within(목록).getByText("기술")).toBeInTheDocument();
    expect(within(목록).getByText("60.0%")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "섹터 비중" })).toBeNull();
  });

  it("레버리지(합 100% 넘음)·공매도(음수)는 원으로 그리지 않는다 — 표만", async () => {
    상태.응답 = { holdings: [
      { symbol: "QQQ", name: "QQQ 스왑", pct: 180, value: 0, market: "US" },
      { symbol: "", name: "현금", pct: 20, value: 0, market: null },
    ], sector_weights: [] };
    그리기("TQQQ", "ETF");
    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "구성 비중" })).toBeNull();
    expect(ETF비중보기들([{ symbol: "A", name: "A", pct: -5 } as never], [], undefined, () => null)).toEqual([]);
  });

  it("야후가 주는 'realestate'(밑줄 없음)도 '부동산' — 영어 그대로 나오지 않는다", () => {
    const 보기들 = ETF비중보기들([], [{ sector: "realestate", pct: 2.1 }, { sector: "real_estate", pct: 1 }], undefined, () => null);
    expect(보기들.find((v) => v.id === "sectors")?.조각들.map((x) => x.name)).toEqual(["부동산", "부동산"]);
  });

  it("미국 ETF — 받은 상위 종목을 업종으로 묶었으면 그렇다고 밝히고 나머지는 '나머지 종목'", async () => {
    상태.응답 = {
      holdings: [
        { symbol: "AAPL", name: "애플", pct: 8.8, value: 0, market: "US" },
        { symbol: "NVDA", name: "엔비디아", pct: 8.0, value: 0, market: "US" },
        { symbol: "AMZN", name: "아마존", pct: 5.2, value: 0, market: "US" },
      ],
      sector_weights: [{ sector: "기술", pct: 16.8 }, { sector: "경기소비재", pct: 5.2 }],
      sector_basis: "holdings", source: "네이버 증권",
    };
    그리기("QQQ", "ETF");
    await userEvent.click(await screen.findByRole("button", { name: "섹터별" }));
    const 목록 = screen.getByRole("list", { name: "섹터별 비중 목록" });
    expect(within(목록).getByText("나머지 종목")).toBeInTheDocument();
    expect(within(목록).getByText("78.0%")).toBeInTheDocument();
    expect(screen.getByText("미국 ETF 는 섹터 비중을 주는 곳이 없어 상위 3종목(ETF의 22.0%)을 업종으로 묶었어요")).toBeInTheDocument();
  });

  it("섹터 이름은 앱의 업종 이름과 같은 말 — 서버가 한글로 보낸 국내 ETF 섹터는 그대로", () => {
    /* 사용자: "ETF 종목상세탭 섹터별 비중이 안나와" — 국내 ETF 는 서버가 네이버 섹터를 '기술'·'경기소비재' 로 보낸다 */
    const 보기들 = ETF비중보기들([], [
      { sector: "기술", pct: 61.09 }, { sector: "consumer_cyclical", pct: 5 }, { sector: "consumer_defensive", pct: 2 },
    ], undefined, () => null);
    expect(보기들.find((v) => v.id === "sectors")?.조각들.map((x) => x.name)).toEqual(["기술", "경기소비재", "필수소비재"]);
  });
});
