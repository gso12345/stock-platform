/**
 * 모든 그래프가 함께 쓰는 바탕 — 기간칩 · 그래프 자리 · 긴 선 줄이기 · 계열 색 · 원 조각 · 금액 눈금 · 그래프 틀.
 *
 * (사용자: "차트부분 통일해주고 편의성, 디자인뿐만아니라 모든 요소에서 개선해줘")
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import 기간칩 from "../기간칩";
import { 차트자리, 차트빈자리 } from "../차트상태";
import 차트틀 from "../ChartFrame";
import { 선줄이기, 흐름점상한 } from "@/utils/선줄이기";
import {
  계열, 계열색, 기타색, 계열표, 계열색찾기, 원조각접기, 원색, 조각색, 원조각최대, 돈눈금, 막대, 막대묶음, 격자,
} from "@/utils/chartTheme";

describe("기간칩 — 모든 그래프의 기간·보기 고르기", () => {
  const 항목 = [{ id: "1개월", label: "1개월" }, { id: "3개월", label: "3개월" }, { id: "1년", label: "1년" }];

  function 그리기(처음 = "3개월", 덧: Partial<React.ComponentProps<typeof 기간칩<string>>> = {}) {
    const 바뀜 = vi.fn();
    function 틀() {
      const [값, set값] = useState(처음);
      return <기간칩 이름="기간" 항목={항목} 값={값} 바꾸기={(v) => { 바뀜(v); set값(v); }} {...덧} />;
    }
    render(<틀 />);
    return 바뀜;
  }

  it("묶음에 이름, 고른 것만 눌림 — 화면 읽기가 '기간, 단추 묶음' 으로 읽는다", () => {
    그리기();
    const 묶음 = screen.getByRole("group", { name: "기간" });
    expect(within(묶음).getByRole("button", { name: "3개월" })).toHaveAttribute("aria-pressed", "true");
    expect(within(묶음).getByRole("button", { name: "1개월" })).toHaveAttribute("aria-pressed", "false");
  });

  it("탭 한 번에 묶음 하나 — 고른 단추만 탭 차례", () => {
    그리기();
    const 단추들 = screen.getAllByRole("button");
    expect(단추들.map((b) => b.getAttribute("tabindex"))).toEqual(["-1", "0", "-1"]);
  });

  it("고른 값이 목록에 없으면 첫 단추가 탭 차례 — 키보드로 못 들어가는 묶음이 되지 않게", () => {
    그리기("없는값");
    expect(screen.getAllByRole("button").map((b) => b.getAttribute("tabindex"))).toEqual(["0", "-1", "-1"]);
  });

  it("화살표로 옆을 고르고 초점도 옮긴다 — 끝에서 처음으로 돈다 · Home/End", async () => {
    const u = userEvent.setup();
    const 바뀜 = 그리기();
    screen.getByRole("button", { name: "3개월" }).focus();
    await u.keyboard("{ArrowRight}");
    expect(바뀜).toHaveBeenLastCalledWith("1년");
    expect(screen.getByRole("button", { name: "1년" })).toHaveFocus();
    await u.keyboard("{ArrowRight}");
    expect(바뀜).toHaveBeenLastCalledWith("1개월");
    await u.keyboard("{End}");
    expect(바뀜).toHaveBeenLastCalledWith("1년");
    await u.keyboard("{Home}");
    expect(바뀜).toHaveBeenLastCalledWith("1개월");
    await u.keyboard("{ArrowLeft}");
    expect(바뀜).toHaveBeenLastCalledWith("1년");
  });

  it("누르면 고른다 · 아이콘만 있는 칩은 이름으로 읽힌다", async () => {
    const 바뀜 = vi.fn();
    render(<기간칩 이름="모양" 값="a" 바꾸기={바뀜} 항목={[
      { id: "a", label: null, 이름: "원그래프로 보기", 아이콘: <svg /> },
      { id: "b", label: null, 이름: "지도로 보기", 아이콘: <svg /> },
    ]} />);
    await userEvent.click(screen.getByRole("button", { name: "지도로 보기" }));
    expect(바뀜).toHaveBeenCalledWith("b");
  });

  it("넘치면 옆으로 밀린다(기본) · 줄바꿈을 주면 다음 줄로", () => {
    const { unmount } = render(<기간칩 이름="가" 항목={항목} 값="1년" 바꾸기={() => {}} />);
    expect(screen.getByRole("group").className).toMatch(/overflow-x-auto/);
    unmount();
    render(<기간칩 이름="나" 항목={항목} 값="1년" 바꾸기={() => {}} 줄바꿈 />);
    expect(screen.getByRole("group").className).toMatch(/flex-wrap/);
    expect(screen.getByRole("group").className).not.toMatch(/overflow-x-auto/);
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
  it("여덟 색을 차례로 — 아홉째부터는 지어내지 않고 기타(회색)", () => {
    expect(계열색).toHaveLength(8);
    expect(계열(0)).toBe("var(--chart-1)");
    expect(계열(7)).toBe("var(--chart-8)");
    expect(계열(8)).toBe(기타색);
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

describe("원 조각 — 일곱 + 기타", () => {
  const 조각 = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `종목${i + 1}`, value: (n - i) * 10 }));

  it("여덟 개까지는 그대로(큰 차례) — 하나 남는 것을 '기타 1개' 로 묶지 않는다", () => {
    expect(원조각접기(조각(8))).toHaveLength(8);
    expect(원조각접기(조각(8)).map((x) => x.name)).toEqual(조각(8).map((x) => x.name));
    expect(원조각접기(조각(8)).some((x) => "묶음" in x)).toBe(false);
    expect(원조각접기([{ name: "작은", value: 1 }, { name: "큰", value: 9 }]).map((x) => x.name)).toEqual(["큰", "작은"]);
  });

  it("아홉 이상이면 큰 일곱 + 기타(합과 개수)", () => {
    const 접은 = 원조각접기(조각(12));
    expect(접은).toHaveLength(원조각최대 + 1);
    const 기타 = 접은[접은.length - 1] as { name: string; value: number; 묶음: number };
    expect(기타.name).toBe("기타");
    expect(기타.묶음).toBe(5);
    expect(기타.value).toBe(50 + 40 + 30 + 20 + 10);
    expect(원색(기타, 7)).toBe(기타색);
    expect(원색(접은[0], 0)).toBe("var(--chart-1)");
  });

  it("0·음수·숫자 아닌 값은 뺀다(빈 조각은 선 하나로 남아 헷갈린다)", () => {
    expect(원조각접기([{ name: "a", value: 0 }, { name: "b", value: -3 }, { name: "c", value: NaN }, { name: "d", value: 2 }])
      .map((x) => x.name)).toEqual(["d"]);
  });

  it("목록 색(조각색)이 원과 같다 — 아홉 이상이면 여덟째부터 회색", () => {
    expect(조각색(6, 12)).toBe("var(--chart-7)");
    expect(조각색(7, 12)).toBe(기타색);
    expect(조각색(7, 8)).toBe("var(--chart-8)");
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
  it("막대 굵기 24px 이하 · 끝만 4px 둥글게 · 움직임 없음 · 이웃 막대 사이 2px", () => {
    expect(막대).toEqual({ radius: [4, 4, 0, 0], maxBarSize: 24, isAnimationActive: false });
    expect(막대묶음.barGap).toBe(2);
  });

  it("격자는 가로 실선만(점선은 기준선처럼 읽혔다)", () => {
    expect(격자).toEqual({ stroke: "var(--border-default)", strokeOpacity: 0.6, vertical: false });
    expect("strokeDasharray" in 격자).toBe(false);
  });
});
