/** 요약 카드 — 지금 얼마인가, 얼마나 벌었나, 매입금액과 환율, 아주 넓은 화면에서는 구성까지. */
import { useMemo } from "react";
import { Card, ChangeBadge } from "@/components/ui";
import { Landmark, Receipt, PieChart as PieIcon } from "lucide-react";
import { 조각색 } from "@/utils/chartTheme";
import { resolveAssetClass } from "@/utils/assetClass";
import type { EnrichedItem } from "@/types/portfolio";
import { use돈 } from "@/hooks/useMoney";
import type { AssetClass } from "@/utils/assetClass";
import type { 보유합계 } from "./holdingsSummary";

export function 요약뼈대({ displaySummary, exchangeRate }: { displaySummary: 보유합계; exchangeRate: number }) {
  const 돈 = use돈();
  return (
    <Card className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between lg:gap-10 lg:px-6 lg:py-5">
      <div className="flex flex-col gap-1.5">
        <span className="text-2xs text-text-muted">평가금액</span>
        {/* 평가금액과 손익은 시세를 받아야 안다. 매입가로 대신 채우면
            그건 그냥 틀린 숫자다 — 여기만 뼈대로 둔다 */}
        <div className="h-6 w-40 rounded bg-bg-elevated animate-pulse" />
        <div className="h-3 w-32 rounded bg-bg-elevated animate-pulse" />
      </div>
      {/* 매입금액과 환율은 시세와 아무 상관이 없다. 내가 얼마에 샀는지는
          보유 목록에 이미 들어 있고, 환율은 따로 받는다.
          그런데도 셋을 통째로 뼈대로 두고 있었다 — 시세가 늦는 동안
          화면 전체가 '아무것도 없는 곳' 으로 보이던 이유다.
          아는 것부터 적어 두면 그 사이가 훨씬 짧게 느껴진다 */}
      <div className="grid grid-cols-2 gap-2 pt-2.5 border-t border-border/50 lg:border-t-0 lg:pt-0 lg:gap-x-10">
        {[
          { label: "매입금액", value: 돈.원(displaySummary.totalCost) },
          { label: "적용 환율", value: `${Math.round(exchangeRate).toLocaleString("ko-KR")}원` },
        ].map((c) => (
          <div key={c.label} className="flex flex-col gap-1">
            <span className="text-2xs text-text-dim">{c.label}</span>
            <span className="text-sm font-mono font-semibold text-text-primary num">{c.value}</span>
          </div>
        ))}
      </div>
    </Card>
  );
}

