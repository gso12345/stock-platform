/**
 * 투자 대가 한 사람 — 최근 13F 의 평가액·분기, 보유 종목과 앞 분기보다 바뀐 것.
 *
 * 탭: 보유 종목(GuruHoldings — 거르기·찾기·정렬) · 비중(원그래프) · 분기별 흐름 · 비교(다른 대가와 겹치는 종목, GuruCompare).
 * 고른 탭과 견줄 대가는 주소에 남는다(?view= · ?with=).
 *
 * 휴대폰은 요약을 세 줄로 줄여 보유 종목이 첫 화면에 보이게 한다 — 예전엔 네 칸 요약·담기 단추·수익률·겹치는 종목 카드를
 * 지나 두 화면을 내려야 첫 종목이 나왔다. 폭 1280px 부터는 왼쪽에 요약과 목록, 오른쪽에 나머지를 나란히 놓는다 — 그보다
 * 좁으면(태블릿 가로) 오른쪽 칸이 250px 이라 수익률 글이 갈라진다.
 */
import { Suspense, lazy, useMemo } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Crown } from "lucide-react";
import { gurusApi, type 대가상세 } from "@/api/gurus";
import { Card, RowSkeleton, UnderlineTabs, cn, 못불러옴, 빈화면 } from "@/components/ui";
import { BackButton } from "@/components/ui/BackButton";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { use보던것 } from "@/hooks/useViewState";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { fmtUSD } from "@/utils/formatters";
import { 응답코드 } from "@/utils/errors";
import { 공시안내, 분기이름, 날짜글, 종목수글, 받지못함 } from "@/components/gurus/GuruCommon";
import {
  겹치는종목칸, 공시뒤수익률칸, 대가비중칸, 분기흐름칸, 수익률한줄, 원화어림글, 팔로우단추, use내해외보유,
} from "@/components/gurus/GuruExtras";
import 대가견주기 from "@/components/gurus/GuruCompare";
import 보유종목 from "@/components/gurus/GuruHoldings";

/* 담기 창(관심종목·내 포트폴리오)은 누를 때만 쓰인다 — 피드 글의 포트폴리오 담기처럼 따로 받는다 */
const 대가담기 = lazy(() => import("@/components/gurus/SaveGuruPortfolio"));

const 받는중_간격 = 5_000;

function 없는사람인가(e: unknown): boolean {
  return 응답코드(e) === 404;
}

/** 사람마다 새로 그린다 — 견주던 대가로 넘어가도 앞 사람에게 친 '찾는 말' 이 남지 않는다 */
export default function GuruDetail() {
  const { id = "" } = useParams();
  return <대가한사람 key={id} id={id} />;
}

function 대가한사람({ id }: { id: string }) {
  const { data, error, isLoading, refetch } = useQuery({
    queryKey: ["guru", id],
    queryFn: () => gurusApi.detail(id),
    staleTime: 10 * 60_000,
    refetchInterval: (q) => (q.state.data?.refreshing && !q.state.data?.loaded ? 받는중_간격 : false),
    retry: (n, e) => !없는사람인가(e) && n < 2,
  });
  use문서제목(data?.name ? `${data.name} 포트폴리오` : "투자 대가");

  return (
    <div className="flex flex-col gap-4 max-w-4xl xl:max-w-6xl mx-auto pb-20">
      <div className="flex items-start gap-3 min-w-0">
        {/* 종목 상세와 같은 뒤로 단추 — 주소로 바로 열었으면 대가 목록으로 */}
        <BackButton className="mt-0.5" 갈곳="/gurus" />
        {data && (
          <div className="min-w-0 flex-1">
            <h1 className="text-2xl font-bold text-text-primary leading-tight">{data.name}</h1>
            <p className="text-text-muted text-xs mt-0.5 break-keep">{data.en} · {data.firm} · {data.style}</p>
          </div>
        )}
        {data && <팔로우단추 id={data.id} 이름={data.name} />}
      </div>
      {isLoading ? (
        <RowSkeleton rows={6} />
      ) : !data ? (
        없는사람인가(error) ? (
          <빈화면 icon={Crown} title="모르는 투자자예요" hint="주소가 바뀌었을 수 있어요. 목록에서 다시 골라 주세요." />
        ) : (
          <못불러옴 사유={error} 다시={() => refetch()} />
        )
      ) : data.loaded ? (
        <공시내용 data={data} />
      ) : data.failed ? (
        <받지못함 needsContact={data.needs_contact} 다시={() => refetch()} />
      ) : (
        <>
          <p className="text-xs text-text-muted" role="status">SEC 에서 공시를 받는 중이에요 — 처음 한 번은 몇 분 걸려요</p>
          <RowSkeleton rows={6} />
        </>
      )}
    </div>
  );
}

