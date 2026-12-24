/** 실적발표 — '뉴스/공시' 탭의 '공시·실적' 칸 맨 위.
 *
 * 사용자: "실적발표일을 공시쪽으로 옮겨줘". 예전엔 두 군데로 갈라져 있었다 — 종목 이름 밑의 '실적 D-12' 배지와, 뉴스
 * 80건 아래에 묻힌 카드. 배지 때문에 종목을 열 때마다 제일 느린 요청(야후, 처음이면 1~3초)을 하나 더 기다렸다.
 * 이제 한 자리에 있고, 이 칸을 열 때만 묻는다. ETF 는 실적이 없다 — 부르는 쪽이 아예 그리지 않는다.
 */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays } from "lucide-react";
import { stocksApi } from "@/api/stocks";
import { 못불러옴 } from "@/components/ui";
import { SectionTitle } from "@/components/stock/DetailBits";
import { 원화인가, 환산값, 가격글, type 돈표기 } from "@/utils/stockFormat";
import { fmtKRW, fmtUSD } from "@/utils/formatters";
import { 받는중이면재촉, 더올까 } from "@/utils/refetch";

/** 그 날까지 며칠 남았나 — 오늘이면 0, 지났으면 음수, 날짜 꼴이 아니면 null.
 *  "2026-01-28" 을 그대로 new Date 에 넣으면 세계표준시 자정이라 사는 곳에 따라 하루가 밀린다 — 연·월·일로 잘라 센다 */
export function 남은날(날짜: string | null | undefined, 지금: Date = new Date()): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(날짜 ?? "");
  if (!m) return null;
  const 그날 = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])).getTime();
  const 오늘 = new Date(지금.getFullYear(), 지금.getMonth(), 지금.getDate()).getTime();
  return Math.round((그날 - 오늘) / 86_400_000);
}

const 디데이 = (남음: number) => (남음 === 0 ? "오늘" : `D-${남음}`);

export default function 실적발표({ market, symbol, 돈, 없을때 = null }: {
  market: string;
  symbol: string;
  /** 금액 적기 — 해외 종목을 원화로 보면 원화로 */
  돈: 돈표기;
  /** 일정도 지난 실적도 없을 때 대신 그릴 것(국내는 아래 공시 목록이 있어 아무것도 안 그린다) */
  없을때?: React.ReactNode;
}) {
  const qc = useQueryClient();
  const { data, isLoading, isError, error, refetch, dataUpdatedAt } = useQuery({
    queryKey: ["earnings", market, symbol],
    queryFn: () => stocksApi.getEarnings(market, symbol),
    enabled: !!symbol,
    staleTime: 3_600_000,
    retry: 1,
    refetchInterval: 받는중이면재촉,
  });
  /* 서버가 아직 받는 중이라며 빈 실적을 먼저 줬다 — 다시 묻는 동안은 '없음' 이 아니라 받는 중이다 */
  const 오는중 = dataUpdatedAt > 0 && 더올까(qc.getQueryState(["earnings", market, symbol]));
  const fmt = (v: number | null | undefined) =>
    v == null ? "—" : 원화인가(돈) ? fmtKRW(환산값(v, 돈)) : fmtUSD(v);

  const 날들 = (data?.upcoming ?? [])
    .map((날) => ({ 날, 남음: 남은날(날) }))
    .filter((x): x is { 날: string; 남음: number } => x.남음 != null)
    .sort((a, b) => a.남음 - b.남음);
  /* 서버가 며칠 묵은 일정을 줄 수 있다(담아 둔 값) — 지난 날짜를 '다음 발표일' 이라고 적지 않는다 */
  const 앞으로 = 날들.filter((x) => x.남음 >= 0);
  const 지난날 = 앞으로.length ? undefined : 날들[날들.length - 1];
  const 지난실적 = data?.history ?? [];

  if (isLoading || (오는중 && !날들.length && !지난실적.length)) return (
    <div role="status" aria-label="실적발표 불러오는 중"
         className="rounded-xl border border-border bg-bg-card p-4 flex flex-col gap-3 animate-pulse">
      <div className="h-4 w-20 rounded bg-bg-elevated" />
      <div className="h-8 w-44 rounded-lg bg-bg-elevated" />
    </div>
  );
  if (isError && !data) return (
    <div className="rounded-xl border border-border bg-bg-card">
      <못불러옴 사유={error} 다시={() => refetch()} compact />
    </div>
  );
  if (!날들.length && !지난실적.length) return <>{없을때}</>;

  return (
    <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
      <div className="px-4 py-3 border-b border-border flex items-center justify-between">
        <h2 className="text-base font-semibold text-text-primary">실적발표</h2>
        <CalendarDays size={14} className="text-text-muted" />
      </div>
      <div className="p-4 flex flex-col gap-4">
        {날들.length > 0 && (
          <div>
            <SectionTitle>{앞으로.length ? "다음 발표일" : "지난 발표일"}</SectionTitle>
            <div className="flex flex-wrap gap-2">
              {(앞으로.length ? 앞으로 : [지난날!]).map(({ 날, 남음 }, i) => (
                <span key={날} className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-accent-blue/10 border border-accent-blue/30 text-accent-blue text-sm font-mono font-semibold whitespace-nowrap">
                  {날.slice(0, 10)}
                  {남음 >= 0 && i === 0 && <span className="font-sans">{디데이(남음)}</span>}
                </span>
              ))}
              {/* 예상치는 다음 발표의 것이다 — 일정이 지났으면 같이 뺀다. 매출 예상도 같이 온다(예전엔 EPS 만 쓰고 버렸다) */}
              {앞으로.length > 0 && data?.eps_estimate != null && (
                <span className="px-3 py-1.5 rounded-lg bg-bg-elevated border border-border text-text-muted text-sm whitespace-nowrap">
                  EPS 예상: {가격글(data.eps_estimate, 돈) ?? "—"}
                </span>
              )}
              {앞으로.length > 0 && data?.revenue_estimate != null && (
                <span className="px-3 py-1.5 rounded-lg bg-bg-elevated border border-border text-text-muted text-sm whitespace-nowrap">
                  매출 예상: {fmt(data.revenue_estimate)}
                </span>
              )}
            </div>
          </div>
        )}
        {지난실적.length > 0 && (
          <div>
            <SectionTitle>과거 실적</SectionTitle>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-text-muted border-b border-border">
                    <th className="text-left pb-2 font-medium">연도</th>
                    <th className="text-right pb-2 font-medium">매출</th>
                    <th className="text-right pb-2 font-medium">순이익</th>
                  </tr>
                </thead>
                <tbody>
                  {[...지난실적].reverse().map((row) => (
                    <tr key={row.period} className="border-b border-border/30 hover:bg-bg-hover">
                      <td className="py-1.5 font-mono text-text-muted">{row.period}</td>
                      {/* 값은 글자색 — 초록·빨강은 오름·내림 색(설정에 따라 뜻이 바뀐다)이라 '흑자·적자' 를 칠하면 반대로
                          읽힌다. 적자는 '-' 가 말한다 */}
                      <td className="py-1.5 text-right font-mono text-text-primary num">{fmt(row.revenue)}</td>
                      <td className="py-1.5 text-right font-mono text-text-primary num">{fmt(row.earnings)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
