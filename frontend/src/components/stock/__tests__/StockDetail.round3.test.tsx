/**
 * 요청 여섯 가지 —
 *   1) 재무제표는 알약 버튼으로 남기기
 *   2) 외국인비중 빼기
 *   3) 휴대폰에서 담기·공유 버튼 때문에 헤더가 불편한 것
 *   4) 모든 종목에서 재무제표·컨센서스가 나오게
 *   6) 한국 ETF 도 ETF 로 보고 보유비중 보여 주기
 *
 * (5번 '정보를 제대로 불러오는지' 는 화면 검사가 아니라 질의 배선 점검이라
 *  아래 '질의 배선' 묶음에서 본다)
 */
import { describe, it, expect } from "vitest";
import { 종목상세원문 } from "./stockDetailSource";
import { isETFStock } from "../../../utils/etf";
import { 받을기간 } from "../DailyTab";
import 재무묶음원문 from "../FinancialTabContainer.tsx?raw";
import 의견묶음원문 from "../AnalystTabContainer.tsx?raw";
import 퀀트원문 from "../QuantTab.tsx?raw";
import 재무표원문 from "../../../utils/financialTable.ts?raw";
import { 화면원문 } from "@/test/screenSource";

const 본문원문 = 화면원문("pages/StockDetail.tsx");

/* 화면이 여러 파일로 쪼개져 있다. 본문만 읽으면 옮겨 간 것을 놓친다 */
const 코드 = 종목상세원문.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");

describe("1. 재무제표 서브탭은 알약 모양으로 둔다", () => {
  it("알약 모양이 유지된다", () => {
    /* 공용 Tabs 로 옮겼더니 칸을 나눠 가지면서 글자가 눌렸다.
       항목이 일곱 개라 가로로 길고, 성격도 '탭' 보다 '필터' 에 가깝다 */
    const i = 코드.indexOf('aria-label="재무제표 항목"');
    expect(i, "재무제표 서브탭을 못 찾음").toBeGreaterThan(-1);
    expect(코드.slice(i, i + 900)).toMatch(/rounded-full/);
  });

  it("모양을 되돌려도 접근성은 남긴다", () => {
    const i = 코드.indexOf('aria-label="재무제표 항목"');
    const 구역 = 코드.slice(i - 100, i + 900);
    expect(구역).toMatch(/role="tablist"/);
    expect(구역).toMatch(/role="tab"/);
    expect(구역).toMatch(/aria-selected=\{finSubTab === value\}/);
  });
});

describe("2. 외국인비중은 빼 둔다", () => {
  it("화면에도 의존성에도 남아 있지 않다", () => {
    expect(코드).not.toMatch(/foreign_rate/);
    expect(코드).not.toMatch(/외국인비중/);
  });
});

describe("3. 휴대폰에서 헤더가 넓어지지 않는다", () => {
  it("버튼 세 개를 한 줄에 눕힌다", () => {
    /* 예전에는 세로로 3층이 쌓여서, 그 세로줄이 종목명 옆을 차지해
       이름이 접히고 화면 위쪽이 통째로 버튼 자리가 됐다 */
    const i담기 = 코드.indexOf('aria-label="보유종목에 담기"');
    const i공유 = 코드.indexOf('aria-label={복사됨');
    const i관심 = 코드.indexOf('aria-pressed={inWatchlist}');
    expect(i관심, "관심종목 버튼을 못 찾음").toBeGreaterThan(-1);
    expect(i담기, "담기 버튼을 못 찾음").toBeGreaterThan(i관심);
    expect(i공유, "공유 버튼을 못 찾음").toBeGreaterThan(i담기);
    /* 셋을 감싸는 가로 묶음이 관심종목 버튼 바로 앞에 있어야 한다.
       세로(flex-col)로 두면 휴대폰에서 3층이 쌓인다 */
    const 앞 = 코드.slice(Math.max(0, i관심 - 700), i관심);
    expect(앞, "버튼을 감싸는 가로 묶음이 없다").toMatch(/<div className="flex items-center gap-1\.5">/);
  });

  it("좁은 화면에서는 관심종목 글자를 숨긴다", () => {
    /* 아이콘 세 개만 나란히 두면 한 줄에 들어간다 */
    expect(코드).toMatch(/hidden sm:inline/);
  });

  it("글자를 숨겨도 버튼 이름은 남는다", () => {
    /* 글자를 숨기면 화면 읽어주는 기능이 '버튼' 이라고만 읽는다 */
    expect(코드).toMatch(/aria-label=\{inWatchlist \? "관심종목에서 빼기" : "관심종목에 넣기"\}/);
    expect(코드).toMatch(/aria-pressed=\{inWatchlist\}/);
  });

  it("좁은 화면에서도 손가락 크기를 지킨다", () => {
    // 글자를 숨기는 대신 44×44 정사각이 된다
    expect(코드).toMatch(/w-11 h-11 sm:w-auto sm:h-auto/);
  });
});

