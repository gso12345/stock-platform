/** 매매 신호 시험의 설정 카드 — 자산배분 탭과 같은 모양: 한 장의 카드, 칸마다 제목, 아래에 붙는 저장·실행. */
import { Globe } from "lucide-react";
import { Button, Card, INPUT_CLASS, cn, 고른칩 } from "@/components/ui";
import type { 전략저장 } from "@/hooks/backtest/useSaveStrategy";
import type { 신호설정 } from "@/hooks/backtest/useSignalSettings";
import { ConditionBuilder } from "../ConditionBuilder";
import { 고급설정, 금액칸, 기간칸, 실행줄, 칸제목 } from "../SettingParts";
import 종목고르기 from "../StockPicker";
import { RANK_OPTIONS, UNIVERSE_OPTIONS, type 신호종류 } from "./options";

/** 이름표가 위에 붙은 입력칸 — 자산배분 설정과 같은 모양(이름표 위, 칸 아래) */
function 입력칸({ id, 이름, className, ...칸 }: { id: string; 이름: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className="flex flex-col gap-1 min-w-0">
      <label htmlFor={id} className="text-xs text-text-muted whitespace-nowrap">{이름}</label>
      <input id={id} className={cn(INPUT_CLASS, "min-w-0", className)} {...칸} />
    </div>
  );
}

export function 신호설정칸({ 종류, 설정, 저장, 도는중, 돌리기, errorMsg }: {
  종류: 신호종류;
  설정: 신호설정;
  저장: 전략저장;
  도는중: boolean;
  돌리기: () => void;
  errorMsg: string | null;
}) {
  const {
    종목, set종목, startDate, setStartDate, endDate, setEndDate, 고른기간, set고른기간, capital, setCapital,
    stopLoss, setStopLoss, takeProfit, setTakeProfit, positionSize, setPositionSize, costRate, setCostRate,
    entryConditions, setEntryConditions, exitConditions, setExitConditions,
    universe, setUniverse, rankBy, setRankBy, topN, setTopN, 못하는이유, 바꾼수,
  } = 설정;

  return (
    <Card className="flex flex-col gap-5 min-w-0">
      {종류 === "single" ? (
        <div className="flex flex-col gap-3">
          <칸제목>테스트 종목</칸제목>
          <종목고르기 고른것={종목} 고르기={set종목} />
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <칸제목>종목 목록</칸제목>
          <div className="grid grid-cols-1 gap-1.5">
            {UNIVERSE_OPTIONS.map((u) => (
              <고른칩 key={u.value} 고름={universe === u.value}
                      className="flex items-center gap-2 text-left"
                      onClick={() => setUniverse(u.value)}>
                <Globe size={13} className={universe === u.value ? "text-accent-blue" : "text-text-muted"} />
                {u.label}
              </고른칩>
            ))}
          </div>
        </div>
      )}

      <기간칸 시작={startDate} 끝={endDate} 고른년={고른기간}
        바꾸기={({ 시작, 끝, 년 }) => { setStartDate(시작); setEndDate(끝); set고른기간(년); }} />

      <금액칸 제목="초기 자본" 이름="초기 자본" 값={capital} 바꾸기={setCapital} />

      {종류 === "universe" && (
        <div className="grid grid-cols-2 gap-3">
          <div className="flex flex-col gap-1 min-w-0">
            <label htmlFor="bt-rank" className="text-xs text-text-muted">순위 기준</label>
            <select id="bt-rank" className={INPUT_CLASS} value={rankBy} onChange={(e) => setRankBy(e.target.value)}>
              {RANK_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <입력칸 id="bt-topn" 이름="상위 N개" type="number" min={5} max={50} value={topN}
            onChange={(e) => setTopN(Number(e.target.value))} />
        </div>
      )}

      <div className="flex flex-col gap-4">
        <칸제목>진입 · 청산 조건</칸제목>
        <ConditionBuilder label="진입 조건" color="blue" group={entryConditions} onChange={setEntryConditions} />
        <div className="border-t border-border" />
        <ConditionBuilder label="청산 조건" color="red" group={exitConditions} onChange={setExitConditions} />
      </div>

      {/* 자주 안 바꾸는 넷 — 손절·익절은 비워 두면 안 쓰는 것, 투자비중·거래비용은 기본값으로 충분하다 */}
      <고급설정 바꾼수={바꾼수}>
        <div className="grid grid-cols-2 gap-2">
          <입력칸 id="bt-stop" 이름="손절 (%)" type="number" placeholder="없음" value={stopLoss}
            onChange={(e) => setStopLoss(e.target.value ? Number(e.target.value) : "")} />
          <입력칸 id="bt-take" 이름="익절 (%)" type="number" placeholder="없음" value={takeProfit}
            onChange={(e) => setTakeProfit(e.target.value ? Number(e.target.value) : "")} />
          <입력칸 id="bt-size" 이름="투자비중 (%)" type="number" min={10} max={100} value={positionSize}
            onChange={(e) => setPositionSize(Number(e.target.value))} />
          {/* 거래비용 — 자산배분 탭에는 있었는데 여기만 없었다. **같은 화면의 두 탭이 다른 기준으로
              계산**하고 있었던 셈이라, 나란히 놓고 보면 신호 쪽이 무조건 좋아 보였다. */}
          <입력칸 id="bt-cost-single" 이름="거래비용 (%)" type="number" min={0} max={5} step={0.01}
            inputMode="decimal" placeholder="0" value={costRate === 0 ? "" : costRate}
            onChange={(e) => setCostRate(e.target.value === "" ? 0 : Number(e.target.value))} />
        </div>
      </고급설정>

      {errorMsg && (
        <p className="text-xs text-accent-red bg-accent-red/10 border border-accent-red/30 rounded-lg px-3 py-2">
          {errorMsg}
        </p>
      )}

      <실행줄 이유={못하는이유} 알림={저장.로그인안내 ? (
        <p className="text-xs text-accent-yellow/90 break-keep">
          전략을 저장하려면 로그인이 필요해요. 백테스트는 로그인 없이도 돼요.
        </p>
      ) : null}>
        <Button variant="secondary" className="flex-1 py-3"
                onClick={저장.저장누름}
                disabled={저장.저장중}>
          {저장.저장중 ? "저장 중…" : "저장"}
        </Button>
        <Button className="flex-1 py-3" disabled={도는중 || !!못하는이유} onClick={돌리기}>
          {종류 === "single"
            ? (도는중 ? "실행 중…" : "백테스트 실행")
            : (도는중 ? "분석 중… (수분 소요)" : "유니버스 백테스트")}
        </Button>
      </실행줄>
    </Card>
  );
}
