/**
 * 그래프 아래 이름표 — 누르면 그 계열이 그래프에서 빠지고, 또 누르면 다시 생긴다(사용자: "PER PBR PSR을 한꺼번에 보되
 * PER을 누르면 PER이 삭제되고 또 한번 누르면 다시 생기도록 해서 원하는 지표만 그래프에 나올 수 있도록 해줘(다른 곳도
 * 통일해줘)").
 *
 * 계열이 여럿인 그래프(손익·밸류에이션·수익성·건전성·현금흐름·사용자설정·컨센서스·수급)가 같은 것을 쓴다. 범례 자리에
 * 그대로 놓여 범례 노릇도 한다 — 색 네모 + 이름. 뺀 것은 속 빈 네모·흐린 글자·가운데 줄.
 *
 * 하나는 남긴다 — 마지막 하나를 빼면 축만 남은 빈 그래프가 된다. 뺀 것은 이 기기에 그래프마다 기억한다(PER 만 보는
 * 사람은 다음 종목에서도 PER 만). 기억한 것이 이 종목의 계열을 다 가리면(그 종목엔 남긴 계열이 없을 때) 다 보인다.
 */
import { use저장된값 } from "@/hooks/useSaved";

export interface 계열항목 {
  /** 자료의 열쇠(revenue·per…) */
  칸: string;
  /** 이름표에 적는 이름 */
  이름: string;
  /** 계열 색 */
  색: string;
}

/** 숨긴 계열의 열쇠들과 바꾸기 — 그래프마다 이 기기에 기억한다(열쇠가 그래프 이름) */
export function use숨긴계열(열쇠: string): [string[], (칸: string) => void] {
  const [숨긴, set숨긴] = use저장된값<string[]>(`숨긴계열:${열쇠}`, [],
    (v) => (Array.isArray(v) && v.every((x) => typeof x === "string") ? (v as string[]) : undefined));
  const 바꾸기 = (칸: string) => set숨긴((앞) => (앞.includes(칸) ? 앞.filter((x) => x !== 칸) : [...앞, 칸]));
  return [숨긴, 바꾸기];
}

/** 지금 그릴 계열과 숨긴 칸 — 숨긴 것이 있는 계열을 다 가리면 다 보인다 */
export function 보이는계열<T extends 계열항목>(계열들: readonly T[], 숨긴: readonly string[]): { 보이는: T[]; 숨김: Set<string> } {
  const 보이는 = 계열들.filter((g) => !숨긴.includes(g.칸));
  if (!보이는.length) return { 보이는: [...계열들], 숨김: new Set() };
  return { 보이는, 숨김: new Set(계열들.filter((g) => 숨긴.includes(g.칸)).map((g) => g.칸)) };
}

export default function 계열토글({ 계열들, 숨김, 바꾸기, 이름 = "그래프에 넣을 것" }: {
  계열들: readonly 계열항목[];
  숨김: ReadonlySet<string>;
  바꾸기: (칸: string) => void;
  /** 묶음의 이름 — 화면 읽기가 읽는다 */
  이름?: string;
}) {
  const 보이는수 = 계열들.filter((g) => !숨김.has(g.칸)).length;
  /* 이름표는 누르는 단추다 — 예전 py-0.5(높이 20px 남짓)는 손가락에 너무 작아 옆 이름표를 누르곤 했다. 위아래를
     py-1.5 로 키우고, 줄 사이(gap-y)는 없앤다 — 단추가 커진 만큼 줄이 벌어지지 않게 */
  return (
    <div role="group" aria-label={이름} className="flex flex-wrap items-center justify-center gap-x-2 gap-y-0">
      {계열들.map((g) => {
        const 켬 = !숨김.has(g.칸);
        const 마지막 = 켬 && 보이는수 <= 1;
        return (
          <button
            key={g.칸}
            type="button"
            aria-pressed={켬}
            disabled={마지막}
            title={마지막 ? "하나는 남겨 둬요" : 켬 ? `눌러서 ${g.이름} 빼기` : `눌러서 ${g.이름} 넣기`}
            onClick={() => 바꾸기(g.칸)}
            className={`flex items-center gap-1.5 px-2 py-1.5 rounded-sm text-xs transition-colors ${
              켬 ? "text-text-secondary" : "text-text-dim line-through"
            } ${마지막 ? "cursor-default" : "hover:text-text-primary hover:bg-bg-hover"}`}
          >
            <span
              aria-hidden="true"
              data-testid="토글네모"
              className="inline-block w-2.5 h-2.5 rounded-sm flex-shrink-0"
              style={켬 ? { background: g.색 } : { boxShadow: `inset 0 0 0 1.5px ${g.색}`, opacity: 0.7 }}
            />
            {g.이름}
          </button>
        );
      })}
    </div>
  );
}
