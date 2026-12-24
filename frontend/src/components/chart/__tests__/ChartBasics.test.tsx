/**
 * 모든 그래프가 함께 쓰는 바탕 — 계열토글 · 그래프 자리 · 긴 선 줄이기 · 계열 색 · 원 조각 · 금액 눈금 · 그래프 틀.
 *
 * (사용자: "차트부분 통일해주고 편의성, 디자인뿐만아니라 모든 요소에서 개선해줘")
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import 계열토글, { use숨긴계열, 보이는계열 } from "../SeriesToggle";
import { 차트자리, 차트빈자리 } from "../ChartState";
import 차트틀 from "../ChartFrame";
import { 선줄이기, 흐름점상한 } from "@/utils/downsampleLine";
import {
  계열, 계열색, 기타색, 계열표, 계열색찾기, 원조각접기, 원색, 조각색, 원조각최대, 돈눈금, 막대, 막대묶음, 격자,
} from "@/utils/chartTheme";

describe("계열토글 — 그래프 아래 이름표를 눌러 빼고 넣기", () => {
  /* 사용자: "PER PBR PSR을 한꺼번에 보되 PER을 누르면 PER이 삭제되고 또 한번 누르면 다시 생기도록 해서 원하는 지표만
     그래프에 나올 수 있도록 해줘(다른 곳도 통일해줘)" */
  const 셋 = [
    { 칸: "per", 이름: "PER", 색: "var(--chart-1)" },
    { 칸: "pbr", 이름: "PBR", 색: "var(--chart-2)" },
    { 칸: "psr", 이름: "PSR", 색: "var(--chart-3)" },
  ];
  function 틀({ 열쇠 = "시험" }: { 열쇠?: string }) {
    const [숨긴, 바꾸기] = use숨긴계열(열쇠);
    const { 보이는, 숨김 } = 보이는계열(셋, 숨긴);
    return (
      <>
        <p data-testid="그린것">{보이는.map((g) => g.칸).join(",")}</p>
        <계열토글 계열들={셋} 숨김={숨김} 바꾸기={바꾸기} />
      </>
    );
  }
  beforeEach(() => localStorage.clear());

  it("처음엔 다 켜져 있다 — 누르면 빠지고, 또 누르면 다시 생긴다", async () => {
    const u = userEvent.setup();
    render(<틀 />);
    const per = screen.getByRole("button", { name: "PER" });
    expect(per).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("그린것")).toHaveTextContent("per,pbr,psr");
    await u.click(per);
    expect(per).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByTestId("그린것")).toHaveTextContent("pbr,psr");
    expect(per.className).toMatch(/line-through/);
    await u.click(per);
    expect(screen.getByTestId("그린것")).toHaveTextContent("per,pbr,psr");
  });

  it("하나는 남긴다 — 마지막 하나는 누를 수 없다", async () => {
    const u = userEvent.setup();
    render(<틀 />);
    await u.click(screen.getByRole("button", { name: "PER" }));
    await u.click(screen.getByRole("button", { name: "PBR" }));
    const psr = screen.getByRole("button", { name: "PSR" });
    expect(psr).toBeDisabled();
    expect(psr).toHaveAttribute("title", "하나는 남겨 둬요");
    expect(screen.getByTestId("그린것")).toHaveTextContent("psr");
  });

  it("뺀 것은 그래프마다 이 기기에 기억한다 — 다른 그래프에는 안 번진다", async () => {
    const u = userEvent.setup();
    const { unmount } = render(<틀 열쇠="가" />);
    await u.click(screen.getByRole("button", { name: "PBR" }));
    unmount();
    const 다시 = render(<틀 열쇠="가" />);
    expect(screen.getByTestId("그린것")).toHaveTextContent("per,psr");
    다시.unmount();
    render(<틀 열쇠="나" />);
    expect(screen.getByTestId("그린것")).toHaveTextContent("per,pbr,psr");
  });

  it("기억한 것이 있는 계열을 다 가리면 다 보인다 — 빈 그래프가 되지 않게", () => {
    expect(보이는계열(셋, ["per", "pbr", "psr"]).보이는.map((g) => g.칸)).toEqual(["per", "pbr", "psr"]);
    expect(보이는계열(셋.slice(0, 1), ["per"]).보이는.map((g) => g.칸)).toEqual(["per"]);
    expect([...보이는계열(셋, ["pbr", "없는것"]).숨김]).toEqual(["pbr"]);
  });

  it("엉뚱한 값이 기억돼 있어도 다 보인다", () => {
    localStorage.setItem("내자산:숨긴계열:시험", JSON.stringify("per"));
    render(<틀 />);
    expect(screen.getByTestId("그린것")).toHaveTextContent("per,pbr,psr");
  });

  it("이름표는 손가락으로 누를 만한 크기 — 위아래 py-1.5, 줄 사이는 벌리지 않는다", () => {
    /* 예전 py-0.5 는 높이 20px 남짓이라 옆 이름표를 누르곤 했다 */
    render(<틀 />);
    for (const 단추 of screen.getAllByRole("button")) {
      expect(단추.className).toMatch(/\bpx-2\b/);
      expect(단추.className).toMatch(/\bpy-1\.5\b/);
      expect(단추.className).not.toMatch(/\bpy-0\.5\b/);
    }
    const 묶음 = screen.getByRole("group", { name: "그래프에 넣을 것" });
    expect(묶음.className).toMatch(/\bgap-y-0\b/);
  });

  it("켠 것은 색 네모, 뺀 것은 속 빈 네모", async () => {
    const u = userEvent.setup();
    render(<틀 />);
    await u.click(screen.getByRole("button", { name: "PBR" }));
    const [가, 나] = screen.getAllByTestId("토글네모");
    expect(가).toHaveStyle({ background: "var(--chart-1)" });
    expect(나.getAttribute("style") ?? "").toMatch(/inset 0 0 0 1\.5px var\(--chart-2\)/);
  });
});

