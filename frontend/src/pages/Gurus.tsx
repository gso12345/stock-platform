/**
 * 투자 대가 — 버핏·애크먼·국민연금 … 이 미국 SEC 에 분기마다 낸 미국 주식 보유(13F).
 *
 * 탭 셋: '대가별' 은 대가마다 카드 하나(평가액·종목 수·상위 다섯 종목·이번 분기에 사고판 수 — 누르면 그 사람의 보유
 * 전부 /gurus/:id), '많이 고른 종목' 은 여럿이 함께 담거나 사고판 종목(GuruPicks), '내 종목' 은 내 자산·관심종목을 가진
 * 대가(GuruMine). 예전엔 카드 27장 아래에 목록이 이어져 휴대폰에서 여덟 화면을 내려야 보였다(사용자: "많이 고른 종목을
 * 볼려면 계속 내려야해서 불편해").
 * 고른 탭·정렬은 주소에 남는다(?tab= · ?sort=) — 종목이나 대가를 보고 뒤로 와도 그대로다.
 * 사고판 말은 어디서나 신규·추가·축소·매도 — 예전엔 카드는 '신규·추가', 탭은 '새로 산·늘린', 줄은 '다 팜' 이었다.
 *
 * 서버가 뒤에서(스케줄러) SEC 공시를 받는다(모두 처음 받을 때는 몇 분). 받는 동안은 받은 사람부터 보여 주고
 * 몇 초마다 다시 묻는다.
 */
import { useEffect, useMemo, useRef } from "react";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { 검색화면 } from "@/constants/searchPages";
import { fmtUSD } from "@/utils/formatters";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { gurusApi, type 다음공시, type 대가목록, type 대가요약 } from "@/api/gurus";
import { Badge, INPUT_CLASS, RowSkeleton, UnderlineTabs, cn, 못불러옴 } from "@/components/ui";
import { 화면들 } from "@/routes/pages";
import {
  공시안내, 분기이름, 비중글, 날짜글, 사고판수, 종목수글, use사고판색, 받지못함,
} from "@/components/gurus/GuruCommon";
import { 수익률한줄, 원화어림글, use팔로우 } from "@/components/gurus/GuruExtras";
import 많이고른종목 from "@/components/gurus/GuruPicks";
import 내종목 from "@/components/gurus/GuruMine";
import { useExchangeRate } from "@/hooks/useExchangeRate";
import { use보던것 } from "@/hooks/useViewState";
import { useAuthStore } from "@/store/authStore";
import { BellRing } from "lucide-react";
import { 비중접기, 작은비중 } from "@/components/chart/WeightDonut";

/** 뒤에서 받는 동안 이만큼마다 다시 묻는다 */
const 받는중_간격 = 5_000;
/** 마우스를 이만큼(ms) 올려 두면 그 대가의 상세를 미리 받는다 — 스쳐 지나가는 카드는 받지 않는다 */
const 머문시간 = 150;

const 탭들 = [
  { id: "people", label: "대가별" },
  { id: "picks", label: "많이 고른 종목" },
  { id: "mine", label: "내 종목" },
];

type 카드순서 = "default" | "total" | "returns" | "filed" | "follow";
const 순서들: { id: 카드순서; label: string }[] = [
  { id: "default", label: "기본 순" },
  { id: "total", label: "평가액 큰 순" },
  { id: "returns", label: "공시 뒤 수익률 순" },
  { id: "filed", label: "최근 공시 순" },
  { id: "follow", label: "알림 받는 대가 먼저" },
];

/** 카드 차례 — 값이 없는 사람은 뒤로, 값이 같으면 원래 차례. 공시를 멈춘 사람(마이클 버리)의 수익률은 한 해 전부터 잰 것이라
 *  견주지 않고 뒤로 보낸다 */
export function 차례대로(gurus: 대가요약[], 순서: 카드순서, 팔로우: string[]): 대가요약[] {
  const 열쇠: Record<카드순서, (g: 대가요약) => number> = {
    default: () => 0,
    total: (g) => g.total ?? -Infinity,
    returns: (g) => (g.stale ? undefined : g.returns?.ret) ?? -Infinity,
    filed: (g) => Number((g.filed ?? "").replace(/-/g, "")),
    follow: (g) => (팔로우.includes(g.id) ? 1 : 0),
  };
  const 값 = 열쇠[순서];
  return [...gurus].sort((a, b) => {
    const [x, y] = [값(a), 값(b)];
    return x === y ? 0 : y - x;
  });
}

/** '다음 공시(4분기)는 2월 16일까지' — 벌써 낸 사람이 있으면 몇 명인지도 */
function 다음공시글(next: 다음공시 | undefined): string {
  if (!next) return "";
  const 분기 = 분기이름(next.period).replace(/^\d{4}년 /, "");
  const 날 = 날짜글(next.due).replace(/^\d{4}년 /, "");
  if (!분기 || !날) return "";
  return `다음 공시(${분기})는 ${날}까지${next.filed ? ` · ${next.filed}명 제출` : ""}`;
}