describe("4. 야후가 비어도 재무제표가 채워진다", () => {
  it("financials 를 두 번째 출처로 쓴다", () => {
    /* 국내 종목은 야후 지표 이력이 비는 일이 흔해서, 위 막대는 DART 값으로 그려지는데 아래 표는 통째로
       비었다 — 같은 카드 안에서. 표 만들기는 utils/financialTable.ts 로 옮겼다 */
    expect(코드).toMatch(/const finRaw: 행\[\] = 재무\?\.\[기간\]/);
    expect(코드).toMatch(/finByPeriod/);
  });
  it("야후에 없는 칸을 financials 로 메운다", () => {
    /* 메운 뒤에도 없으면 선행PER 만 지난 해 값을 셈한다(utils/financialTable 지난선행PER) */
    expect(코드).toMatch(/const 메움 = finByPeriod\.get\(year\)\?\.\[key\];\s*if \(메움 != null\) return 메움;/);
  });

  it("야후에 없는 연도도 열로 세운다", () => {
    /* 단 두 출처를 같은 이름표로 줄여서 세워야 한다 — 아래 '열이 중복되지 않는다' 묶음 참고 */
    expect(코드).toMatch(/\.\.\.fin\.map\(\(r\) => periodLabel\(String\(r\.period\)\)\)/);
  });
  it("분기는 라벨이 어긋나므로 섞지 않는다", () => {
    /* DART 분기(1분기·반기·3분기)는 야후 분기와 라벨이 달라 섞으면 열이 어긋난다. 야후가 아예 빈 경우에만 쓴다 */
    expect(코드).toMatch(/const fin: 행\[\] = \(기간 === "annual" \|\| mh\.length === 0\) \? finRaw : \[\]/);
  });
  it("새 요청을 만들지 않는다", () => {
    /* financials 는 재무 탭에서 이미 받고 있던 것이다.
       나오는 자리는 미리받기 1 + 실제 질의 1, 딱 둘이어야 한다 */
    expect((코드.match(/queryKey: \["stock-financials"/g) ?? []).length).toBe(2);
    expect((코드.match(/financialsApi\.get\(/g) ?? []).length).toBe(2);
  });

  it("컨센서스 연도도 함께 붙는다", () => {
    expect(코드).toMatch(/const allYears = \[\.\.\.mhYears, \.\.\.fcstYears\]/);
  });
});

describe("6. 한국 ETF 를 ETF 로 알아본다", () => {
  it.each([
    ["KODEX 200"],
    ["TIGER 미국나스닥100"],
    ["RISE 200"],
    ["KBSTAR 200"],
    ["PLUS 고배당주"],
    ["ARIRANG 고배당주"],
    ["ACE 국고채10년"],
    ["KINDEX 중국본토CSI300"],
    ["HANARO 200"],
    ["KOSEF 국고채10년"],
    ["SOL 미국배당다우존스"],
    ["TIMEFOLIO K이노베이션액티브"],
  ])("%s → ETF", (이름) => {
    expect(isETFStock("KR", 이름)).toBe(true);
  });

  it.each([
    ["삼성전자"],
    ["SK하이닉스"],
    ["NAVER"],
    ["카카오"],
    ["현대차"],
    ["삼성바이오로직스"],
    ["삼성물산"],
    ["미래에셋증권"],
    ["한국투자금융지주"],
  ])("%s → 일반 종목", (이름) => {
    expect(isETFStock("KR", 이름)).toBe(false);
  });

  it("이름이 아직 안 왔으면 ETF 로 단정하지 않는다", () => {
    /* 로딩 중에 ETF 로 봤다가 아니면 탭이 깜빡인다 */
    expect(isETFStock("KR", "")).toBe(false);
    expect(isETFStock("KR", null)).toBe(false);
    expect(isETFStock("KR", undefined)).toBe(false);
  });

  it("브랜드로 시작만 하고 띄어쓰기가 없으면 일반 종목이다", () => {
    /* SOLUS첨단소재는 실제 상장사인데 'SOL' 로 시작한다. 브랜드 뒤 공백을
       요구하지 않으면 이런 회사가 전부 ETF 로 잡힌다.
       (뮤테이션 테스트에서 실제로 이 구멍이 드러났다) */
    expect(isETFStock("KR", "SOLUS첨단소재")).toBe(false);
    expect(isETFStock("KR", "SOLUM")).toBe(false);
    // 반대로 공백이 있으면 ETF 다
    expect(isETFStock("KR", "SOL 미국배당다우존스")).toBe(true);
  });

  it("일반 종목으로 헷갈리기 쉬운 브랜드는 낱말까지 본다", () => {
    /* '삼성'·'미래에셋'·'한국투자' 는 운용사 브랜드이면서 대기업 이름이다.
       띄어쓰기만으로 가르면 띄어 쓴 일반 종목이 ETF 가 된다.
       그래서 이 브랜드들만 ETF 임을 알리는 낱말을 함께 요구한다 */
    expect(isETFStock("KR", "삼성 우선주")).toBe(false);
    expect(isETFStock("KR", "한국투자 지주")).toBe(false);
    // 낱말이 있으면 ETF 로 본다
    expect(isETFStock("KR", "삼성 레버리지 WTI원유 선물 ETN")).toBe(true);
    expect(isETFStock("KR", "미래에셋 인버스 2배")).toBe(true);
  });

  it("시장이 ETF 면 이름과 무관하게 ETF 다", () => {
    expect(isETFStock("ETF", "")).toBe(true);
    expect(isETFStock("etf", "아무거나")).toBe(true);
  });

  it("해외 ETF 는 이름에 적혀 있으므로 그대로 인정한다", () => {
    expect(isETFStock("US", "SPDR S&P 500 ETF Trust")).toBe(true);
    expect(isETFStock("US", "Apple Inc.")).toBe(false);
  });

  it("화면이 이 판정을 쓴다 — 이름에 ETF 글자가 있는지만 보지 않는다", () => {
    expect(코드).toMatch(/const isETF = isETFStock\(m, d\?\.name\)/);
    expect(코드, "옛 판정이 남아 있다").not.toMatch(/\/\\bETF\\b\/i\.test/);
  });

  it("한국 ETF 배지도 ETF 로 뜬다", () => {
    /* KOSPI 로 뜨면 일반 종목과 구분이 안 된다 */
    expect(코드).toMatch(/isETF \? "ETF" :/);
  });

  it("한국 ETF 에는 수급 탭 대신 보유비중 탭이 뜬다", () => {
    expect(코드).toMatch(/isKR && !isKRETF \? \[\{ id: "supply"/);
    expect(코드).toMatch(/isETF \? \[\{ id: "holdings"/);
  });
});

describe("5. 질의 배선 — 안 부르거나 헛부르는 곳이 없다", () => {
  it("모든 질의에 종목이 있어야 부른다", () => {
    /* 종목이 비었는데 부르면 빈 심볼로 요청이 나간다. 본문은 '올바른종목'(종목 꼴 검사를 통과해야 참 —
       빈 문자열은 못 지난다)으로, 탭 컴포넌트는 !!symbol 로 막는다 */
    const 질의들 = 코드.match(/queryKey: \[[^\]]*\][\s\S]{0,400}?enabled: [^,\n]+/g) ?? [];
    expect(질의들.length).toBeGreaterThan(8);
    for (const q of 질의들) {
      const 키 = q.match(/queryKey: \[([^,\]]*)/)?.[1] ?? "?";
      /* news-image 는 종목이 아니라 기사 주소로 묻는다(enabled 에 !!item.link) */
      if (/exchange-rate|watchlist-|portfolio-items-all|news-image/.test(키)) continue;
      expect(q, `${키}: enabled 에 종목 검사가 없다`).toMatch(/!!sym|!!symbol|올바른종목/);
    }
    /* 퀀트탭은 열쇠를 변수로 둬서 위 무늬에 안 걸린다 — 따로 본다 */
    expect(퀀트원문).toMatch(/queryKey: 열쇠,[\s\S]{0,200}?enabled: !!symbol/);
  });
  it("탭 전용 질의는 그 탭에서만 켜진다", () => {
    /* 탭 전용 질의는 그 탭의 묶음 컴포넌트 안에 있고, 묶음은 그 탭일 때만 그려진다 — 본문에서
       enabled 에 mainTab 을 거는 대신, 아예 안 그려서 안 부른다 */
    for (const [키, 탭, 이름, 원문] of [
      ["stock-financials", "financial", "재무제표탭", 재무묶음원문],
      ["analyst", "analyst", "투자의견탭", 의견묶음원문],
      ["quant-score", "quant", "QuantTab", 퀀트원문],
    ] as const) {
      expect(원문, `${키} 질의가 묶음 안에 없다`).toMatch(new RegExp(`\\["${키}", market, symbol`));
      expect(본문원문, `${이름} 이 ${탭} 탭과 무관하게 그려진다`)
        /* 퀀트는 ETF 에서 안 그린다(사용자: "ETF는 퀀트점수 나오지 않도록") — 그 조건 하나만 더 붙을 수 있다 */
        .toMatch(new RegExp(`mainTab === "${탭}" && (?:!isETF && )?\\(?\\s*<${이름} `));
    }
    /* 본문에 남은 재무·퀀트 질의는 미리받기뿐이다 */
    expect(본문원문).not.toMatch(/useQuery[^(]*\(\{\s*queryKey: \["(stock-financials|quant-score)"/);
    /* 투자의견은 미국 종목 머리줄 요약에도 쓴다 — 탭과 같은 열쇠라 탭을 열 때 또 받지 않는다 */
    expect(본문원문).toMatch(/queryKey: \["analyst", m, sym\],[\s\S]{0,200}?enabled: 올바른종목 && !isKR/);
  });
  it("prefetch 키가 실제 질의 키와 어긋나지 않는다", () => {
    /* 탭에 손을 대면 그 탭이 쓸 자료를 미리 받는다. 키가 한 글자라도 다르면 미리 받은 것은 버려지고
       탭을 열 때 또 받는다. 탭 컴포넌트는 market·symbol 이라는 이름으로 받으니 m·sym 으로 맞춰 비교한다 */
    const 다듬기 = (s: string) =>
      s.replace(/\bmarket\b/g, "m").replace(/\bsymbol\b/g, "sym").replace(/\s+/g, " ").trim();
    const pre = [...코드.matchAll(/prefetchQuery\(\{ queryKey: \[([^\]]+)\]/g)].map((m) => 다듬기(m[1]));
    const 질의 = [...코드.matchAll(/\n\s*queryKey: \[([^\]]+)\]/g)].map((m) => 다듬기(m[1]));
    /* 키 끝자리가 탭 안의 상태(정렬·기간·가중치)라 글자로는 안 맞는 곳 — 그 상태의 첫 값이 미리 받은 키와
       같은지를 바로 아래에서 따로 본다. 목록을 늘리려면 왜 괜찮은지 여기에 적어야 한다 */
    const 예외: [RegExp, string][] = [
      [/quant-score/, "가중치 자리를 null 로 채워 미리 받는다 (사용자 설정 전 기본 점수)"],
      [/stock-news/, '정렬 첫 값이 "latest" 다'],
      [/stock-ohlcv/, '일별 탭이 1개월에 "3mo" 를 받는다 — 아래 \'일별 미리받기\' 검사'],
    ];
    expect(pre.length).toBeGreaterThan(5);
    for (const p of pre) {
      if (예외.some(([무늬]) => 무늬.test(p))) continue;
      expect(질의, `미리받기 키 [${p}] 와 같은 질의가 없다`).toContain(p);
    }
    expect(코드).toMatch(/prefetchQuery\(\{ queryKey: \["stock-news", m, sym, "latest"\]/);
    expect(코드).toMatch(/const \[newsSort, setNewsSort\] = useState<"latest" \| "popular">\("latest"\)/);
    expect(코드).toMatch(/queryKey: \["stock-news", market, symbol, newsSort\]/);
  });
  it("일별 미리받기가 실제로 그 기간을 쓴다", () => {
    /* 미리받기는 ["stock-ohlcv", m, sym, "1d", "3mo"] 다. 일별 탭이 첫 진입(1개월)에 "3mo" 를
       고르지 않으면 미리 받은 것이 통째로 버려진다 */
    expect(코드).toMatch(/prefetchQuery\(\{ queryKey: \["stock-ohlcv", m, sym, "1d", "3mo"\]/);
    expect(받을기간(1).기간).toBe("3mo");
    expect(코드).toMatch(/const \[개월, set개월\] = useState\(1\)/);
    expect(코드, "종목이 바뀔 때 리셋돼야 첫 진입에 3mo 가 된다")
      .toMatch(/useEffect\(\(\) => \{ set개월\(1\); \}, \[market, symbol\]\)/);
  });
  it("같은 데이터를 두 번 받지 않는다", () => {
    /* 일별 탭·차트 탭·미리받기가 같은 ohlcv 를 쓴다 — 키 앞부분을 맞춰 캐시를 나눠 쓴다.
       같은 기간·봉이면 react-query 가 하나로 합친다 */
    expect((코드.match(/queryKey: \["stock-ohlcv", (m|market), (sym|symbol)/g) ?? []).length).toBe(3);
  });
});

describe("헤더 배지는 이름·버튼 줄 아래 한 줄로", () => {
  it("이름 옆이 아니라 아래 줄에 둔다", () => {
    /* 배지가 이름 옆에 있으면 헤더를 밀어 버튼이 화면 밖으로 나갔다 — 배지 줄이 버튼보다 뒤에 와야 한다 */
    const i헤더행 = 코드.indexOf('data-testid="종목머리"');
    const i배지 = 코드.indexOf('{sym.replace(".KS", "").replace(".KQ", "")}</span>');
    const i버튼 = 코드.indexOf('aria-label="보유종목에 담기"');
    expect(i헤더행).toBeGreaterThan(-1);
    expect(i배지, "배지 줄을 못 찾음").toBeGreaterThan(-1);
    expect(i배지, "배지가 아직 버튼보다 앞(=헤더 행 안)에 있다").toBeGreaterThan(i버튼);
  });
  it("이름이 길면 두 줄까지 두고 나머지는 줄인다", () => {
    /* 한 줄로 자르니 'Berkshire Hathaway Inc. Class B' 같은 이름이 무슨 종목인지 몰랐다 — 두 줄까지,
       잘린 이름은 title 로 다 보인다. 띄어쓰기 없는 긴 한글 이름(크라우드스트라이크)은 낱말 안에서도 꺾는다 */
    /* 휴대폰은 이름이 한 줄 전체(둘째 줄)를 쓴다 — 단추 넷이 이름 옆을 먹어 '삼성전|자' 로 꺾였다 */
    expect(코드).toMatch(/grid grid-cols-\[auto_minmax\(0,1fr\)\] sm:grid-cols-\[auto_minmax\(0,1fr\)_auto\]/);
    expect(코드).toMatch(/min-w-0 col-span-2 row-start-2 sm:col-span-1 sm:col-start-2 sm:row-start-1/);
    expect(코드).toMatch(/leading-tight line-clamp-2 break-keep \[overflow-wrap:anywhere\]" title=\{이름\}/);
  });
  it("왜 비었는지 화면에서 알 수 있다", () => {
    /* 서버가 이유를 주면 그대로 보여 준다. 로그를 뒤지지 않고도
       원인을 말할 수 있어야 고칠 수 있다 — 실제로 보유비중이 안 나올 때
       이게 없어서 원인을 좁히는 데 여러 번 오갔다 */
    /* 응답 꼴(EtfHoldings)에 reason 이 들어가서 as any 를 거치지 않는다 — 실제로 그려지는지는
       stock/__tests__/EtfHoldingsTab.test.tsx 가 본다 */
    expect(코드).toMatch(/data\?\.reason && \(/);
    expect(코드).toMatch(/\{data\.reason\}/);
  });

  it("접히지 않고 가로로 민다", () => {
    const i = 코드.indexOf('{sym.replace(".KS", "").replace(".KQ", "")}</span>');
    expect(i, "배지 줄을 못 찾음").toBeGreaterThan(-1);
    const 여는태그 = 코드.slice(Math.max(0, i - 400), i);
    expect(여는태그, "아직 flex-wrap 이라 접힌다").not.toMatch(/flex-wrap/);
    expect(여는태그).toMatch(/overflow-x-auto scrollbar-hide/);
  });
  it("배지가 눌려 찌그러지지 않는다", () => {
    /* 한 줄에 몰아넣으면 flex 가 각 배지를 줄여 버려서 글자가 잘린다.
       시장·업종·보유 셋 다 안 줄어들게 못 박는다(실적 D-day 배지는 공시 쪽으로 옮겼다) */
    expect((코드.match(/flex-shrink-0 whitespace-nowrap/g) ?? []).length).toBeGreaterThanOrEqual(3);
  });
});

describe("재무제표 열이 중복되지 않는다", () => {
  it("두 출처를 같은 이름표로 줄인다", () => {
    /* 재무제표 응답이 야후 폴백을 타면 '2025-06-30' 꼴로 온다. 그대로 쓰면 같은 자료가 "2025"(야후 쪽) 와
       "2025-06-30" 두 열로 서서 값이 똑같은 칸이 나란히 찍혔다 */
    expect(코드, "financials 기간을 안 줄이고 그대로 쓴다")
      .not.toMatch(/fin\.map\(\(r\) => String\(r\.period\)\)/);
    expect(코드).toMatch(/fin\.map\(\(r\) => periodLabel\(String\(r\.period\)\)\)/);
  });
  it("값을 찾는 자리도 같은 이름표를 쓴다", () => {
    expect(코드).toMatch(/fin\.map\(\(r\) => \[periodLabel\(String\(r\.period\)\), r\]\)/);
  });
  it("이름표 함수가 두 곳에 따로 있지 않다", () => {
    /* 표 만들기는 utils/financialTable.ts 한 곳 — 재무탭 묶음은 그것을 부르기만 한다 */
    expect((재무표원문.match(/const periodLabel = /g) ?? []).length).toBe(1);
    expect(재무묶음원문).not.toMatch(/const periodLabel = /);
    expect(재무묶음원문).toMatch(/재무표만들기\(/);
  });
});