describe("그래프 자리", () => {
  it("불러오는 중 — 그래프와 같은 높이(아래가 밀리지 않게), 화면 읽기에 알린다", () => {
    render(<차트자리 높이={240} />);
    const 자리 = screen.getByRole("status", { name: "그래프 불러오는 중" });
    expect(자리).toHaveStyle({ height: "240px" });
  });

  it("빈 자리 — 같은 높이에 무엇이 없는지 한 문장, 필요하면 아래 한 줄", () => {
    render(<차트빈자리 높이={180} 글="이 기간에 그릴 값이 없어요" 아래="다른 기간을 골라 보세요" />);
    expect(screen.getByText("이 기간에 그릴 값이 없어요").parentElement).toHaveStyle({ height: "180px" });
    expect(screen.getByText("다른 기간을 골라 보세요")).toBeTruthy();
  });
});

describe("그래프 틀 — 설명과 흐림", () => {
  it("설명을 주면 그림으로 읽힌다(role=img) · 흐림이면 옅게, 바쁨을 알린다", async () => {
    render(<차트틀 height={100} 설명="삼성전자 3개월 흐름 — +20.0%" 흐림>{(R) => <R.LineChart data={[]} />}</차트틀>);
    const 그림 = await screen.findByRole("img", { name: "삼성전자 3개월 흐름 — +20.0%" });
    expect(그림).toHaveAttribute("aria-busy", "true");
    expect(그림).toHaveStyle({ opacity: "0.55" });
  });

  it("설명이 없으면 그림 역할도 없다(빈 '그래픽' 한 마디를 만들지 않는다)", async () => {
    const { container } = render(<차트틀 height={100}>{(R) => <R.LineChart data={[]} />}</차트틀>);
    await vi.waitFor(() => expect(container.querySelector(".recharts-responsive-container")).not.toBeNull());
    expect(screen.queryByRole("img")).toBeNull();
  });
});

