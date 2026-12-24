/**
 * 종목상세 '앱처럼' 모양 — "앱느낌이 너무 안 나는 것 같아"
 *
 * 화면 모양은 셋(기본/간단히/앱처럼)에서 고르다가, 지금은 '앱처럼' 하나만 남았다
 * (사용자: "앱처럼을 기본으로 해주고 기본설정은 완전히 없애줘" — ScreenLayout 테스트).
 * 이 파일은 그 모양이 무너지지 않게 지킨다.
 *
 * 휴대폰 폭으로 띄워 보니 시세 지표 열 개가 굵은 칸선이 그어진 격자로
 * 펼쳐져 화면의 절반을 먹었다. 스프레드시트처럼 보였고, 정작 종목상세에
 * 들어온 이유인 차트는 스크롤해야 나왔다. 차트 위에도 컨트롤이 세 줄
 * (기간 / 캔들·라인·영역·LOG / 지표) 이었다.
 *
 * 화면 자체는 눈으로 확인했다(브라우저로 띄워 사진을 찍었다). 여기서
 * 못 박는 건 그 구조가 되돌아가지 않게 하는 것이다.
 */
import { describe, it, expect } from "vitest";
/* 차트 탭·가격 머리는 종목 상세에서 나왔다 */
import ChartTab원문 from "../ChartTab.tsx?raw";
import 가격머리원문 from "../PriceHeader.tsx?raw";
import { 화면원문 } from "@/test/screenSource";

const StockDetail원문 = 화면원문("pages/StockDetail.tsx");
const StockChart원문 = 화면원문("components/chart/StockChart.tsx");

describe("시세 지표", () => {
  it("차트 아래 '통계' 로 내려간다", () => {
    /* 다른 앱들은 종목명 → 큰 가격 → 곧바로 차트다. 지표를 가격 옆에
       붙여 두면 차트가 화면 한 장 뒤로 밀린다 */
    const 통계 = StockDetail원문.indexOf("{/* 통계 한눈에 보기");
    const 차트그리는곳 = StockDetail원문.indexOf("<ChartTab");
    expect(통계).toBeGreaterThan(-1);
    expect(차트그리는곳).toBeGreaterThan(-1);
    expect(통계).toBeGreaterThan(차트그리는곳);

    // 자리만 옮기고 안 그리면 지표가 통째로 사라진 것이다
    const 구역 = StockDetail원문.slice(통계, 통계 + 2000);
    expect(구역).toMatch(/\{mainTab === "chart" && d && \(/);
    /* 상세가 오기 전에도 이 자리가 보여야 한다. 예전에는 d 가 올
       때까지 통계 묶음이 통째로 없어서, 아래에 숫자가 더 온다는 것을
       알 방법이 없었다 — 처음 온 사람에게는 '이 화면은 원래 이게
       전부' 로 보인다 */
    expect(구역).toMatch(/\{mainTab === "chart" && !d && loadingDetail && \(/);
  });

  it("가격을 카드에 가두지 않는다", () => {
    /* 제목 밑에 큰 숫자가 바로 오는 것이 앱의 모양이다. 테두리를 두르면
       한 덩어리로 안 읽힌다 */
    expect(StockDetail원문).toMatch(/\{d \? \(\s*\n\s*<가격머리 /);
    expect(가격머리원문).toMatch(/return \(\s*\n\s*<div className="overflow-hidden">\s*\n\s*\{\/\* 현재가 \+ 등락 \*\/\}/);
    // 가격은 줄바꿈하지 않고, 바로 밑이 등락이다(사용자: "+1200(+0.67%) 다시 주가 밑에 위치하도록 해줘")
    expect(가격머리원문).toMatch(/"font-mono font-bold text-text-primary num text-\[2\.125rem\] leading-none whitespace-nowrap"[^\n]*\n\s*<div className=\{`flex items-center gap-x-1\.5 whitespace-nowrap/);
  });

  it("칸선을 긋지 않는다", () => {
    /* 굵은 격자선이 스프레드시트 느낌의 주범이었다 */
    const 시작 = StockDetail원문.indexOf("{/* 통계 한눈에 보기");
    expect(시작).toBeGreaterThan(-1);
    const 구역 = StockDetail원문.slice(시작, 시작 + 1400);
    expect(구역).not.toMatch(/border-r border-border/);
    expect(구역).not.toMatch(/border-t border-border/);
  });

  it("로딩 뼈대에 옛 격자가 남아 있지 않다", () => {
    /* 뼈대가 열 칸인데 본체는 차트 아래 3열이라, 값이 도착할 때 화면이
       크게 튀었다 */
    const 시작 = StockDetail원문.indexOf("뼈대는 실제로 그려질 모양과 같아야 한다");
    expect(시작).toBeGreaterThan(-1);
    const 구역 = StockDetail원문.slice(시작, 시작 + 400);
    expect(구역).not.toMatch(/배당수익률/);
    expect(구역).not.toMatch(/52주/);
  });
});

describe("차트 컨트롤", () => {
  it("캔들·라인·LOG 는 톱니를 눌렀을 때만 편다", () => {
    /* 늘 펼쳐 두면 차트가 보이기도 전에 컨트롤이 세 줄이 된다 */
    expect(ChartTab원문).toMatch(/set차트설정열림/);
    expect(ChartTab원문).toMatch(/\{차트설정열림 && \(/);
  });

  it("지표 이름표와 설정은 차트 위에 겹쳐 얹는다", () => {
    /* 줄을 따로 두면 그만큼 차트가 아래로 밀린다 */
    expect(StockChart원문).toMatch(/absolute top-1\.5 left-2 right-2/);
    // 겹쳐 놓아도 차트를 눌러 움직이는 것은 막지 않아야 한다
    expect(StockChart원문).toMatch(/pointer-events-none/);
    expect(StockChart원문).toMatch(/pointer-events-auto/);
  });

  it("지표 설정 버튼에 이름이 있다", () => {
    /* 아이콘만 있는 버튼은 화면을 읽어주는 프로그램에서 '버튼'으로만 읽힌다 */
    expect(StockChart원문).toMatch(/aria-label="지표 설정"/);
  });
});