function 공시내용({ data }: { data: 대가상세 }) {
  const 넓음 = use넓은화면(1280);
  const 환율 = useExchangeRate();
  const 내것 = use내해외보유();
  const { 값, 고치기 } = use보던것();
  const 보유 = useMemo(() => data.holdings ?? [], [data]);
  const 원화 = 원화어림글(data.total, 환율);

  /* 비중 — 내 자산 '비중' 과 같은 원그래프(종목별 · 업종별). 업종을 못 받았으면 종목별만 */
  const 탭들 = [
    { id: "holdings", label: "보유 종목" },
    ...(보유.some((h) => h.value > 0) ? [{ id: "weights", label: "비중" }] : []),
    ...(data.flow && data.flow.periods.length >= 2 ? [{ id: "flow", label: "분기별 흐름" }] : []),
    { id: "compare", label: "비교" },
  ];
  const 탭 = 탭들.find((t) => t.id === 값.get("view"))?.id ?? "holdings";

  /* 사용자: "투자 대가의 포트폴리오를 관심종목이나 내 포트폴리오에 추가하는 기능" */
  const 담기 = <Suspense fallback={null}><대가담기 이름={data.name} 보유={보유} /></Suspense>;
  return (
    <>
      {data.stale && (
        <Card className="flex items-start gap-2 border-accent-yellow/40">
          <AlertTriangle size={16} className="text-accent-yellow shrink-0 mt-0.5" aria-hidden="true" />
          <p className="text-xs text-text-secondary break-keep">
            {분기이름(data.period)} 공시가 마지막이에요. 그 뒤로 13F 를 내지 않아 지금 보유와 다를 수 있어요.
          </p>
        </Card>
      )}
      <div className={cn("grid gap-4 items-start", 넓음 && "grid-cols-3")}>
        <div className={cn("flex flex-col gap-4 min-w-0", 넓음 && "col-span-2")}>
          {넓음 ? <넓은요약 data={data} 원화={원화} /> : <><좁은요약 data={data} 원화={원화} />{담기}</>}
          <UnderlineTabs tabs={탭들} active={탭} onChange={(t) => 고치기({ view: t === "holdings" ? "" : t })}
                         ariaLabel="대가 포트폴리오 보기" idPrefix="대가-보기" />
          <section role="tabpanel" id="대가-보기-panel" aria-labelledby={`대가-보기-tab-${탭}`} className="min-w-0">
            {탭 === "holdings" && <보유종목 data={data} 내것={내것} />}
            {탭 === "weights" && (
              <대가비중칸 보유={보유} 나머지={data.rest} sectors={data.sectors} total={data.total ?? 0} />
            )}
            {탭 === "flow" && data.flow && <Card><분기흐름칸 flow={data.flow} /></Card>}
            {탭 === "compare" && (
              <대가견주기 data={data} 상대={값.get("with")} 고르기={(상대) => 고치기({ with: 상대 })} />
            )}
          </section>
        </div>
        {넓음 && (
          /* 목록을 내려도 따라온다. 안내를 펼쳐 화면보다 길어지면 이 칸만 따로 굴린다 — 그냥 붙여 두면 아래쪽을 볼 길이 없다 */
          <aside className="flex flex-col gap-4 min-w-0 sticky top-0 max-h-[calc(100vh-4rem)] overflow-y-auto p-1 -m-1">
            {담기}
            {data.returns && <공시뒤수익률칸 r={data.returns} />}
            {내것 && 내것.size > 0 && <겹치는종목칸 보유={보유} 내것={내것} 큰것만={!!data.keep} />}
            <공시안내 />
          </aside>
        )}
      </div>
      {!넓음 && <공시안내 />}
    </>
  );
}

/** 앞 분기보다 평가액이 — '앞 분기 +8.6%'. 앞 분기를 모르면 빈 글 */
function 증감글(data: 대가상세): string {
  if (!data.prev_total || !data.total) return "";
  const p = (data.total / data.prev_total - 1) * 100;
  return `앞 분기 ${p >= 0 ? "+" : "−"}${Math.abs(p).toFixed(1)}%`;
}

/** '11월 14일' — 해는 분기 이름이 이미 말한다 */
const 짧은날 = (d: string | undefined) => 날짜글(d).replace(/^\d{4}년 /, "");

/** 휴대폰·태블릿 — 세 줄로 */
function 좁은요약({ data, 원화 }: { data: 대가상세; 원화: string }) {
  return (
    <Card className="flex flex-col gap-1">
      <div className="flex items-baseline gap-x-1.5 flex-wrap">
        <span className="text-xl font-bold text-text-primary tabular-nums">{fmtUSD(data.total)}</span>
        {원화 && <span className="text-2xs text-text-dim">{원화}</span>}
        <span className="ml-auto text-2xs text-text-muted tabular-nums">{증감글(data)}</span>
      </div>
      <p className="text-2xs text-text-muted break-keep">
        {종목수글(data.count)} · {분기이름(data.period)} · {짧은날(data.filed)} 공시{data.amended && " · 고친 공시까지 반영"}
      </p>
      {data.returns && <수익률한줄 r={data.returns} 풀이 />}
    </Card>
  );
}

/** 넓은 화면 — 네 칸으로 */
function 넓은요약({ data, 원화 }: { data: 대가상세; 원화: string }) {
  return (
    <Card className="grid grid-cols-4 gap-3">
      <요약칸 이름="주식 평가액" 값={fmtUSD(data.total)} 덧={[원화, 증감글(data)].filter(Boolean)} />
      <요약칸 이름="종목 수" 값={`${(data.count ?? 0).toLocaleString("ko-KR")}개`} />
      <요약칸 이름="기준" 값={분기이름(data.period)} 덧={[`${분기이름(data.prev_period) || "앞 분기"}와 견줌`]} />
      <요약칸 이름="공시" 값={짧은날(data.filed)} 덧={[data.amended ? "고친 공시까지 반영" : 날짜글(data.filed).slice(0, 5)]} />
    </Card>
  );
}

function 요약칸({ 이름, 값, 덧 = [] }: { 이름: string; 값: string; 덧?: string[] }) {
  return (
    <div className="min-w-0">
      <p className="text-2xs text-text-muted">{이름}</p>
      <p className="text-base font-bold text-text-primary tabular-nums truncate">{값}</p>
      {덧.map((x) => <p key={x} className="text-2xs text-text-dim truncate">{x}</p>)}
    </div>
  );
}
