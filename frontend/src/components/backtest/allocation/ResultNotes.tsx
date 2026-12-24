/** 결과를 읽을 때 알아 둘 것 — 기간이 짧아진 까닭, 실제로 담은 자산. */
import { Suspense } from "react";
import { Card } from "@/components/ui";
import type { 자산배분결과 } from "@/api/stocks";
import { AlertTriangle, Info } from "lucide-react";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 툴팁, 조각색, 원조각 } from "@/utils/chartTheme";
import { 차트틀 } from "@/components/chart/LazyChartFrame";

/** **누구 때문에 기간이 짧아졌나.**
 *
 *  ── 무엇이 문제였나 ──────────────────────────────────────
 *
 *  모든 자산에 값이 있는 날만 잰다. 2015년에 생긴 ETF 와 1993년부터
 *  있는 지수를 같이 담으면 2015년부터만 재진다 — 그 처리 자체는 맞다.
 *  없는 쪽을 0 으로 치면 포트폴리오가 반토막 난 것처럼 보이고, 마지막
 *  값을 끌어다 쓰면 상장 전에 이미 갖고 있던 셈이 된다.
 *
 *  문제는 **말을 안 했다는 것**이다. 화면에는 '2015-01-02 ~ 2024-12-31'
 *  만 떴다. 1993년부터 재려던 사람은 왜 사라졌는지 알 수 없고, 기간을
 *  늘려도 또 같은 결과가 나오고, 무엇을 빼야 길어지는지도 모른다.
 *  '20년을 쟀다' 고 믿은 채 10년짜리 성적을 읽는 일도 생긴다.
 *
 *  ── 누구를 지목하나 ──────────────────────────────────────
 *
 *  **시작을 늦춘 자산**은 자료가 제일 늦게 시작하는 것이고, 그게 곧
 *  결과의 시작일이다. 같은 날 시작하는 자산이 둘이면 둘 다 적는다 —
 *  하나만 빼서는 기간이 안 늘어나기 때문이다.
 *
 *  끝을 앞당긴 자산도 같은 식으로 본다(상장폐지·거래정지).
 */
/** 이만큼은 '짧아졌다' 고 안 본다.
 *
 *  요청한 시작일이 주말·휴장일이면 자료는 다음 거래일부터고, 끝을 오늘로 잡으면 자료는 마지막 거래일까지다.
 *  그때마다 '모든 자산의 시세가 11-07부터라 못 쟀어요 — 빼거나 확장을 켜세요' 라고 하면 **거짓 경고**다(담은 자산을
 *  전부 범인으로 몬다. 실제로 토요일을 시작일로 돌려 보고 찾았다). 추석·설 연휴는 7일까지 쉬므로 열흘을 둔다 —
 *  10년을 재다가 열흘이 빠지는 것은 결과를 바꾸지 않는다. */
export const 봐줄날 = 10;
const 날차이 = (가: string, 나: string) => Math.abs(Date.parse(나) - Date.parse(가)) / 86_400_000;

/** 시작을 늦춘·끝을 앞당긴 자산의 이름들 — 없으면 둘 다 빈 목록(경고 상자를 그릴지도 이걸로 본다) */
export function 짧아진자산(r: 자산배분결과): { 늦게시작: string[]; 일찍끝남: string[] } {
  const 범위 = r.asset_range;
  if (!범위) return { 늦게시작: [], 일찍끝남: [] };

  const 이름 = (심볼: string) =>
    (r.assets ?? []).find((a) => a.symbol === 심볼)?.name || 심볼;

  /** 그 날짜에 걸린 자산들 — 같은 날이면 다 적는다 */
  const 걸린것 = (뽑기: "first" | "last", 날: string) =>
    Object.entries(범위)
      .filter(([, v]) => v[뽑기] === 날)
      .map(([심볼]) => 이름(심볼));

  //: 요청보다 늦게 시작했나 / 일찍 끝났나
  const 늦게시작 = r.requested_start && r.start_date > r.requested_start
    && 날차이(r.requested_start, r.start_date) > 봐줄날
    ? 걸린것("first", r.start_date) : [];
  const 일찍끝남 = r.requested_end && r.end_date < r.requested_end
    && 날차이(r.end_date, r.requested_end) > 봐줄날
    ? 걸린것("last", r.end_date) : [];

  return { 늦게시작, 일찍끝남 };
}

/** 결과 아래 안내 한 칸 — 경고면 노란 상자와 느낌표, 아니면 흐린 상자와 i */
export function 안내상자({ 경고 = false, children }: { 경고?: boolean; children: React.ReactNode }) {
  return (
    <div className={`flex items-start gap-2 rounded-xl px-3 py-2.5 ${경고
      ? "bg-accent-yellow/10 border border-accent-yellow/25" : "bg-bg-elevated/60"}`}
         role={경고 ? "note" : undefined}>
      {경고
        ? <AlertTriangle size={14} aria-hidden className="text-accent-yellow flex-shrink-0 mt-0.5" />
        : <Info size={14} aria-hidden className="text-text-dim flex-shrink-0 mt-0.5" />}
      <div className="flex-1 min-w-0 flex flex-col gap-1">{children}</div>
    </div>
  );
}

