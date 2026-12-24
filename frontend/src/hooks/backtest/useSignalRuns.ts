/** 매매 신호 시험을 서버에 맡겨 돌린다 — 단일 종목과 유니버스. 돌린 설정과 결과를 들고 있다. */
import { useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { backtestApi, type 단일결과, type 유니버스결과 } from "@/api/stocks";
import { 새열쇠 } from "@/components/backtest/ProgressBar";
import type { 단일설정, 유니버스설정 } from "@/components/backtest/shareResult";
import { 유니버스시장, type 신호종류 } from "@/components/backtest/signal/options";
import type { 신호설정 } from "./useSignalSettings";

export function use신호돌리기(설정: 신호설정, 끝나면: (종류: 신호종류) => void) {
  const {
    종목, startDate, endDate, capital, entryConditions, exitConditions, stopLoss, takeProfit, positionSize, costRate,
    universe, rankBy, topN, 단일지금, 유니버스지금,
  } = 설정;
  const [result, setResult] = useState<단일결과 | null>(null);
  const [universeResult, setUniverseResult] = useState<유니버스결과 | null>(null);
  /** 돌린 그 설정 — 공유·저장·펼친 요약은 '지금 칸에 적힌 것' 이 아니라 '이 결과를 낸 것' 을 쓴다 */
  const 돌린설정 = useRef<{ 단일?: 단일설정; 유니버스?: 유니버스설정 }>({});

  /* 진행 열쇠 — 돌릴 때마다 새로(같은 열쇠를 다시 쓰면 앞 요청의 진행이 남아 막대가 80% 에서 시작한다).
     처음 한 번은 자던 서버를 깨우는 시간을 어림에 얹는다 */
  const [단일열쇠, set단일열쇠] = useState<string | undefined>();
  const [유니버스열쇠, set유니버스열쇠] = useState<string | undefined>();
  const [처음인가, set처음인가] = useState(true);

  const runMutation = useMutation({
    mutationFn: () => {
      돌린설정.current.단일 = 단일지금();
      const 열쇠 = 새열쇠();
      set단일열쇠(열쇠);
      return backtestApi.run({
        symbol: 종목.symbol, market: 종목.market, start_date: startDate, end_date: endDate,
        initial_capital: Number(capital), entry_conditions: entryConditions,
        exit_conditions: exitConditions,
        stop_loss: stopLoss || undefined, take_profit: takeProfit || undefined,
        /* 화면은 퍼센트(95)로 들고, 서버는 비율(0.95)로 받는다 */
        position_size: positionSize / 100,
        cost_rate: costRate,
        progress_key: 열쇠,
      });
    },
    onSuccess: (data) => { setResult(data); 끝나면("single"); set처음인가(false); },
    /* 실패는 결과 자리에 적는다(SignalResults) — 요청실패말로: FastAPI 422 의 detail 은 **객체 배열**이라
       그대로 넣으면 화면이 죽고, '실패했어요' 만 띄우면 자던 서버가 깨느라 늦은 것도 고장으로 읽힌다 */
  });

  const universeMutation = useMutation({
    mutationFn: () => {
      돌린설정.current.유니버스 = 유니버스지금();
      const 열쇠 = 새열쇠();
      set유니버스열쇠(열쇠);
      return backtestApi.runUniverse({
        universe, market: 유니버스시장(universe),
        start_date: startDate, end_date: endDate,
        initial_capital: Number(capital), entry_conditions: entryConditions,
        exit_conditions: exitConditions, stop_loss: stopLoss || null,
        take_profit: takeProfit || null, position_size: positionSize / 100,
        cost_rate: costRate,
        rank_by: rankBy, top_n: topN,
        progress_key: 열쇠,
      });
    },
    onSuccess: (data) => { setUniverseResult(data); 끝나면("universe"); set처음인가(false); },
  });

  return {
    runMutation, universeMutation, result, universeResult, 단일열쇠, 유니버스열쇠, 처음인가,
    돌린단일: 돌린설정.current.단일,
    돌린유니버스: 돌린설정.current.유니버스,
  };
}

export type 신호실행 = ReturnType<typeof use신호돌리기>;
