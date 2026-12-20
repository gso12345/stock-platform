/**
 * 퀀트 점수 화면.
 *
 * ── 무엇이 문제였나 ──
 *
 * 숫자가 글자로만 놓여 있었다. "78 / 100  B" — 값은 다 있는데 그게
 * 좋은 건지 나쁜 건지 한눈에 안 들어온다. 78이 100 중에 어디쯤인지
 * 알려면 머릿속에서 자를 대야 한다.
 *
 * 팩터 막대는 **늘 파랑**이었다. 20점짜리와 90점짜리가 같은 색으로
 * 그려졌다는 뜻이다 — 바로 옆 숫자는 색이 갈리는데 막대만 안 갈려서,
 * 같은 값을 두 규칙으로 칠하고 있었다.
 *
 * 그리고 '어디가 좋고 어디가 나쁜가' 를 다섯 칸을 눈으로 훑어 비교해야
 * 했다. 그건 화면이 할 일이다.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import QuantScoreView, { 강점약점, 게이지길이, 점수색값, 순위줄 } from "@/components/stock/QuantScoreView";
import { scoreColor, gradeColor } from "@/utils/quant";
import type { QuantFactor, QuantScoreResult } from "@/api/stocks";

const 지표 = (key: string, value: number | null, score: number | null) =>
  ({ key, label: key, value, score, unit: "%", direction: "high" as const });

const 팩터 = (key: string, label: string, score: number | null, weight = 20): QuantFactor =>
  ({ key: key as QuantFactor["key"], label, weight, score,
     metrics: [지표(`${key}1`, 12, score), 지표(`${key}2`, null, null)] });

const 점수 = (덮: Partial<QuantScoreResult> = {}): QuantScoreResult => ({
  total_score: 78, grade: "B",
  factors: [
    팩터("value", "가치", 55), 팩터("growth", "성장", 31),
    팩터("profit", "수익성", 92), 팩터("safety", "안정성", 70),
    팩터("momentum", "모멘텀", 44),
  ],
  weights: {} as never, enabled_metrics: {} as never,
  ...덮,
});

const 그리기 = (덮: Partial<React.ComponentProps<typeof QuantScoreView>> = {}) =>
  render(<QuantScoreView quantScore={점수()} 받는중={false} 모으는중={false}
                         설정버튼={<button>기준 수정</button>} 설정패널={null} {...덮} />);

describe("점수색값", () => {
  it("막대·게이지는 파랑 한 색의 진하기, 약한 것만 주황 — 경계는 60·40", () => {
    /* 사용자: "퀀트점수 색깔 별로야 바꿔줘" — 예전엔 좋음·주의(초록·호박)라 신호등 같았다 */
    expect(점수색값(100)).toBe("var(--score-hi)");
    expect(점수색값(60)).toBe("var(--score-hi)");
    expect(점수색값(59)).toBe("var(--score-mid)");
    expect(점수색값(40)).toBe("var(--score-mid)");
    expect(점수색값(39)).toBe("var(--score-lo)");
    expect(점수색값(0)).toBe("var(--score-lo)");
  });

  it("글자와 막대의 경계가 같다 — 주황 막대면 글자도 주황, 아니면 글자는 글자색", () => {
    /* 경계가 어긋나면 같은 점수가 글자와 막대에서 다른 말을 한다 */
    for (const s of [0, 39, 40, 59, 60, 100]) {
      const 약함 = 점수색값(s) === "var(--score-lo)";
      expect(scoreColor(s) === "text-score-lo-ink").toBe(약함);
    }
    expect(scoreColor(60)).toBe("text-text-primary");
    expect(scoreColor(59)).toBe("text-text-secondary");
  });

  it("숫자는 파랑으로 칠하지 않는다 — 빨강/파랑 설정에서 '내림' 으로 읽힌다", () => {
    /* 빨강=오름 설정에서 낮은 점수의 빨간 막대가 '올랐다' 로 읽혔다. 파랑 숫자는 '내렸다' 로 읽힌다 */
    for (const s of [0, 39, 40, 59, 60, 100]) {
      expect(scoreColor(s)).not.toMatch(/accent-(green|red|blue|yellow)|score-hi/);
      expect(점수색값(s)).not.toMatch(/^#/);
      expect(점수색값(s)).not.toMatch(/good|warn|accent/);
    }
  });

  it("값이 없으면 흐린 색", () => {
    expect(점수색값(null)).toBe("var(--text-dim)");
    expect(scoreColor(null)).toBe("text-text-muted");
  });
});

