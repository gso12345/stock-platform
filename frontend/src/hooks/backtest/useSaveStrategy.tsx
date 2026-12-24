/**
 * 매매 전략 저장 — 설정 칸의 '저장' 과 결과 머리의 '결과 저장', 이름을 묻는 창까지.
 *
 *     const 저장 = use전략저장({ ... });
 *     <button onClick={저장.저장누름}>저장</button>
 *     {저장.화면}
 */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { backtestApi } from "@/api/stocks";
import type { 단일설정, 유니버스설정 } from "@/components/backtest/shareResult";
import { 유니버스시장, type 신호종류 } from "@/components/backtest/signal/options";
import { 돌린설정저장으로, 짧은목록이름 } from "@/components/backtest/signal/summary";
import { NameDialog } from "@/components/ui";
import type { use알림 } from "@/hooks/useDialogs";
import { useAuthStore } from "@/store/authStore";
import { 읽을수있는오류 } from "@/utils/errors";
import type { 신호실행 } from "./useSignalRuns";
import type { 신호설정 } from "./useSignalSettings";

export function use전략저장({ 종류, 설정, 실행, 보이기, 오류적기 }: {
  /** 지금 보고 있는 시험 */
  종류: 신호종류;
  설정: 신호설정;
  실행: 신호실행;
  보이기: ReturnType<typeof use알림>["보이기"];
  /** 못 저장한 까닭을 설정 칸 아래에도 적는다 */
  오류적기: (글: string) => void;
}) {
  const { isLoggedIn } = useAuthStore();
  const qc = useQueryClient();
  const { 종목, universe, 단일지금, 유니버스지금 } = 설정;
  const { 돌린단일, 돌린유니버스 } = 실행;

  /* 전략 저장 — 자산배분 탭처럼 '저장' 을 누르면 이름을 묻는다. 로그인 전에는 단추를 그대로 두고,
     누르면 왜 안 되는지 말한다(아예 안 그리면 '저장이 어디 있지' 가 된다) */
  const [이름창, set이름창] = useState(false);
  /** 결과 머리의 '결과 저장' 으로 연 이름 창 — 어느 탭의 결과인가 */
  const [결과저장창, set결과저장창] = useState<"single" | "universe" | null>(null);
  const [로그인안내, set로그인안내] = useState(false);

  /** 전략 저장 — 설정 칸의 '저장' 은 지금 칸에 적힌 것을, 결과 머리의 '결과 저장' 은 그 결과를 낸 것을 담는다.
   *  어느 쪽이든 종목·기간·자본까지(run_settings) 담아 불러오면 같은 백테스트가 열린다 */
  const saveStrategyMutation = useMutation({
    mutationFn: ({ 이름, s, 종류 }: { 이름: string; s: 단일설정 | 유니버스설정; 종류: "single" | "universe" }) =>
      backtestApi.saveStrategy({
        name: 이름,
        market: 종류 === "single" ? (s as 단일설정).market
          : 유니버스시장((s as 유니버스설정).universe),
        entry_conditions: s.entry, exit_conditions: s.exit,
        stop_loss: s.stop_loss || undefined, take_profit: s.take_profit || undefined,
        run_settings: 돌린설정저장으로(s, 종류),
      }),
    onSuccess: () => {
      set이름창(false);
      set결과저장창(null);
      qc.invalidateQueries({ queryKey: ["strategies"] });
      보이기("저장했어요. ‘불러오기’ 에서 열면 같은 백테스트가 다시 열려요", "success");
    },
    onError: (err: any) => {
      set결과저장창(null);
      오류적기(읽을수있는오류(err?.response?.data?.detail, "전략을 저장하지 못했어요"));
      보이기(읽을수있는오류(err?.response?.data?.detail, "전략을 저장하지 못했어요"), "error");
    },
  });

  /** 결과 머리의 '결과 저장' — 로그인 전이면 창 대신 왜 안 되는지 말한다 */
  const 결과저장누름 = (종류: "single" | "universe") => {
    if (!isLoggedIn) {
      보이기("결과를 저장하려면 로그인이 필요해요. 백테스트는 로그인 없이도 돼요", "info");
      return;
    }
    set결과저장창(종류);
  };

  const 화면 = (
    <>
      {이름창 && (
        <NameDialog
          title="이 전략을 저장할까요?"
          설명="진입·청산 조건과 손절·익절, 종목·기간·자본까지 저장해요. ‘불러오기’ 에서 다시 열 수 있어요."
          첫값={`${종류 === "single" ? 종목.name : 짧은목록이름(universe)} 전략`}
          진행중={saveStrategyMutation.isPending}
          onConfirm={(이름) => saveStrategyMutation.mutate({
            이름, 종류, s: 종류 === "single" ? 단일지금() : 유니버스지금() })}
          onClose={() => set이름창(false)}
        />
      )}
      {결과저장창 && (결과저장창 === "single" ? 돌린단일 : 돌린유니버스) && (
        <NameDialog
          title="이 결과를 저장할까요?"
          설명={결과저장창 === "single"
            ? "이 결과를 낸 종목·기간·자본과 진입·청산 조건을 저장해요. ‘불러오기’ 에서 열면 같은 백테스트가 바로 다시 돌아요."
            : "이 결과를 낸 종목 목록·기간·자본과 조건을 저장해요. ‘불러오기’ 에서 열면 같은 설정이 들어와요(몇 분 걸려 바로 돌리지는 않아요)."}
          첫값={`${결과저장창 === "single" ? 돌린단일!.name : 짧은목록이름(돌린유니버스!.universe)} 전략`}
          진행중={saveStrategyMutation.isPending}
          onConfirm={(이름) => saveStrategyMutation.mutate({
            이름, 종류: 결과저장창, s: (결과저장창 === "single" ? 돌린단일 : 돌린유니버스)! })}
          onClose={() => set결과저장창(null)}
        />
      )}
    </>
  );

  return {
    저장누름: isLoggedIn ? () => set이름창(true) : () => set로그인안내(true),
    결과저장누름,
    저장중: saveStrategyMutation.isPending,
    로그인안내: 로그인안내 && !isLoggedIn,
    화면,
  };
}

export type 전략저장 = ReturnType<typeof use전략저장>;