export function 기간이짧아진이유({ r }: { r: 자산배분결과 }) {
  const { 늦게시작, 일찍끝남 } = 짧아진자산(r);
  if (!늦게시작.length && !일찍끝남.length) return null;

  return (
    <p className="text-xs text-text-secondary break-keep">
      {늦게시작.length > 0 && (
        <>
          <b className="text-text-primary">{늦게시작.join(" · ")}</b>의 시세가 {r.start_date}부터라
          그 앞은 못 쟀어요{r.requested_start && ` (${r.requested_start}부터 요청)`}.
          {" "}그 자산을 빼거나, ETF라면 ‘확장’을 켜면 더 길게 잴 수 있어요.
        </>
      )}
      {늦게시작.length > 0 && 일찍끝남.length > 0 && <br />}
      {일찍끝남.length > 0 && (
        <>
          <b className="text-text-primary">{일찍끝남.join(" · ")}</b>의 시세가 {r.end_date}까지라
          그 뒤는 못 쟀어요{r.requested_end && ` (${r.requested_end}까지 요청)`}.
        </>
      )}
    </p>
  );
}

/** 무엇을 어떤 비중으로 담았나.
 *
 *  결과만 보고 있으면 **무슨 조합이었는지 잊는다** — 특히 저장해 둔
 *  실험을 나중에 열었을 때 그렇다. 설정 화면으로 돌아가 확인해야 하는데,
 *  그러면 결과가 화면에서 사라진다.
 *
 *  서버가 준 비중을 그대로 쓴다. 화면에서 다시 계산하면 '동일 비중' 이나
 *  '합이 100이 아닌 입력' 을 서버와 다르게 풀 수 있고, 그러면 결과를
 *  낸 비중과 화면에 적힌 비중이 달라진다. */
export function 담은자산({ r }: { r: 자산배분결과 }) {
  const 것들 = r.assets ?? [];
  if (!것들.length) return null;
  /* 서버는 비율(0.6)로 준다 — 합으로 나눈 값이다. 퍼센트로 보여 준다. */
  const 합 = 것들.reduce((a, x) => a + (Number(x.weight) || 0), 0);
  const 조각들 = 것들.map((a, i) => ({
    key: `${a.market}:${a.symbol}`,
    name: a.name || a.symbol,
    몫: 합 > 0 ? (Number(a.weight) || 0) / 합 * 100 : 0,
    색: 조각색(i, 것들.length),
  }));
  /* 비중 0 인 자산은 원에 안 그린다 — 빈 조각은 선 하나로 남아 헷갈린다 */
  const 그릴것 = 조각들.filter((x) => x.몫 > 0);
  const 넓음 = use넓은화면();
  const 원높이 = 넓음 ? 220 : 180;
  return (
    <Card className="flex flex-col gap-3">
      <span className="text-base font-semibold text-text-primary">담은 자산</span>
      {/* 내 자산 화면과 같은 모양 — 원그래프 옆에 색 점과 비중 */}
      <div className="flex flex-col sm:flex-row gap-3 sm:gap-4 items-center sm:items-start">
        <div className="flex-shrink-0 w-full sm:w-44 lg:w-56" data-testid="담은자산-원">
          <Suspense fallback={<div style={{ height: 원높이 }} />}>
            <차트틀 height={원높이}>
              {(R: any) => (
                <R.PieChart>
                  <R.Pie data={그릴것} dataKey="몫" nameKey="name"
                         cx="50%" cy="50%" outerRadius={넓음 ? 92 : 72} innerRadius={넓음 ? 40 : 30}
                         {...원조각}>
                    {그릴것.map((x) => <R.Cell key={x.key} fill={x.색} />)}
                  </R.Pie>
                  <R.Tooltip {...툴팁} itemStyle={{ color: "var(--text-primary)" }} formatter={(v: number, n: string) => [`${v.toFixed(1)}%`, n]} />
                </R.PieChart>
              )}
            </차트틀>
          </Suspense>
        </div>
        <div className="flex-1 min-w-0 w-full self-center flex flex-col gap-1.5">
          {조각들.map((x) => (
            <div key={x.key} className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: x.색 }} />
              <span className="text-xs text-text-primary truncate flex-1 min-w-0">{x.name}</span>
              <div className="w-16 h-1.5 bg-bg-elevated rounded-full overflow-hidden flex-shrink-0 hidden sm:block">
                <div className="h-full rounded-full" style={{ width: `${Math.min(x.몫, 100)}%`, background: x.색 }} />
              </div>
              <span className="text-xs font-mono tabular-nums text-text-secondary w-12 text-right flex-shrink-0">
                {x.몫.toFixed(1)}%
              </span>
            </div>
          ))}
        </div>
      </div>
      {/* 실제로 계산에 쓴 비중이라고 말해 준다 — '동일 비중' 을 골랐으면
          내가 적은 수와 다를 수 있다. */}
      <p className="text-2xs text-text-dim break-keep">
        계산에 실제로 쓴 비중이에요.
      </p>
    </Card>
  );
}
