/**
 * 종목 상세는 기본으로 흐름 차트(PriceTrend)를 보여 주고, 캔들은 '자세히' 를 눌러야 나온다. 캔들용 일봉 전체(1MB
 * 남짓)를 종목을 열 때마다 받고 있었다 — 보일 때만 받는지 본다. 차트 탭은 ChartTab 으로 나왔다(차트 탭일 때만
 * 그려지고, 전체보기도 그 안에 있다).
 */
import { describe, it, expect } from "vitest";
import 차트탭 from "../ChartTab.tsx?raw";
import { 화면원문 } from "@/test/screenSource";

const 상세 = 화면원문("pages/StockDetail.tsx");

function 질의(원문: string, 키: string) {
  const i = 원문.indexOf(`queryKey: ${키}`);
  expect(i).toBeGreaterThan(-1);
  return 원문.slice(i, 원문.indexOf("});", i));
}

describe("종목 상세 캔들 차트", () => {
  it("차트 탭일 때만 차트 탭을 그린다 — 전체보기도 그 안에 있다", () => {
    expect(상세).toMatch(/\{mainTab === "chart" && \(\s*<ChartTab /);
    expect(차트탭).toMatch(/\{fullscreen && ohlcv\?\.length \? \(\s*<전체화면 /);
  });
  it("캔들은 자세히를 켰을 때만 보인다", () => {
    expect(차트탭).toMatch(/const 캔들보임 = 자세한차트;/);
  });
  it("캔들 일봉은 보일 때만 받는다", () => {
    const 구역 = 질의(차트탭, '["stock-ohlcv", market, symbol, candleType, chartPeriod]');
    expect(구역).toMatch(/enabled: !!symbol && 캔들보임,/);
  });
  it("분봉 캔들을 보는 동안만 상세가 시세를 쉰다", () => {
    const 구역 = 질의(상세, '["stock-detail", m, sym]');
    expect(구역).toMatch(/refetchInterval: detail주기,/);
    expect(상세).toMatch(/const detail주기 = 분봉보는중 \|\| 시세주기 === false \? false : /);
    expect(상세).toMatch(/on분봉=\{set분봉보는중\}/);
    expect(차트탭).toMatch(/const 봄 = isIntraday && 캔들보임;\s*on분봉\?\.\(봄\);/);
  });
  it("차트 탭이 내려가면 '안 본다' 로 되돌린다", () => {
    expect(차트탭).toMatch(/return \(\) => \{ if \(봄\) on분봉\?\.\(false\); \};/);
  });
});

describe("캔들 차트 코드도 보일 때만", () => {
  it("차트 라이브러리를 곧바로 끌어오지 않는다", () => {
    for (const 원문 of [상세, 차트탭]) {
      expect(원문).not.toMatch(/^import\s+StockChart\b/m);
      expect(원문).not.toMatch(/from "@\/components\/chart\/StockChart";/);
    }
    expect(차트탭).toMatch(/const StockChart = lazy\(\(\) => import\("@\/components\/chart\/StockChart"\)\);/);
  });
  it("그릴 때는 자리부터 잡는다 — 받는 동안 화면이 튀지 않게", () => {
    expect(차트탭).toMatch(/<Suspense fallback=\{<차트자리 높이=\{차트높이\} \/>\}>\s*<StockChart/);
    expect(차트탭).toMatch(/<Suspense fallback=\{<div style=\{\{ height: Math\.max\(260, 전체차트높이\) \}\} \/>\}>\s*<StockChart/);
  });
});
