/**
 * 비중 원그래프 — 내 자산 '비중' 탭과 같은 모양을 ETF 보유비중 · 투자 대가 · 자산배분 전략이 같이 쓴다.
 *
 * 사용자: "종목상세탭 ETF 보유비중도 그렇고 대가 포트폴리오도 그렇고 원그래프가 없어서 보기 불편한거 같아 —
 * 원그래프 추가하고 다른 메뉴와 통일된 그래프로 추가해줘". 그래서 새로 꾸미지 않고 내 자산의 원을 그대로 따른다.
 *   - 도넛(가운데가 빈 원) · 조각 사이는 바탕색 2px(원조각) · 움직임 없음 · 같은 툴팁 상자(조각 이름과 몫)
 *   - 큰 차례로 열 + 기타(회색). 열하나 이상이면 접는다 — 색은 계열 색 차례 그대로, 돌려 쓰지 않는다
 *   - 기준이 여럿이면 처음에는 회색 기타가 절반을 넘지 않는 기준을 보인다(분산된 포트폴리오는 업종별)
 *   - 옆(휴대폰은 아래) 목록: 색 점 · 이름 · 짧은 막대(조각 색) · 몫 · 값. 원에서 기타로 접힌 줄은 회색 점
 *   - 기준(종목별·업종별…)이 여럿이면 카드 머리의 밑줄 단추로 고른다(내 자산의 종목별·자산유형별과 같다)
 * 목록에 따로 없는 나머지(ETF 가 상위 25개만 알려 줄 때 남은 479종목)는 '기타' 조각에 더한다.
 *
 * 작은 원(작은비중원)은 카드 한 귀퉁이에 넣는 것 — 그래프 묶음(recharts)을 받지 않고 SVG 로 바로 그린다.
 * 색·조각 차례·틈은 큰 원과 같다.
 */
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import 차트틀 from "@/components/chart/ChartFrame";
import { 차트빈자리 } from "@/components/chart/ChartState";
import { Card, cn } from "@/components/ui";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 툴팁, 원조각, 원조각최대, 접지않는수, 계열, 기타색 } from "@/utils/chartTheme";

export interface 비중조각 {
  /** 줄의 열쇠 — 이름이 같은 두 종류(구글 GOOGL·GOOG)가 있으니 주면 이것을 쓴다 */
  id?: string;
  name: string;
  value: number;
  /** 이름 옆 흐린 글(티커 따위) */
  덧?: string | null;
  /** 누르면 갈 곳(종목 상세) */
  주소?: string | null;
}

/** 목록에 따로 없는 나머지 — 몫(value)과 몇 개인지(모르면 비운다). 이름을 주면 목록의 끝줄을 그 이름으로
 *  ('분류 없음' 처럼 뜻이 있는 나머지). 원에서는 늘 회색 '기타' 조각에 든다.
 *  개수모름 — 나머지가 여럿인데 몇 개인지 원천이 알려 주지 않는다(QQQ 는 상위 10종목만 온다). 이때 '그 밖' 에
 *  개수를 달지 않는다: 접힌 줄만 세면 '그 밖 3종목' 이 되는데, 실제로는 90종목 넘게 더 있다
 *  (사용자: "QQQ … 기타에 종목이 더 많을텐데 3종목이라고 나와") */
export interface 남은비중 { value: number; 개수?: number; 이름?: string; 개수모름?: boolean }

export interface 원의조각 { id: string; name: string; value: number; 묶음?: number; 색: string }

export interface 접은비중<T extends 비중조각 = 비중조각> {
  /** 큰 차례로 늘어놓은 것(0 이하·숫자가 아닌 것은 뺀다) */
  차례: T[];
  /** 원의 조각 — 열(열하나 이상이거나 나머지가 있으면) + 기타 */
  조각: 원의조각[];
  /** 차례의 i 번째 색 — 원에서 기타로 접힌 것은 회색 */
  색: (i: number) => string;
  /** 제 색을 받은 조각 수(나머지는 기타) */
  색칠수: number;
  /** 나머지까지 더한 합 — 몫(%)의 바탕 */
  합: number;
  남은값: number;
  남은개수: number;
  /** 나머지가 몇 개인지 모른다 — '그 밖' 에 개수를 달지 않는다 */
  개수모름: boolean;
  남은이름?: string;
}