export default function Gurus() {
  const { data, error, isLoading, refetch } = useQuery({
    queryKey: ["gurus"],
    queryFn: gurusApi.list,
    staleTime: 10 * 60_000,
    refetchInterval: (q) => (q.state.data?.refreshing ? 받는중_간격 : false),
  });
  const { 값, 고치기 } = use보던것();
  const 탭 = 탭들.find((t) => t.id === 값.get("tab"))?.id ?? "people";
  use문서제목(검색화면.gurus.이름);

  return (
    <div className="flex flex-col gap-5 max-w-6xl mx-auto pb-20">
      <div>
        <h1 className="text-2xl font-bold text-text-primary">투자 대가</h1>
        <p className="text-text-muted text-xs mt-0.5 break-keep">
          버핏·애크먼·국민연금이 분기마다 공시한 미국 주식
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
          {/* 탭만 바꾼다 — 다른 탭에서 고른 것(정렬·목록)은 주소에 그대로 남는다 */}
          <UnderlineTabs tabs={탭들} active={탭} idPrefix="대가" ariaLabel="투자 대가 보기"
            onChange={(t) => 고치기({ tab: t === "people" ? "" : t })} />
          {data.refreshing && (
            <p className="text-2xs text-text-dim" role="status">SEC 에서 새 공시를 받는 중이에요</p>
          )}
          <div role="tabpanel" id="대가-panel" aria-labelledby={`대가-tab-${탭}`}>
            {탭 === "picks" ? <많이고른종목 data={data} />
              : 탭 === "mine" ? <내종목 data={data} />
              : <대가카드들 data={data} />}
          </div>
          <공시안내 />
        </>
      )}
    </div>
  );
}

/** 카드 묶음 — 팔로우(새 공시 알림)·환율을 한 번만 묻고 카드마다 나눠 준다. 위에는 다음 공시 날짜와 정렬 */
function 대가카드들({ data }: { data: 대가목록 }) {
  const 로그인함 = useAuthStore((s) => s.isLoggedIn);
  const 팔로우 = use팔로우();
  const 환율 = useExchangeRate();
  const { 값, 고치기 } = use보던것();
  /* 알림을 받는 대가는 로그인해야 있다 */
  const 고를것 = 순서들.filter((o) => o.id !== "follow" || 로그인함);
  const 순서 = 고를것.find((o) => o.id === 값.get("sort"))?.id ?? "default";
  const 카드들 = useMemo(() => 차례대로(data.gurus, 순서, 팔로우), [data.gurus, 순서, 팔로우]);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <p className="min-w-0 text-2xs text-text-dim break-keep">{다음공시글(data.next)}</p>
        <select value={순서} aria-label="대가 정렬"
                onChange={(e) => 고치기({ sort: e.target.value === "default" ? "" : e.target.value })}
                className={cn(INPUT_CLASS, "w-auto shrink-0 py-1.5 text-xs")}>
          {고를것.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {카드들.map((g) => <대가카드 key={g.id} g={g} 알림={팔로우.includes(g.id)} 환율={환율} />)}
      </div>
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
  /* 손가락이 닿거나 초점이 오면 화면 코드만 미리 받는다. 자료(많은 곳은 90KB)는 마우스를 잠깐 올려 둘 때만 — 예전엔
     휴대폰에서 카드 위를 쓸어 넘기기만 해도 손이 닿은 카드의 상세를 다 받았다 */
  const 대기 = useRef<ReturnType<typeof setTimeout>>();
  const 코드미리 = () => { 화면들.GuruDetail().catch(() => {}); };
  const 벗어남 = () => clearTimeout(대기.current);
  const 올려둠 = () => {
    코드미리();
    벗어남();
    대기.current = setTimeout(() => {
      qc.prefetchQuery({ queryKey: ["guru", g.id], queryFn: () => gurusApi.detail(g.id), staleTime: 10 * 60_000 });
    }, 머문시간);
  };
  useEffect(() => () => clearTimeout(대기.current), []);
  return (
    <Link to={`/gurus/${g.id}`} onMouseEnter={올려둠} onMouseLeave={벗어남} onFocus={코드미리} onTouchStart={코드미리}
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
            <span className="text-2xs text-text-muted">{종목수글(g.count)} · {분기이름(g.period)}</span>
          </div>
          <상위비중 g={g} 산색={산색} />
          {g.stale ? (
            <p className="text-2xs text-accent-yellow break-keep">
              {분기이름(g.period)} 뒤로 공시가 없어요 · {날짜글(g.filed)} 공시
            </p>
          ) : (
            /* 3천 종목이 넘는 곳은 큰 종목만 센 수다 — '5,600종목' 옆의 '신규 82' 가 전부로 읽히지 않게 */
            <사고판수 앞말={g.keep ? `상위 ${g.keep}종목` : "이번 분기"} 신규={g.new} 추가={g.add} 축소={g.reduce} 매도={g.sold} />
          )}
          {g.returns && <수익률한줄 r={g.returns} />}
        </>
      )}
    </Link>
  );
}
