/**
 * 투자자별 수급 — 외국인·기관·개인이 얼마나 사고 팔았나.
 *
 * 이 탭은 "서비스 준비중입니다" 안내판이었다. 그런데 백엔드는 진작 다 만들어
 * 두었다 — stocks.py 의 /KR/{symbol}/supply-demand 가 pykrx 로 일별 순매수
 * 거래대금을 돌려주고, 10분 캐시와 분당 10회 제한까지 걸려 있다. 프론트에서
 * 이 주소를 부르는 코드가 한 줄도 없었을 뿐이다.
 *
 * 값은 순매수 '거래대금'(원)이다. 주식 수가 아니라 금액이므로 억/조로 줄여
 * 읽는다. 음수면 순매도다.
 *
 * 세 가지를 같이 보여 준다.
 *   - 누적: 이 기간 동안 결국 누가 담았나 (숫자 셋으로 한눈에)
 *   - 일별: 언제 사고 언제 팔았나 — 날마다 한 막대에 산 쪽은 위로, 판 쪽은 아래로 쌓는다
 *   - 누적 흐름: 누가 꾸준히 담아 왔나 — 날마다 더한 선
 * 예전엔 일별을 투자자마다 따로 세운 막대(하루 세 개)로 그려, 120일이면 막대가 머리카락보다 가늘어 안 보였다.
 *
 * 그래프 모양·색은 다른 그래프와 같다(utils/chartTheme) — 외국인은 어느 화면에서나 1번 색.
 */
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import 차트틀 from "@/components/chart/ChartFrame";
import 계열토글, { use숨긴계열, 보이는계열 } from "@/components/chart/SeriesToggle";
import { 차트자리 } from "@/components/chart/ChartState";
import { 못불러옴 } from "@/components/ui";
import { Users } from "lucide-react";
import { stocksApi } from "@/api/stocks";
import { use저장된값 } from "@/hooks/useSaved";
import { 격자, 축, 툴팁, 영점, 계열표, 막대, 막대묶음, 막대커서, 선커서 } from "@/utils/chartTheme";

/* 재무제표 탭과 같은 색 규칙을 쓴다 — 화면마다 외국인 색이 달라지면 안 된다 */
const 색 = 계열표.수급;
const 이름 = { foreign: "외국인", institution: "기관", individual: "개인" } as const;
const 투자자 = ["foreign", "institution", "individual"] as const;

const 기간들 = [
  { id: 20,  label: "20일" },
  { id: 60,  label: "60일" },
  { id: 120, label: "120일" },
];
const 보기들 = [
  { id: "일별" as const, label: "일별" },
  { id: "누적" as const, label: "누적 흐름" },
];
type 보기 = typeof 보기들[number]["id"];

/** 거래대금을 사람이 읽는 단위로. 조·억까지만 내려간다 — 그 아래는 이 화면에서 의미가 없다 */
function 금액(v: number): string {
  const a = Math.abs(v);
  const 부호 = v < 0 ? "-" : "";
  if (a >= 1e12) return `${부호}${(a / 1e12).toFixed(1)}조`;
  if (a >= 1e8)  return `${부호}${Math.round(a / 1e8).toLocaleString("ko-KR")}억`;
  if (a >= 1e4)  return `${부호}${Math.round(a / 1e4).toLocaleString("ko-KR")}만`;
  return `${부호}${Math.round(a).toLocaleString("ko-KR")}`;
}