/** '그 밖 N종목' — 개수를 모르면 개수 없이 '그 밖' */
export function 그밖글(개수: number, 단위: string, 개수모름 = false): string {
  return `그 밖${!개수모름 && 개수 > 0 ? ` ${개수.toLocaleString("ko-KR")}${단위}` : ""}`;
}

/** 큰 차례로 열 + 기타로 접는다. 열하나 이상이면 접고(원조각접기와 같은 규칙), 목록에 없는 나머지가 있으면
 *  기타 조각이 어차피 생기므로 열하나째부터 기타에 넣는다. 기타는 묶인 개수(나머지의 개수까지)를 단다 */
export function 비중접기<T extends 비중조각>(조각들: T[], 남은것?: 남은비중 | null, 최대 = 원조각최대): 접은비중<T> {
  const 차례 = 조각들
    .filter((x) => Number.isFinite(x.value) && x.value > 0)
    .sort((a, b) => b.value - a.value);
  const 남은값 = 남은것 && Number.isFinite(남은것.value) && 남은것.value > 0 ? 남은것.value : 0;
  const 남은개수 = 남은값 > 0 ? Math.max(0, Math.round(남은것?.개수 ?? 0)) : 0;
  const 개수모름 = 남은값 > 0 && !!남은것?.개수모름;
  const n = 차례.length;
  const k = 남은값 > 0 || n > 접지않는수(최대) ? Math.min(n, 최대) : n;
  const 조각: 원의조각[] = 차례.slice(0, k).map((x, i) => ({
    id: x.id ?? x.name, name: x.name, value: x.value, 색: 계열(i),
  }));
  const 접힌값 = 차례.slice(k).reduce((s, x) => s + x.value, 0) + 남은값;
  if (접힌값 > 0) {
    const 묶음 = n - k + 남은개수;
    조각.push({ id: "__기타", name: "기타", value: 접힌값, ...(묶음 > 0 && !개수모름 ? { 묶음 } : {}), 색: 기타색 });
  }
  const 합 = 차례.reduce((s, x) => s + x.value, 0) + 남은값;
  return {
    차례, 조각, 색: (i) => (i < k ? 계열(i) : 기타색), 색칠수: k, 합, 남은값, 남은개수, 개수모름,
    ...(남은값 > 0 && 남은것?.이름 ? { 남은이름: 남은것.이름 } : {}),
  };
}

const 몫글 = (몫: number) => `${몫.toFixed(1)}%`;
const 개수글 = (n: number) => n.toLocaleString("ko-KR");

/** 도넛 — 내 자산 비중과 같은 크기(보통 180px, 넓은 화면 250px)·같은 조각·같은 툴팁 */
export function 비중원({ 접은, 이름, 값글, 크게 = false }: {
  접은: 접은비중;
  /** 화면 읽기의 첫마디 — '종목별 비중' */
  이름: string;
  값글?: (v: number) => string;
  크게?: boolean;
}) {
  const { 조각, 합 } = 접은;
  const 몫 = (v: number) => (합 > 0 ? (v / 합) * 100 : 0);
  const 설명 = `${이름} 원 그래프 — `
    + 조각.slice(0, 3).map((d) => `${d.name} ${몫글(몫(d.value))}`).join(", ")
    + (조각.length > 3 ? ` 외 ${조각.length - 3}` : "");
  return (
    <차트틀 height={크게 ? 250 : 180} 설명={설명}>
      {(R) => (
        <R.PieChart>
          <R.Pie data={조각} dataKey="value" nameKey="name" cx="50%" cy="50%"
                 outerRadius={크게 ? 108 : 72} innerRadius={크게 ? 52 : 30} {...원조각}>
            {조각.map((d) => <R.Cell key={d.id} fill={d.색} />)}
          </R.Pie>
          {/* 조각 이름·몫까지(기타는 몇 개를 묶었는지) — 내 자산 원과 같은 상자 */}
          <R.Tooltip
            {...툴팁}
            itemStyle={{ color: "var(--text-primary)" }}
            formatter={(v: unknown, n: unknown, item: { payload?: { 묶음?: number } }) => {
              const 퍼센트 = 몫글(몫(Number(v)));
              const 묶음 = item?.payload?.묶음 ? ` (${개수글(item.payload.묶음)}개)` : "";
              return [값글 ? `${값글(Number(v))} · ${퍼센트}` : 퍼센트, `${String(n)}${묶음}`];
            }}
          />
        </R.PieChart>
      )}
    </차트틀>
  );
}

