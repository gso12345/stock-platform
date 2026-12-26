/**
 * 종목 상세의 '투자 대가 보유' — 최근 13F 에 이 종목을 담은 대가(그 사람 포트폴리오에서의 비중 큰 순)와
 * 이번 분기에 다 판 대가. 미국 종목·ETF 만(13F 는 미국 상장 주식만 담는다).
 *
 * 아무도 없거나 서버가 공시를 아직 못 받았으면(SEC 연락 이메일 전) 그리지 않는다 — 빈 카드로 자리만 차지하지 않게.
 * 공시를 멈춘 사람(마이클 버리)은 그 사람의 마지막 분기를 적고 사고판 표시는 하지 않는다 — '이번 분기' 가 아니다.
 *
 * 순매수 인원과 보유 인원은 '많이 고른 종목'(GuruPicks)과 같은 셈이다 — 구글처럼 종류가 여럿인 회사는 합쳐서 센다.
 */
import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Crown } from "lucide-react";
import { gurusApi } from "@/api/gurus";
import { 분기이름, 비중글, 변화표시, 분할표시, 사고판수, 순매수글 } from "@/components/gurus/GuruCommon";

const 처음수 = 5;

export default function 이종목대가({ symbol }: { symbol: string }) {
  const { data } = useQuery({
    queryKey: ["guru-holders", symbol],
    queryFn: () => gurusApi.holders(symbol),
    staleTime: 30 * 60_000,
    retry: 1,
  });
  const [다봄, set다봄] = useState(false);
  const 가진 = data?.holders ?? [];
  const 판 = (data?.sold ?? []).filter((g) => !g.stale);
  if (!가진.length && !판.length) return null;
  const 보일 = 다봄 ? 가진 : 가진.slice(0, 처음수);
  const 보유인원 = 가진.filter((g) => !g.stale).length;
  /* 앞 분기와 견줄 수 있는 사람이 하나도 없으면(증권 번호가 바뀌었다) '순매수 0명' 은 뜻이 없다 */
  const 셈 = data?.moves && Object.values(data.moves).some((n) => n > 0) ? data.moves : undefined;

  return (
    <section aria-labelledby="이종목-대가" className="rounded-xl border border-border bg-bg-card">
      <div className="flex items-baseline justify-between gap-2 px-4 pt-4 pb-2">
        <h2 id="이종목-대가" className="flex items-center gap-1.5 text-base font-bold text-text-primary">
          <Crown size={16} className="text-accent-yellow" aria-hidden="true" />투자 대가 보유
        </h2>
        <span className="text-2xs text-text-dim whitespace-nowrap">{분기이름(data?.basis_period)} 13F</span>
      </div>
      {(보유인원 > 0 || 셈) && (
        <div className="px-4 pb-2 flex flex-col gap-0.5">
          <p className="text-xs font-semibold text-text-primary tabular-nums">
            {보유인원}명 보유{셈 && data?.net !== undefined && <> · <순매수글 net={data.net} 이름붙여 /></>}
            {data?.symbols && <span className="font-normal text-text-dim"> · {data.symbols.join("·")} 합산</span>}
          </p>
          {셈 && <사고판수 신규={셈.new} 추가={셈.add} 축소={셈.reduce} 매도={셈.sold} />}
        </div>
      )}
      {가진.length > 0 ? (
        <>
          <p className="px-4 pb-1 text-2xs text-text-dim break-keep">비중은 그 사람 포트폴리오에서 이 종목의 몫이에요</p>
          <ol className="divide-y divide-border">
            {보일.map((g) => (
              <li key={g.id} className="flex items-center gap-3 px-4 py-2.5">
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline gap-1.5 min-w-0">
                    <Link to={`/gurus/${g.id}`} className="text-sm font-semibold text-text-primary truncate hover:underline">
                      {g.name}
                    </Link>
                    {g.stale ? (
                      <span className="text-2xs text-accent-yellow shrink-0 whitespace-nowrap"
                            title="그 뒤로 13F 를 내지 않아 지금 보유와 다를 수 있어요">
                        {분기이름(g.period)} 공시
                      </span>
                    ) : <분할표시 split={g.split} />}
                  </div>
                  <p className="text-2xs text-text-muted truncate">{g.firm}</p>
                </div>
                <p className="text-sm font-semibold tabular-nums text-text-primary shrink-0">{비중글(g.weight)}</p>
                <div className="w-12 sm:w-16 flex justify-end shrink-0">
                  {g.stale ? <span className="text-xs text-text-dim">—</span>
                           : <변화표시 change={g.change} pct={g.change_pct} />}
                </div>
              </li>
            ))}
          </ol>
          {가진.length > 처음수 && (
            <button type="button" onClick={() => set다봄((v) => !v)} aria-expanded={다봄}
                    className="w-full border-t border-border py-3 text-xs font-semibold text-accent-blue hover:bg-bg-elevated">
              {다봄 ? "접기" : `${가진.length - 처음수}명 더 보기`}
            </button>
          )}
        </>
      ) : (
        <p className="px-4 pb-3 text-xs text-text-dim">지금 들고 있는 대가는 없어요</p>
      )}
      {판.length > 0 && (
        <p className="px-4 py-3 border-t border-border text-2xs text-text-muted break-keep">
          이번 분기에 다 판 대가 ·{" "}
          {판.map((g, i) => (
            <Fragment key={g.id}>
              {i > 0 && " · "}
              <Link to={`/gurus/${g.id}`} className="font-semibold text-text-secondary hover:underline">{g.name}</Link>
            </Fragment>
          ))}
        </p>
      )}
      <p className="px-4 pb-3 pt-1 text-2xs text-text-dim break-keep">
        분기 마지막 날의 보유예요. 공시는 분기가 끝나고 최대 45일 뒤에 나와요.
      </p>
    </section>
  );
}
