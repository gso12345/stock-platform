/**
 * 투자 대가 — 버핏·애크먼·국민연금 … 이 미국 SEC 에 분기마다 낸 미국 주식 보유(13F).
 *
 * 탭 둘: '대가별' 은 대가마다 카드 하나(평가액·종목 수·상위 다섯 종목·이번 분기에 사고판 수 — 누르면 그 사람의 보유
 * 전부 /gurus/:id), '많이 고른 종목' 은 여럿이 함께 담거나 사고판 종목(GuruPicks). 예전엔 카드 27장 아래에 목록이
 * 이어져 휴대폰에서 여덟 화면을 내려야 보였다(사용자: "많이 고른 종목을 볼려면 계속 내려야해서 불편해").
 * 고른 탭은 주소에 남는다(?tab=picks) — 종목을 보고 뒤로 와도 그 탭이다.
 * 사고판 말은 어디서나 신규·추가·축소·매도 — 예전엔 카드는 '신규·추가', 탭은 '새로 산·늘린', 줄은 '다 팜' 이었다.
 *
 * 서버가 뒤에서(스케줄러) SEC 공시를 받는다(스무 명 남짓, 30초쯤). 받는 동안은 받은 사람부터 보여 주고
 * 몇 초마다 다시 묻는다.
 */
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { fmtUSD } from "@/utils/formatters";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { gurusApi, type 대가요약 } from "@/api/gurus";
import { Badge, RowSkeleton, UnderlineTabs, 못불러옴 } from "@/components/ui";
import { 화면들 } from "@/routes/pages";
import { 공시안내, 분기이름, 비중글, 날짜글, 사고판수, use사고판색, 받지못함 } from "@/components/gurus/GuruCommon";
import { 수익률한줄, 원화어림글, use팔로우 } from "@/components/gurus/GuruExtras";
import 많이고른종목 from "@/components/gurus/GuruPicks";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { BellRing } from "lucide-react";
import { 비중접기, 작은비중 } from "@/components/chart/WeightDonut";

/** 뒤에서 받는 동안 이만큼마다 다시 묻는다 */
const 받는중_간격 = 5_000;

const 탭들 = [
  { id: "people", label: "대가별" },
  { id: "picks", label: "많이 고른 종목" },
];

export default function Gurus() {
  const { data, error, isLoading, refetch } = useQuery({
    queryKey: ["gurus"],
    queryFn: gurusApi.list,
    staleTime: 10 * 60_000,
    refetchInterval: (q) => (q.state.data?.refreshing ? 받는중_간격 : false),
  });
  const [주소값, set주소값] = useSearchParams();
  const 탭 = 주소값.get("tab") === "picks" ? "picks" : "people";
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
          <UnderlineTabs tabs={탭들} active={탭} idPrefix="대가" ariaLabel="투자 대가 보기"
            onChange={(t) => set주소값(t === "picks" ? { tab: "picks" } : {}, { replace: true })} />
          {data.refreshing && (
            <p className="text-2xs text-text-dim" role="status">SEC 에서 새 공시를 받는 중이에요</p>
          )}
          <div role="tabpanel" id="대가-panel" aria-labelledby={`대가-tab-${탭}`}>
            {탭 === "picks" ? <많이고른종목 data={data} /> : <대가카드들 gurus={data.gurus} />}
          </div>
          <공시안내 />
        </>
      )}
    </div>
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
  const { 산색 } = use사고판색();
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
            <사고판수 앞말="이번 분기" 신규={g.new} 추가={g.add} 축소={g.reduce} 매도={g.sold} />
          )}
          {g.returns && <수익률한줄 r={g.returns} />}
        </>
      )}
    </Link>
  );
}