/** 목록의 한 줄 — 내 자산 비중 목록과 같은 꼴(색 점 · 이름 · 짧은 막대 · 몫 · 값) */
function 비중줄({ 색, 이름, 덧, 주소, 몫, 값, 흐림 = false }: {
  색: string; 이름: string; 덧?: string | null; 주소?: string | null; 몫: number; 값?: string; 흐림?: boolean;
}) {
  const 글 = (
    <>
      {이름}
      {덧 && <>{" "}<span className="text-2xs text-text-dim">{덧}</span></>}
    </>
  );
  return (
    <li className="flex items-center gap-2 py-1">
      <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: 색 }} data-testid="비중점" />
      {주소 ? (
        <Link to={주소} title={이름}
              className="flex-1 min-w-0 truncate text-xs text-text-secondary hover:text-accent-blue transition-colors">
          {글}
        </Link>
      ) : (
        <span title={이름} className={cn("flex-1 min-w-0 truncate text-xs", 흐림 ? "text-text-muted" : "text-text-secondary")}>
          {글}
        </span>
      )}
      <div className="flex-shrink-0 w-16 h-1.5 bg-bg-elevated rounded-full overflow-hidden hidden sm:block" aria-hidden="true">
        <div className="h-full rounded-full" style={{ width: `${Math.min(100, Math.max(0, 몫))}%`, background: 색 }} />
      </div>
      <span className="text-xs font-mono font-semibold text-text-primary w-12 text-right flex-shrink-0">{몫글(몫)}</span>
      {값 !== undefined && (
        <span className="text-xs font-mono text-text-muted text-right flex-shrink-0 w-16 hidden sm:block">{값}</span>
      )}
    </li>
  );
}

/** 원 옆의 목록 — 줄 하나가 조각 하나다(제 색을 받은 조각들 + '그 밖 N개' 한 줄 = 원의 기타). 목록최대를 늘리면
 *  기타로 접힌 것도 회색 점으로 하나씩 적는다(섹터처럼 열 남짓일 때). 색은 원과 같다 */
export function 비중목록({ 접은, 값글, 목록최대 = 원조각최대, 단위 = "개", 이름 }: {
  접은: 접은비중;
  값글?: (v: number) => string;
  목록최대?: number;
  /** '그 밖 N종목' 의 '종목' */
  단위?: string;
  이름: string;
}) {
  const { 차례, 합, 색, 색칠수, 남은값, 남은개수, 개수모름, 남은이름 } = 접은;
  const 몫 = (v: number) => (합 > 0 ? (v / 합) * 100 : 0);
  /* 제 색을 받은 조각은 다 적는다 — 색을 받은 조각보다 목록최대가 작으면 색 있는 줄이 '그 밖' 회색으로 어긋난다 */
  const 줄수 = Math.max(목록최대, 색칠수);
  const 보일 = 차례.slice(0, 줄수);
  const 뒤 = 차례.slice(줄수);
  const 뒤값 = 뒤.reduce((s, x) => s + x.value, 0) + 남은값;
  const 뒤개수 = 뒤.length + 남은개수;
  return (
    <ul className="flex flex-col gap-0.5" aria-label={`${이름} 목록`}>
      {보일.map((x, i) => (
        <비중줄 key={x.id ?? x.name} 색={색(i)} 이름={x.name} 덧={x.덧} 주소={x.주소}
              몫={몫(x.value)} 값={값글?.(x.value)} />
      ))}
      {뒤값 > 0 && (
        <비중줄 색={기타색}
              이름={남은이름 && !뒤.length ? 남은이름 : 그밖글(뒤개수, 단위, 개수모름)}
              몫={몫(뒤값)} 값={값글?.(뒤값)} 흐림 />
      )}
    </ul>
  );
}

