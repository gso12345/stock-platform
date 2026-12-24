/** 매매 신호 시험의 설정 — 종목(또는 종목 목록), 기간·자본, 진입·청산 조건, 손절·익절·투자비중·거래비용. */
import { useState } from "react";
import type { ConditionGroup } from "@/types";
import { 기간에서날짜 } from "@/components/backtest/settingValues";
import type { 단일설정, 유니버스설정 } from "@/components/backtest/shareResult";
import { 기본종목, type 고른종목 } from "@/components/backtest/StockPicker";
import { DEFAULT_ENTRY, DEFAULT_EXIT } from "@/components/backtest/signal/options";

export function use신호설정() {
  // 단일종목
  const [종목, set종목] = useState<고른종목>(기본종목.US);
  /* 기간은 오늘에서 거슬러 잰다 — 예전엔 2020-01-01~2024-12-31 에 못 박혀, 몇 해 지나면 '최근' 이 아니었다 */
  const [startDate, setStartDate] = useState(() => 기간에서날짜(5).start_date);
  const [endDate, setEndDate] = useState(() => 기간에서날짜(5).end_date);
  /** 지금 고른 기간 칩 — 날짜를 손으로 고치면 풀린다 */
  const [고른기간, set고른기간] = useState<number | null>(5);
  const [capital, setCapital] = useState<number | "">(10_000_000);
  const [stopLoss, setStopLoss] = useState<number | "">("");
  const [takeProfit, setTakeProfit] = useState<number | "">("");
  const [positionSize, setPositionSize] = useState(95);
  /* 퍼센트로 들고 있다가 그대로 보낸다 — 비율로 바꾸는 것은 서버 한 곳에서만 */
  const [costRate, setCostRate] = useState(0);
  const [entryConditions, setEntryConditions] = useState<ConditionGroup>(DEFAULT_ENTRY);
  const [exitConditions, setExitConditions] = useState<ConditionGroup>(DEFAULT_EXIT);

  // 유니버스
  const [universe, setUniverse] = useState("SP500");
  const [rankBy, setRankBy] = useState("total_return");
  const [topN, setTopN] = useState(20);

  const 단일지금 = (): 단일설정 => ({
    symbol: 종목.symbol, market: 종목.market, name: 종목.name,
    start_date: startDate, end_date: endDate, capital: Number(capital) || 0,
    stop_loss: stopLoss, take_profit: takeProfit, position_size: positionSize, cost_rate: costRate,
    entry: entryConditions, exit: exitConditions,
  });
  const 유니버스지금 = (): 유니버스설정 => ({
    universe, rank_by: rankBy, top_n: topN,
    start_date: startDate, end_date: endDate, capital: Number(capital) || 0,
    stop_loss: stopLoss, take_profit: takeProfit, position_size: positionSize, cost_rate: costRate,
    entry: entryConditions, exit: exitConditions,
  });
  /** 공유받거나 불러온 설정을 칸에 넣는다 — 종목·종목 목록은 부르는 쪽이 넣는다 */
  const 매매칸넣기 = (s: 단일설정 | 유니버스설정) => {
    setStartDate(s.start_date); setEndDate(s.end_date); set고른기간(null);
    setCapital(s.capital); setStopLoss(s.stop_loss); setTakeProfit(s.take_profit);
    setPositionSize(s.position_size); setCostRate(s.cost_rate);
    setEntryConditions(s.entry); setExitConditions(s.exit);
  };

  /** 돌릴 수 없는 이유 — 단추 바로 위에 적는다 */
  const 못하는이유 = !Number(capital) || Number(capital) < 100_000
    ? "초기 자본을 10만원 이상 넣어 주세요"
    : startDate >= endDate ? "종료일이 시작일보다 뒤여야 해요" : null;

  /** 손절·익절·투자비중·거래비용 중 기본값에서 바꾼 수 — 접혀 있어도 보인다 */
  const 바꾼수 = [stopLoss !== "", takeProfit !== "", positionSize !== 95, costRate !== 0].filter(Boolean).length;

  return {
    종목, set종목, startDate, setStartDate, endDate, setEndDate, 고른기간, set고른기간, capital, setCapital,
    stopLoss, setStopLoss, takeProfit, setTakeProfit, positionSize, setPositionSize, costRate, setCostRate,
    entryConditions, setEntryConditions, exitConditions, setExitConditions,
    universe, setUniverse, rankBy, setRankBy, topN, setTopN,
    단일지금, 유니버스지금, 매매칸넣기, 못하는이유, 바꾼수,
  };
}

export type 신호설정 = ReturnType<typeof use신호설정>;
