/**
 * 두 대가 견주기 — 이 대가와 고른 대가가 함께 가진 종목, 두 포트폴리오가 얼마나 겹치는지.
 *
 * 겹치는 비중 = 종목마다 두 사람 비중 가운데 작은 쪽을 모두 더한 값 — 똑같이 담았으면 100%, 함께 가진 종목이 없으면 0%.
 * 종류가 여럿인 회사(구글 A·C)는 보이는 이름이 같다 — 합쳐 한 줄로 센다('많이 고른 종목' 과 같은 셈). 보유 종목 표는 종류마다
 * 따로라 숫자가 달라 보이므로, 합친 줄은 티커를 'GOOGL·GOOG' 처럼 모두 적는다.
 * 서버에 따로 묻지 않는다: 고른 대가의 상세(그 사람 화면이 쓰는 것과 같은 자료)를 받아 화면에서 견준다.
 */
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { gurusApi, type 대가상세, type 대가종목 } from "@/api/gurus";
import { Card, INPUT_CLASS, RowSkeleton, cn, 못불러옴, 용어힌트 } from "@/components/ui";
import { 계열 } from "@/utils/chartTheme";
import { 종목주소 } from "@/utils/stockPath";
import { 분기이름, 비중글, 줄이름 } from "./GuruCommon";

const 처음줄수 = 10;
/** 한쪽만 가진 종목은 큰 것 몇 개만 */
const 한쪽수 = 5;

interface 한회사 { 이름: string; symbol?: string | null; market?: string | null; 기호들: string[]; 비중: number }
export interface 견준줄 {
  이름: string; symbol?: string | null; market?: string | null; 기호들: string[]; 이쪽: number; 저쪽: number;
}

/** 겹치지 않게 이어 붙인다 — 앞의 것이 먼저 */
const 이어 = (앞: string[], 뒤: string[]) => [...앞, ...뒤.filter((s) => !앞.includes(s))];

/** 회사마다 하나로 — 비중은 더하고, 티커는 큰 쪽의 것(보유는 큰 것부터 온다) */
function 회사로(보유: 대가종목[]): Map<string, 한회사> {
  const 표 = new Map<string, 한회사>();
  for (const h of 보유) {
    const 앞 = 표.get(h.display);
    const 기호 = h.symbol ? [h.symbol] : [];
    if (앞) {
      앞.비중 += h.weight ?? 0;
      앞.기호들 = 이어(앞.기호들, 기호);
    } else {
      표.set(h.display, { 이름: h.display, symbol: h.symbol, market: h.market, 기호들: 기호, 비중: h.weight ?? 0 });
    }
  }
  return 표;
}

/** 두 사람의 보유 → 겹치는 비중(%), 함께 가진 종목(함께 크게 담은 것부터), 한쪽만 가진 종목(큰 것부터) */
export function 견주기(이쪽: 대가종목[], 저쪽: 대가종목[]): {
  겹침: number; 함께: 견준줄[]; 이쪽만: 한회사[]; 저쪽만: 한회사[];
} {
  const 이 = 회사로(이쪽);
  const 저 = 회사로(저쪽);
  const 함께: 견준줄[] = [];
  for (const [이름, x] of 이) {
    const y = 저.get(이름);
    if (y) {
      함께.push({
        이름, symbol: x.symbol ?? y.symbol, market: x.market ?? y.market, 기호들: 이어(x.기호들, y.기호들),
        이쪽: x.비중, 저쪽: y.비중,
      });
    }
  }
  const 작은쪽 = (r: 견준줄) => Math.min(r.이쪽, r.저쪽);
  함께.sort((a, b) => 작은쪽(b) - 작은쪽(a) || b.이쪽 + b.저쪽 - a.이쪽 - a.저쪽);
  const 큰순 = (xs: 한회사[]) => xs.sort((a, b) => b.비중 - a.비중);
  return {
    겹침: 함께.reduce((s, r) => s + 작은쪽(r), 0),
    함께,
    이쪽만: 큰순([...이.values()].filter((x) => !저.has(x.이름))),
    저쪽만: 큰순([...저.values()].filter((x) => !이.has(x.이름))),
  };
}