/** 한 기준(종목별·업종별…)의 비중 */
export interface 비중보기 {
  id: string;
  label: string;
  조각들: 비중조각[];
  남은것?: 남은비중 | null;
  /** 값 칸(넓은 화면)과 툴팁의 값 — 없으면 몫(%)만 */
  값글?: (v: number) => string;
  단위?: string;
  목록최대?: number;
  /** 원과 목록 아래에 붙일 한 줄(출처·설명) */
  아래?: ReactNode;
}

/** 비중 카드 — 머리(기준 고르기 · 오른쪽 작은 제목) + 원 + 목록. 내 자산 '비중' 카드와 같은 꼴 */
/** 원에서 회색 기타가 차지하는 몫(0~1) */
export function 기타몫(접은: 접은비중): number {
  const 기타 = 접은.조각.find((x) => x.id === "__기타");
  return 기타 && 접은.합 > 0 ? 기타.value / 접은.합 : 0;
}

/** 처음 보일 기준 — 회색 기타가 절반을 넘지 않는 첫 기준(없으면 첫 기준). 1,900종목을 가진 대가나 500종목 ETF 는
 *  종목별 원의 90%가 회색 '기타' 라 볼 것이 없다 — 업종별(섹터)은 열 남짓이라 거의 다 제 색이다
 *  (사용자: "기타라고 표시되는 부분의 비중이 너무 많은 거 같아"). 몇 종목에 몰린 것은 그대로 종목별 */
export function 처음기준(보기들: 비중보기[]): 비중보기 | undefined {
  return 보기들.find((v) => 기타몫(비중접기(v.조각들, v.남은것)) <= 0.5) ?? 보기들[0];
}

export default function 비중원그래프({ 보기들, 제목, 처음, 제목글 }: {
  보기들: 비중보기[];
  /** 머리 오른쪽의 작은 글(기준일·출처) */
  제목?: ReactNode;
  /** 처음 고른 기준 — 안 주면 회색 기타가 절반을 넘지 않는 첫 기준(처음기준) */
  처음?: string;
  /** 카드의 이름(h2) — 눈에는 기준 단추가 이름이라 화면 읽기에만 준다. 다른 카드가 h2 로 묶음 이름을 달 때 */
  제목글?: string;
}) {
  const [고른것, set고른것] = useState(처음);
  const 넓은화면 = use넓은화면();
  const 쓸것 = 보기들.filter((v) => v.조각들.some((x) => Number.isFinite(x.value) && x.value > 0));
  const 보기 = 쓸것.find((v) => v.id === 고른것) ?? 처음기준(쓸것);
  if (!보기) return null;
  const 접은 = 비중접기(보기.조각들, 보기.남은것);
  const 이름 = `${보기.label} 비중`;
  return (
    <Card className="flex flex-col gap-3">
      {제목글 && <h2 className="sr-only">{제목글}</h2>}
      <div className="flex items-center justify-between gap-2 border-b border-border -mx-4 px-4 pb-0">
        {쓸것.length > 1 ? (
          <div className="flex overflow-x-auto scrollbar-hide" role="group" aria-label="비중 기준">
            {쓸것.map(({ id, label }) => (
              <button key={id} type="button" onClick={() => set고른것(id)} aria-pressed={보기.id === id}
                className={cn("px-4 py-2.5 text-xs font-semibold border-b-2 -mb-px transition-all whitespace-nowrap",
                  보기.id === id
                    ? "border-accent-blue text-accent-blue"
                    : "border-transparent text-text-muted hover:text-text-primary")}>
                {label}
              </button>
            ))}
          </div>
        ) : (
          <h3 className="px-0 py-2.5 text-xs font-semibold text-text-primary border-b-2 border-transparent -mb-px">{이름}</h3>
        )}
        {제목 && <span className="text-2xs text-text-muted text-right pb-1.5 min-w-0 truncate">{제목}</span>}
      </div>
      {접은.차례.length === 0 ? (
        <차트빈자리 높이={160} 글="그릴 비중이 없어요" />
      ) : (
        <div className="flex flex-col sm:flex-row gap-2 sm:gap-4 lg:gap-8 items-center sm:items-start lg:items-center lg:justify-center">
          <div className="flex-shrink-0 w-full sm:w-44 lg:w-64">
            <비중원 key={보기.id} 접은={접은} 이름={이름} 값글={보기.값글} 크게={넓은화면} />
          </div>
          <div className="flex-1 min-w-0 w-full self-center lg:max-w-[440px]">
            <비중목록 접은={접은} 값글={보기.값글} 단위={보기.단위} 목록최대={보기.목록최대} 이름={이름} />
          </div>
        </div>
      )}
      {보기.아래}
    </Card>
  );
}