describe("긴 선 줄이기(LTTB)", () => {
  const 값 = (p: { y: number }) => p.y;

  it("상한 이하면 그대로(사본)", () => {
    const 점 = [{ y: 1 }, { y: 2 }, { y: 3 }];
    const 줄인 = 선줄이기(점, 10, 값);
    expect(줄인).toEqual(점);
    expect(줄인).not.toBe(점);
  });

  it("상한만큼만 남기고 처음·끝은 늘 남긴다 — 기간 수익이 그대로", () => {
    const 점 = Array.from({ length: 5000 }, (_, i) => ({ y: Math.sin(i / 50) * 100 + i / 10 }));
    const 줄인 = 선줄이기(점, 흐름점상한, 값);
    expect(줄인.length).toBe(흐름점상한);
    expect(줄인[0]).toBe(점[0]);
    expect(줄인[줄인.length - 1]).toBe(점[점.length - 1]);
  });

  it("하루짜리 급등·급락(꼭짓점)을 지킨다 — n 번째마다 뽑으면 사라지는 것", () => {
    const 점 = Array.from({ length: 3000 }, () => ({ y: 100 }));
    점[1234] = { y: 900 };
    점[2345] = { y: -500 };
    const 줄인 = 선줄이기(점, 300, 값);
    expect(줄인.some((p) => p.y === 900)).toBe(true);
    expect(줄인.some((p) => p.y === -500)).toBe(true);
  });

  it("차례가 그대로다(날짜 순)", () => {
    const 점 = Array.from({ length: 2000 }, (_, i) => ({ i, y: (i * 7919) % 101 }));
    const 줄인 = 선줄이기(점, 200, 값);
    for (let k = 1; k < 줄인.length; k++) expect(줄인[k].i).toBeGreaterThan(줄인[k - 1].i);
  });

  it("상한이 셋보다 작거나 숫자가 아니면 줄이지 않는다", () => {
    const 점 = Array.from({ length: 10 }, (_, i) => ({ y: i }));
    expect(선줄이기(점, 2, 값)).toHaveLength(10);
    expect(선줄이기(점, NaN, 값)).toHaveLength(10);
  });
});

describe("계열 색", () => {
  it("열 색을 차례로 — 열하나째부터는 지어내지 않고 기타(회색)", () => {
    expect(계열색).toHaveLength(10);
    expect(계열(0)).toBe("var(--chart-1)");
    expect(계열(7)).toBe("var(--chart-8)");
    expect(계열(9)).toBe("var(--chart-10)");
    expect(계열(10)).toBe(기타색);
    expect(계열(-1)).toBe(기타색);
    expect(계열(1.5)).toBe(기타색);
  });

  it("같은 것은 같은 색 — 매출은 손익·추정 모두 1번, 외국인은 1번", () => {
    expect(계열표.손익.revenue).toBe(계열표.추정.revenue_est);
    expect(계열색찾기("revenue")).toBe("var(--chart-1)");
    expect(계열색찾기("op_income")).toBe("var(--chart-2)");
    expect(계열색찾기("debt_ratio")).toBe("var(--chart-3)");
    expect(계열색찾기("free_cf")).toBe("var(--chart-4)");
    expect(계열색찾기("모르는것")).toBe("var(--chart-1)");
    expect(계열색찾기("toString")).toBe("var(--chart-1)");   // 물려받은 이름에 속지 않는다
  });

  it("한 묶음 안에서 색이 겹치지 않는다", () => {
    for (const 묶음 of Object.values(계열표) as Record<string, string>[]) {
      const 이름들 = Object.keys(묶음).filter((k) => k !== "eps_est");
      const 색들 = 이름들.map((k) => 묶음[k]);
      expect(new Set(색들).size, Object.keys(묶음).join(",")).toBe(색들.length);
    }
  });
});

