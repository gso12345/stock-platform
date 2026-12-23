/**
 * 그래프 아래 연도 — 누르면 그 해가 그래프에서 빠지고, 아랫줄에 남은 이름을 누르면 다시 들어온다(사용자: "재무제표에서
 * 그래프에 있는 연표 누르면 삭제 추가 가능"). PER 이 300배까지 튄 해 하나가 나머지 막대를 눌러 버릴 때 그 해만 빼고 본다.
 *
 * 가로축 글자 자리에 그대로 놓여 축 노릇도 한다 — 막대 바로 밑이 그 해의 단추다. 뺀 해는 자리를 비워 두지 않고(남은 막대가
 * 그만큼 넓어진다) 바로 아랫줄에 가운데 줄을 그어 남는다. 계열 이름표(계열토글)와 같은 규칙 — 하나는 남긴다, 기억한 것이
 * 다 가리면 다 보인다.
 *
 * 뺀 해는 종목마다(연간·분기 따로) 앱을 켜 둔 동안만 기억한다 — 튄 해는 종목마다 다르다. 늘 볼 기간은 위의 연도 고르기가
 * 기기에 기억한다. 재무 탭의 그래프들은 같은 것을 함께 쓴다(손익에서 뺀 해는 밸류에이션에서도 빠져 있다). 표는 그대로다.
 */
import { useReducer } from "react";
import { 그래프글자 } from "@/utils/chartTheme";

const 기억 = new Map<string, readonly string[]>();
const 없음: readonly string[] = [];

/** 뺀 해들 · 하나 빼고 넣기 · 모두 넣기. 열쇠는 '시장:종목:기간' */
export function use뺀해(열쇠: string): [readonly string[], (해: string) => void, () => void] {
  const [, 다시그리기] = useReducer((n: number) => n + 1, 0);
  const 바꾸기 = (해: string) => {
    const 앞 = 기억.get(열쇠) ?? 없음;
    기억.set(열쇠, 앞.includes(해) ? 앞.filter((y) => y !== 해) : [...앞, 해]);
    다시그리기();
  };
  const 모두넣기 = () => { 기억.delete(열쇠); 다시그리기(); };
  return [기억.get(열쇠) ?? 없음, 바꾸기, 모두넣기];
}

/** 그릴 줄과 뺀 해 — 뺀 것이 있는 해를 다 가리면(연도 고르기로 그 해만 남겼을 때) 다 보인다 */
export function 보이는해<T extends Record<string, any>>(자료: readonly T[], x: string, 뺀: readonly string[]): { 남은: T[]; 뺀해: string[] } {
  const 남은 = 자료.filter((r) => !뺀.includes(String(r[x])));
  if (!남은.length || 남은.length === 자료.length) return { 남은: [...자료], 뺀해: [] };
  return { 남은, 뺀해: 자료.filter((r) => 뺀.includes(String(r[x]))).map((r) => String(r[x])) };
}

/** 좁은 칸의 두 줄 — '2024-12' → 2024 / 12월, '2024 Q4' → 2024 / Q4, '2026E' → 2026 / E */
export function 두줄글(글: string): [string, string] {
  const 월 = /^(\d{4})-(\d{2})$/.exec(글);
  if (월) return [월[1], `${Number(월[2])}월`];
  const 분기 = /^(\d{4}) (Q\d)$/.exec(글);
  if (분기) return [분기[1], 분기[2]];
  return 글.endsWith("E") ? [글.slice(0, -1), "E"] : [글, ""];
}

/** 가장 좁은 폰(360px)에서 막대가 서는 자리(px) — 카드·축을 뺀 나머지 */
const 폰막대자리 = 234;

export default function 해토글({ 해들, 뺀해, 바꾸기, 모두넣기, 글, 안쪽, 좁음 = false, 이름 = "그래프에 넣을 연도" }: {
  /** 지금 그려진 해(왼쪽부터). 비면 축 줄 없이 뺀 해만 */
  해들: readonly string[];
  뺀해: readonly string[];
  바꾸기: (해: string) => void;
  모두넣기: () => void;
  /** 해 → 적을 글('2024-12-31' → '2024') */
  글: (해: string) => string;
  /** 막대가 서는 자리의 양옆 여백(px) — 그래프의 여백 + 세로축 폭. 단추가 막대 바로 밑에 서게 */
  안쪽: { 왼쪽: number; 오른쪽: number };
  /** 휴대폰인가 — 한 줄에 다 안 들어가면 두 줄로 적는다 */
  좁음?: boolean;
  이름?: string;
}) {
  const 가장긴 = Math.max(0, ...해들.map((y) => 글(y).length));
  const 두줄 = 좁음 && 해들.length * (가장긴 * 6.1 + 4) > 폰막대자리;
  const 마지막 = 해들.length <= 1;
  if (!해들.length && !뺀해.length) return null;
  return (
    <div role="group" aria-label={이름} style={{ fontSize: 그래프글자.눈금 }}>
      {해들.length > 0 && (
        <div className="flex items-start" style={{ paddingLeft: 안쪽.왼쪽, paddingRight: 안쪽.오른쪽 }} data-testid="해줄">
          {해들.map((y) => {
            const [위, 아래] = 두줄 ? 두줄글(글(y)) : [글(y), ""];
            return (
              <button
                key={y}
                type="button"
                aria-pressed
                aria-label={글(y)}
                disabled={마지막}
                title={마지막 ? undefined : `눌러서 ${글(y)} 빼기`}
                onClick={() => 바꾸기(y)}
                className={`flex-1 min-w-0 py-2 rounded-sm num leading-tight text-center text-text-muted whitespace-nowrap transition-colors ${
                  마지막 ? "cursor-default" : "hover:text-text-primary hover:bg-bg-hover active:bg-bg-hover"
                }`}
              >
                {위}
                {아래 && <span className="block">{아래}</span>}
              </button>
            );
          })}
        </div>
      )}
      {뺀해.length > 0 && (
        <div className="flex flex-wrap items-center justify-center gap-1.5 pt-1 pb-1.5" data-testid="뺀해줄">
          {뺀해.map((y) => (
            <button
              key={y}
              type="button"
              aria-pressed={false}
              aria-label={글(y)}
              title={`눌러서 ${글(y)} 넣기`}
              onClick={() => 바꾸기(y)}
              className="px-2 py-1.5 rounded-sm border border-dashed border-border num leading-tight text-text-dim whitespace-nowrap transition-colors hover:text-text-primary hover:bg-bg-hover"
            >
              <span aria-hidden="true">+ </span><span className="line-through">{글(y)}</span>
            </button>
          ))}
          {뺀해.length > 1 && (
            <button type="button" onClick={모두넣기}
              className="px-2 py-1.5 rounded-sm leading-tight font-semibold text-accent-blue whitespace-nowrap hover:bg-bg-hover">
              모두 넣기
            </button>
          )}
        </div>
      )}
    </div>
  );
}
