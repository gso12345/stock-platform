/**
 * 국내 ETF 의 시장 배지 — 사용자: "한국 ETF는 KR로 나와 이거 ETF로 고쳐줘".
 * 국내 ETF 는 국내 시장(KR)으로 열고 담지만(값·차트를 국내에서 받는다) 배지는 'ETF'.
 * 새 브랜드(KIWOOM·TIME·WON·1Q·KoAct …)가 빠져 있으면 그 ETF 는 일반 국내 종목으로 보였다.
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { isETFStock, 시장글 } from "@/utils/etf";
import { MarketBadge } from "@/components/ui";

describe("시장글 — 국내 ETF 는 'ETF'", () => {
  it.each([
    "KODEX 200", "TIGER 미국나스닥100", "KIWOOM 200TR", "TIME 미국나스닥100액티브", "WON 반도체밸류체인액티브",
    "1Q 미국S&P500", "KoAct 배당성장액티브", "TRUSTON 주주가치액티브", "DAISHIN343 AI반도체&인프라액티브",
    "VITA MZ소비액티브", "SOL 미국배당다우존스", "ACE 미국30년국채액티브", "RISE 200", "PLUS 고배당주",
  ])("%s → ETF", (이름) => {
    expect(isETFStock("KR", 이름)).toBe(true);
    expect(시장글("KR", 이름)).toBe("ETF");
  });

  it.each(["삼성전자", "키움증권", "HK이노엔", "SK하이닉스", "한국투자금융지주", "NH투자증권"])(
    "%s 는 일반 종목 → KR", (이름) => {
      expect(시장글("KR", 이름)).toBe("KR");
    });

  it("이름을 모르면 그대로 · 미국은 담은 시장 그대로", () => {
    expect(시장글("KR", undefined)).toBe("KR");
    expect(시장글("US", "SPDR S&P 500 ETF Trust")).toBe("US");
    expect(시장글("ETF", "SPY")).toBe("ETF");
  });

  it("배지 — 국내 ETF 는 보라 'ETF', 일반 국내 종목은 파랑 'KR'", () => {
    render(<><MarketBadge market="KR" name="KODEX 200" /><MarketBadge market="KR" name="삼성전자" /></>);
    expect(screen.getByText("ETF")).toHaveClass("text-accent-purple");
    expect(screen.getByText("KR")).toHaveClass("text-accent-blue");
  });
});
