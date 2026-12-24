/**
 * 투자 대가 — 버핏·애크먼·국민연금 … 이 미국 SEC 에 분기마다 낸 미국 주식 보유(13F).
 *
 * 위: 대가마다 카드 하나 — 평가액·종목 수·상위 다섯 종목·이번 분기에 사고판 수. 카드를 누르면 그 사람의
 * 보유 전부(/gurus/:id). 아래: 여럿이 함께 고른 종목(많이 담은 · 신규·추가 · 축소·매도) — 다섯 줄부터.
 * 사고판 말은 어디서나 신규·추가·축소·매도 — 예전엔 카드는 '신규·추가', 탭은 '새로 산·늘린', 줄은 '다 팜' 이었다.
 *
 * 서버가 뒤에서(스케줄러) SEC 공시를 받는다(스무 명 남짓, 30초쯤). 받는 동안은 받은 사람부터 보여 주고
 * 몇 초마다 다시 묻는다.
 */
import { useState } from "react";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { fmtUSD } from "@/utils/formatters";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { gurusApi, type 대가목록, type 대가요약, type 모두의종목 } from "@/api/gurus";
import { Badge, Card, ChipTabs, RowSkeleton, 못불러옴 } from "@/components/ui";
import { 화면들 } from "@/routes/pages";
import { 종목주소 } from "@/utils/stockPath";
import { 공시안내, 분기이름, 비중글, 날짜글, use사고판색, 받지못함 } from "@/components/gurus/GuruCommon";
import { 수익률한줄, 원화어림글, use팔로우 } from "@/components/gurus/GuruExtras";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { BellRing } from "lucide-react";
import { 비중접기, 작은비중 } from "@/components/chart/WeightDonut";

/** 여럿이 고른 종목은 처음에 이만큼만 — 대가 카드가 이 메뉴의 주인공이다 */
const 처음줄수 = 5;
/** 뒤에서 받는 동안 이만큼마다 다시 묻는다 */
const 받는중_간격 = 5_000;

type 모두탭 = "held" | "bought" | "sold";
const 모두탭들: { id: 모두탭; label: string; 설명: string }[] = [
  { id: "held", label: "많이 담은", 설명: "여러 대가가 함께 들고 있는 종목" },
  { id: "bought", label: "신규·추가", 설명: "이번 분기에 새로 사거나(신규) 주식 수를 늘린(추가) 대가가 많은 종목" },
  { id: "sold", label: "축소·매도", 설명: "이번 분기에 주식 수를 줄이거나(축소) 다 판(매도) 대가가 많은 종목" },
];

export default function Gurus() {
  const { data, error, isLoading, refetch } = useQuery({
    queryKey: ["gurus"],
    queryFn: gurusApi.list,
    staleTime: 10 * 60_000,
    refetchInterval: (q) => (q.state.data?.refreshing ? 받는중_간격 : false),
  });
  use문서제목("투자 대가");

  return (
    <div className="flex flex-col gap-5 max-w-6xl mx-auto pb-20">
      <div>
        <h1 className="text-2xl font-bold text-text-primary">투자 대가</h1>
        <p className="text-text-muted text-xs mt-0.5 break-keep">
          버핏·애크먼·국민연금이 미국 SEC 에 분기마다 낸 미국 주식 보유(13F)를 봐요
        </p>
      </div>

      {isLoading ? (
        <RowSkeleton rows={5} />
      ) : !data ? (
        <못불러옴 사유={error} 다시={() => refetch()} />
      ) : data.failed ? (
        <받지못함 needsContact={data.needs_contact} 다시={() => refetch()} />
      ) : (
        <>
          <section className="flex flex-col gap-3" aria-labelledby="대가-목록">
            <div className="flex items-baseline justify-between gap-2 flex-wrap">
              <h2 id="대가-목록" className="text-sm font-bold text-text-primary">대가별 포트폴리오</h2>
              {data.refreshing && (
                <span className="text-2xs text-text-dim" role="status">SEC 에서 새 공시를 받는 중이에요</span>
              )}
            </div>
            <대가카드들 gurus={data.gurus} />
          </section>
          <모두의선택 data={data} />
          <공시안내 />
        </>
      )}
    </div>
  );
}

