/**
 * 주가예측 메뉴를 지웠다(사용자: "주가예측메뉴 완전히 삭제(가치 위치 기능만 종목상세탭에 추가)"). 예전에 공유한 주소로
 * 들어와도 빈 화면이 아니라 — 종목이 있으면 그 종목의 재무제표 탭(가치 위치가 옮겨 간 곳), 없으면 첫 화면으로.
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Routes, Route, useLocation } from "react-router-dom";
import { 옛주가예측 } from "../LegacyRedirects";
import { 화면들 } from "../pages";

function 주소보기() {
  const l = useLocation();
  return <p data-testid="주소">{l.pathname}{l.search}</p>;
}

function 열기(주소: string) {
  const { unmount } = render(
    <MemoryRouter initialEntries={[주소]}>
      <Routes>
        <Route path="/predict" element={<옛주가예측 />} />
        <Route path="*" element={<주소보기 />} />
      </Routes>
    </MemoryRouter>,
  );
  const 간곳 = screen.getByTestId("주소").textContent;
  unmount();
  return 간곳;
}

describe("옛 주가예측 주소", () => {
  it("종목이 있으면 그 종목의 재무제표 탭으로", () => {
    expect(열기("/predict?m=KR&s=005930&n=삼성전자")).toBe("/stocks/KR/005930?tab=financial");
    expect(열기("/predict?m=us&s=BRK.B")).toBe("/stocks/US/BRK.B?tab=financial");
  });

  it("종목이 없거나 시장을 모르면 첫 화면으로", () => {
    expect(열기("/predict")).toBe("/");
    expect(열기("/predict?m=KR")).toBe("/");
    expect(열기("/predict?m=XX&s=005930")).toBe("/");
    expect(열기("/predict?m=KR&s=%20%20")).toBe("/");
  });

  it("화면 목록에도 주가예측이 없다", () => {
    expect(Object.keys(화면들)).not.toContain("Predict");
  });
});