describe("원 조각 — 열 + 기타(사용자: \"원그래프 상위 10종목 까지는 나오도록 해주고 그 후에 기타로\")", () => {
  const 조각 = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `종목${i + 1}`, value: (n - i) * 10 }));

  it("열 개까지는 그대로(큰 차례) — 하나 남는 것을 '기타 1개' 로 묶지 않는다", () => {
    expect(원조각접기(조각(10))).toHaveLength(10);
    expect(원조각접기(조각(10)).map((x) => x.name)).toEqual(조각(10).map((x) => x.name));
    expect(원조각접기(조각(10)).some((x) => "묶음" in x)).toBe(false);
    expect(원조각접기([{ name: "작은", value: 1 }, { name: "큰", value: 9 }]).map((x) => x.name)).toEqual(["큰", "작은"]);
  });

  it("열하나 이상이면 큰 열 + 기타(합과 개수) — 계열 색 열을 다 쓴다", () => {
    /* 예전엔 일곱·여덟 + 기타라 한 조각을 더 회색에 묻었다
       (사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아") */
    expect(원조각최대).toBe(계열색.length);
    expect(원조각최대).toBe(10);
    const 접은 = 원조각접기(조각(14));
    expect(접은).toHaveLength(원조각최대 + 1);
    const 기타 = 접은[접은.length - 1] as { name: string; value: number; 묶음: number };
    expect(기타.name).toBe("기타");
    expect(기타.묶음).toBe(4);
    expect(기타.value).toBe(40 + 30 + 20 + 10);
    expect(원색(기타, 10)).toBe(기타색);
    expect(원색(접은[0], 0)).toBe("var(--chart-1)");
    expect(원색(접은[9], 9)).toBe("var(--chart-10)");
  });

  it("열하나면 열 + '기타 1개' — 열하나째 색은 없다(지어내면 색맹 검사를 못 지킨다)", () => {
    const 접은 = 원조각접기(조각(11));
    expect(접은).toHaveLength(11);
    expect(접은[10]).toMatchObject({ name: "기타", 묶음: 1, value: 10 });
  });

  it("0·음수·숫자 아닌 값은 뺀다(빈 조각은 선 하나로 남아 헷갈린다)", () => {
    expect(원조각접기([{ name: "a", value: 0 }, { name: "b", value: -3 }, { name: "c", value: NaN }, { name: "d", value: 2 }])
      .map((x) => x.name)).toEqual(["d"]);
  });

  it("목록 색(조각색)이 원과 같다 — 열하나 이상이면 열하나째부터 회색", () => {
    expect(조각색(8, 12)).toBe("var(--chart-9)");
    expect(조각색(9, 12)).toBe("var(--chart-10)");
    expect(조각색(10, 12)).toBe(기타색);
    expect(조각색(10, 11)).toBe(기타색);
    expect(조각색(9, 10)).toBe("var(--chart-10)");
    // 카드의 작은 원(최대 다섯)은 여섯까지 다 제 색
    expect(조각색(5, 6, 5)).toBe("var(--chart-6)");
    expect(조각색(5, 7, 5)).toBe(기타색);
  });
});

describe("금액 눈금", () => {
  it("원화 — 조·억·만, 열 아래는 소수 한 자리(0.5조 간격이 '1조·2조·2조' 로 겹치지 않게)", () => {
    expect(돈눈금(1.5e12, true)).toBe("1.5조");
    expect(돈눈금(2e12, true)).toBe("2조");
    expect(돈눈금(15e12, true)).toBe("15조");
    expect(돈눈금(5e11, true)).toBe("5000억");
    expect(돈눈금(-3e8, true)).toBe("-3억");
    expect(돈눈금(25000, true)).toBe("2.5만");
    expect(돈눈금(0, true)).toBe("0");
  });

  it("달러 — B·M·K", () => {
    expect(돈눈금(1.2e11, false)).toBe("120B");
    expect(돈눈금(2.5e9, false)).toBe("2.5B");
    expect(돈눈금(3e6, false)).toBe("3M");
    expect(돈눈금(1500, false)).toBe("1.5K");
    expect(돈눈금(12.345, false)).toBe("12.35");
  });

  it("숫자가 아니면 빈 글", () => {
    expect(돈눈금(NaN, true)).toBe("");
    expect(돈눈금(Infinity, false)).toBe("");
  });
});

describe("막대·격자 모양", () => {
  it("막대 굵기 40px 이하 · 끝만 4px 둥글게 · 움직임 없음 · 이웃 막대 사이 2px · 묶음 여백 14%", () => {
    /* 24px 는 PC 에서 실처럼 가늘었다(사용자: "재무제표 그래프가 얇은 거 같아 좀 더 두껍게") */
    expect(막대).toEqual({ radius: [4, 4, 0, 0], maxBarSize: 40, isAnimationActive: false });
    expect(막대묶음).toEqual({ barGap: 2, barCategoryGap: "14%" });
  });

  it("격자는 가로 실선만(점선은 기준선처럼 읽혔다)", () => {
    expect(격자).toEqual({ stroke: "var(--border-default)", strokeOpacity: 0.6, vertical: false });
    expect("strokeDasharray" in 격자).toBe(false);
  });
});
