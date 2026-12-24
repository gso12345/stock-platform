/**
 * 종목 상세의 소스를 한 덩어리로 읽는다.
 *
 * 이 화면을 검사하는 파일이 여덟이고, 전부 pages/StockDetail.tsx 하나만
 * 읽고 있었다. 탭을 별도 파일로 떼어 내자 열한 검사가 한꺼번에 깨졌다 —
 * 코드가 옮겨 갔을 뿐 동작은 그대로인데도.
 *
 * 검사가 "어느 파일에 있는가" 를 보고 있었던 셈이다. 봐야 하는 것은
 * "이 화면이 그렇게 동작하는가" 다. 그래서 파일 경계를 여기서 지운다.
 *
 * 앞으로 탭을 더 떼어 내면 아래 목록에만 추가하면 된다.
 */
import { 화면원문 } from "@/test/screenSource";
import 투자의견탭 from "../AnalystTab.tsx?raw";
import 작은부품 from "../DetailBits.tsx?raw";
import 뉴스탭 from "../NewsTab.tsx?raw";
import 일별탭 from "../DailyTab.tsx?raw";
import 보유비중탭 from "../EtfHoldingsTab.tsx?raw";
/* 종목 상세 점검(12월)에서 본체를 다시 나눴다 — 차트 탭·가격 줄·퀀트 탭·재무/투자의견 묶음·탭 경계, 그리고 값 규칙
   (표기·기본 지표·재무 표)을 도구로 뺐다 */
import 차트탭 from "../ChartTab.tsx?raw";
import 가격머리 from "../PriceHeader.tsx?raw";
import 퀀트탭 from "../QuantTab.tsx?raw";
import 재무묶음 from "../FinancialTabContainer.tsx?raw";
import 투자의견묶음 from "../AnalystTabContainer.tsx?raw";
import 탭경계 from "../TabErrorBoundary.tsx?raw";
import 실적발표 from "../EarningsCard.tsx?raw";
import 해토글 from "../../chart/YearToggle.tsx?raw";
import 재무표 from "../../../utils/financialTable.ts?raw";
import 기본지표 from "../../../utils/basicMetrics.ts?raw";
import 종목표기 from "../../../utils/stockFormat.ts?raw";

const 본문 = 화면원문("pages/StockDetail.tsx");
const 재무제표탭 = 화면원문("components/stock/FinancialTab.tsx");

/** 화면을 이루는 모든 파일을 이어 붙인 것 */
export const 종목상세원문 = [
  본문, 재무제표탭, 투자의견탭, 작은부품, 뉴스탭, 일별탭, 보유비중탭,
  차트탭, 가격머리, 퀀트탭, 재무묶음, 투자의견묶음, 탭경계, 실적발표, 해토글, 재무표, 기본지표, 종목표기,
].join("\n");

/** 본문 파일만 (파일 크기·lazy 처럼 '어느 파일인가' 가 뜻을 갖는 검사용) */
export const 종목상세본문 = 본문;

/** 주석·설명글이 검사에 걸리지 않게 걷어낸다 */
export const 코드만 = (s: string) =>
  s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
