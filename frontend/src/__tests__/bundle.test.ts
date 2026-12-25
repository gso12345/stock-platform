/**
 * 화면마다 처음 받는 JS 가 얼마나 되는가 —
 * "피드속도 처음 들어갈 때 느림"
 *
 * 두 번째부터는 괜찮은데 처음만 느리다면 서버 캐시로는 설명이 안 된다.
 * 빌드 산출물을 뜯어 보니 피드가 recharts 409KB 를 받고 있었다. 피드는
 * 차트를 한 장도 안 그리는데.
 *
 * 왜 딸려왔나 — recharts 가 clsx 를 의존한다. vite 설정이 묶음을 이름표로
 * 가르고 있어서(`{ "chart-recharts": ["recharts"] }`), rollup 이 recharts 에서
 * 도달 가능한 clsx 까지 그 청크로 끌어갔다. 그러자 clsx 를 쓰는 공용 ui
 * 청크가 차트 묶음을 import 하게 됐고, 결국 **모든 화면**이 recharts 를
 * 받았다.
 *
 * ── 이 파일이 preload 가 아니라 import 체인을 보는 이유 ──
 *
 * 처음에는 vite 의 modulepreload 목록을 세고 "707KB → 308KB" 라고 적었다.
 * 틀렸다. preload 목록에서 빼는 것은 `<link rel=modulepreload>` 를 지울
 * 뿐, import 문은 그대로라 같은 바이트를 **더 늦게** 받는다. 병렬이 직렬이
 * 되니 오히려 나빠진다.
 *
 * 그래서 여기서는 실제 import 문을 따라간다. 그것만이 "모듈 본문이 실행되기
 * 전에 반드시 받아야 하는 것" 이다.
 *
 * dist 가 없으면 건너뛴다(테스트가 빌드를 강요하지는 않는다).
 */