describe("등급 색", () => {
  it("S 보라 · A/B 파랑 · C 가운데 · D/F 주황", () => {
    expect(gradeColor("S")).toBe("text-accent-purple");
    expect(gradeColor("A")).toBe("text-score-hi-ink");
    expect(gradeColor("B")).toBe("text-score-hi-ink");
    expect(gradeColor("C")).toBe("text-text-secondary");
    expect(gradeColor("D")).toBe("text-score-lo-ink");
    expect(gradeColor("F")).toBe("text-score-lo-ink");
    expect(gradeColor(null)).toBe("text-text-muted");
  });
});

describe("게이지길이", () => {
  const R = 56;
  it("0점이면 0, 100점이면 반원 전체", () => {
    expect(게이지길이(0, R)).toBe(0);
    expect(게이지길이(100, R)).toBeCloseTo(Math.PI * R);
  });

  it("절반이면 절반", () => {
    expect(게이지길이(50, R)).toBeCloseTo(Math.PI * R / 2);
  });

  it("범위를 벗어난 값은 가둔다", () => {
    /* 서버가 101 을 주면 호가 반원을 넘어 반대쪽으로 그려진다 */
    expect(게이지길이(150, R)).toBeCloseTo(Math.PI * R);
    expect(게이지길이(-10, R)).toBe(0);
  });

  it("점수가 없으면 안 그린다", () => {
    /* 0 으로 그리면 '0점' 과 구분이 안 된다 */
    expect(게이지길이(null, R)).toBeNull();
  });
});

describe("강점약점", () => {
  it("제일 높은 것과 낮은 것을 뽑는다", () => {
    const { 강점, 약점 } = 강점약점(점수().factors);
    expect(강점?.label).toBe("수익성");
    expect(약점?.label).toBe("성장");
  });

  it("점수가 없는 팩터는 안 센다", () => {
    /* '데이터가 없어서 0' 을 약점이라고 하면 거짓말이다 */
    const { 약점 } = 강점약점([팩터("a", "가치", 55), 팩터("b", "성장", null), 팩터("c", "수익성", 92)]);
    expect(약점?.label).toBe("가치");
  });

  it("다 똑같으면 강점도 약점도 아니다", () => {
    /* '수익성이 강점(50점)' 인데 나머지도 전부 50점이면 뜻이 없다 */
    const { 강점, 약점 } = 강점약점([팩터("a", "가치", 50), 팩터("b", "성장", 50)]);
    expect(강점).toBeNull();
    expect(약점).toBeNull();
  });

  it("잰 것이 하나뿐이면 비교할 것이 없다", () => {
    const { 강점 } = 강점약점([팩터("a", "가치", 50), 팩터("b", "성장", null)]);
    expect(강점).toBeNull();
  });

  it("빈 목록에도 안 터진다", () => {
    expect(강점약점([]).강점).toBeNull();
    expect(강점약점(undefined).강점).toBeNull();
  });
});