/* ── 작은 원 — 카드 귀퉁이용(그래프 묶음 없이 SVG) ─────────────────────────── */

/** 원 위의 한 점 — 3시에서 반시계 방향. 큰 원(recharts 의 Pie: 0° 가 3시, 각이 늘면 반시계)과 같은 차례로
 *  쌓는다. 예전엔 12시에서 시계 방향이라 카드의 작은 원만 거꾸로 쌓였다(사용자: "반시계방향으로 … 모두 통일해줘") */
function 점(cx: number, cy: number, r: number, 각: number): [number, number] {
  const 라 = (각 * Math.PI) / 180;
  return [cx + r * Math.cos(라), cy - r * Math.sin(라)];
}

/** 도넛 조각 하나의 길 — 바깥 호(반시계, sweep 0) → 안쪽 호(되돌아 시계, sweep 1).
 *  한 조각이 다 차면(360°) 두 반쪽으로 나눠 그린다 — 시작과 끝이 같은 호는 SVG 가 안 그린다 */
export function 조각길(cx: number, cy: number, 바깥: number, 안: number, 시작: number, 끝: number): string {
  if (끝 - 시작 >= 359.999) {
    return 조각길(cx, cy, 바깥, 안, 시작, 시작 + 180) + " " + 조각길(cx, cy, 바깥, 안, 시작 + 180, 끝);
  }
  const 큰호 = 끝 - 시작 > 180 ? 1 : 0;
  const [x1, y1] = 점(cx, cy, 바깥, 시작);
  const [x2, y2] = 점(cx, cy, 바깥, 끝);
  const [x3, y3] = 점(cx, cy, 안, 끝);
  const [x4, y4] = 점(cx, cy, 안, 시작);
  const f = (v: number) => Number(v.toFixed(3));
  return `M${f(x1)} ${f(y1)} A${바깥} ${바깥} 0 ${큰호} 0 ${f(x2)} ${f(y2)} `
    + `L${f(x3)} ${f(y3)} A${안} ${안} 0 ${큰호} 1 ${f(x4)} ${f(y4)} Z`;
}

/** 작은 도넛 — 카드 귀퉁이(자산배분 전략 · 투자 대가 카드). 색·차례·틈은 큰 원과 같다. 뜻은 옆 목록이 말하므로
 *  화면 읽기에는 한 문장(설명)만 준다. 설명이 없으면 화면 읽기에서 뺀다(카드 전체가 링크라 목록이 이미 읽힐 때) */
export function 작은비중원({ 접은, 크기 = 56, 설명 }: { 접은: 접은비중<비중조각>; 크기?: number; 설명?: string }) {
  const { 조각, 합 } = 접은;
  if (!(합 > 0) || !조각.length) return null;
  const c = 크기 / 2;
  const 바깥 = c - 1;
  const 안 = Math.round(바깥 * 0.45);
  let 각 = 0;
  return (
    <svg width={크기} height={크기} viewBox={`0 0 ${크기} ${크기}`} className="shrink-0"
         {...(설명 ? { role: "img", "aria-label": 설명 } : { "aria-hidden": true })}>
      {조각.map((d) => {
        const 시작 = 각;
        각 += (d.value / 합) * 360;
        return (
          <path key={d.id} d={조각길(c, c, 바깥, 안, 시작, 각)} fill={d.색}
                stroke="var(--bg-card)" strokeWidth={조각.length > 1 ? 1.5 : 0} />
        );
      })}
    </svg>
  );
}