function 모두의선택({ data }: { data: 대가목록 }) {
  const [탭, set탭] = useState<모두탭>("held");
  const [다봄, set다봄] = useState(false);
  const 이름 = new Map(data.gurus.map((g) => [g.id, g.name]));
  const 센사람 = data.gurus.filter((g) => g.loaded && !g.stale).length;
  const 줄들 = data.consensus[탭];
  const 지금탭 = 모두탭들.find((t) => t.id === 탭)!;
  const { 산색, 판색 } = use사고판색();
  if (!센사람) return null;
  return (
    <section className="flex flex-col gap-3" aria-labelledby="대가-모두">
      <div className="flex items-baseline justify-between gap-2 flex-wrap">
        <h2 id="대가-모두" className="text-sm font-bold text-text-primary">여럿이 고른 종목</h2>
        <span className="text-2xs text-text-dim">
          {분기이름(data.basis_period)} 공시를 낸 {센사람}명 기준
        </span>
      </div>
      <ChipTabs tabs={모두탭들} active={탭} onChange={(t) => { set탭(t as 모두탭); set다봄(false); }}
                ariaLabel="여럿이 고른 종목 보기" idPrefix="대가-모두" />
      <div role="tabpanel" id="대가-모두-panel" aria-labelledby={`대가-모두-tab-${탭}`}>
        <Card className="p-0">
          <p className="px-4 pt-3 pb-1 text-2xs text-text-muted break-keep">{지금탭.설명}</p>
          {줄들.length === 0 ? (
            <p className="px-4 pb-3 text-xs text-text-dim">두 명 넘게 겹친 종목이 아직 없어요</p>
          ) : (
            <ol className="divide-y divide-border">
              {줄들.slice(0, 다봄 ? 줄들.length : 처음줄수).map((x, i) => (
                <모두줄 key={(x.symbol ?? x.display) + i} x={x} 순위={i + 1} 이름={이름}
                        색={탭 === "bought" ? 산색 : 탭 === "sold" ? 판색 : "text-text-primary"} />
              ))}
            </ol>
          )}
          {!다봄 && 줄들.length > 처음줄수 && (
            <button type="button" onClick={() => set다봄(true)}
                    className="w-full border-t border-border py-3 text-xs font-semibold text-accent-blue hover:bg-bg-elevated rounded-b-xl">
              {줄들.length - 처음줄수}개 더 보기
            </button>
          )}
        </Card>
      </div>
    </section>
  );
}

function 모두줄({ x, 순위, 이름, 색 }: { x: 모두의종목; 순위: number; 이름: Map<string, string>; 색: string }) {
  const 주소 = 종목주소(x.market, x.symbol);
  const 누구 = x.who.map((id) => 이름.get(id) ?? id);
  /* 세 사람 넘게 골랐으면 '외 N명' — 눌러서 다 본다. 예전엔 마우스를 올려야만(title) 보여서 폰에서는 볼 길이 없었다 */
  const [펼침, set펼침] = useState(false);
  const 남은수 = 누구.length - 3;
  return (
    <li className="flex items-center gap-3 px-4 py-2.5">
      <span className="w-5 text-2xs text-text-dim tabular-nums shrink-0">{순위}</span>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-1.5 min-w-0">
          {주소 ? (
            <Link to={주소} className="text-sm font-semibold text-text-primary truncate hover:underline">{x.display}</Link>
          ) : (
            <span className="text-sm font-semibold text-text-primary truncate">{x.display}</span>
          )}
          {x.symbol && <span className="text-2xs text-text-dim shrink-0">{x.symbol}</span>}
        </div>
        <p className="text-2xs text-text-muted break-keep">
          {(펼침 || 남은수 <= 0 ? 누구 : 누구.slice(0, 3)).join(" · ")}
          {남은수 > 0 && (
            <button type="button" onClick={() => set펼침((v) => !v)} aria-expanded={펼침}
                    className="ml-1 font-semibold text-accent-blue hover:underline">
              {펼침 ? "접기" : `외 ${남은수}명`}
            </button>
          )}
        </p>
      </div>
      <span className={`text-sm font-bold tabular-nums shrink-0 ${색}`}>{x.count}명</span>
    </li>
  );
}

/** 카드 묶음 — 팔로우(새 공시 알림)·환율을 한 번만 묻고 카드마다 나눠 준다 */
function 대가카드들({ gurus }: { gurus: 대가요약[] }) {
  const 팔로우 = use팔로우();
  const 환율 = useExchangeRate();
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      {gurus.map((g) => <대가카드 key={g.id} g={g} 알림={팔로우.includes(g.id)} 환율={환율} />)}
    </div>
  );
}

