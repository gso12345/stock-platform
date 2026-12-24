/** 로그인 전 미리보기에 쓰는 예시 보유 종목 — 수량과 매입가만 예시다(시세는 화면이 실제로 받아 채운다). */
import type { EnrichedItem } from "@/types/portfolio";

type PreviewEnrichedBase = Omit<EnrichedItem, "isForexItem" | "nativeAvgPrice" | "nativeValue" | "nativePnl">;

/* 자산유형 탭이 일곱 개인데 예시에는 주식뿐이라, 로그인 전에는 '금'이나
   '채권'을 눌러도 빈 화면만 나왔다. 유형별 합계·구성 차트가 무엇을 하는
   기능인지 보려면 예시 자체에 그 유형들이 있어야 한다.
   (유형은 @/utils/assetClass 가 종목명·코드로 알아서 분류한다 —
    GLD→금, TLT→채권, JEPI→커버드콜) */
export const PREVIEW_ENRICHED: PreviewEnrichedBase[] = [
  { id: -1, symbol: "005930", market: "KR", name: "삼성전자",   shares: 50,  avgPrice: 100000, currency: "KRW",
    currentPriceNative: 72400,  currentValueKRW: 3_620_000,  costKRW: 5_000_000,  pnlKRW: -1_380_000, pnlRate: -27.60, weight: 0 },
  { id: -2, symbol: "NVDA",   market: "US", name: "엔비디아",   shares: 50,  avgPrice: 110,   currency: "USD", inputExchangeRate: 1320,
    currentPriceNative: 875,    currentValueKRW: 57_750_000, costKRW: 7_260_000,  pnlKRW: 50_490_000, pnlRate: 695.45, weight: 0 },
  { id: -3, symbol: "AAPL",   market: "US", name: "애플",       shares: 30,  avgPrice: 172,   currency: "USD", inputExchangeRate: 1310,
    currentPriceNative: 195,    currentValueKRW: 7_663_500,  costKRW: 6_759_600,  pnlKRW:  903_900, pnlRate: 13.37, weight: 0 },
  { id: -4, symbol: "000660", market: "KR", name: "SK하이닉스", shares: 10,  avgPrice: 300000, currency: "KRW",
    currentPriceNative: 185000, currentValueKRW: 1_850_000,  costKRW: 3_000_000,  pnlKRW: -1_150_000, pnlRate: -38.33, weight: 0 },
  { id: -5, symbol: "SPY",    market: "ETF", name: "S&P500 ETF", shares: 10, avgPrice: 420, currency: "USD", inputExchangeRate: 1300,
    currentPriceNative: 535,    currentValueKRW: 6_955_000,  costKRW: 5_460_000,  pnlKRW: 1_495_000, pnlRate: 27.38, weight: 0 },
  { id: -6, symbol: "GLD",    market: "ETF", name: "SPDR 골드 ETF", shares: 15, avgPrice: 185, currency: "USD", inputExchangeRate: 1310,
    currentPriceNative: 244,    currentValueKRW: 4_941_000,  costKRW: 3_635_250,  pnlKRW: 1_305_750, pnlRate: 35.92, weight: 0 },
  { id: -7, symbol: "TLT",    market: "ETF", name: "미국 장기국채 ETF", shares: 20, avgPrice: 95, currency: "USD", inputExchangeRate: 1330,
    currentPriceNative: 88,     currentValueKRW: 2_376_000,  costKRW: 2_527_000,  pnlKRW: -151_000, pnlRate: -5.98, weight: 0 },
  { id: -8, symbol: "JEPI",   market: "ETF", name: "JPM 커버드콜 ETF", shares: 40, avgPrice: 55, currency: "USD", inputExchangeRate: 1320,
    currentPriceNative: 58,     currentValueKRW: 3_132_000,  costKRW: 2_904_000,  pnlKRW: 228_000, pnlRate: 7.85, weight: 0 },
  /* 현금은 시세가 없다. 평가금액 = 매입금액이라 손익이 늘 0이고,
     그래서 '현금 비중'을 눈으로 확인할 수 있다 */
  { id: -9, symbol: "현금", market: "KR", name: "원화 현금", shares: 1, avgPrice: 5_000_000, currency: "KRW",
    assetClass: "현금",
    currentPriceNative: 5_000_000, currentValueKRW: 5_000_000, costKRW: 5_000_000, pnlKRW: 0, pnlRate: 0, weight: 0 },
];

/* 시세를 물어볼 대상 — 현금은 시세가 없으니 뺀다 */
export const PREVIEW_PRICEABLE = PREVIEW_ENRICHED.filter((i) => i.assetClass !== "현금");
