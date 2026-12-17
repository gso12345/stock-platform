/**
 * 투자 대가 — 버핏·애크먼·국민연금 … 이 미국 SEC 에 분기마다 낸 미국 주식 보유(13F).
 *
 * 위: 대가마다 카드 하나 — 평가액·종목 수·상위 다섯 종목·이번 분기에 사고판 수. 카드를 누르면 그 사람의
 * 보유 전부(/gurus/:id). 아래: 여럿이 함께 고른 종목(많이 담은 · 이번 분기 산 · 줄이거나 판) — 다섯 줄부터.
 *
 * 서버는 처음 물을 때 SEC 에서 공시를 받는다(스무 명 남짓, 30초쯤). 그동안 받은 사람부터 보여 주고
 * 몇 초마다 다시 묻는다.
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Crown } from "lucide-react";
import { gurusApi, type 대가목록, type 대가요약, type 모두의종목 } from "@/api/gurus";
import { Badge, Card, ChipTabs, RowSkeleton, 못불러옴, 빈화면 } from "@/components/ui";
import { 화면들 } from "@/routes/pages";
import { 종목주소 } from "@/utils/종목주소";
import { 공시안내, 달러로, 분기이름, 비중글, 날짜글, use사고판색 } from "@/components/gurus/대가공통";

/** 여럿이 고른 종목은 처음에 이만큼만 — 대가 카드가 이 메뉴의 주인공이다 */
const 처음줄수 = 5;
/** 뒤에서 받는 동안 이만큼마다 다시 묻는다 */
const 받는중_간격 = 5_000;

type 모두탭 = "held" | "bought" | "sold";
const 모두탭들: { id: 모두탭; label: string; 설명: string }[] = [
  { id: "held", label: "많이 담은", 설명: "여러 대가가 함께 들고 있는 종목" },
  { id: "bought", label: "이번 분기 산", 설명: "새로 사거나 주식 수를 늘린 대가가 많은 종목" },
  { id: "sold", label: "줄이거나 판", 설명: "주식 수를 줄이거나 다 판 대가가 많은 종목" },
];

export default function Gurus() {
  const { data, error, isLoading, refetch } = useQuery({
    queryKey: ["gurus"],
    queryFn: gurusApi.list,
    staleTime: 10 * 60_000,
    refetchInterval: (q) => (q.state.data?.refreshing ? 받는중_간격 : false),
  });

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
        <빈화면 icon={Crown} title="SEC 공시를 받지 못했어요"
               hint="미국 SEC 가 잠시 응답하지 않아요. 조금 뒤에 다시 열어 주세요."
               action={{ label: "다시 불러오기", onClick: () => refetch() }} />
      ) : (
        <>
          <section className="flex flex-col gap-3" aria-labelledby="대가-목록">
            <div className="flex items-baseline justify-between gap-2 flex-wrap">
              <h2 id="대가-목록" className="text-sm font-bold text-text-primary">대가별 포트폴리오</h2>
              {data.refreshing && (
                <span className="text-2xs text-text-dim" role="status">SEC 에서 새 공시를 받는 중이에요</span>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {data.gurus.map((g) => <대가카드 key={g.id} g={g} />)}
            </div>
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
  const 누구글 = 누구.length > 3 ? `${누구.slice(0, 3).join(" · ")} 외 ${누구.length - 3}명` : 누구.join(" · ");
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
        <p className="text-2xs text-text-muted truncate" title={누구.join(" · ")}>{누구글}</p>
      </div>
      <span className={`text-sm font-bold tabular-nums shrink-0 ${색}`}>{x.count}명</span>
    </li>
  );
}

function 대가카드({ g }: { g: 대가요약 }) {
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
          <p className="text-sm font-bold text-text-primary truncate">{g.name}</p>
          <p className="text-2xs text-text-muted truncate">{g.firm}</p>
        </div>
        {g.stale ? <Badge variant="yellow">공시 멈춤</Badge> : <Badge>{g.style}</Badge>}
      </div>
      {!g.loaded ? (
        <div className="flex flex-col gap-2 animate-pulse" aria-label="불러오는 중">
          <div className="h-5 w-32 rounded bg-bg-elevated" />
          <div className="h-3 w-full rounded bg-bg-elevated" />
          <div className="h-3 w-4/5 rounded bg-bg-elevated" />
        </div>
      ) : (
        <>
          <div className="flex items-baseline gap-1.5 flex-wrap">
            <span className="text-base font-bold text-text-primary tabular-nums">{달러로(g.total)}</span>
            <span className="text-2xs text-text-muted">{g.count}종목 · {분기이름(g.period)}</span>
          </div>
          <ul className="flex flex-col gap-1">
            {(g.top ?? []).map((t, i) => (
              <li key={(t.symbol ?? t.display) + i} className="flex items-center gap-2 text-xs">
                {/* 같은 회사의 두 종류(버크셔 A·B, 구글 A·C)는 이름이 같다 — 티커로 가른다 */}
                <span className="min-w-0 flex-1 truncate text-text-secondary">
                  {t.display}{t.symbol && <span className="ml-1 text-2xs text-text-dim">{t.symbol}</span>}
                </span>
                {t.change === "new" && <span className={`text-2xs font-semibold ${산색}`}>신규</span>}
                <span className="tabular-nums text-text-primary font-semibold shrink-0">{비중글(t.weight)}</span>
              </li>
            ))}
          </ul>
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
        </>
      )}
    </Link>
  );
}