/** 카드의 상위 다섯 종목 + 작은 원 — 다섯이 전체의 얼마인지('그 밖' 회색 조각)가 한눈에 보인다(몰아 담았나,
 *  넓게 나눴나). 원·색은 내 자산 비중 원과 같다(사용자: "대가 포트폴리오도 … 원그래프가 없어서 보기 불편").
 *  같은 회사의 두 종류(버크셔 A·B, 구글 A·C)는 이름이 같다 — 이름 옆 티커로 가른다 */
function 상위비중({ g, 산색 }: { g: 대가요약; 산색: string }) {
  const 상위 = (g.top ?? []).map((t, i) => ({
    id: `${t.symbol ?? t.display}-${i}`, name: t.display, 덧: t.symbol, value: t.weight, change: t.change,
  }));
  const 남은 = 100 - 상위.reduce((s, x) => s + (Number.isFinite(x.value) && x.value > 0 ? x.value : 0), 0);
  /* 반올림 찌꺼기(99.98)는 나머지로 치지 않는다 */
  const 접은 = 비중접기(상위, 남은 > 0.05 ? { value: 남은, 개수: Math.max(0, (g.count ?? 0) - 상위.length) } : null, 5);
  return (
    <작은비중 접은={접은} 이름="보유 비중" 몫글={비중글} 값이몫 단위="종목" 링크안
      줄끝={(x) => x.change === "new" ? <span className={`text-2xs font-semibold ${산색}`}>신규</span> : null} />
  );
}

function 대가카드({ g, 알림, 환율 }: { g: 대가요약; 알림: boolean; 환율: number }) {
  const qc = useQueryClient();
  const { 산색, 판색 } = use사고판색();
  const 미리 = () => {
    화면들.GuruDetail().catch(() => {});
    qc.prefetchQuery({ queryKey: ["guru", g.id], queryFn: () => gurusApi.detail(g.id), staleTime: 10 * 60_000 });
  };
  return (
    <Link to={`/gurus/${g.id}`} onMouseEnter={미리} onFocus={미리} onTouchStart={미리}
          className="flex flex-col gap-3 bg-bg-card border border-border rounded-xl p-4 hover:border-accent-blue/40
                     transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent-blue/60">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-bold text-text-primary truncate flex items-center gap-1">
            <span className="truncate">{g.name}</span>
            {알림 && <BellRing size={11} className="text-accent-yellow shrink-0" aria-label="새 공시 알림 받는 중" />}
          </p>
          <p className="text-2xs text-text-muted truncate">{g.firm}</p>
        </div>
        {/* 세 칸으로 놓이는 PC 에서 '거시경제·분산' 이 두 줄로 꺾였다 — 배지는 줄지도 꺾이지도 않게 */}
        <span className="shrink-0 whitespace-nowrap">
          {g.stale ? <Badge variant="yellow">공시 멈춤</Badge> : <Badge>{g.style}</Badge>}
        </span>
      </div>
      {!g.loaded ? (
        <div className="flex flex-col gap-2 animate-pulse" role="status" aria-label="불러오는 중">
          <div className="h-5 w-32 rounded bg-bg-elevated" />
          <div className="h-3 w-full rounded bg-bg-elevated" />
          <div className="h-3 w-4/5 rounded bg-bg-elevated" />
        </div>
      ) : (
        <>
          <div className="flex items-baseline gap-1.5 flex-wrap">
            <span className="text-base font-bold text-text-primary tabular-nums">{fmtUSD(g.total)}</span>
            {원화어림글(g.total, 환율) && <span className="text-2xs text-text-dim">{원화어림글(g.total, 환율)}</span>}
            <span className="text-2xs text-text-muted">{g.count}종목 · {분기이름(g.period)}</span>
          </div>
          <상위비중 g={g} 산색={산색} />
          {g.stale ? (
            <p className="text-2xs text-accent-yellow break-keep">
              {분기이름(g.period)} 뒤로 공시가 없어요 · {날짜글(g.filed)} 공시
            </p>
          ) : (
            <p className="text-2xs text-text-muted flex flex-wrap gap-x-2">
              <span>이번 분기</span>
              <span className={g.new ? 산색 : undefined}>신규 {g.new ?? 0}</span>
              <span className={g.add ? 산색 : undefined}>추가 {g.add ?? 0}</span>
              <span className={g.reduce ? 판색 : undefined}>축소 {g.reduce ?? 0}</span>
              <span className={g.sold ? 판색 : undefined}>매도 {g.sold ?? 0}</span>
            </p>
          )}
          {g.returns && <수익률한줄 r={g.returns} />}
        </>
      )}
    </Link>
  );
}
