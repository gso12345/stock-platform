/**
 * 팩터 전략 백테스트 탭 — 사용자: "팩터전략백테스트 만들어줘"(앞서 "모멘텀주에만 투자하는 전략, 가치주에만 투자하는
 * 전략 이렇게 해서 예측하는 거" 를 물었다).
 *
 * 종목 묶음 · 팩터 · 위쪽 몇 % · 갈아타는 주기 · 기간 · 거래 비용을 골라 서버(/backtest/factor)에 보내고, 받은 결과를
 * 그린다. 자산배분 탭과 같은 모양 — 왼쪽(폰은 위) 설정 한 장, 오른쪽(폰은 아래) 진행 막대 · 결과. 결과가 나오면
 * 좁은 화면에서는 설정을 한 줄로 접는다.
 * 가치(PER·PBR)는 지난 실적이 그날그날 있어야 해서 아직 없다 — 칸 아래에 까닭을 적어 둔다.
 */
import { useEffect, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Layers } from "lucide-react";
import { backtestApi, type 팩터결과 } from "@/api/stocks";
import { Button, Card, INPUT_CLASS, 고른칩, 빈화면, 못불러옴, cn } from "@/components/ui";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 요청실패말 } from "@/utils/errors";
import { 설정판배치 } from "./AllocationTab";
import { 칸제목, 기간칸, 실행줄, 설정요약, 설정접기줄, use결과로, 부드럽게가기, type 설정항목 } from "./SettingParts";
import { 진행막대, 서버아래말, 새열쇠, 깨우는초 } from "./ProgressBar";
import 팩터결과화면 from "./FactorResult";
import {
  팩터묶음표, 팩터표, 몫표, 갈아타기표, 기본비용, 첫팩터설정, 보낼팩터, 팩터못돌리는이유, 팩터요약, type 팩터설정,
} from "./factors";

/** 펼친 요약 — 결과를 낸 설정을 한눈에 */
function 팩터항목(s: 팩터설정): 설정항목[] {
  return [
    { 이름: "종목 묶음", 값: 팩터묶음표.find((x) => x.value === s.universe)?.label ?? s.universe },
    { 이름: "팩터", 값: 팩터표.find((x) => x.value === s.factor)?.label ?? s.factor },
    { 이름: "고를 몫", 값: `위쪽 ${s.pick_pct}%` },
    { 이름: "갈아타기", 값: 갈아타기표.find((x) => x.value === s.rebalance)?.label ?? s.rebalance },
    { 이름: "기간", 값: `${s.start_date.replace(/-/g, ".")} ~ ${s.end_date.replace(/-/g, ".")}` },
    { 이름: "거래 비용", 값: `한쪽 ${s.cost_rate}%` },
  ];
}

