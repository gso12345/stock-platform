/** 재무제표 탭의 막대그래프 한 칸 — 추정한 해는 옅게. */
import { 막대, 막대묶음 } from "@/utils/chartTheme";
import 차트틀 from "@/components/chart/ChartFrame";
import 계열토글, { use숨긴계열, 보이는계열 } from "@/components/chart/SeriesToggle";
import 해토글, { 보이는해 } from "@/components/chart/YearToggle";
import { 차트빈자리 } from "@/components/chart/ChartState";

/** 컨센서스 추정 해('2026E')인가 — 표 머리·눈금이 이미 'E' 를 붙여 쓴다 */
const 추정해인가 = (v: unknown): boolean => String(v ?? "").endsWith("E");

/** 추정 해의 막대 투명도 — 실적보다 옅게. 같은 색이라 어느 계열인지는 그대로 읽힌다 */
const 추정막대투명도 = 0.4;

/** 그래프 한 계열 — 칸(자료의 열쇠)·이름(이름표·툴팁)·색 */
export interface 계열줄 { 칸: string; 이름: string; 색: string }

export interface 재무막대속성 {
  자료: any[];
  계열들: 계열줄[];
  높이: number;
  눈금?: (v: number) => string;
  값글: (v: number, 칸: string) => string;
  설명: string;
  x?: string;
  /** 뺀 계열을 기억할 그래프 이름(손익·배수…) */
  열쇠: string;
  /** 탭의 축·격자·툴팁·여백(chartProps) */
  틀: { margin: { left: number; right: number; top: number; bottom: number }; cartesianGridProps: object; xAxisProps: object; yAxisProps: object; tooltipProps: object };
  /** 연도 단추 — 뺀 해와 바꾸는 법(탭의 그래프들이 함께 쓴다) */
  해: { 뺀: readonly string[]; 바꾸기: (해: string) => void; 모두넣기: () => void; 글: (해: string) => string; 좁음: boolean; 이름: string };
}

/** 막대 밑 연도 줄의 높이 — 그래프에서 이만큼 덜어, 연도까지 합친 키가 빈 자리(차트자리)와 같게 */
const 해줄높이 = 28;

/** 막대 그래프 한 벌 — 축·격자·툴팁·0 선을 한 모양으로. 막대 밑 연도(해토글)와, 계열이 둘 이상이면 아래 이름표(계열토글)를
 *  눌러 빼고 넣는다. 부품으로 둔다 — 뺀 계열을 기억하는 훅을 그래프마다 부른다 */
export function 재무막대({ 자료, 계열들, 높이, 눈금, 값글, 설명, x = "period", 열쇠, 틀, 해 }: 재무막대속성) {
  const [숨긴, 바꾸기] = use숨긴계열(`재무:${열쇠}`);
  const { 보이는, 숨김 } = 보이는계열(계열들, 숨긴);
  const { 남은, 뺀해 } = 보이는해(자료, x, 해.뺀);
  const 이름표: Record<string, string> = Object.fromEntries(계열들.map((g) => [g.칸, g.이름]));
  /* 음수(적자·투자 현금 유출·마이너스 PER)가 있으면 0 에 선 — 아래로 뻗은 막대가 어디서 시작하는지 */
  const 음수 = 남은.some((r) => 보이는.some((g) => typeof r[g.칸] === "number" && r[g.칸] < 0));
  const 뺀것 = [...뺀해.map(해.글), ...계열들.filter((g) => 숨김.has(g.칸)).map((g) => g.이름)];
  /* 그릴 값이 하나도 없으면(고른 지표가 이 종목엔 없거나, 남긴 계열이 다 비었을 때) 축만 선 빈 틀 대신 다른 그래프와
     같은 빈 자리 — 무엇이 없는지 한 문장. 예전엔 눈금 '0' 하나만 있는 틀이라 그래프가 고장 난 줄 알았다 */
  const 값있음 = 남은.some((r) => 보이는.some((g) => typeof r[g.칸] === "number" && Number.isFinite(r[g.칸])));
  /* 컨센서스 추정 해(2026E)는 실적과 같은 색으로 옅게 — 예전엔 실적과 똑같이 그려 추정이 실적처럼 읽혔다 */
  const 추정있음 = 남은.some((r) => 추정해인가(r[x]));
  const R틀 = 틀 as any;
  return (
    <div className="flex flex-col gap-1.5">
      <div>
        {값있음 ? (
          <차트틀 height={높이 - 해줄높이} 설명={뺀것.length ? `${설명} — ${뺀것.join("·")} 뺌` : 설명}>
            {(R) => (
              <R.BarChart data={남은} margin={R틀.margin} {...막대묶음}>
                <R.CartesianGrid {...R틀.cartesianGridProps}/>
                {/* 연도 글자는 아래 단추(해토글)가 적는다 — 그림 안의 글자는 화면 읽기·키보드로 누를 수 없다 */}
                <R.XAxis dataKey={x} {...R틀.xAxisProps} tick={false} height={1}/>
                <R.YAxis {...R틀.yAxisProps} tickFormatter={눈금}/>
                <R.Tooltip {...R틀.tooltipProps}
                  formatter={((v: unknown, n: string) => [v == null ? "—" : 값글(Number(v), n), 이름표[n] ?? n]) as any}/>
                {음수 && <R.ReferenceLine y={0} stroke="var(--text-dim)" strokeWidth={1}/>}
                {보이는.map((g) => (
                  <R.Bar key={g.칸} dataKey={g.칸} fill={g.색} {...막대}>
                    {추정있음 && 남은.map((r, i) => (
                      <R.Cell key={i} fillOpacity={추정해인가(r[x]) ? 추정막대투명도 : 1}/>
                    ))}
                  </R.Bar>
                ))}
              </R.BarChart>
            )}
          </차트틀>
        ) : (
          <차트빈자리 높이={높이 - 해줄높이} 글={`${보이는.map((g) => g.이름).join("·")} 자료가 아직 없어요`} />
        )}
        <해토글 해들={값있음 ? 남은.map((r) => String(r[x])) : []} 뺀해={뺀해} 바꾸기={해.바꾸기} 모두넣기={해.모두넣기}
          글={해.글} 좁음={해.좁음} 이름={해.이름}
          안쪽={{ 왼쪽: 틀.margin.left + R틀.yAxisProps.width, 오른쪽: 틀.margin.right }} />
      </div>
      {값있음 && 추정있음 && (
        <p className="text-2xs text-text-muted text-center">옅은 막대(E)는 애널리스트 컨센서스 추정치예요</p>
      )}
      {계열들.length > 1 && <계열토글 계열들={계열들} 숨김={숨김} 바꾸기={바꾸기} />}
    </div>
  );
}
