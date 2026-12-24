/**
 * 비중 원그래프 — 내 자산 '비중' 과 같은 규칙을 ETF 보유비중 · 투자 대가 · 자산배분 전략이 같이 쓴다.
 * 사용자: "원그래프 추가하고 다른 메뉴와 통일된 그래프로 추가해줘".
 *   1) 열까지는 다 제 색, 열하나 이상이면 열 + 기타(회색) — 원조각접기와 같은 규칙, 색은 계열 색 차례
 *      (사용자: "원그래프 상위 10종목 까지는 나오도록 해주고 그 후에 기타로 표시해줘")
 *   2) 목록에 없는 나머지(ETF 의 남은 479종목)는 기타에 들고, 기타는 몇 개를 묶었는지 단다
 *   3) 옆 목록의 줄 하나가 조각 하나 — 제 색을 받은 조각 + '그 밖 N개'(= 원의 기타)
 *   4) 작은 원(카드 귀퉁이)은 그래프 묶음 없이 SVG — 한 조각이 다 차도 그려진다
 */
import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import 비중원그래프, { 비중접기, 비중목록, 작은비중원, 작은비중, 조각길, 그밖글, 처음기준, 기타몫 } from "@/components/chart/WeightDonut";
import { 계열, 기타색 } from "@/utils/chartTheme";

const 조각 = (name: string, value: number) => ({ name, value });

describe("비중접기 — 내 자산 원과 같은 규칙", () => {
  it("여덟까지는 다 제 색(큰 차례) — 0·음수·숫자 아닌 것은 뺀다", () => {
    const 접은 = 비중접기([조각("b", 2), 조각("a", 5), 조각("영", 0), 조각("음", -1), 조각("x", NaN)]);
    expect(접은.차례.map((x) => x.name)).toEqual(["a", "b"]);
    expect(접은.조각.map((x) => [x.name, x.색])).toEqual([["a", 계열(0)], ["b", 계열(1)]]);
    expect(접은.합).toBe(7);
    expect(접은.색칠수).toBe(2);
  });

  it("열이면 열 다 제 색 — 하나 남는 것을 '기타 1개' 로 묶지 않는다", () => {
    const 접은 = 비중접기(Array.from({ length: 10 }, (_, i) => 조각(`s${i}`, 12 - i)));
    expect(접은.조각).toHaveLength(10);
    expect(접은.조각.every((x) => x.색 !== 기타색)).toBe(true);
  });

  it("열하나 이상이면 상위 열 + 기타(회색, 묶인 개수) — 계열 색 열을 다 쓴다", () => {
    const 접은 = 비중접기(Array.from({ length: 14 }, (_, i) => 조각(`s${i}`, 20 - i)));
    expect(접은.조각).toHaveLength(11);
    expect(접은.조각[10]).toMatchObject({ name: "기타", 묶음: 4, 색: 기타색 });
    expect(접은.조각[10].value).toBe(10 + 9 + 8 + 7);
    expect(접은.색(9)).toBe(계열(9));
    expect(접은.색(10)).toBe(기타색);
  });

  it("열하나면 열 + 기타 1개 — 열하나째 색은 없다", () => {
    const 접은 = 비중접기(Array.from({ length: 11 }, (_, i) => 조각(`s${i}`, 12 - i)));
    expect(접은.색칠수).toBe(10);
    expect(접은.조각[10]).toMatchObject({ name: "기타", 묶음: 1, value: 2, 색: 기타색 });
  });

  it("카드의 작은 원(최대 다섯)은 여섯까지 다 제 색 — 하나 남는 것을 '기타 1개' 로 묶지 않는다", () => {
    expect(비중접기(Array.from({ length: 6 }, (_, i) => 조각(`s${i}`, 10 - i)), null, 5).색칠수).toBe(6);
    expect(비중접기(Array.from({ length: 7 }, (_, i) => 조각(`s${i}`, 10 - i)), null, 5).색칠수).toBe(5);
  });

  it("목록에 없는 나머지는 기타에 든다 — 개수까지(ETF 상위 25개 + 남은 479종목)", () => {
    const 접은 = 비중접기([조각("엔비디아", 7), 조각("애플", 6)], { value: 87, 개수: 479 });
    expect(접은.조각.map((x) => x.name)).toEqual(["엔비디아", "애플", "기타"]);
    expect(접은.조각[2]).toMatchObject({ value: 87, 묶음: 479, 색: 기타색 });
    expect(접은.합).toBe(100);
  });

  it("나머지가 있으면 열하나째부터 기타 — 기타 조각이 어차피 생기므로", () => {
    const 접은 = 비중접기(Array.from({ length: 11 }, (_, i) => 조각(`s${i}`, 12 - i)), { value: 5 });
    expect(접은.색칠수).toBe(10);
    expect(접은.조각[10]).toMatchObject({ name: "기타", value: 2 + 5, 묶음: 1 });
  });
});