export default function SupplyDemandTab({ symbol, isMobile }: { symbol: string; isMobile: boolean }) {
  /* 기간·보기는 기억한다 — 60일로 보는 사람은 종목을 옮겨도 60일 */
  const [days, setDays] = use저장된값<number>("수급기간", 20,
    (v) => 기간들.some((g) => g.id === v) ? (v as number) : undefined);
  const [보는것, set보는것] = use저장된값<보기>("수급보기", "일별",
    (v) => 보기들.some((g) => g.id === v) ? (v as 보기) : undefined);

  const { data, isLoading, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["supply-demand", symbol, days],
    queryFn: () => stocksApi.getSupplyDemand(symbol, days),
    enabled: !!symbol,
    retry: 1,
    // 백엔드 캐시가 10분이라 그보다 자주 물어봐야 새 값이 안 나온다
    staleTime: 600_000,
    /* 기간을 바꾸는 동안 앞 그림을 옅게 둔다 — 예전엔 빈 화면에 도는 원으로 바뀌었다 돌아와 아래가 출렁였다 */
    placeholderData: (앞) => 앞,
  });

  const 행 = useMemo(() => data ?? [], [data]);

  const 누적 = useMemo(() => {
    const 합 = { foreign: 0, institution: 0, individual: 0 };
    for (const r of 행) {
      합.foreign     += r.foreign     || 0;
      합.institution += r.institution || 0;
      합.individual  += r.individual  || 0;
    }
    return 합;
  }, [행]);

  /* 날짜는 "2026-08-07" 로 온다. 가로축에 그대로 넣으면 스무 개가 겹치므로
     월/일만 남긴다. 누적 흐름은 날마다 더한 값 */
  const 차트데이터 = useMemo(() => {
    const 합 = { foreign: 0, institution: 0, individual: 0 };
    return 행.map((r) => {
      for (const k of 투자자) 합[k] += r[k] || 0;
      return {
        ...r, 날짜: r.date.slice(5).replace("-", "/"),
        누적_foreign: 합.foreign, 누적_institution: 합.institution, 누적_individual: 합.individual,
      };
    });
  }, [행]);

  /* 외국인·기관·개인 — 그래프 아래 이름표를 누르면 빼고 다시 누르면 넣는다(일별·누적 흐름이 같이 쓴다) */
  const [숨긴투자자, 투자자바꾸기] = use숨긴계열("수급");
  const 투자자계열 = 투자자.map((k) => ({ 칸: k as string, 이름: 이름[k], 색: 색[k] }));
  const { 보이는: 보이는투자자, 숨김: 숨긴칸 } = 보이는계열(투자자계열, 숨긴투자자);
  const 보임 = (k: string) => 보이는투자자.some((g) => g.칸 === k);

  const 높이 = isMobile ? 240 : 320;
  /* 기간·보기 — 앱의 다른 필터 칩과 같은 모양 */
  const 알약 = (켬: boolean) => `px-3 py-1.5 text-sm font-semibold rounded-lg transition-all ${
    켬 ? "bg-accent-blue text-white" : "bg-bg-card border border-border text-text-muted hover:text-text-primary"
  }`;
  const 기간고르기 = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex gap-1.5">
        {기간들.map(({ id: d, label }) => (
          <button key={d} aria-pressed={days === d} onClick={() => setDays(d)} className={알약(days === d)}>
            {label}
          </button>
        ))}
      </div>
      <div className="flex gap-1.5">
        {보기들.map(({ id, label }) => (
          <button key={id} aria-pressed={보는것 === id} onClick={() => set보는것(id)} className={알약(보는것 === id)}>
            {label}
          </button>
        ))}
      </div>
    </div>
  );

  if (isLoading) {
    return (
      <div className="flex flex-col gap-4">
        {기간고르기}
        <div role="status" aria-label="수급 불러오는 중" className="h-[104px] rounded-xl bg-bg-elevated animate-pulse" />
        <차트자리 높이={높이} />
      </div>
    );
  }

  /* 실패는 다시 누를 수 있게 — 예전엔 '잠시 후 다시 시도해 주세요' 글만 있고 누를 데가 없어 새로 고쳐야 했다 */
  if (isError && !행.length) {
    return (
      <div className="flex flex-col gap-4">
        {기간고르기}
        <div className="rounded-xl border border-border bg-bg-card">
          <못불러옴 사유={error} 다시={() => refetch()} compact />
        </div>
      </div>
    );
  }

  /* 데이터가 없는 경우가 실제로 있다 — KRX 조회가 막히거나(해외 IP 차단),
     신규 상장이라 기간이 안 채워졌거나. 그때 빈 차트를 그리면 축만 남아
     고장난 것처럼 보이므로 이유를 적어 준다. */
  if (!행.length) {
    return (
      <div className="flex flex-col gap-4">
        {기간고르기}
        <div className="rounded-xl border border-border bg-bg-card flex flex-col items-center justify-center py-20 gap-3">
          <Users size={36} className="text-text-muted/30" />
          <div className="text-center">
            <p className="text-text-primary font-semibold text-base">수급 데이터가 없어요</p>
            <p className="text-text-muted text-sm mt-1">이 종목은 아직 집계된 수급이 없습니다</p>
          </div>
        </div>
      </div>
    );
  }

  const 눈금간격 = Math.max(0, Math.floor(차트데이터.length / (isMobile ? 5 : 10)) - 1);
  /* 막대가 넉넉하면 쌓은 칸 사이에 바탕색 실선을 그어 가른다. 촘촘하면(120일) 그 선이 막대를 지워 버려 뺀다 */
  const 굵음 = 차트데이터.length <= 60;
  const 설명 = `${이름.foreign}·${이름.institution}·${이름.individual} ${보는것 === "일별" ? "일별 순매수" : "누적 순매수 흐름"}, 최근 ${days}일 — `
    + 투자자.map((k) => `${이름[k]} ${누적[k] >= 0 ? "+" : ""}${금액(누적[k])}`).join(", ");

  return (
    <div className="flex flex-col gap-4">
      {기간고르기}

      {/* 누적 순매수 — 결국 누가 담았나. 숫자는 글자색, 누구인지는 그래프와 같은 색 네모로 */}
      <div className="rounded-xl border border-border bg-bg-card overflow-hidden transition-opacity"
        style={{ opacity: isPlaceholderData ? 0.55 : 1 }} aria-busy={isPlaceholderData || undefined}>
        <div className="px-4 pt-3.5 pb-2">
          <span className="text-base font-semibold text-text-primary">누적 순매수</span>
          <span className="text-2xs text-text-dim ml-2">최근 {days}일 · 거래대금</span>
        </div>
        <div className="grid grid-cols-3 divide-x divide-border border-t border-border">
          {투자자.map((k) => {
            const v = 누적[k];
            const 샀나 = v >= 0;
            return (
              <div key={k} className="px-3 py-3.5 flex flex-col gap-1 items-center">
                <span className="text-2xs text-text-muted inline-flex items-center gap-1.5">
                  <span aria-hidden="true" data-testid="계열점" className="inline-block w-2 h-2 rounded-[2px]" style={{ background: 색[k] }} />
                  {이름[k]}
                </span>
                <span className="text-base font-mono font-bold num text-text-primary">
                  {샀나 ? "+" : ""}{금액(v)}
                </span>
                <span className="text-2xs text-text-dim">{샀나 ? "순매수" : "순매도"}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* 일별 — 언제 사고 언제 팔았나 / 누적 흐름 — 누가 꾸준히 담아 왔나 */}
      <div className="rounded-xl border border-border bg-bg-card overflow-hidden">
        <div className="px-4 pt-3.5 pb-1">
          <span className="text-base font-semibold text-text-primary">{보는것 === "일별" ? "일별 순매수" : "누적 순매수 흐름"}</span>
          {보는것 === "일별" && <span className="text-2xs text-text-dim ml-2">산 쪽은 위, 판 쪽은 아래</span>}
        </div>
        <div className="px-2 pb-3">
          <차트틀 height={높이} 설명={설명} 흐림={isPlaceholderData}>
            {(R) => 보는것 === "일별" ? (
              <R.BarChart data={차트데이터} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}
                stackOffset="sign" {...막대묶음} barCategoryGap={굵음 ? 막대묶음.barCategoryGap : "8%"}>
                <R.CartesianGrid {...격자} />
                <R.XAxis dataKey="날짜" {...축} interval={눈금간격} />
                <R.YAxis {...축} width={isMobile ? 46 : 58} tickFormatter={금액} />
                {/* 0선이 없으면 순매수와 순매도가 눈으로 안 갈린다 */}
                <R.ReferenceLine y={0} {...영점} />
                <R.Tooltip
                  {...툴팁}
                  cursor={막대커서}
                  formatter={(v: number, n: string) => [금액(v), 이름[n as keyof typeof 이름] ?? n]}
                />
                {투자자.filter(보임).map((k) => (
                  <R.Bar key={k} dataKey={k} stackId="수급" fill={색[k]} maxBarSize={막대.maxBarSize} isAnimationActive={false}
                    stroke={굵음 ? "var(--bg-card)" : undefined} strokeWidth={굵음 ? 1 : 0} />
                ))}
              </R.BarChart>
            ) : (
              <R.LineChart data={차트데이터} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
                <R.CartesianGrid {...격자} />
                <R.XAxis dataKey="날짜" {...축} interval={눈금간격} />
                <R.YAxis {...축} width={isMobile ? 46 : 58} tickFormatter={금액} />
                <R.ReferenceLine y={0} {...영점} />
                <R.Tooltip
                  {...툴팁}
                  cursor={선커서}
                  formatter={(v: number, n: string) => [금액(v), 이름[n.replace("누적_", "") as keyof typeof 이름] ?? n]}
                />
                {투자자.filter(보임).map((k) => (
                  <R.Line key={k} type="monotone" dataKey={`누적_${k}`} stroke={색[k]} strokeWidth={2}
                    dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--bg-card)" }} isAnimationActive={false} />
                ))}
              </R.LineChart>
            )}
          </차트틀>
          <div className="pt-1.5">
            <계열토글 이름="그래프에 넣을 투자자" 계열들={투자자계열} 숨김={숨긴칸} 바꾸기={투자자바꾸기} />
          </div>
        </div>
      </div>
    </div>
  );
}