/** 좁은 칸의 이름 — '스탠리 드러켄밀러' → '드러켄밀러' */
const 짧은이름 = (이름: string) => 이름.split(" ").pop() ?? 이름;

export default function 대가견주기({ data, 상대, 고르기 }: {
  data: 대가상세;
  /** 견줄 대가 id — 없거나 모르는 사람이면 목록의 첫 사람 */
  상대: string | null;
  고르기: (id: string) => void;
}) {
  const 목록 = useQuery({ queryKey: ["gurus"], queryFn: gurusApi.list, staleTime: 10 * 60_000 });
  const 후보 = (목록.data?.gurus ?? []).filter((g) => g.id !== data.id && g.loaded);
  const 고른 = 후보.find((g) => g.id === 상대) ?? 후보[0];
  const 저 = useQuery({
    queryKey: ["guru", 고른?.id],
    queryFn: () => gurusApi.detail(고른?.id ?? ""),
    enabled: !!고른,
    staleTime: 10 * 60_000,
  });
  const [다봄, set다봄] = useState(false);
  const 답 = useMemo(
    () => (저.data?.loaded ? 견주기(data.holdings ?? [], 저.data.holdings ?? []) : null),
    [data.holdings, 저.data],
  );

  if (목록.isLoading) return <RowSkeleton rows={5} />;
  if (!고른) return <못불러옴 사유={목록.error} 다시={() => 목록.refetch()} />;

  const 두이름: [string, string] = [data.name, 고른.name];
  /* 서버가 큰 종목만 보내는 사람이 끼면 '빌 애크먼만 가진 종목' 도 저쪽이 작게는 가졌을 수 있다 */
  const 큰것만 = [data, 저.data].flatMap((d) => (d?.keep ? [d.name] : []));
  const 남긴수 = Math.min(...[data.keep, 저.data?.keep].flatMap((n) => (n ? [n] : [])));
  const 최대 = Math.max(0, ...(답?.함께 ?? []).map((r) => Math.max(r.이쪽, r.저쪽)));
  return (
    <div className="flex flex-col gap-3">
      <Card className="flex flex-col gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-sm font-bold text-text-primary truncate">{data.name}</span>
          <span className="text-2xs text-text-dim shrink-0" aria-hidden="true">vs</span>
          <select value={고른.id} aria-label="견줄 대가"
                  onChange={(e) => { 고르기(e.target.value); set다봄(false); }}
                  className={cn(INPUT_CLASS, "w-auto min-w-0 py-1.5 font-semibold")}>
            {후보.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
          </select>
          <Link to={`/gurus/${고른.id}`} className="ml-auto shrink-0 text-2xs font-semibold text-accent-blue hover:underline">
            보러 가기
          </Link>
        </div>
        {답 && (
          <div className="flex items-end gap-6">
            <div>
              <p className="text-2xs text-text-muted"><용어힌트 이름="겹치는 비중" /></p>
              <p className="text-xl font-bold tabular-nums text-text-primary">{답.함께.length ? 비중글(답.겹침) : "0%"}</p>
            </div>
            <div>
              <p className="text-2xs text-text-muted">함께 가진 종목</p>
              <p className="text-base font-semibold tabular-nums text-text-secondary">{답.함께.length}개</p>
            </div>
          </div>
        )}
        {저.data?.period && 저.data.period !== data.period && (
          <p className="text-2xs text-accent-yellow break-keep">
            공시 분기가 달라요 — {data.name} {분기이름(data.period)} · {고른.name} {분기이름(저.data.period)}
          </p>
        )}
        {답 && 큰것만.length > 0 && (
          <p className="text-2xs text-text-dim break-keep">{큰것만.join(" · ")}의 평가액 상위 {남긴수}종목만 견줬어요</p>
        )}
      </Card>

      {저.isLoading ? <RowSkeleton rows={5} />
        : !답 ? <못불러옴 사유={저.error} 다시={() => 저.refetch()} />
        : (
          <>
            <Card className="p-0 overflow-hidden">
              {답.함께.length === 0 ? (
                <p className="px-4 py-6 text-center text-xs text-text-dim">함께 가진 종목이 없어요</p>
              ) : (
                <>
                  <div className="flex items-center gap-3 px-4 py-2 border-b border-border text-2xs text-text-muted">
                    <span className="flex-1">함께 가진 종목</span>
                    {두이름.map((n, i) => (
                      <span key={n} title={n} className="w-16 shrink-0 flex items-center justify-end gap-1">
                        <span aria-hidden="true" className="w-1.5 h-1.5 rounded-full shrink-0" style={{ backgroundColor: 계열(i) }} />
                        <span className="truncate">{짧은이름(n)}</span>
                      </span>
                    ))}
                  </div>
                  <ol className="divide-y divide-border">
                    {(다봄 ? 답.함께 : 답.함께.slice(0, 처음줄수)).map((r) => <함께줄 key={r.이름} r={r} 최대={최대} />)}
                  </ol>
                </>
              )}
              {답.함께.length > 처음줄수 && (
                <button type="button" onClick={() => set다봄((v) => !v)} aria-expanded={다봄}
                        className="w-full border-t border-border py-3 text-xs font-semibold text-accent-blue hover:bg-bg-elevated">
                  {다봄 ? "접기" : `${답.함께.length - 처음줄수}개 더 보기`}
                </button>
              )}
            </Card>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <한쪽만 이름={data.name} 종목들={답.이쪽만} />
              <한쪽만 이름={고른.name} 종목들={답.저쪽만} />
            </div>
          </>
        )}
    </div>
  );
}

function 함께줄({ r, 최대 }: { r: 견준줄; 최대: number }) {
  const 주소 = 종목주소(r.market, r.symbol);
  const 두비중 = [r.이쪽, r.저쪽];
  return (
    <li className={cn("relative flex items-center gap-3 px-4 py-2.5", 주소 && "hover:bg-bg-elevated/60 transition-colors")}>
      <div className="min-w-0 flex-1 flex flex-col gap-1">
        <줄이름 이름={r.이름} 기호={r.기호들.join("·")} 주소={주소} />
        <div className="flex flex-col gap-0.5" aria-hidden="true">
          {두비중.map((w, i) => (
            <div key={i} className="h-1 rounded-full" style={{
              width: `${최대 > 0 ? Math.max(1.5, (w / 최대) * 100) : 0}%`, backgroundColor: 계열(i),
            }} />
          ))}
        </div>
      </div>
      {두비중.map((w, i) => (
        <p key={i} className="w-16 shrink-0 text-right text-sm font-semibold tabular-nums text-text-primary">{비중글(w)}</p>
      ))}
    </li>
  );
}

/** 한 사람만 가진 종목 — 큰 것 다섯 */
function 한쪽만({ 이름, 종목들 }: { 이름: string; 종목들: 한회사[] }) {
  return (
    <Card className="flex flex-col gap-2 min-w-0">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-bold text-text-primary truncate">{이름}만 가진 종목</h2>
        <span className="text-2xs text-text-dim shrink-0">{종목들.length}개</span>
      </div>
      {종목들.length === 0 ? <p className="text-xs text-text-dim">없어요</p> : (
        <ul className="flex flex-col gap-1.5">
          {종목들.slice(0, 한쪽수).map((x) => {
            const 주소 = 종목주소(x.market, x.symbol);
            return (
              <li key={x.이름} className="relative flex items-baseline gap-2 text-xs">
                <줄이름 이름={x.이름} 기호={x.기호들.join("·")} 주소={주소} />
                <span className="ml-auto shrink-0 tabular-nums text-text-secondary">{비중글(x.비중)}</span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