/** 돌림 — 돌리기 시작했을 때. 위(백테스트 화면)가 이 탭을 다른 탭을 보는 동안에도 숨겨 둔다(결과·계산을 지킨다) */
export default function 팩터탭({ 돌림 }: { 돌림?: () => void } = {}) {
  const [설정, set설정] = useState<팩터설정>(() => 첫팩터설정());
  const [결과, set결과] = useState<팩터결과 | null>(null);
  const [오류, set오류] = useState<string | null>(null);
  const [진행열쇠, set진행열쇠] = useState<string | undefined>();
  const [처음인가, set처음인가] = useState(true);
  const 나란히 = use넓은화면(1280);
  const [접음, set접음] = useState(false);
  const 접힘 = 접음 && !!결과 && !나란히;
  const [결과자리, 결과로] = use결과로();
  const 판 = useRef<HTMLDivElement>(null);
  /** 이 결과를 낸 설정 — 접힌 요약은 지금 칸이 아니라 결과를 낸 것을 적는다 */
  const 돌린설정 = useRef<팩터설정 | null>(null);
  const 바꿈 = (덧: Partial<팩터설정>) => set설정((앞) => ({ ...앞, ...덧 }));
  const 못하는이유 = 팩터못돌리는이유(설정);
  const 묶음 = 팩터묶음표.find((x) => x.value === (돌린설정.current ?? 설정).universe) ?? 팩터묶음표[0];
  const 고른팩터 = 팩터표.find((x) => x.value === 설정.factor) ?? 팩터표[0];

  const 돌리기 = useMutation({
    mutationFn: () => {
      const 열쇠 = 새열쇠();
      set진행열쇠(열쇠);
      돌린설정.current = 설정;
      돌림?.();
      return backtestApi.runFactor({ ...보낼팩터(설정), progress_key: 열쇠 });
    },
    onSuccess: (d) => { set결과(d); set오류(null); set처음인가(false); set접음(true); },
    onError: (e: unknown) => set오류(요청실패말(e, "계산에 실패했어요. 잠시 후 다시 시도해 주세요")),
  });
  const 누름 = () => { 돌리기.mutate(); 결과로(); };

  /* 결과가 나와 설정을 접으면 그 자리(요약 + 결과)로 — 위에서 화면 두세 장이 빠지므로 보던 자리가 어긋난다 */
  useEffect(() => {
    if (접힘) 부드럽게가기(판.current);
  }, [접힘]);

  return (
    <div ref={판} className={cn(설정판배치, "scroll-mt-3")}>
      <div className="flex flex-col gap-2 min-w-0">
        {접힘 ? (
          <설정요약 줄={팩터요약(돌린설정.current ?? 설정)} 펼치기={() => set접음(false)}
            항목들={팩터항목(돌린설정.current ?? 설정)} />
        ) : (<>
          {!!결과 && !나란히 && !돌리기.isPending && <설정접기줄 접기={() => set접음(true)} />}
          <Card className="flex flex-col gap-5 min-w-0">
            <div className="flex flex-col gap-3">
              <칸제목>종목 묶음</칸제목>
              <div className="grid grid-cols-1 gap-1.5">
                {팩터묶음표.map((u) => (
                  <고른칩 key={u.value} 고름={설정.universe === u.value} className="text-left"
                    /* 묶음을 바꾸면 거래 비용도 그 시장의 어림으로 — 국내는 팔 때 세금이 있다 */
                    onClick={() => 바꿈({ universe: u.value, cost_rate: 기본비용(u.value) })}>
                    {u.label}
                  </고른칩>
                ))}
              </div>
            </div>

            <div className="flex flex-col gap-3">
              <칸제목>팩터</칸제목>
              <div className="flex flex-wrap gap-1.5" role="group" aria-label="팩터">
                {팩터표.map((f) => (
                  <고른칩 key={f.value} 작게 고름={설정.factor === f.value} onClick={() => 바꿈({ factor: f.value })}>
                    {f.label}
                  </고른칩>
                ))}
              </div>
              <p className="text-xs text-text-secondary break-keep" data-testid="팩터설명">{고른팩터.설명}</p>
              <p className="text-2xs text-text-dim break-keep">
                가치(PER·PBR) 전략은 지난 실적이 그날그날 있어야 해서 아직 없어요
              </p>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div className="flex flex-col gap-3">
                <칸제목>고를 몫</칸제목>
                <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="고를 몫">
                  {몫표.map((p) => (
                    <고른칩 key={p} 작게 className="px-0" 고름={설정.pick_pct === p} ariaLabel={`위쪽 ${p}%`}
                      onClick={() => 바꿈({ pick_pct: p })}>{p}%</고른칩>
                  ))}
                </div>
              </div>
              <div className="flex flex-col gap-3">
                <칸제목>갈아타기</칸제목>
                <div className="grid grid-cols-2 gap-1.5" role="group" aria-label="갈아타기">
                  {갈아타기표.map((g) => (
                    <고른칩 key={g.value} 작게 className="px-0" 고름={설정.rebalance === g.value}
                      onClick={() => 바꿈({ rebalance: g.value })}>{g.label}</고른칩>
                  ))}
                </div>
              </div>
            </div>

            <기간칸 시작={설정.start_date} 끝={설정.end_date} 고른년={설정.years}
              바꾸기={({ 시작, 끝, 년 }) => 바꿈({ start_date: 시작, end_date: 끝, years: 년 })} />

            <div className="flex flex-col gap-1 min-w-0">
              <label htmlFor="ft-cost" className="text-xs text-text-muted">거래 비용 (%, 사고팔 때마다)</label>
              <input id="ft-cost" type="number" min={0} max={5} step={0.01} inputMode="decimal"
                className={cn(INPUT_CLASS, "min-w-0")} value={설정.cost_rate}
                onChange={(e) => 바꿈({ cost_rate: e.target.value === "" ? 0 : Number(e.target.value) })} />
              <p className="text-2xs text-text-dim break-keep">
                국내는 팔 때 세금이 있어 0.15%쯤, 미국은 0.05%쯤으로 잡았어요. 자주 갈아탈수록 많이 깎여요
              </p>
            </div>

            <실행줄 이유={못하는이유}>
              <Button className="flex-1 py-3" disabled={돌리기.isPending || !!못하는이유} onClick={누름}>
                {돌리기.isPending ? "분석 중… (처음엔 몇 분)" : "팩터 백테스트"}
              </Button>
            </실행줄>
          </Card>
        </>)}
      </div>

      <div ref={결과자리} className="flex flex-col gap-4 min-w-0 scroll-mt-3">
        {돌리기.isPending ? (
          /* 처음엔 종목 수백 곳의 시세를 받느라 몇 분 — 서버가 적어 주는 '종목 37/100' 을 %로 */
          <진행막대 열쇠={진행열쇠} 예상={묶음.개수 * 0.35 + 3 + (처음인가 ? 깨우는초 : 0)}
            어림글={() => "종목마다 시세를 받는 중"}
            아래글={(서버) => 서버 ? 서버아래말(서버) : `${묶음.개수}종목쯤의 시세를 받아요 — 처음엔 몇 분 걸릴 수 있어요`} />
        ) : 오류 ? (
          /* 서버가 말한 까닭(기간이 1년이 안 돼요 · 시세를 받지 못했어요…)을 그대로 — 공용 '못불러옴' 이 글은 그대로
             적는다(예전엔 글도 오류 객체처럼 읽어 늘 '서버에 연결하지 못했습니다' 가 됐다 — 시험으로 찾았다) */
          <Card className="border-accent-red/40">
            <못불러옴 사유={오류} 다시={() => 돌리기.mutate()} compact />
          </Card>
        ) : 결과 ? (
          <팩터결과화면 r={결과} />
        ) : (
          <Card>
            <빈화면 icon={Layers} title="팩터를 고르고 ‘팩터 백테스트’ 를 눌러 보세요"
              hint="예: 국내 시가총액 상위 100 가운데 지난 12개월 많이 오른 20%를 매달 갈아타며 10년 — 같은 종목 전부를 똑같이 산 것과 견줘요" />
          </Card>
        )}
      </div>
    </div>
  );
}