import { describe, it, expect } from "vitest";
import { readFileSync, existsSync, statSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { 화면원문 } from "@/test/screenSource";

const ASSETS = join(process.cwd(), "dist", "assets");
const 빌드있음 = existsSync(ASSETS);

/** 한 청크가 정적으로 import 하는 파일들 */
function 바로가져오는것(파일: string): string[] {
  const s = readFileSync(join(ASSETS, 파일), "utf8").slice(0, 8000);
  return [...s.matchAll(/from"\.\/([^"]+)"|import"\.\/([^"]+)"/g)]
    .map((m) => m[1] ?? m[2])
    .filter((f) => f.endsWith(".js"));
}

/** 라우트를 열 때 실제로 받아야 하는 청크 전부 (import 를 끝까지 따라간다) */
function 받는것(라우트: string): string[] {
  const 시작 = readdirSync(ASSETS).find((f) => f.startsWith(라우트) && f.endsWith(".js"));
  if (!시작) return [];
  const 본것 = new Set<string>();
  const 남은 = [시작];
  while (남은.length) {
    const f = 남은.pop()!;
    if (본것.has(f) || !existsSync(join(ASSETS, f))) continue;
    본것.add(f);
    남은.push(...바로가져오는것(f));
  }
  return [...본것];
}

const KB = (파일들: string[]) =>
  파일들.reduce((s, f) => s + statSync(join(ASSETS, f)).size, 0) / 1024;

describe.skipIf(!빌드있음)("첫 진입에 받는 JS", () => {
  it("피드가 recharts 를 안 받는다", () => {
    /* 여기가 알맹이다. 피드에는 차트가 없다 */
    const c = 받는것("Feed-");
    expect(c.length, "Feed 청크를 못 찾았다 — 빌드가 오래됐을 수 있다").toBeGreaterThan(0);
    expect(c.filter((f) => f.includes("recharts"))).toEqual([]);
  });

  it("차트 없는 화면들도 안 받는다", () => {
    /* clsx 가 차트 묶음에 섞이면 이 화면들이 한꺼번에 무거워진다 —
       실제로 대시보드·퀀트·관심종목이 다 recharts 를 받고 있었다 */
    for (const 라우트 of ["Dashboard-", "Quant-", "Watchlist-"]) {
      const c = 받는것(라우트);
      if (!c.length) continue;
      expect(c.filter((f) => f.includes("recharts")), 라우트).toEqual([]);
    }
  });

  it("피드가 받는 양이 520KB 를 넘지 않는다", () => {
    /* 고치기 전 817KB. 넉넉히 잡아도 이 선을 넘으면 뭔가 또 딸려온 것이다.
       500 → 510(2026-12): 앱을 열자마자 지난번 피드·공모주를 보여 주는 코드(queryPersist)가 모든 화면이 함께 받는
       뼈대(index)에 0.4KB 더해 500.4KB 가 됐다. 새로 딸려 온 묶음은 없다 — 포트폴리오 담기 창(10KB)은 그 글을 열 때
       따로 받게 뺐다(PostRow 의 lazy).
       510 → 515(2026-12-19): 국내 ETF 를 'KR' 대신 'ETF' 로 보이게(사용자: "한국 ETF는 KR로 나와") 검색창·시장 배지가
       ETF 판별(utils/etf, 1KB)을 쓴다 — 둘 다 모든 화면에 있어 그것이 종목 상세 묶음에서 뼈대로 옮겨 왔다(실측 510.26KB).
       새로 딸려 온 묶음은 없다.
       515 → 520(2026-12-20): 삼성 인터넷 다크 덧칠 안내 띠(layout/삼성다크안내 — 앱 틀이 어느 화면에서나 띄운다)와
       불러오기 표시 기본값판(settingsStore)이 뼈대에 1.5KB 더했다(실측 516.25KB). 띠만 따로 떼어도 0.6KB 라 선 안으로
       못 들어온다. 새로 딸려 온 묶음은 없다.
       그 띠는 같은 날 사용자 말("문구는 모두 삭제해줘")로 뺐다 — 실측 514.20KB. 선은 520 그대로 둔다
       (515 로 되돌리면 0.8KB 차이라 너무 빠듯하다) */
    const kb = KB(받는것("Feed-"));
    expect(kb, `피드가 ${kb.toFixed(0)}KB 를 받는다`).toBeLessThan(520);
  });

  it("포트폴리오 담기와 글 고치기 창은 피드가 처음 받는 것에 없다 — 여는 때 따로", () => {
    const 피드 = 받는것("Feed-");
    for (const 창 of ["PostPortfolio-", "PostEditor-"]) {
      expect(readdirSync(ASSETS).some((f) => f.startsWith(창)), `${창} 묶음을 못 찾았다`).toBe(true);
      expect(피드.filter((f) => f.startsWith(창)), `피드에 ${창} 이 딸려 왔다`).toEqual([]);
    }
  });

  it("내 자산도 이제는 recharts 를 미리 안 받는다", () => {
    /* 예전에는 반대였다 — "내 자산은 원그래프가 화면의 알맹이라
       목록보다 먼저 눈에 들어온다" 는 이유로 일부러 미리 받게 뒀다.
       그 배치에서는 맞는 판단이었다.

       지금은 원그래프가 '비중' 탭 안에 있다. 기본 탭('자산')을 여는
       사람은 그림을 아예 안 본다 — 그 사람에게 132KB 를 먼저 받게 할
       이유가 없다. 탭을 누르면 그때 받는다(차트틀이 동적으로 받는다). */
    const 자산 = 받는것("Portfolio-");
    expect(자산.length, "Portfolio 청크를 못 찾았다 — 빌드가 오래됐을 수 있다").toBeGreaterThan(0);
    expect(자산.filter((f) => f.includes("recharts"))).toEqual([]);
  });

  it("대시보드 첫 진입이 520KB 를 넘지 않고, 그래프 묶음을 안 받는다", () => {
    /* 앱을 열면 처음 뜨는 화면이다. 실측 482KB(2026-12). 대시보드에는 그래프가 없다(지수 그래프는 지수 상세
       화면) — 그래프 묶음(recharts 515KB · lightweight-charts 163KB)이 딸려 오면 여기서 걸린다.

       아이콘 묶음(vendor-lucide 50KB)을 풀어 화면마다 나눠 보기도 했다. 압축 전으로는 27KB 줄지만 압축하면
       0.5KB 뿐이고(아이콘 그림은 잘 줄어든다) 파일 수는 10 → 16 으로 늘어, 되돌렸다 — 한도는 압축 전으로 재니,
       압축 전만 줄이는 고침이 좋아 보이지 않게 주의한다 */
    const c = 받는것("Dashboard-");
    expect(c.length, "Dashboard 청크를 못 찾았다 — 빌드가 오래됐을 수 있다").toBeGreaterThan(0);
    expect(c.filter((f) => f.includes("recharts") || f.includes("chart-lw"))).toEqual([]);
    const kb = KB(c);
    expect(kb, `대시보드가 ${kb.toFixed(0)}KB 를 받는다`).toBeLessThan(520);
  });

  it("내 자산 첫 진입이 620KB 를 넘지 않는다", () => {
    /* 위 검사만 있으면 recharts 대신 다른 큰 것이 딸려 와도 통과한다.

       처음 잴 때 실측 508KB(압축 전)였다. recharts 를 미리 받던 때는 여기에
       515KB 가 더해져 1MB 를 넘었다. 한도는 그 사이에 그은 선이라,
       그래프 라이브러리 한 벌이 다시 들어오면 반드시 걸린다.

       600KB 에서 620KB 로 올렸다(2026-12) — 그때 실측 599.98KB 로 이미 선 위에 서 있었고, 대시보드 점검에서
       더한 0.8KB(실시간 다시 붙기 간격·뉴욕 시각으로 센 장 시간)는 내 자산 화면도 쓰는 코드다. 선을 올린
       까닭이 '그래프 한 벌' 을 잡는 데는 그대로 충분하다 */
    const kb = KB(받는것("Portfolio-"));
    expect(kb, `내 자산이 ${kb.toFixed(0)}KB 를 받는다`).toBeLessThan(620);
  });
});

describe("소스 쪽 약속", () => {
  it("묶음을 이름표가 아니라 경로로 가른다", () => {
    /* 배열 방식은 recharts 에서 도달 가능한 것을 전부 끌어간다.
       clsx 가 그렇게 끌려 들어갔다 */
    const s = readFileSync(join(process.cwd(), "vite.config.ts"), "utf8");
    expect(s).toMatch(/manualChunks\(id/);
    // 주석에 옛 방식을 예시로 적어 두므로, 실제 설정 값만 본다
    const 코드 = s.split("\n").filter((l) => !l.trim().startsWith("*") && !l.includes("//")).join("\n");
    expect(코드).not.toMatch(/manualChunks:\s*\{/);
  });

  it("공용 유틸을 차트 묶음에서 떼어 둔다", () => {
    const s = readFileSync(join(process.cwd(), "vite.config.ts"), "utf8");
    const i = s.indexOf("manualChunks(id");
    const 구역 = s.slice(i, i + 1400);
    // clsx 판정이 recharts 판정보다 앞에 있어야 한다
    const clsx = 구역.indexOf("clsx");
    const recharts = 구역.indexOf("chart-recharts");
    expect(clsx, "clsx 를 따로 빼는 규칙이 없다").toBeGreaterThan(-1);
    expect(clsx).toBeLessThan(recharts);
  });

  it("피드가 포트폴리오 그림을 정적으로 걸지 않는다", () => {
    /* 피드 목록은 원 그래프 대신 색 띠(포트폴리오띠)를 그린다 — 띠는 차트 묶음 없이 그린다. 원 그래프와 담기 창
       (PostPortfolio)은 글을 펼친 화면에서만 나오고, 거기서도 PortfolioSnapshot 이 차트를 따로 받는다 */
    const 읽기 = (길: string) => readFileSync(join(process.cwd(), "src", 길), "utf8");
    const 펼친것 = 읽기("components/community/post/PostPortfolio.tsx");
    const 피드 = 화면원문("pages/Feed.tsx").replace(펼친것, "");
    for (const s of [피드, 읽기("components/community/PortfolioStrip.tsx")]) {
      expect(s).not.toMatch(/^import PortfolioSnapshot from/m);
      expect(s).not.toMatch(/^import .*(PortfolioChart|PostPortfolio|PostEditor)/m);
      expect(s).not.toMatch(/from "recharts"/);
    }
    expect(피드).toMatch(/lazy\(\(\) => import\("\.\/PostPortfolio"\)\)/);
    expect(피드).toMatch(/lazy\(\(\) => import\("\.\/PostEditor"\)\)/);
    expect(읽기("components/portfolio/PortfolioSnapshot.tsx")).toMatch(/lazy\(\(\) => import\("\.\/PortfolioChart"\)\)/);
  });

  it("preload 를 손대서 해결한 척하지 않는다", () => {
    /* modulePreload 필터는 링크만 지운다 — 같은 바이트를 더 늦게 받게
       될 뿐이라 오히려 나빠진다. 한 번 그렇게 고쳤다가 되돌렸다 */
    const s = readFileSync(join(process.cwd(), "vite.config.ts"), "utf8");
    expect(s).not.toMatch(/resolveDependencies/);
  });
});