describe("화면", () => {
  it("점수와 등급을 크게 보여 준다", () => {
    그리기();
    expect(screen.getByText("78")).toBeInTheDocument();
    expect(screen.getByText("B")).toBeInTheDocument();
  });

  it("강점·약점을 글로 적는다", () => {
    그리기();
    const 줄 = screen.getByTestId("강점약점");
    expect(줄).toHaveTextContent("강점");
    expect(줄).toHaveTextContent("수익성");
    expect(줄).toHaveTextContent("약점");
    expect(줄).toHaveTextContent("성장");
  });

  it("팩터 막대를 점수 색으로 칠한다", () => {
    /* 여기가 원래 늘 파랑이었다. 20점과 90점이 같은 색이면 색이
       아무 말도 안 한다 */
    const { container } = 그리기();
    const 색들 = [...container.querySelectorAll<HTMLElement>("[style*='background']")]
      .map((e) => e.style.background);
    expect(색들).toContain("var(--score-hi)");      // 92점 — 진한 파랑
    expect(색들).toContain("var(--score-lo)");      // 31점 — 주황
    expect(색들).not.toContain("rgb(59, 130, 246)"); // 늘 같은 파랑이던 것
  });

  it("막대 바탕 줄이 칸 바탕과 다른 색이다 — '100 중 얼마' 가 보인다", () => {
    /* 예전엔 bg-primary 라, 바탕이 같은 칸에서는 바탕 줄이 안 보이고 채운 막대만 떠 있었다 */
    그리기();
    const 막대들 = screen.getAllByTestId("점수막대");
    expect(막대들.length).toBeGreaterThan(0);
    for (const m of 막대들) {
      expect(m.className).not.toMatch(/\bbg-bg-(primary|elevated)\b/);
      expect(m.className).toMatch(/\bbg-text-dim\/20\b/);
    }
  });

  it("강점·약점 칩은 파랑·주황 옅은 바탕에 같은 색 글자 — 초록·빨강이 아니다", () => {
    그리기();
    const 줄 = screen.getByTestId("강점약점");
    const 강 = within(줄).getByText("강점");
    const 약 = within(줄).getByText("약점");
    expect(강.className).toMatch(/\bbg-score-hi\/15\b/);
    expect(강.className).toMatch(/\btext-score-hi-ink\b/);
    expect(약.className).toMatch(/\bbg-score-lo\/15\b/);
    expect(약.className).toMatch(/\btext-score-lo-ink\b/);
    expect(줄.innerHTML).not.toMatch(/accent-(green|red)/);
  });

  it("제목은 h2 — 화면 읽기가 제목으로 건너뛴다", () => {
    그리기();
    expect(screen.getByRole("heading", { level: 2, name: "퀀트 점수" })).toBeInTheDocument();
  });

  it("자본잠식 안내는 warn — 내림 색(빨강)이 아니다", () => {
    render(<순위줄 r={{ flags: { capital_impaired: true } } as never} />);
    const 글 = screen.getByText(/자본잠식이에요/);
    expect(글.className).toMatch(/\btext-warn\b/);
    expect(글.className).not.toMatch(/accent-red/);
  });

  it("불러오는 중에는 자리를 잡아 둔다", () => {
    /* 예전에는 '···' 이었다. 점 세 개는 '값이 없다' 와 구분이 안 된다 */
    그리기({ quantScore: undefined, 받는중: true });
    expect(screen.getAllByRole("status", { name: "불러오는 중" }).length).toBeGreaterThan(0);
    expect(screen.queryByTestId("강점약점")).toBeNull();
  });

  it("아직 모으는 중이면 그렇게 말한다", () => {
    그리기({ 모으는중: true });
    expect(screen.getByText(/점수가 바뀔 수 있어요/)).toBeInTheDocument();
  });

  it("값이 없는 지표는 흐리게 둔다", () => {
    /* 있는 것과 같은 무게로 그리면 눈이 없는 값에도 똑같이 머문다 */
    const { container } = 그리기();
    expect(container.querySelectorAll(".opacity-50").length).toBeGreaterThan(0);
  });

  it("설정 버튼과 패널을 그대로 얹는다", () => {
    그리기({ 설정패널: <div>가중치 패널</div> });
    expect(screen.getByRole("button", { name: "기준 수정" })).toBeInTheDocument();
    expect(screen.getByText("가중치 패널")).toBeInTheDocument();
  });

  it("점수가 없어도 안 터진다", () => {
    그리기({ quantScore: 점수({ total_score: null, grade: null }) });
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });
});

describe("못 받았을 때", () => {
  /* 예전엔 게이지가 '—' 인 채 빈 칸으로 남아, 이 종목은 점수를 못 내는 줄 알았다. 서버가 자다 깨는 중이면
     한 번 더 누르면 되는 일이다 */
  it("점수가 없으면 '못 불러옴' 과 다시 시도 — 누르면 다시 묻는다", async () => {
    const 다시 = vi.fn();
    그리기({ quantScore: undefined, 오류: { response: { status: 500 } }, 다시 });
    expect(screen.getByText("서버에 문제가 있어 불러오지 못했습니다")).toBeInTheDocument();
    expect(screen.queryByTestId("강점약점")).toBeNull();
    // 기준 수정은 남긴다 — 기준을 바꾸면 다시 묻는다
    expect(screen.getByRole("button", { name: "기준 수정" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "다시 시도" }));
    expect(다시).toHaveBeenCalledTimes(1);
  });

  it("앞서 받은 점수가 있으면 오류가 있어도 그 점수를 보인다", () => {
    그리기({ 오류: { response: { status: 500 } }, 다시: vi.fn() });
    expect(screen.getByText("78")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "다시 시도" })).toBeNull();
  });
});

describe("종목상세에 실제로 붙어 있는가", () => {
  it("퀀트 탭이 이 화면을 쓴다", async () => {
    const fs = await import("fs");
    const path = await import("path");
    const 상세 = fs.readFileSync(path.resolve(__dirname, "../../../pages/StockDetail.tsx"), "utf-8");
    /* 받기·다시 묻기·기준 수정은 QuantTab, 그리기는 QuantScoreView */
    const 탭 = fs.readFileSync(path.resolve(__dirname, "../QuantTab.tsx"), "utf-8");
    /* ETF 에는 퀀트 탭을 안 그린다(사용자: "ETF는 퀀트점수 나오지 않도록 그냥 아예 없애줘") */
    expect(상세).toContain('mainTab === "quant" && !isETF && <QuantTab ');
    expect(탭).toContain("<QuantScoreView");
    // 옛 그리기가 남아 있으면 두 벌이 된다
    for (const 소스 of [상세, 탭]) {
      expect(소스).not.toContain("text-4xl font-mono font-bold text-text-primary");
      expect(소스).not.toContain("bg-accent-blue rounded-full");
    }
  });
});
