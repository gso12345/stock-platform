/**
 * 2차 점검에서 나온 것들 — 잘못된 정보, 받아 놓고 안 쓰던 데이터,
 * 끊겨 있던 흐름, 통일 안 된 모양.
 *
 * 화면은 눈으로 못 봤다(이 환경에 브라우저가 없다). 그래서 값이 예쁘게
 * 보이는지가 아니라, 고친 구조가 유지되는지를 지킨다.
 */
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { 종목상세원문 as 원본, 종목상세본문 } from "./stockDetailSource";
import 수급원본 from "../stock/SupplyDemandTab.tsx?raw";
import 최근조회원본 from "../../utils/recentlyViewed.ts?raw";
import 캐시원본 from "../../api/queryClient.ts?raw";
import RangeBar from "../stock/RangeBar";
import 뒤로원본 from "../ui/BackButton.tsx?raw";

const 코드만 = (s: string) =>
  s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
const 코드 = 코드만(원본);
const 수급 = 코드만(수급원본);
const 최근 = 코드만(최근조회원본);
const 캐시 = 코드만(캐시원본);
/* 백엔드는 vite 의 루트 밖이라 ?raw 로 못 읽는다 — 파일로 직접 읽는다 */
const 설정원본 = readFileSync(join(process.cwd(), "../backend/app/core/config.py"), "utf8");
const 설정 = 설정원본.replace(/"""[\s\S]*?"""/g, "").replace(/^\s*#.*$/gm, "");
const 본체 = readFileSync(join(process.cwd(), "../backend/app/main.py"), "utf8")
  .replace(/"""[\s\S]*?"""/g, "").replace(/^\s*#.*$/gm, "");

describe("잘못된 정보를 보여 주지 않는다", () => {
  it("백엔드가 안 만드는 지표는 고를 수 없다", () => {
    /* ROCE 는 백엔드(_process)가 계산하지 않는다. 목록에 두면 20칸 중
       하나를 써 놓고 영원히 '—' 만 본다 */
    expect(코드).not.toMatch(/key:\s*"roce"/);
  });

  it("거래대금은 서버가 준 실제 값을 먼저 쓴다", () => {
    /* 종가 × 거래량은 근사치다. 장중에는 하루 종일 오르내린 가격으로
       체결된 것을 마지막 가격 하나로 곱하는 셈이라 실제와 다르다 */
    expect(코드).toMatch(/d\.amount \?\?/);
  });

  it("표시등이 장 세션을 따라간다", () => {
    /* 예전에는 조건 없이 초록 점이 뛰었다 — 휴장에도, 값이 멈춰도 */
    /* 점 자체가 세션에 묶여 있어야 한다. 창을 넓게 잡으면 바로 아래의
       라벨 표현에 걸려 통과해 버린다(뮤테이션에서 실제로 빠져나갔다) */
    expect(코드, "세션과 무관하게 늘 초록으로 뛴다")
      .toMatch(/장세션 === "regular" \? "bg-accent-green animate-pulse"/);
    expect(코드, "휴장이면 회색이어야 한다").toMatch(/장세션 === "closed" \? "bg-text-dim"/);
    expect(코드, "휴장 표시가 없다").toMatch(/SESSION_LABEL\[장세션\]/);
  });
});

describe("받아 놓고 안 쓰던 것을 보여 준다", () => {
  it("외국인 지분율은 빼 두었다", () => {
    /* 한 번 넣었다가 뺐다 — 통계 칸이 이미 빽빽한데 굳이 필요하지
       않다는 판단이었다. 수급 탭에 투자자별 흐름이 따로 있다 */
    const 코드2 = 원본.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
    expect(코드2).not.toMatch(/foreign_rate/);
  });

  it.each([
    ["상장주식수",    /d\.shares_outstanding/],
    ["이동평균",      /d\.ma50/],
    ["EPS 성장률",    /key:"eps_growth"/],
    ["매출 예상",     /revenue_estimate/],
  ])("%s 를 쓴다", (_이름, 무늬) => {
    expect(코드).toMatch(무늬);
  });

  it("컨센서스 연도를 표에 붙인다", () => {
    /* 그리는 배관(헤더 색·getVal 의 E 분기)은 원래 다 있었는데
       allYears 에서 예측 연도를 빼 놓아 아무 데도 안 쓰였다 */
    expect(코드).toMatch(/const allYears = \[\.\.\.mhYears, \.\.\.fcstYears\]/);
    expect(코드, "표 키와 예측 키가 다른데 매핑이 없다").toMatch(/revenue: "revenue_est"/);
  });

  it("예측 연도는 연간에만 붙인다", () => {
    /* 컨센서스는 연간으로만 온다 — 분기 표에 'E' 열이 붙으면 엉뚱한 해의 추정치가 분기 옆에 선다 */
    expect(코드).toMatch(/const fcstYears = 기간 === "annual"/);
  });
  it("실적발표일은 공시 쪽에만 — 본체는 묻지도, 머리에 배지로 적지도 않는다", () => {
    /* 사용자: "실적발표일을 공시쪽으로 옮겨줘". 배지 때문에 종목을 열 때마다 제일 느린 요청을 하나 더 기다렸다 */
    expect(코드만(종목상세본문)).not.toMatch(/getEarnings|실적Dday/);
  });
});

describe("52주 위치 바", () => {
  const 원 = (v: number) => `₩${v.toLocaleString("ko-KR")}`;

  it("밴드 안에서의 위치를 숫자로도 알려 준다", () => {
    /* 색과 점만으로 알리면 그걸 못 보는 사람에게는 정보가 아니다 */
    render(<RangeBar low={100} high={200} current={150} fmt={원} />);
    expect(screen.getByText("50% 지점")).toBeInTheDocument();
  });

  it("밴드를 벗어난 값도 막대 안에 가둔다", () => {
    /* 52주 신고가를 막 뚫으면 현재가가 고가보다 크다 */
    render(<RangeBar low={100} high={200} current={260} fmt={원} />);
    expect(screen.getByText("100% 지점")).toBeInTheDocument();
  });

  it("폭이 0이면 아무것도 그리지 않는다", () => {
    // 신규 상장 등으로 고가=저가면 나눗셈이 무한대가 된다
    const { container } = render(<RangeBar low={100} high={100} current={100} fmt={원} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("그림 하나로 읽힌다 — 어디서 어디 사이에 지금이 어디쯤인지 한 문장", () => {
    /* 점과 띠는 화면 읽기에 아무 말도 안 한다 */
    render(<RangeBar low={100} high={200} current={150} fmt={원}
      lowLabel="52주 최저 ₩100" highLabel="52주 최고 ₩200" />);
    const 그림 = screen.getByRole("img");
    expect(그림.getAttribute("aria-label")).toBe("52주 최저 ₩100, 52주 최고 ₩200 사이에서 지금 ₩150 — 50% 지점");
  });

  it("이름표를 안 주면 값으로 말한다", () => {
    render(<RangeBar low={100} high={200} current={260} fmt={원} />);
    expect(screen.getByRole("img", { name: "최저 ₩100, 최고 ₩200 사이에서 지금 ₩260 — 100% 지점" })).toBeInTheDocument();
  });
});

describe("끊겨 있던 길을 잇는다", () => {
  it("보유종목에 담을 수 있다", () => {
    /* 종목 화면에서 바로 담는 길 — 관심종목 화면의 모달을 그대로 쓴다(누를 때만 받아 오게 lazy) */
    expect(코드, "관심종목 화면이 쓰는 모달을 재사용해야 한다")
      .toMatch(/import\("@\/components\/watchlist\/WatchlistModals"\)/);
    expect(코드, "모달을 그리지 않는다").toMatch(/<AddToPortfolioModal/);
    expect(코드).toMatch(/set담기열림\(true\)/);
  });
  it("내가 가진 수량·평단을 보여 준다", () => {
    expect(코드).toMatch(/const 내보유 = useMemo/);
    // 여러 계좌에 나눠 담았을 수 있다
    expect(코드, "수량 가중 평단이 아니다").toMatch(/총액 \/ 수량/);
  });

  it("보유 조회가 새 요청을 만들지 않는다", () => {
    /* 내 자산·퀀트·글쓰기가 이미 받아 둔 것을 읽는다.
       예전에는 이름표를 여기 직접 적었다. 그런데 일곱 곳이 같은
       이름표를 각자 정의하고 있었고, **먼저 붙은 쪽의 fetcher 가
       이겨서** 내 자산의 고침이 통째로 죽어 있었다. 지금은 정의가
       한 벌이다(hooks/usePortfolioItems). 요청이 안 느는 것은
       그대로이고, 이제 시세까지 같이 받아 온다. */
    expect(코드).toMatch(/use보유목록\(/);
  });

  it("주소를 복사할 수 있고 보던 탭이 담긴다", () => {
    expect(코드).toMatch(/clipboard\.writeText/);
    expect(코드, "탭이 주소에 안 담긴다").toMatch(/\?tab=\$\{mainTab\}/);
  });

  it("공유받은 주소로 들어오면 그 탭이 열린다", () => {
    expect(코드).toMatch(/get\("tab"\)/);
    // 그 종목에 없는 탭이면 무시해야 한다 (되돌리기와 싸우지 않게)
    expect(코드).toMatch(/탭목록\.some\(\(t\) => t\.id === 원하는탭\)/);
  });

  it("한 번 적용한 뒤에는 주소가 탭을 붙잡지 않는다", () => {
    /* 계속 적용하면 사용자가 탭을 옮겨도 주소 때문에 되돌아간다 */
    expect(코드, "한 번만 적용하는 가드가 없다")
      .toMatch(/if \(주소탭적용됨\.current \|\| !탭목록\.length\) return;/);
    expect(코드).toMatch(/주소탭적용됨\.current = true;/);
  });

  it("ETF 구성종목에서 그 종목으로 넘어갈 수 있다", () => {
    /* 줄 전체(h)를 넘긴다 — 갈 시장(h.market)을 서버가 알려 준다. 눌러서 어디로 가는지는
       stock/__tests__/EtfHoldingsTab.test.tsx 가 실제로 눌러 본다 */
    /* 주소는 종목주소 한 규칙으로 만든다(기호가 종목 꼴이 아니면 null — 갈 곳이 없다) */
    expect(코드).toMatch(/const 갈곳 = \(h: ETF구성종목\): string \| null =>\s*h\.symbol \? 종목주소\(h\.market \?\?/);
    expect(코드).toMatch(/onClick=\{주소 \? \(\) => navigate\(주소\)/);
    // 갈 곳 없는 항목(현금 등)까지 눌리게 하면 안 된다 — 키보드로 닿는 것도 갈 곳이 있을 때만
    expect(코드).toMatch(/주소 \? "cursor-pointer/);
    expect(코드).toMatch(/tabIndex=\{주소 \? 0 : undefined\}/);
  });
});

describe("모양을 앱에 맞춘다", () => {
  it("재무제표 서브탭은 알약 모양으로 두되 역할은 붙인다", () => {
    /* 모양은 알약, 공용 Tabs 가 주던 것(역할·선택 상태)만 손으로 붙여 둔다. 자세한 검사는 round3 */
    expect(코드).toMatch(/aria-label="재무제표 항목"/);
    expect(코드).toMatch(/aria-selected=\{finSubTab === value\}/);
  });
  it("글자 크기를 px 로 못 박지 않는다", () => {
    /* 설정(html font-size)이 rem 만 키운다. px 로 박으면 정작 가장 중요한
       현재가가 안 커진다 */
    expect(코드).not.toMatch(/text-\[\d+px\]/);
  });

  it("차트 틀 색을 테마에서 읽는다", () => {
    /* 다크 값을 손으로 적어 두면 라이트 모드에서 차트만 어둡게 남는다 */
    expect(코드).not.toMatch(/#232840|#141824/);
    expect(코드).toMatch(/from "@\/utils\/chartTheme"/);
    expect(수급, "수급 탭도 같은 토큰을 써야 한다").toMatch(/from "@\/utils\/chartTheme"/);
    /* import 만 보면 그 옆에 하드코딩을 되살려도 통과한다.
       틀 색으로 쓰이는 어두운 헥스가 남아 있지 않은지 본다
       (지표 선 색 #3b82f6 등은 정보라서 그대로 둔다) */
    expect(수급, "다크 전용 틀 색이 남아 있다").not.toMatch(/#232840|#141824|#4b5563/);
  });

  it("시장 배지가 토큰 색을 쓰고 KOSPI/KOSDAQ 을 구분한다", () => {
    expect(코드).not.toMatch(/text-blue-400|bg-green-900|border-purple-700/);
    expect(코드).toMatch(/isKR \? \(d\?\.market \?\? "KR"\)/);
  });

  it("주요 버튼이 손가락에 맞는 크기다", () => {
    /* 뒤로가기는 공용 BackButton 으로 바뀌었다 — 크기는 그 부품이 책임진다 */
    expect(코드).toMatch(/<BackButton /);
    expect(뒤로원본).toMatch(/aria-label="뒤로 가기"/);
    expect(뒤로원본).toMatch(/"w-11 h-11 /);
    const j = 코드.indexOf('aria-label="보유종목에 담기"');
    expect(j, "담기 버튼을 못 찾음").toBeGreaterThan(-1);
    expect(코드.slice(j, j + 400)).toMatch(/w-11 h-11/);
  });
  it("토글이 눌린 상태를 알려 준다", () => {
    /* 원화 토글은 한 부품(DetailBits 원화단추)을 가격 머리·재무·투자의견 세 곳이 쓴다 — 지워도 통과하지 않게 개수로 못 박는다 */
    expect((코드.match(/aria-pressed=\{showKRW\}/g) ?? []).length).toBe(1);
    expect((코드.match(/<원화단추 /g) ?? []).length).toBe(3);
    expect(코드).toMatch(/aria-pressed=\{로그\}/);
    expect(코드).toMatch(/aria-pressed=\{모양 === value\}/);
    /* 모양 고르기는 한 부품을 보통 화면·전체화면 두 곳에서 쓴다 */
    expect((코드.match(/<모양고르기 /g) ?? []).length).toBe(2);
  });
  it("아이콘만 있는 버튼에 이름이 있다", () => {
    expect(코드).toMatch(/aria-label="차트 새로고침"/);
    expect(코드).toMatch(/aria-label="차트 전체보기"/);
  });
});

describe("보안", () => {
  it("공시 링크도 뉴스 링크와 같은 검사를 거친다", () => {
    expect(코드).not.toMatch(/href=\{item\.url\}/);
    expect(코드).toMatch(/href=\{safeExternalUrl\(item\.url\)\}/);
  });

  it("최근 본 종목을 사람별로 나눠 담는다", () => {
    /* 공용 기기에서 앞사람이 본 종목이 다음 사람에게 그대로 넘어갔다 */
    expect(최근).toMatch(/function 내칸\(\)/);
    expect(최근).toMatch(/\$\{BASE\}:u\$\{id\}/);
    expect(최근, "비로그인도 자기 칸이 있어야 한다").toMatch(/guest/);
  });

  it("사람이 바뀌면 예전 공용 기록을 지운다", () => {
    /* 칸을 나눈 것만으로는 이미 쌓인 것이 안 없어진다 */
    expect(캐시).toMatch(/최근조회정리\(\)/);
    expect(최근).toMatch(/localStorage\.removeItem\(BASE\)/);
  });

  it("최근 조회를 읽을 때 모양을 확인한다", () => {
    expect(최근).toMatch(/Array\.isArray\(읽은것\)/);
  });

  it("프로덕션에서 서명 키가 없으면 크게 알린다", () => {
    /* DATABASE_URL 에서 파생하면, 그 주소를 아는 사람이 아무 계정의 토큰이든 위조할 수 있다.

       운영은 뜰 때(main.lifespan) DB(system_settings.jwt_secret)의 키로 바꿔 끼운다. 그래서 키 생성부는
       '환경변수가 없다 — DB 키를 읽을 것' 을 warning 으로 남기고, DB 를 못 읽어 **정말** 파생 키로 돌 때
       main.lifespan 이 위험과 조치를 적은 안내(_SECRET_KEY_안내)를 error 로 남긴다. 예전엔 DB 키로 멀쩡히
       돌 때도 '파생 키로 서명 중' 이라는 error 가 찍혀 실제 상태를 가렸다 */
    const i = 설정.indexOf("def stable_secret_key");
    const 끝 = 설정.indexOf("FRONTEND_URL");
    const 함수 = 설정.slice(i, 끝 > i ? 끝 : i + 2000);
    expect(함수, "키 생성부에 프로덕션 분기가 없다")
      .toMatch(/APP_ENV in \("production", "staging"\)/);
    expect(함수, "조용히 넘어간다 — 최소한 로그로 남겨야 한다").toMatch(/log\.(warning|error)\(/);
    expect(본체, "DB 키를 못 읽어 파생 키로 돌 때 오류로 남기지 않는다")
      .toMatch(/\.error\(f?"\[보안\][^\n]*_SECRET_KEY_안내/);
    // 개발 환경의 편의는 그대로 둔다
    expect(설정).toMatch(/hashlib\.sha256\(seed\.encode\(\)\)/);
  });

  it("경고문이 무엇을 해야 하는지까지 알려 준다", () => {
    /* "SECRET_KEY 를 설정하세요" 만 있으면 무엇이 왜 위험한지 모른 채
       지나친다. 위험과 조치를 함께 적는다 */
    expect(설정원본).toMatch(/위조/);
    expect(설정원본).toMatch(/token_urlsafe/);
  });
});
