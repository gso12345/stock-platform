/**
 * 막대그래프 자리 — recharts 를 필요할 때만 받아 온다.
 *
 * 종목 상세를 열면 recharts(gzip 108KB)가 늘 딸려 왔다. 그런데 이 라이브러리를
 * 쓰는 곳은 재무제표·투자의견·수급 탭뿐이고, 기본으로 열리는 차트 탭은
 * 전혀 다른 라이브러리(lightweight-charts)를 쓴다. 즉 가격 차트만 보고
 * 나가는 사람도 108KB 를 받고 있었다 — 그 화면 전체가 190KB 인데 그중
 * 절반이 안 쓰는 것이었다.
 *
 * 같은 교훈이 이미 코드에 있다. Feed 가 PortfolioSnapshot 을 lazy 로 받으며
 * 남긴 주석 — "이걸 정적으로 걸어 두면 recharts 가 피드 청크에 딸려 온다".
 * 종목 상세에는 그 처리를 안 했다.
 *
 * 왜 이런 모양인가
 *   그래프마다 축·눈금·막대 구성이 제각각이라(열두 개가 다 다르다) 하나의
 *   부품으로 묶으면 옮기다 흘리기 쉽다. 그래서 JSX 는 그대로 두고,
 *   recharts 를 함수 인자로 넘겨 준다. 부르는 쪽은 태그 앞에 R. 만 붙는다.
 *
 *       <차트틀 height={200}>
 *         {(R) => (
 *           <R.BarChart data={...}>
 *             <R.XAxis .../>
 *           </R.BarChart>
 *         )}
 *       </차트틀>
 *
 * 받아 오는 동안에는 같은 높이의 빈 자리를 둔다. 안 그러면 그래프가 뜰 때
 * 아래 내용이 밀려 내려가면서 읽던 자리를 잃는다.
 */
import { useEffect, useState, type ReactElement } from "react";
import { 차트자리 } from "./ChartState";

type Recharts = typeof import("recharts");

/** 한 번 받아 두면 다음 그래프부터는 기다림이 없다 */
let 받아둔것: Recharts | null = null;
let 받는중: Promise<Recharts> | null = null;

/** recharts 를 받는다(한 번 받으면 그것을 쓴다). 가져오기는 시험이 바꿔 끼운다 */
export function 그래프받기(가져오기: () => Promise<Recharts> = () => import("recharts")): Promise<Recharts> {
  /* 실패하면 잊는다 — 실패한 약속을 들고 있으면 한 번 끊긴 뒤로(폰 망이 잠깐 끊겼거나, 배포로 옛 조각 파일이
     사라졌거나) 모든 그래프가 새로 고칠 때까지 깜빡이는 빈 자리로 남았다. 다음에 그리는 그래프가 다시 받는다 */
  if (!받는중) {
    받는중 = 가져오기().then((m) => (받아둔것 = m)).catch((e) => {
      받는중 = null;
      throw e;
    });
  }
  return 받는중;
}
const 받기 = () => 그래프받기();

/** 그래프 코드를 미리 받아 둔다. 데이터를 기다리는 동안 부르면 둘이 동시에
 *  내려온다 — 안 부르면 데이터가 온 뒤에야 받기 시작해 왕복이 하나 더 붙는다 */
export function 그래프미리받기(): void {
  받기().catch(() => {});
}

export default function 차트틀({
  height, children, 설명, 흐림 = false,
}: {
  height: number;
  children: (R: Recharts) => ReactElement;
  /** 그래프가 말하는 것을 한 문장으로 — 화면 읽기가 그림 대신 이것을 읽는다(role="img").
   *  예: "삼성전자 3개월 흐름 — +20.0%, 최고 +25.0%, 최저 −3.0%". 그림만 있으면 '그래픽' 한 마디뿐이었다 */
  설명?: string;
  /** 다시 받는 중 — 앞의 그림을 지우지 않고 옅게 둔다(빈 상자가 번쩍이며 아래가 밀리지 않게) */
  흐림?: boolean;
}) {
  const [R, setR] = useState<Recharts | null>(받아둔것);

  useEffect(() => {
    if (R) return;
    let 살아있음 = true;
    받기().then((m) => { if (살아있음) setR(m); }).catch(() => {});
    return () => { 살아있음 = false; };
  }, [R]);

  if (!R) return <차트자리 높이={height} />;
  return (
    <div
      role={설명 ? "img" : undefined}
      aria-label={설명}
      aria-busy={흐림 || undefined}
      className="w-full transition-opacity duration-200"
      style={{ opacity: 흐림 ? 0.55 : 1 }}
    >
      <R.ResponsiveContainer width="100%" height={height}>
        {children(R)}
      </R.ResponsiveContainer>
    </div>
  );
}