/** 카드 속 작은 원 + 짧은 목록(자산배분 전략 · 투자 대가 카드가 같이 쓴다). 줄은 원의 조각과 하나씩 맞는다 —
 *  제 색을 받은 것은 그 색 점, 나머지는 회색 점의 '그 밖 N개' 한 줄(원의 회색 조각). 그래서 비중접기의 '최대' 로
 *  몇 줄까지 적을지 정한다(카드에서는 넷·다섯) */
export function 작은비중<T extends 비중조각>({ 접은, 이름, 몫글: 글 = 몫글, 값이몫 = false, 단위 = "개", 줄끝, 링크안 = false }: {
  접은: 접은비중<T>;
  /** '자산 비중' — 원의 화면 읽기 글과 목록 이름의 첫마디 */
  이름: string;
  몫글?: (몫: number) => string;
  /** 값이 이미 몫(%)이면 — 다시 나누면 24.95 가 24.949999… 처럼 흔들려 다른 화면의 숫자와 어긋난다 */
  값이몫?: boolean;
  /** '그 밖 N종목' 의 '종목' */
  단위?: string;
  /** 몫 앞에 붙일 것(신규 표시 따위) */
  줄끝?: (x: T) => ReactNode;
  /** 카드 전체가 링크면 목록 글이 이미 링크 이름으로 읽힌다 — 원의 설명은 겹치니 뺀다 */
  링크안?: boolean;
}) {
  const { 차례, 합, 색, 색칠수, 남은값, 남은개수, 개수모름 } = 접은;
  if (!(합 > 0) || !차례.length) return null;
  const 몫 = (v: number) => (값이몫 ? v : (v / 합) * 100);
  const 보일 = 차례.slice(0, 색칠수);
  const 뒤 = 차례.slice(색칠수);
  const 뒤값 = 뒤.reduce((s, x) => s + x.value, 0) + 남은값;
  const 뒤개수 = 뒤.length + 남은개수;
  const 그밖 = 그밖글(뒤개수, 단위, 개수모름);
  const 설명 = `${이름} 원 그래프 — `
    + 보일.map((x) => `${x.name} ${글(몫(x.value))}`).join(", ")
    + (뒤값 > 0 ? `, ${그밖} ${글(몫(뒤값))}` : "");
  return (
    <div className="flex items-center gap-3">
      <작은비중원 접은={접은} 설명={링크안 ? undefined : 설명} />
      <ul className="flex-1 min-w-0 flex flex-col gap-1" {...(링크안 ? {} : { "aria-label": `${이름} 목록` })}>
        {보일.map((x, i) => (
          <li key={x.id ?? x.name} className="flex items-center gap-2 text-xs">
            <span className="w-2 h-2 rounded-full shrink-0" style={{ background: 색(i) }} data-testid="비중점" />
            <span className="min-w-0 flex-1 truncate text-text-secondary" title={x.name}>
              {x.name}
              {x.덧 && <>{" "}<span className="text-2xs text-text-dim">{x.덧}</span></>}
            </span>
            {줄끝?.(x)}
            <span className="tabular-nums text-text-primary font-semibold shrink-0">{글(몫(x.value))}</span>
          </li>
        ))}
        {뒤값 > 0 && (
          <li className="flex items-center gap-2 text-xs">
            <span className="w-2 h-2 rounded-full shrink-0" style={{ background: 기타색 }} data-testid="비중점" />
            <span className="min-w-0 flex-1 truncate text-text-muted">{그밖}</span>
            <span className="tabular-nums text-text-muted shrink-0">{글(몫(뒤값))}</span>
          </li>
        )}
      </ul>
    </div>
  );
}