export function 요약카드({ isLoggedIn, displaySummary, allDisplayEnriched, assetFilterTab, 시세전부실패, exchangeRate }: {
  isLoggedIn: boolean;
  displaySummary: 보유합계;
  allDisplayEnriched: EnrichedItem[];
  assetFilterTab: AssetClass | "전체";
  시세전부실패: boolean;
  exchangeRate: number;
}) {
  const 돈 = use돈();
  /* 숫자만 바뀌면 '전체 합계인 줄' 알고 오해한다. 카드 이름에 무엇의
     합계인지 같이 적는다 — '총 평가금액' vs '채권 평가금액' */
  const 요약범위 = assetFilterTab === "전체" ? "총" : assetFilterTab;

  /* 아주 넓은 화면(xl)의 요약 카드 네 번째 칸 — 구성. 자산유형별 한 줄 막대와 비중 위 세 종목.
     PC 에서는 요약 카드 옆이 비어 있었고, 구성은 '비중' 탭을 눌러야만 보였다(사용자: "내자산 PC버전에서도
     최적화된 화면"). 비중 탭처럼 자산유형 탭과 상관없이 전체 보유로 세고, 같은 종목을 여러 포트폴리오에
     담았으면 한 줄로 합친다. 색은 원그래프와 같은 차례(큰 것부터 PIE_COLORS)다. 비중은 금액이 아니라 안 가린다 */
  const 구성요약 = useMemo(() => {
    const 값 = (e: EnrichedItem) => Math.max(0, e.currentValueKRW);
    const 총 = allDisplayEnriched.reduce((s, e) => s + 값(e), 0);
    if (!(총 > 0)) return null;
    const 유형 = new Map<string, number>();
    const 종목 = new Map<string, { 이름: string; 값: number }>();
    for (const e of allDisplayEnriched) {
      const k = resolveAssetClass(e);
      유형.set(k, (유형.get(k) ?? 0) + 값(e));
      const 열쇠 = `${e.market}:${e.symbol}`;
      const 있던 = 종목.get(열쇠);
      if (있던) 있던.값 += 값(e);
      else 종목.set(열쇠, { 이름: e.name || e.symbol, 값: 값(e) });
    }
    const 큰순 = <T extends { 비중: number }>(줄: T[]) => 줄.filter((u) => u.비중 > 0).sort((a, b) => b.비중 - a.비중);
    return {
      유형들: 큰순([...유형].map(([이름, v]) => ({ 이름, 비중: (v / 총) * 100 }))),
      위: 큰순([...종목].map(([키, s]) => ({ 키, 이름: s.이름, 비중: (s.값 / 총) * 100 }))).slice(0, 3),
    };
  }, [allDisplayEnriched]);

  return (
    <Card className={`flex flex-col p-0 overflow-hidden lg:grid lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,0.9fr)] ${
      구성요약 ? "xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)_minmax(0,0.8fr)_minmax(0,1.25fr)]" : ""} ${!isLoggedIn ? "opacity-90" : ""}`}>
      {/* 지금 얼마인가 */}
      <div className="flex flex-col gap-1 px-4 pt-4 pb-3.5 lg:px-6 lg:py-5 lg:justify-center">
        <span className="text-2xs text-text-muted">{요약범위} 평가금액</span>
        <span className={`text-3xl leading-none font-mono font-bold num ${
          시세전부실패 ? "text-text-secondary" : "text-text-primary"
        }`}>
          {돈.원(displaySummary.totalValue)}
        </span>
        {/* 시세를 하나도 못 받았으면 이 숫자는 **매입금액**이다.
            그렇게 만들어 둔 이유가 있다(원화로 입력한 해외 종목에
            환율을 두 번 곱하는 사고를 막는다). 문제는 화면이 그
            사실을 어디에도 안 적었다는 것이다 — 평가손익이 +0원
            으로 뜨고, 사람은 그걸 '본전' 으로 읽는다.
            실제로는 '모른다' 가 맞는 답이다. */}
        {시세전부실패 && (
          <span className="text-2xs text-accent-yellow break-keep">
            지금 시세를 못 받았어요. 매입금액을 그대로 보여 주는 중이라
            손익은 아직 알 수 없어요.
          </span>
        )}
      </div>

      {/* 얼마나 벌었나 — 줄마다 하나씩 */}
      <div className="flex flex-col gap-2 px-4 py-3 bg-bg-elevated/40 border-y border-border/50 lg:border-y-0 lg:border-x lg:justify-center lg:px-6 lg:gap-3">
        {[
          { label: "평가손익", 금액: displaySummary.totalPnl,             비율: displaySummary.totalRate },
          { label: "오늘",     금액: displaySummary.totalDailyChangeKRW,  비율: displaySummary.totalDailyChangeRate },
        ].map((행) => (
          <div key={행.label} className="flex items-baseline justify-between gap-3">
            <span className="text-xs text-text-muted shrink-0">{행.label}</span>
            {/* 관심종목·퀀트와 같은 부품을 쓴다. 같은 것이 화면마다
                다른 모양이면 읽는 사람이 매번 다시 익혀야 한다 */}
            <ChangeBadge value={행.비율} 금액={행.금액} 통화="KRW" className="text-sm" 내돈 />
          </div>
        ))}
      </div>

      {/* 참고값 */}
      <div className="grid grid-cols-2 gap-2 px-4 py-3 lg:grid-cols-1 lg:content-center lg:gap-3 lg:px-6">
        {[
          { label: "매입금액", value: 돈.원(displaySummary.totalCost), icon: Receipt },
          { label: "적용 환율", value: `${Math.round(exchangeRate).toLocaleString("ko-KR")}원`, icon: Landmark },
        ].map((c) => (
          <div key={c.label} className="flex flex-col gap-0.5 min-w-0">
            <span className="text-2xs text-text-dim flex items-center gap-1">
              <c.icon size={11} />{c.label}
            </span>
            <span className="text-sm font-mono font-semibold text-text-secondary num truncate">{c.value}</span>
          </div>
        ))}
      </div>

      {/* 구성 — 아주 넓은 화면에서만(위 구성요약 주석) */}
      {구성요약 && (
        <div className="hidden xl:flex flex-col justify-center gap-2 px-6 py-4 border-l border-border/50 min-w-0"
          role="group" aria-label="구성">
          <span className="text-2xs text-text-muted flex items-center gap-1">
            <PieIcon size={11} />{assetFilterTab === "전체" ? "구성" : "전체 구성"}
          </span>
          <div className="flex h-2 rounded-full overflow-hidden bg-bg-elevated" role="img"
            aria-label={`자산유형별 ${구성요약.유형들.map((u) => `${u.이름} ${u.비중.toFixed(0)}%`).join(", ")}`}>
            {구성요약.유형들.map((u, i) => (
              <span key={u.이름} style={{ width: `${u.비중}%`, background: 조각색(i, 구성요약.유형들.length) }} />
            ))}
          </div>
          <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-2xs text-text-secondary">
            {구성요약.유형들.map((u, i) => (
              <span key={u.이름} className="flex items-center gap-1 whitespace-nowrap">
                <span className="w-1.5 h-1.5 rounded-full flex-shrink-0" style={{ background: 조각색(i, 구성요약.유형들.length) }} />
                {u.이름} <b className="font-mono num font-semibold text-text-primary">{u.비중.toFixed(0)}%</b>
              </span>
            ))}
          </div>
          <ol className="flex flex-col gap-0.5" aria-label="비중 위 세 종목">
            {구성요약.위.map((w) => (
              <li key={w.키} className="flex items-center justify-between gap-2 text-xs">
                <span className="truncate text-text-secondary">{w.이름}</span>
                <span className="font-mono num font-semibold text-text-primary">{w.비중.toFixed(1)}%</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Card>
  );
}
