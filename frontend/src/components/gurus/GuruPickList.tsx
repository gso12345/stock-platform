/**
 * 대가 여럿이 고른 종목 목록 한 칸 — '많이 고른 종목' 의 여섯 목록(GuruPicks)과 '내 종목'(GuruMine)이 함께 쓴다.
 * 줄을 누르면 그 종목으로, 이름 줄을 누르면 누가 사고팔았는지 펼친다.
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import type { 고른목록들, 모두의종목 } from "@/api/gurus";
import { Card, cn } from "@/components/ui";
import { 종목주소 } from "@/utils/stockPath";
import { 비중글, 사고판수, 상장폐지표시, 순매수글, 줄이름, use사고판색 } from "./GuruCommon";

/** 처음에 보이는 종목 수 — 나머지(스무 개까지)는 '더 보기' 로 */
const 처음줄수 = 10;
/** 줄마다 먼저 보이는 이름 수 — 누르면 누가 샀고 누가 팔았는지 모두 본다 */
const 처음이름수 = 3;

/** 어느 목록인가 — 줄 오른쪽에 크게 보일 수가 다르다. mine 은 내 종목을 가진 대가 */
export type 목록종류 = keyof 고른목록들 | "mine";

export default function 종목목록({ 줄들, 볼것, 이름, 펼침, 펼치기 }: {
  줄들: 모두의종목[];
  볼것: 목록종류;
  /** 대가 id → 이름 */
  이름: Map<string, string>;
  펼침: boolean;
  펼치기: (켬: boolean) => void;
}) {
  const 남은 = 줄들.length - 처음줄수;
  return (
    <Card className="p-0 overflow-hidden">
      {줄들.length === 0 ? (
        <p className="px-4 py-6 text-center text-xs text-text-dim">
          {볼것 === "fresh" ? "이번 분기에 새로 크게 산 종목이 없어요" : "두 명 이상 겹친 종목이 아직 없어요"}
        </p>
      ) : (
        <ol className="divide-y divide-border">
          {(펼침 ? 줄들 : 줄들.slice(0, 처음줄수)).map((x, i) => (
            <종목줄 key={x.symbol ?? x.display} x={x} 순위={i + 1} 볼것={볼것} 이름={이름} />
          ))}
        </ol>
      )}
      {남은 > 0 && (
        <button type="button" onClick={() => 펼치기(!펼침)} aria-expanded={펼침}
                className="w-full border-t border-border py-3 text-xs font-semibold text-accent-blue hover:bg-bg-elevated">
          {펼침 ? "접기" : `${남은}개 더 보기`}
        </button>
      )}
    </Card>
  );
}

function 종목줄({ x, 순위, 볼것, 이름 }: { x: 모두의종목; 순위: number; 볼것: 목록종류; 이름: Map<string, string> }) {
  const 주소 = 종목주소(x.market, x.symbol);
  const { 판색 } = use사고판색();
  const [펼침, set펼침] = useState(false);
  /* 내 종목인데 이번 분기에 다 팔기만 했다 — 가진 사람이 없으니 판 사람을 적는다 */
  const 판것뿐 = x.who.length === 0;
  const 누구 = 판것뿐 ? x.moves?.sold ?? [] : x.who;
  const 남은수 = 누구.length - 처음이름수;
  return (
    <li className={cn("relative flex gap-3 px-4 py-2.5", 주소 && "hover:bg-bg-elevated/60 transition-colors")}>
      <span className="w-5 pt-0.5 text-2xs text-text-dim tabular-nums shrink-0">{순위}</span>
      <div className="min-w-0 flex-1 flex flex-col gap-0.5">
        <줄이름 이름={x.display} 기호={x.symbol} 주소={주소}>{x.gone && <상장폐지표시 />}</줄이름>
        {x.moves && (
          <사고판수 신규={x.moves.new.length} 추가={x.moves.add.length} 축소={x.moves.reduce.length} 매도={x.moves.sold.length} />
        )}
        {펼침 && x.moves && <누가했나 x={x} moves={x.moves} 이름={이름} />}
        {/* 이름 줄은 폭 전체가 단추이고, 줄의 아래 여백까지 눌린다 — '외 12명' 네 글자만 누르게 하면 휴대폰에서 자꾸 빗나가 종목
            화면으로 간다. 늘 한 줄로 — 좁으면 이름만 줄이고 '외 N명' 은 남긴다(PC 세 칸에서 '외 8명' 만 다음 줄로 떨어졌다) */}
        <button type="button" onClick={() => set펼침((v) => !v)} aria-expanded={펼침}
                className="relative z-10 flex items-baseline gap-1 w-full -mt-1 pt-1 -mb-2.5 pb-2.5 text-left text-2xs text-text-muted break-keep hover:text-text-secondary">
          {펼침 && x.moves ? <span className="font-semibold text-accent-blue">접기</span> : (
            <>
              <span className={cn("min-w-0", !펼침 && "truncate")}>
                {판것뿐 && <><span className={판색}>매도</span>{" "}</>}
                {(펼침 ? 누구 : 누구.slice(0, 처음이름수)).map((id) => 이름.get(id) ?? id).join(" · ")}
              </span>
              {남은수 > 0 && " "}
              {남은수 > 0 && (
                <span className="shrink-0 font-semibold text-accent-blue">{펼침 ? "접기" : `외 ${남은수}명`}</span>
              )}
            </>
          )}
        </button>
      </div>
      <div className="text-right shrink-0 tabular-nums whitespace-nowrap"><줄끝수 x={x} 볼것={볼것} /></div>
    </li>
  );
}

/** 줄 오른쪽 — 그 목록이 세는 것을 크게, 견줄 것을 작게. 예전 서버(순매수 인원을 안 보낸다)면 사람 수만 */
function 줄끝수({ x, 볼것 }: { x: 모두의종목; 볼것: 목록종류 }) {
  const { 산색, 판색 } = use사고판색();
  if (볼것 === "fresh" && x.weight !== undefined) {
    return (
      <>
        <p className={cn("text-sm font-bold", 산색)}>{비중글(x.weight)}</p>
        <p className="text-2xs text-text-muted">{x.count > 1 ? `가장 큰 비중 · ${x.count}명` : "비중"}</p>
      </>
    );
  }
  if ((볼것 === "bought" || 볼것 === "sold") && x.net !== undefined) {
    return (
      <>
        <p className="text-sm font-bold"><순매수글 net={x.net} /></p>
        {x.holders !== undefined && <p className="text-2xs text-text-muted">보유 {x.holders}명</p>}
      </>
    );
  }
  return (
    <>
      <p className={cn("text-sm font-bold", 볼것 === "added" ? 산색 : 볼것 === "cut" ? 판색 : "text-text-primary")}>{x.count}명</p>
      {x.net !== undefined && <p className="text-2xs"><순매수글 net={x.net} 이름붙여 /></p>}
    </>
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
    <dl className="relative z-10 flex flex-col gap-0.5 text-2xs" aria-label={`${x.display} — 누가 사고팔았나`}>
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
