/**
 * 많이 고른 종목 — 대가 여럿이 함께 담은 종목과, 이번 분기에 산 사람이 판 사람보다 많은(적은) 종목.
 *
 * 사용자: "모바일기준 많이 고른 종목을 볼려면 계속 내려야해서 불편해" → 대가 카드 27장 아래에 있던 것을 탭으로 뺐다.
 *         "순매수기준으로 몇명샀는지 궁금해 / 그종목에서 신규추가-축소매도해서 몇명인지" → 순매수 인원.
 *         "더보기하면 20위까지 나오도록 해줘" → 열 개를 먼저 보이고 '더 보기' 로 스무 개.
 *
 * 순매수 인원 = 신규·추가한 사람 − 축소·매도한 사람. 서버가 회사마다 한 사람을 한 번만 세어 보낸다(구글 A·C 는 한 회사).
 * 예전엔 '신규·추가' 와 '축소·매도' 를 따로 세서, 구글은 산 쪽에도 판 쪽에도 위에 있었다.
 *
 * 휴대폰은 칩으로 한 목록씩, PC 는 세 목록을 나란히 — 한 목록의 너비가 휴대폰과 비슷해 줄 모양이 같다. 폭 1280px 부터다 —
 * 그보다 좁으면(태블릿 가로) 한 칸이 250px 남짓이라 '신규·추가·축소·매도' 줄이 꺾인다.
 */
import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import type { 대가목록, 모두의종목 } from "@/api/gurus";
import { Card, ChipTabs, cn } from "@/components/ui";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 종목주소 } from "@/utils/stockPath";
import { 분기이름, 사고판수, 순매수글, use사고판색 } from "./GuruCommon";

/** 처음에 보이는 종목 수 — 나머지(스무 개까지)는 '더 보기' 로 */
const 처음줄수 = 10;
/** 줄마다 먼저 보이는 이름 수 — 누르면 누가 샀고 누가 팔았는지 모두 본다 */
const 처음이름수 = 3;

type 목록id = "held" | "bought" | "sold";
const 목록들: { id: 목록id; label: string }[] = [
  { id: "held", label: "많이 담은" },
  { id: "bought", label: "순매수" },
  { id: "sold", label: "순매도" },
];

export default function 많이고른종목({ data }: { data: 대가목록 }) {
  const 넓음 = use넓은화면(1280);
  const [주소값, set주소값] = useSearchParams();
  const 고른것 = 목록들.find((x) => x.id === 주소값.get("list"))?.id ?? "held";
  /* 펼친 목록은 주소의 상태에 — 종목을 보고 뒤로 와도 펼친 채다 */
  const { state } = useLocation();
  const 펼친 = (state as { 펼친목록?: 목록id[] } | null)?.펼친목록 ?? [];
  const 바꾸기 = (고칠: { 목록?: 목록id; 펼친목록?: 목록id[] }) => {
    const 새값 = new URLSearchParams(주소값);
    const 목록 = 고칠.목록 ?? 고른것;
    if (목록 === "held") 새값.delete("list"); else 새값.set("list", 목록);
    set주소값(새값, { replace: true, state: { 펼친목록: 고칠.펼친목록 ?? 펼친 } });
  };

  const 이름 = new Map(data.gurus.map((g) => [g.id, g.name]));
  const 센사람 = data.gurus.filter((g) => g.loaded && !g.stale).length;
  if (!센사람) return <p className="text-xs text-text-dim">아직 받은 공시가 없어요</p>;

  const 목록칸 = (id: 목록id) => (
    <종목목록 줄들={data.consensus[id]} 볼것={id} 이름={이름} 펼침={펼친.includes(id)}
      펼치기={(켬) => 바꾸기({ 펼친목록: 켬 ? [...펼친, id] : 펼친.filter((x) => x !== id) })} />
  );
  return (
    <div className="flex flex-col gap-3">
      {!넓음 && (
        <ChipTabs tabs={목록들} active={고른것} onChange={(t) => 바꾸기({ 목록: t as 목록id })}
                  ariaLabel="많이 고른 종목 보기" idPrefix="대가-고른" />
      )}
      <p className="text-2xs text-text-dim break-keep">
        {분기이름(data.basis_period)} 공시를 낸 {센사람}명 기준 · 순매수 = 신규·추가 − 축소·매도
      </p>
      {넓음 ? (
        <div className="grid grid-cols-3 gap-3 items-start">
          {목록들.map(({ id, label }) => (
            <section key={id} aria-labelledby={`대가-고른-${id}`} className="flex flex-col gap-2 min-w-0">
              <h2 id={`대가-고른-${id}`} className="text-sm font-bold text-text-primary">{label}</h2>
              {목록칸(id)}
            </section>
          ))}
        </div>
      ) : (
        <div role="tabpanel" id="대가-고른-panel" aria-labelledby={`대가-고른-tab-${고른것}`}>{목록칸(고른것)}</div>
      )}
    </div>
  );
}