describe("비중목록 — 줄 하나가 조각 하나", () => {
  function 그리기(접은: ReturnType<typeof 비중접기>, 덧: Partial<Parameters<typeof 비중목록>[0]> = {}) {
    return render(<MemoryRouter><비중목록 접은={접은} 이름="종목별 비중" {...덧} /></MemoryRouter>);
  }

  it("제 색을 받은 조각 + '그 밖 N종목'(= 원의 기타) — 몫은 나머지까지 더한 합으로", () => {
    그리기(비중접기([조각("엔비디아", 7), 조각("애플", 6)], { value: 87, 개수: 479 }), { 단위: "종목" });
    const 줄들 = within(screen.getByRole("list", { name: "종목별 비중 목록" })).getAllByRole("listitem");
    expect(줄들.map((x) => x.textContent)).toEqual(["엔비디아7.0%", "애플6.0%", "그 밖 479종목87.0%"]);
    const 점들 = screen.getAllByTestId("비중점").map((x) => x.getAttribute("style"));
    expect(점들[0]).toContain(계열(0));
    expect(점들[2]).toContain(기타색);
  });

  it("나머지가 몇 개인지 모르면 '그 밖' 에 개수를 달지 않는다 — 접힌 줄만 세면 틀린 수가 된다", () => {
    /* 사용자: "QQQ종목상세탭 기타에 종목이 더 많은텐데 3종목이라고 나와" — 상위 10종목만 오는데, 접힌 3줄만 셌다 */
    const 접은 = 비중접기(Array.from({ length: 10 }, (_, i) => 조각(`s${i}`, 8 - i * 0.5)), { value: 54, 개수모름: true });
    expect(접은.개수모름).toBe(true);
    const 기타 = 접은.조각[접은.조각.length - 1];
    expect(기타).toMatchObject({ name: "기타" });
    expect(기타).not.toHaveProperty("묶음");          // 툴팁에도 '(3개)' 를 달지 않는다
    그리기(접은, { 단위: "종목" });
    const 줄들 = screen.getAllByRole("listitem");
    expect(줄들[줄들.length - 1].textContent).toMatch(/^그 밖\d/);
    expect(screen.queryByText(/그 밖 \d/)).toBeNull();
  });

  it("그밖글 — 개수를 알면 개수, 모르거나 0 이면 '그 밖' 만", () => {
    expect(그밖글(501, "종목")).toBe("그 밖 501종목");
    expect(그밖글(1234, "개")).toBe("그 밖 1,234개");
    expect(그밖글(3, "종목", true)).toBe("그 밖");
    expect(그밖글(0, "종목")).toBe("그 밖");
  });

  it("열 다 제 색이면 열 줄 다 — 아홉만 적고 열째를 '그 밖' 으로 돌리지 않는다", () => {
    그리기(비중접기(Array.from({ length: 10 }, (_, i) => 조각(`s${i}`, 12 - i))));
    expect(screen.getAllByRole("listitem")).toHaveLength(10);
    expect(screen.queryByText(/그 밖/)).toBeNull();
  });

  it("목록최대를 늘리면 기타로 접힌 것도 회색 점으로 하나씩(섹터처럼 열 남짓일 때)", () => {
    그리기(비중접기(Array.from({ length: 12 }, (_, i) => 조각(`업종${i}`, 20 - i))), { 목록최대: 14 });
    expect(screen.getAllByRole("listitem")).toHaveLength(12);
    expect(screen.getAllByTestId("비중점")[9].getAttribute("style")).toContain(계열(9));
    expect(screen.getAllByTestId("비중점")[10].getAttribute("style")).toContain(기타색);
  });

  it("뜻이 있는 나머지는 제 이름으로 끝줄('기타(분류 없음)')", () => {
    그리기(비중접기([조각("기술", 60), 조각("금융", 35)], { value: 5, 이름: "기타(분류 없음)" }));
    const 줄들 = screen.getAllByRole("listitem");
    expect(줄들[줄들.length - 1]).toHaveTextContent("기타(분류 없음)5.0%");
  });

  it("주소가 있으면 링크, 티커는 이름 옆에 흐리게 · 값 칸은 값글이 있을 때만", () => {
    그리기(비중접기([{ name: "애플", value: 75.9e9, 덧: "AAPL", 주소: "/stocks/US/AAPL" }]), {
      값글: (v) => `$${(v / 1e9).toFixed(1)}B`,
    });
    expect(screen.getByRole("link", { name: "애플 AAPL" })).toHaveAttribute("href", "/stocks/US/AAPL");
    expect(screen.getByText("$75.9B")).toBeInTheDocument();
  });
});

