/**
 * 저장한 자산배분 카드의 비중 — 작은 원 + 목록(큰 넷, 다섯이면 다섯 + '그 밖 N개').
 *
 * 예전엔 담은 자산의 이름만 'A · B · C' 로 적어, 어떤 비율로 담았는지는 열어 봐야 알았다(사용자: "원그래프를
 * 추가하기 적절한데는 모두 추가해줘"). 원과 색은 내 자산 '비중' 원과 같다(비중원의 작은비중).
 *
 * 비중은 60 으로 줘도 0.6 으로 줘도 된다 — 합으로 나눠 맞춘다. '같은 비중' 으로 저장했거나 비중을 하나도
 * 안 적었으면 똑같이 나눈다. 둘 다 서버(portfolio_backtest 의 비중 맞추기)와 같다.
 */
import { 비중접기, 작은비중 } from "@/components/chart/WeightDonut";
import type { 배분자산 } from "@/api/backtest";

/** '60%' · '33.3%' — 딱 떨어지면 소수점 없이 */
export function 배분몫글(몫: number): string {
  const 한자리 = Math.round(몫 * 10) / 10;
  return `${Number.isInteger(한자리) ? 한자리.toFixed(0) : 한자리.toFixed(1)}%`;
}

export default function 배분비중({ 자산들, 같은비중 = false }: { 자산들: 배분자산[]; 같은비중?: boolean | null }) {
  const 적힌합 = 자산들.reduce((s, a) => s + (Number(a.weight) > 0 ? Number(a.weight) : 0), 0);
  const 고르게 = !!같은비중 || !(적힌합 > 0);
  const 접은 = 비중접기(자산들.map((a, i) => ({
    id: `${a.market}:${a.symbol}:${i}`,
    name: a.name || a.symbol,
    value: 고르게 ? 1 : Number(a.weight),
  })), null, 4);
  return <작은비중 접은={접은} 이름="자산 비중" 몫글={배분몫글} />;
}