function 종목목록({ 줄들, 볼것, 이름, 펼침, 펼치기 }: {
  줄들: 모두의종목[];
  볼것: 목록id;
  이름: Map<string, string>;
  펼침: boolean;
  펼치기: (켬: boolean) => void;
}) {
  const 남은 = 줄들.length - 처음줄수;
  return (
    <Card className="p-0">
      {줄들.length === 0 ? (
        <p className="px-4 py-6 text-center text-xs text-text-dim">두 명 이상 겹친 종목이 아직 없어요</p>
      ) : (
        <ol className="divide-y divide-border">
          {(펼침 ? 줄들 : 줄들.slice(0, 처음줄수)).map((x, i) => (
            <종목줄 key={x.symbol ?? x.display} x={x} 순위={i + 1} 볼것={볼것} 이름={이름} />
          ))}
        </ol>
      )}
      {남은 > 0 && (
        <button type="button" onClick={() => 펼치기(!펼침)} aria-expanded={펼침}
                className="w-full border-t border-border py-3 text-xs font-semibold text-accent-blue hover:bg-bg-elevated rounded-b-xl">
          {펼침 ? "접기" : `${남은}개 더 보기`}
        </button>
      )}
    </Card>
  );
}

function 종목줄({ x, 순위, 볼것, 이름 }: { x: 모두의종목; 순위: number; 볼것: 목록id; 이름: Map<string, string> }) {
  const 주소 = 종목주소(x.market, x.symbol);
  const [펼침, set펼침] = useState(false);
  const 남은수 = x.who.length - 처음이름수;
  return (
    <li className="flex gap-3 px-4 py-2.5">
      <span className="w-5 pt-0.5 text-2xs text-text-dim tabular-nums shrink-0">{순위}</span>
      <div className="min-w-0 flex-1 flex flex-col gap-0.5">
        <div className="flex items-baseline gap-1.5 min-w-0">
          {주소 ? (
            <Link to={주소} className="text-sm font-semibold text-text-primary truncate hover:underline">{x.display}</Link>
          ) : (
            <span className="text-sm font-semibold text-text-primary truncate">{x.display}</span>
          )}
          {x.symbol && <span className="text-2xs text-text-dim shrink-0">{x.symbol}</span>}
        </div>
        {x.moves && (
          <사고판수 신규={x.moves.new.length} 추가={x.moves.add.length} 축소={x.moves.reduce.length} 매도={x.moves.sold.length} />
        )}
        {펼침 && x.moves && <누가했나 x={x} moves={x.moves} 이름={이름} />}
        {/* 이름 줄 전체가 단추 — '외 12명' 네 글자만 누르게 하면 휴대폰에서 자꾸 빗나간다. 늘 한 줄로 — 좁으면 이름만
            줄이고 '외 N명' 은 남긴다(PC 세 칸에서 '외 8명' 만 다음 줄로 떨어졌다) */}
        <button type="button" onClick={() => set펼침((v) => !v)} aria-expanded={펼침}
                className="flex items-baseline gap-1 w-fit max-w-full -my-1 py-1 text-left text-2xs text-text-muted break-keep hover:text-text-secondary">
          {펼침 && x.moves ? <span className="font-semibold text-accent-blue">접기</span> : (
            <>
              <span className={cn("min-w-0", !펼침 && "truncate")}>
                {(펼침 ? x.who : x.who.slice(0, 처음이름수)).map((id) => 이름.get(id) ?? id).join(" · ")}
              </span>
              {남은수 > 0 && " "}
              {남은수 > 0 && (
                <span className="shrink-0 font-semibold text-accent-blue">{펼침 ? "접기" : `외 ${남은수}명`}</span>
              )}
            </>
          )}
        </button>
      </div>
      <div className="text-right shrink-0 tabular-nums whitespace-nowrap">
        {볼것 === "held" || x.net === undefined ? (
          <>
            <p className="text-sm font-bold text-text-primary">{x.count}명</p>
            {x.net !== undefined && <p className="text-2xs"><순매수글 net={x.net} 이름붙여 /></p>}
          </>
        ) : (
          <>
            <p className="text-sm font-bold"><순매수글 net={x.net} /></p>
            {x.holders !== undefined && <p className="text-2xs text-text-muted">보유 {x.holders}명</p>}
          </>
        )}
      </div>
    </li>
  );
}

/** 누가 새로 사고(신규) 늘리고(추가) 줄이고(축소) 다 팔았나(매도), 그대로 든 사람(유지)은 누구인가 — 이름을 누르면 그 대가로 */
function 누가했나({ x, moves, 이름 }: { x: 모두의종목; moves: NonNullable<모두의종목["moves"]>; 이름: Map<string, string> }) {
  const { 산색, 판색 } = use사고판색();
  const 무리들: { label: string; 색: string; 누구: string[] }[] = [
    { label: "신규", 색: 산색, 누구: moves.new },
    { label: "추가", 색: 산색, 누구: moves.add },
    { label: "축소", 색: 판색, 누구: moves.reduce },
    { label: "매도", 색: 판색, 누구: moves.sold },
    { label: "유지", 색: "text-text-dim", 누구: moves.same },
  ];
  return (
    <dl className="flex flex-col gap-0.5 text-2xs" aria-label={`${x.display} — 누가 사고팔았나`}>
      {무리들.filter((m) => m.누구.length > 0).map((m) => (
        <div key={m.label} className="flex gap-2">
          <dt className={cn("shrink-0 font-semibold", m.색)}>{m.label}</dt>
          <dd className="text-text-muted break-keep">
            {m.누구.map((id, i) => (
              <span key={id}>
                {i > 0 && " · "}
                <Link to={`/gurus/${id}`} className="hover:underline">{이름.get(id) ?? id}</Link>
              </span>
            ))}
          </dd>
        </div>
      ))}
    </dl>
  );
}
