/**
 * 종목 상세의 '투자 대가 보유' — 최근 13F 에 이 종목을 담은 대가(그 사람 포트폴리오에서의 비중 큰 순)와
 * 이번 분기에 다 판 대가, 분기마다 몇 명이 가졌었나. 미국 종목·ETF 만(13F 는 미국 상장 주식만 담는다).
 *
 * 아무도 없거나 서버가 공시를 아직 못 받았으면(SEC 연락 이메일 전) 그리지 않는다 — 빈 카드로 자리만 차지하지 않게.
 * 공시를 멈춘 사람(마이클 버리)은 그 사람의 마지막 분기를 적고 사고판 표시는 하지 않는다 — '이번 분기' 가 아니다.
 * 남보다 먼저 다음 분기 공시를 낸 사람은 그 분기를 적는다(한 달 반 동안 두 분기가 섞인다).
 *
 * 순매수 인원과 보유 인원은 '많이 고른 종목'(GuruPicks)과 같은 셈이다 — 구글처럼 종류가 여럿인 회사는 합쳐서 센다.
 */
import { Fragment, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { gurusApi } from "@/api/gurus";
import { Card, cn } from "@/components/ui";
import {
  분기막대, 분기이름, 비중글, 변화칸, 변화표시, 분할표시, 사고판수, 순매수글, 정확한율, 줄이름,
} from "@/components/gurus/GuruCommon";

const 처음수 = 5;

export default function 이종목대가({ symbol }: { symbol: string }) {
  const { data } = useQuery({
    queryKey: ["guru-holders", symbol],
    queryFn: () => gurusApi.holders(symbol),
    staleTime: 30 * 60_000,
    retry: 1,
  });
  const [다봄, set다봄] = useState(false);
  if (!data) return null;
  const 가진 = data.holders;
  const 판 = data.sold.filter((g) => !g.stale);
  if (!가진.length && !판.length) return null;
  const 보일 = 다봄 ? 가진 : 가진.slice(0, 처음수);
  const 보유인원 = 가진.filter((g) => !g.stale).length;
  /* 앞 분기와 견줄 수 있는 사람이 하나도 없으면(증권 번호가 바뀌었다) '순매수 0명' 은 뜻이 없다 */
  const 셈 = data.moves && Object.values(data.moves).some((n) => n > 0) ? data.moves : undefined;
  const 추이 = data.trend && data.trend.periods.length >= 2 ? data.trend : undefined;

  return (
    <section aria-labelledby="이종목-대가">
      <Card className="p-0 overflow-hidden">
        <div className="flex items-baseline justify-between gap-2 px-4 py-3 border-b border-border">
          <h2 id="이종목-대가" className="text-base font-semibold text-text-primary">투자 대가 보유</h2>
          <span className="text-2xs text-text-dim whitespace-nowrap">{분기이름(data.basis_period)} 13F</span>
        </div>
        {(보유인원 > 0 || 셈) && (
          <div className="px-4 pt-3 pb-2 flex flex-col gap-0.5">
            <p className="text-sm font-semibold text-text-primary tabular-nums">
              {보유인원}명 보유{셈 && data.net !== undefined && <> · <순매수글 net={data.net} 이름붙여 /></>}
              {data.symbols && <span className="text-2xs font-normal text-text-dim"> · {data.symbols.join("·")} 합산</span>}
            </p>
            {셈 && <사고판수 신규={셈.new} 추가={셈.add} 축소={셈.reduce} 매도={셈.sold} />}
          </div>
        )}
        {추이 && (
          <div className="px-4 pt-1 pb-3">
            <h3 className="mb-1 text-2xs text-text-dim">분기마다 보유한 대가 수</h3>
            <분기막대 이름="분기마다 보유한 대가 수" periods={추이.periods} 값들={추이.counts} 높이={36}
                    글={(n) => `${n ?? 0}명`} 풀이={(n) => `${n ?? 0}명 보유`} />
          </div>
        )}
        {가진.length > 0 ? (
          <>
            <p className="px-4 py-1.5 border-t border-border text-2xs text-text-dim break-keep">
              비중은 그 사람 포트폴리오에서 이 종목의 몫이에요
            </p>
            <ol className="divide-y divide-border border-t border-border">
              {보일.map((g) => (
                <li key={g.id} className="relative flex items-center gap-3 px-4 py-2.5 hover:bg-bg-elevated/60 transition-colors">
                  <div className="min-w-0 flex-1">
                    <줄이름 이름={g.name} 주소={`/gurus/${g.id}`} 풍선말={g.stale ? undefined : 정확한율(g.change, g.change_pct)}>
                      {g.stale ? (
                        <span className="text-2xs text-accent-yellow shrink-0 whitespace-nowrap"
                              title="그 뒤로 13F 를 내지 않아 지금 보유와 다를 수 있어요">
                          {분기이름(g.period)} 공시
                        </span>
                      ) : (
                        <>
                          {g.period > data.basis_period && (
                            <span className="text-2xs text-text-dim shrink-0 whitespace-nowrap">{분기이름(g.period)} 공시</span>
                          )}
                          <분할표시 split={g.split} />
                        </>
                      )}
                    </줄이름>
                    <p className="text-2xs text-text-muted truncate">{g.firm}</p>
                  </div>
                  <p className="text-sm font-semibold tabular-nums text-text-primary shrink-0">{비중글(g.weight)}</p>
                  <div className={cn(변화칸, "flex justify-end")}>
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
          <p className="px-4 py-3 border-t border-border text-xs text-text-dim">지금 들고 있는 대가는 없어요</p>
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
        <p className="px-4 py-3 border-t border-border text-2xs text-text-dim break-keep">
          분기 마지막 날의 보유예요. 공시는 분기가 끝나고 최대 45일 뒤에 나와요. 3천 종목 넘게 굴리는 곳은 상위 500종목까지만 셌어요.
        </p>
      </Card>
    </section>
  );
}