describe("비중원그래프 — 카드", () => {
  it("기준이 여럿이면 밑줄 단추로 고른다(눌린 것은 aria-pressed) · 그릴 것 없는 기준은 단추도 없다", async () => {
    render(
      <MemoryRouter>
        <비중원그래프 제목글="구성 비중" 보기들={[
          { id: "a", label: "종목별", 조각들: [조각("애플", 3), 조각("구글", 1)] },
          { id: "b", label: "업종별", 조각들: [조각("기술", 1)] },
          { id: "c", label: "빈것", 조각들: [조각("없음", 0)] },
        ]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { level: 2, name: "구성 비중" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "종목별" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByRole("button", { name: "빈것" })).toBeNull();
    expect(screen.getByText("75.0%")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "업종별" }));
    expect(screen.getByRole("button", { name: "업종별" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("list", { name: "업종별 비중 목록" })).toHaveTextContent("기술100.0%");
  });

  it("처음에는 회색 기타가 절반을 넘지 않는 기준 — 1,900종목 대가는 업종별, 몇 종목에 몰린 대가는 종목별", async () => {
    /* 사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아" — 종목별 원의 90%가 회색 기타였다 */
    const 많은종목 = Array.from({ length: 40 }, (_, i) => 조각(`종목${i}`, 1));
    const 업종 = [조각("기술", 25), 조각("경기소비재", 20), 조각("산업재", 15), 조각("헬스케어", 11)];
    render(
      <MemoryRouter>
        <비중원그래프 보기들={[
          { id: "a", label: "종목별", 조각들: 많은종목, 남은것: { value: 60, 개수: 1876 } },
          { id: "b", label: "업종별", 조각들: 업종, 남은것: { value: 29, 이름: "기타(분류 없음)" } },
        ]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: "업종별" })).toHaveAttribute("aria-pressed", "true");
    // 고르면 그대로 — 다시 종목별로 갈 수 있다
    await userEvent.click(screen.getByRole("button", { name: "종목별" }));
    expect(screen.getByRole("button", { name: "종목별" })).toHaveAttribute("aria-pressed", "true");
  });

  it("몇 종목에 몰려 있으면 처음은 종목별 그대로 · 둘 다 기타가 크면 첫 기준", () => {
    const 몰린 = [조각("애플", 40), 조각("은행", 30), 조각("콜라", 10), 조각("석유", 5)];
    expect(처음기준([
      { id: "a", label: "종목별", 조각들: 몰린, 남은것: { value: 15, 개수: 26 } },
      { id: "b", label: "업종별", 조각들: [조각("기술", 50), 조각("금융", 50)] },
    ])?.id).toBe("a");
    expect(처음기준([
      { id: "a", label: "구성 종목", 조각들: [조각("엔비디아", 9), 조각("애플", 8)], 남은것: { value: 83, 개수모름: true } },
      { id: "b", label: "섹터", 조각들: [조각("기술", 30)], 남은것: { value: 70, 이름: "나머지 종목" } },
    ])?.id).toBe("a");
    expect(기타몫(비중접기([조각("a", 1)], { value: 3 }))).toBe(0.75);
    expect(기타몫(비중접기([조각("a", 1)]))).toBe(0);
  });

  it("그릴 비중이 하나도 없으면 카드를 그리지 않는다", () => {
    const { container } = render(<MemoryRouter><비중원그래프 보기들={[{ id: "a", label: "종목별", 조각들: [] }]} /></MemoryRouter>);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("작은 원 — 카드 귀퉁이(SVG)", () => {
  it("조각마다 길 하나, 색은 큰 원과 같다 · 화면 읽기에는 한 문장", () => {
    render(<작은비중원 접은={비중접기([조각("SPY", 60), 조각("TLT", 40)])} 설명="자산 비중 — SPY 60%, TLT 40%" />);
    const 그림 = screen.getByRole("img", { name: "자산 비중 — SPY 60%, TLT 40%" });
    const 길들 = 그림.querySelectorAll("path");
    expect(길들).toHaveLength(2);
    expect(길들[0].getAttribute("fill")).toBe(계열(0));
    expect(길들[1].getAttribute("fill")).toBe(계열(1));
  });

  it("큰 원(recharts)과 같은 차례 — 3시에서 시작해 반시계 방향으로 쌓는다", () => {
    // 첫 4분의 1 조각: 3시(55,28)에서 반시계(sweep 0)로 12시(28,1)까지 → 안쪽은 되돌아(sweep 1)
    expect(조각길(28, 28, 27, 12, 0, 90)).toBe("M55 28 A27 27 0 0 0 28 1 L28 16 A12 12 0 0 1 40 28 Z");
    // 둘째 조각은 12시에서 9시 쪽(왼쪽 위)으로 — 예전(12시에서 시계)엔 오른쪽 아래로 갔다
    const 둘째 = 조각길(28, 28, 27, 12, 90, 180);
    expect(둘째.startsWith("M28 1 ")).toBe(true);
    expect(둘째).toContain(" 1 28 L");                          // 9시(1,28)에서 끝난다
  });

  it("한 조각이 다 차도(100%) 그려진다 — 시작과 끝이 같은 호는 SVG 가 안 그린다", () => {
    const 길 = 조각길(28, 28, 27, 12, 0, 360);
    expect(길.match(/M/g)).toHaveLength(2);           // 두 반쪽
    render(<작은비중원 접은={비중접기([조각("SPY", 1)])} 설명="SPY 100%" />);
    expect(screen.getByRole("img", { name: "SPY 100%" }).querySelector("path")?.getAttribute("d")).toContain("A27 27");
  });

  it("그릴 것이 없으면 아무것도 없다", () => {
    const { container } = render(<작은비중원 접은={비중접기([])} 설명="없음" />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("작은비중 — 카드 속 작은 원 + 짧은 목록(자산배분 전략 · 투자 대가 카드)", () => {
  it("줄 하나가 조각 하나 — 넷까지 접으면 넷은 제 색 점, 나머지는 회색 점의 '그 밖 N개'", () => {
    const 접은 = 비중접기([조각("e", 6), 조각("a", 30), 조각("b", 25), 조각("c", 20), 조각("d", 15), 조각("f", 4)], null, 4);
    render(<작은비중 접은={접은} 이름="자산 비중" />);
    const 목록 = screen.getByRole("list", { name: "자산 비중 목록" });
    const 줄들 = within(목록).getAllByRole("listitem");
    expect(줄들.map((x) => x.textContent)).toEqual(
      ["a30.0%", "b25.0%", "c20.0%", "d15.0%", "그 밖 2개10.0%"]);   // 큰 차례 · e 6 + f 4
    const 점들 = within(목록).getAllByTestId("비중점");
    expect(점들.map((x) => x.style.background)).toEqual([계열(0), 계열(1), 계열(2), 계열(3), 기타색]);
    // 원도 같은 다섯 조각 — 넷 + 회색
    const 원 = screen.getByRole("img", { name: /^자산 비중 원 그래프 — a 30.0%, b 25.0%, c 20.0%, d 15.0%, 그 밖 2개 10.0%$/ });
    expect([...원.querySelectorAll("path")].map((p) => p.getAttribute("fill")))
      .toEqual([계열(0), 계열(1), 계열(2), 계열(3), 기타색]);
  });

  it("다섯이면 다섯 다 제 색 — 하나 남는 것을 '그 밖 1개' 로 묶지 않는다", () => {
    render(<작은비중 접은={비중접기(["a", "b", "c", "d", "e"].map((n) => 조각(n, 20)), null, 4)} 이름="자산 비중" />);
    expect(screen.getAllByTestId("비중점")).toHaveLength(5);
    expect(screen.queryByText(/그 밖/)).toBeNull();
  });

  it("값이 이미 몫(%)이면 그대로 적는다 · 나머지와 개수 · 몫 앞에 붙일 것(신규)", () => {
    const 접은 = 비중접기(
      [{ name: "애플", 덧: "AAPL", value: 24.95, 새것: false }, { name: "옥시덴털", 덧: "OXY", value: 4.82, 새것: true }],
      { value: 100 - 24.95 - 4.82, 개수: 28 }, 5);
    render(<작은비중 접은={접은} 이름="보유 비중" 값이몫 단위="종목" 몫글={(v) => `${v.toFixed(2)}%`}
                   줄끝={(x) => (x.새것 ? <span>신규</span> : null)} />);
    expect(screen.getByText("24.95%")).toBeInTheDocument();         // 다시 나눠 24.949999… 로 흔들리지 않는다
    expect(screen.getByText("그 밖 28종목")).toBeInTheDocument();
    expect(screen.getByText("70.23%")).toBeInTheDocument();
    expect(within(screen.getByText("옥시덴털").closest("li")!).getByText("신규")).toBeInTheDocument();
    expect(screen.getByText("AAPL")).toHaveClass("text-2xs");       // 티커는 이름 옆에 흐리게
  });

  it("카드 전체가 링크면 원은 화면 읽기에서 뺀다 — 목록 글이 이미 링크 이름으로 읽힌다", () => {
    const { container } = render(<작은비중 접은={비중접기([조각("SPY", 60), 조각("TLT", 40)])} 이름="자산 비중" 링크안 />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    expect(screen.queryByRole("list", { name: /목록/ })).toBeNull();
  });

  it("그릴 것이 없으면 아무것도 없다", () => {
    const { container } = render(<작은비중 접은={비중접기([조각("영", 0)])} 이름="자산 비중" />);
    expect(container).toBeEmptyDOMElement();
  });
});
