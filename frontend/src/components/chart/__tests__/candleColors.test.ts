/**
 * 캔들 차트 색 — 다른 그래프와 같은 계열 색, 설정의 오름·내림 색(사용자: "차트부분 통일해주고 … 모든 요소에서 개선해줘").
 *
 * 캔들 차트는 캔버스라 CSS 변수를 못 읽는다. 이동평균선은 '계열:n' 으로 담고 그 테마의 값으로 푼다.
 * 예전 기본값 20일 파랑·60일 보라는 색맹 시뮬레이션에서 거의 같은 색이었고(ΔE 1.3), 과매수·과매도 기준선과 MACD
 * 막대는 설정과 상관없이 늘 빨강·초록이었다.
 */
import { describe, it, expect } from "vitest";
import { 계열풀기, 계열값, getThemeColors } from "@/components/chart/stock/seriesData";
import { 오름색, 내림색 } from "@/hooks/usePnlColors";
import { 화면원문 } from "@/test/screenSource";

const 원문 = 화면원문("components/chart/StockChart.tsx");

const 코드 = 원문.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");

describe("계열 색 풀기", () => {
  it("'계열:n' 은 그 테마의 n+1 번째 색 — 다크와 라이트가 다른 값", () => {
    expect(계열풀기("계열:0", 계열값.dark)).toBe("#338ced");
    expect(계열풀기("계열:0", 계열값.light)).toBe("#257de0");
    expect(계열풀기("계열:1", 계열값.dark)).toBe("#e76624");
  });

  it("예전에 담긴 hex 는 그대로 — 사용자가 고른 색을 함부로 바꾸지 않는다", () => {
    expect(계열풀기("#123456", 계열값.dark)).toBe("#123456");
  });

  it("엉뚱한 글은 그대로(그리기 라이브러리가 무시한다), 범위 밖 번호는 첫 색", () => {
    expect(계열풀기("계열:9", 계열값.dark)).toBe("#338ced");
    expect(계열풀기("빨강", 계열값.dark)).toBe("빨강");
  });
});

describe("테마 색", () => {
  it("계열 색은 테마를 따른다", () => {
    expect(getThemeColors("green-red", false).계열).toEqual(계열값.dark);
    expect(getThemeColors("green-red", true).계열).toEqual(계열값.light);
  });

  it("기준선은 오름·내림 색이 아니라 옅은 회색 — 설정과 무관", () => {
    const 가 = getThemeColors("green-red", false).기준선;
    const 나 = getThemeColors("red-blue", false).기준선;
    expect(가).toBe(나);
    // 다크 판의 버금 글자색(새 디자인 #aab0ba)을 옅게 — 예전 디자인은 예전 버금 글자색(#94a3b8)
    expect(가).toMatch(/^rgba\(170,176,186,0\.45\)$/);
    expect(getThemeColors("red-blue", false, true).기준선).toMatch(/^rgba\(148,163,184,0\.45\)$/);
  });
});

describe("캔들 차트 코드에 박힌 색이 남지 않는다", () => {
  it("과매수·과매도 기준선에 빨강·초록을 박지 않는다", () => {
    expect(코드).not.toMatch(/#ef4444[0-9a-f]{2}"/i);
    expect(코드).not.toMatch(/#10b981[0-9a-f]{2}"/i);
    /* 기준선 모양은 한 자리에 — RSI 70/30 · CCI ±100 · W%R −20/−80 · ADX 25 · ROC 0 · MFI 80/20 이 다 그것을 쓴다 */
    expect(코드).toMatch(/const 기준옵 = \{ color: C\.기준선,/);
    expect((코드.match(/addLineSeries\(기준옵\)/g) ?? []).length).toBeGreaterThanOrEqual(10);
  });

  it("캔들의 오름·내림 색은 손익 색과 한 자리에서 — 따로 적어 두면 한쪽만 고쳐진다", () => {
    for (const 설정 of ["green-red", "red-blue"] as const) {
      expect(getThemeColors(설정, false).up).toBe(오름색(설정));
      expect(getThemeColors(설정, false).down).toBe(내림색(설정));
    }
  });

  it("ADX 의 +DI·−DI 이름표도 설정의 오름·내림 색 — 선 색과 어긋나지 않게", () => {
    expect(코드).toContain('<span className={오름클래스}>+DI</span> <span className={내림클래스}>−DI</span>');
  });

  it("MACD 막대는 설정의 오름·내림 색", () => {
    expect(코드).toMatch(/hexToRgba\(d\.value >= 0 \? C\.up : C\.down, 0\.4\)/);
  });

  it("기본 이동평균선은 계열 1·2번(파랑·주황 — 색 검사를 통과한 이웃)", () => {
    expect(코드).toMatch(/mas: \[\{ period: 20, color: MA_PALETTE\[0\] \}, \{ period: 60, color: MA_PALETTE\[1\] \}\]/);
    expect(코드).toMatch(/const MA_PALETTE = \["계열:0","계열:1"/);
  });

  it("담긴 옛 색(손으로 고른 열 색)은 읽을 때 계열 차례로 바꾼다", () => {
    expect(코드).toMatch(/옛MA색\.has\(String\(m\.color\)\.toLowerCase\(\)\)/);
  });
});
