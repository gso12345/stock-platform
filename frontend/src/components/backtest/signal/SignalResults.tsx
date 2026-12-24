/** 매매 신호 시험의 결과 자리 — 도는 중이면 진행, 실패하면 까닭, 끝나면 결과, 아직이면 안내. */
import { BarChart2, Globe } from "lucide-react";
import type { 유니버스줄 } from "@/api/stocks";
import { Card, 못불러옴, 빈화면 } from "@/components/ui";
import type { 신호실행 } from "@/hooks/backtest/useSignalRuns";
import type { 신호설정 } from "@/hooks/backtest/useSignalSettings";
import type { use알림 } from "@/hooks/useDialogs";
import { csv내려받기 } from "@/utils/csv";
import { 요청실패말 } from "@/utils/errors";
import { 글공유, 공유알림 } from "@/utils/share";
import { 단일결과CSV } from "../exportResult";
import { 깨우는초, 서버아래말, 진행막대 } from "../ProgressBar";
import { 공유주소, type 단일설정, type 유니버스설정 } from "../shareResult";
import 단일결과화면 from "../SingleResult";
import 유니버스결과화면 from "../UniverseResult";
import { UNIVERSE_OPTIONS, type 신호종류 } from "./options";
import { 짧은목록이름 } from "./summary";

type 알리기 = ReturnType<typeof use알림>["보이기"];

async function 공유하기(s: 단일설정 | 유니버스설정 | undefined, 탭: 신호종류, 보이기: 알리기) {
  if (!s) return;
  const 주소 = 공유주소(탭 === "single"
    ? { 탭: "single", 설정: s as 단일설정 }
    : { 탭: "universe", 설정: s as 유니버스설정 });
  const 머리 = 탭 === "single"
    ? `${(s as 단일설정).name} 백테스트`
    : `${짧은목록이름((s as 유니버스설정).universe)} 백테스트`;
  const 알림 = 공유알림(await 글공유(주소, 머리));
  if (알림) 보이기(알림.글, 알림.종류);
}

export function 단일결과칸({ 실행, 설정, 보이기, 저장하기 }: {
  실행: 신호실행; 설정: 신호설정; 보이기: 알리기; 저장하기: () => void;
}) {
  const { runMutation, result, 단일열쇠, 처음인가, 돌린단일 } = 실행;
  const { 종목, startDate, endDate, capital } = 설정;
  return (
    runMutation.isPending ? (
      /* 몇 초씩 걸린다(자던 서버를 깨우면 30초 넘게). 동그라미만 돌면 얼마나 걸릴지 몰라 사람이 멈춘 줄
         알고 다시 누른다 — 서버가 적어 주는 실제 진행(시세 → 계산 → 견주기)을 %로 */
      <진행막대 열쇠={단일열쇠} 예상={3 + (처음인가 ? 깨우는초 : 0)}
        어림글={(비율) => 비율 < 0.7 ? "과거 데이터로 돌려보는 중" : "전략을 계산하는 중"}
        아래글={(서버) => 서버 ? 서버아래말(서버) : `${돌린단일?.name ?? 종목.name} 한 종목을 돌려요`} />
    ) : runMutation.isError ? (
      /* 서버가 말한 까닭을 그대로(기간에 시세가 없어요 · 데이터가 모자라요…) — 오류 객체를 넘기면 상태 코드로
         말을 골라, 422 도 '불러오지 못했습니다 · 서버가 자고 있었다면…' 이 됐다 */
      <Card className="border-accent-red/40">
        <못불러옴 사유={요청실패말(runMutation.error, "백테스트 실행에 실패했어요. 잠시 후 다시 시도해주세요")}
          다시={() => runMutation.mutate()} compact />
      </Card>
    ) : result ? (
      <단일결과화면 r={result}
        돌린자본={돌린단일?.capital ?? (Number(capital) || 0)}
        요청시작={돌린단일?.start_date ?? startDate}
        공유하기={() => 공유하기(돌린단일, "single", 보이기)}
        저장하기={저장하기}
        내보내기={() => csv내려받기(
          `백테스트_${돌린단일?.symbol ?? 종목.symbol}_${result.start_date ?? startDate}_${result.end_date ?? endDate}.csv`,
          단일결과CSV(result, `${돌린단일?.name ?? 종목.name} 내 전략`))} />
    ) : (
      <Card>
        <빈화면 icon={BarChart2} title="종목과 조건을 정하고 ‘백테스트 실행’ 을 눌러 보세요"
          hint="이동평균·RSI·MACD 등 15개 넘는 기술적 지표를 조건으로 쓸 수 있어요" />
      </Card>
    )
  );
}

/** 유니버스 결과 — 기다리는 동안은 종목 몇 개 중 몇 개를 돌렸는지 %로 */
export function 유니버스결과칸({ 실행, 설정, 보이기, 저장하기, 자세히 }: {
  실행: 신호실행; 설정: 신호설정; 보이기: 알리기; 저장하기: () => void;
  /** 순위표에서 종목을 눌렀다 */
  자세히: (줄: 유니버스줄) => void;
}) {
  const { universeMutation, universeResult, 유니버스열쇠, 처음인가, 돌린유니버스 } = 실행;
  const { universe, rankBy } = 설정;
  const 유니버스개수 = UNIVERSE_OPTIONS.find((u) => u.value === (돌린유니버스?.universe ?? universe))?.개수 ?? 100;
  return (
    universeMutation.isPending ? (
      <진행막대 열쇠={유니버스열쇠} 예상={유니버스개수 * 0.3 + 2 + (처음인가 ? 깨우는초 : 0)}
        어림글={() => "종목마다 시세를 받아 돌리는 중"}
        아래글={(서버) => 서버 ? 서버아래말(서버) : `${유니버스개수}종목쯤을 차례로 돌려요 — 몇 분 걸릴 수 있어요`} />
    ) : universeMutation.isError ? (
      /* 예전엔 실패해도 결과 자리에 빈 화면('고른 목록의 모든 종목에…')이 떴다 — 까닭은 설정 칸 맨 아래에만
         있어, 폰에서는 결과 자리로 내려온 사람이 못 봤다 */
      <Card className="border-accent-red/40">
        <못불러옴 사유={요청실패말(universeMutation.error, "유니버스 백테스트 실행에 실패했어요. 잠시 후 다시 시도해주세요")}
          다시={() => universeMutation.mutate()} compact />
      </Card>
    ) : universeResult ? (
      <유니버스결과화면 r={universeResult} 처음기준={돌린유니버스?.rank_by ?? rankBy}
        공유하기={() => 공유하기(돌린유니버스, "universe", 보이기)}
        저장하기={저장하기}
        자세히={자세히} />
    ) : (
      <Card>
        <빈화면 icon={Globe} title="고른 목록의 모든 종목에 같은 조건을 돌려요"
          hint="종목마다 성과를 재서 순위를 매겨요. 몇 분 걸릴 수 있어요" />
      </Card>
    )
  );
}
