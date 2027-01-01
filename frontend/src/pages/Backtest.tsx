import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { backtestApi, type 저장된실험, type 저장한전략, type 유니버스줄 } from "@/api/stocks";
import { UnderlineTabs, ChipTabs, cn } from "@/components/ui";
import { FolderOpen } from "lucide-react";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { use알림 } from "@/hooks/useDialogs";
import 자산배분탭, { 설정판배치 } from "@/components/backtest/AllocationTab";
import 팩터탭 from "@/components/backtest/FactorTab";
import type { 설정 as 배분설정 } from "@/components/backtest/allocation/settings";
import { 설정요약, 설정접기줄, use결과로, 부드럽게가기 } from "@/components/backtest/SettingParts";
import 불러오기창 from "@/components/backtest/LoadSavedModal";
import { 기본종목, type 고른종목 } from "@/components/backtest/StockPicker";
import { 공유열쇠, 공유읽기 } from "@/components/backtest/shareResult";
import { 돌린설정읽기 } from "@/components/backtest/resultAnalysis";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { 검색화면 } from "@/constants/searchPages";
import { use신호설정 } from "@/hooks/backtest/useSignalSettings";
import { use신호돌리기 } from "@/hooks/backtest/useSignalRuns";
import { use전략저장 } from "@/hooks/backtest/useSaveStrategy";
import { 신호설정칸 } from "@/components/backtest/signal/SignalForm";
import { 단일결과칸, 유니버스결과칸 } from "@/components/backtest/signal/SignalResults";
import { 단일꼴, 요약줄, 짧은목록이름, 펼칠것 } from "@/components/backtest/signal/summary";

type 전략탭 = "single" | "universe" | "factor";
type 페이지탭 = "alloc" | 전략탭;

/* 탭 줄은 둘 — '자산배분' 과 '종목 전략'. '자산배분' 을 맨 앞에 둔다 — 보통 사람이 실제로 하는 투자가 이쪽이다
   (여러 자산을 비중대로 담고 매달 넣고 가끔 비중을 맞추는 것).
   예전엔 넷(자산배분·단일 종목·유니버스·팩터)이 한 줄이었다. 뒤의 셋은 모두 '종목을 사고파는 규칙' 을 시험하는
   것이라 한 묶음으로 두고, 안에서 칩으로 고른다(사용자: "단일종목 유니버스 팩터 합칠 수 있으면 합쳐주고").
   더 예전엔 '전략 저장소' 탭도 있었다 — 저장한 것은 탭 줄 오른쪽 '불러오기' 로 연다(사용자가 고른 1·2번). */
const PAGE_TABS = [
  { id: "alloc",    label: "자산배분" },
  { id: "strategy", label: "종목 전략" },
];
/** 종목 전략 셋 — 이름이 짧아 무엇이 다른지 한 줄로 붙인다 */
const 전략종류: { id: 전략탭; label: string; 설명: string }[] = [
  { id: "single",   label: "단일 종목", 설명: "매매 신호(진입·청산 조건)를 한 종목에 걸어 봐요" },
  { id: "universe", label: "유니버스",  설명: "같은 매매 신호를 종목 묶음 전부에 걸어, 어느 종목에서 잘 통했는지 순위를 매겨요" },
  { id: "factor",   label: "팩터",      설명: "모멘텀·변동성 같은 성격으로 종목을 줄 세워 위쪽만 담고, 정해진 때마다 갈아타요" },
];

export default function Backtest() {
  use문서제목(검색화면.backtest.이름);
  const [pageTab, setPageTab] = useState<페이지탭>("alloc");
  /** '종목 전략' 을 다시 누르면 마지막에 보던 것(단일 종목·유니버스·팩터)으로 */
  const 마지막전략 = useRef<전략탭>("single");
  if (pageTab !== "alloc") 마지막전략.current = pageTab;
  /* 한 번 **돌린** 탭은 내리지 않고 숨겨 둔다 — 자산배분·팩터는 설정과 결과를 탭 안에 들고 있어, 다른 탭을 보고
     오면 결과가 사라졌다(몇 분 걸린 팩터 결과도, 돌던 계산도). 숨긴 채로 계산이 끝나면 돌아왔을 때 결과가 있다.
     안 돌린 탭은 예전처럼 내린다 — 숨긴 칸이 늘 있으면 같은 이름표('시작일')가 화면에 둘셋 겹친다 */
  const [붙든탭, set붙든탭] = useState<ReadonlySet<"alloc" | "factor">>(() => new Set());
  const 붙들기 = (탭: "alloc" | "factor") => set붙든탭((앞) => (앞.has(탭) ? 앞 : new Set(앞).add(탭)));
  /* 설정과 결과가 나란히 놓이는 폭(xl, 설정판배치). 그보다 좁으면 둘이 위아래라, 결과가 나오면 설정을 한 줄로
     접는다(사용자가 고른 3번) */
  const 나란히 = use넓은화면(1280);
  const { 보이기, 화면: 알림창 } = use알림();

  /* 전략 저장소 **메뉴**(/strategies)에서 자산배분·전략을 누르면 여기로 온다. 주소에 번호를 실어 보내므로
     그걸 읽어 바로 열어 준다. 안 읽으면 백테스트 첫 화면만 뜨고 무엇을 누른 것인지 사라진다. */
  const [주소파라미터, set주소파라미터] = useSearchParams();

  /** 매매 신호(단일 종목·유니버스)의 설정 칸 — 두 시험이 기간·자본·조건을 같이 쓴다 */
  const 설정 = use신호설정();
  const {
    종목, set종목, setStartDate, setEndDate, set고른기간, setCapital, setStopLoss, setTakeProfit, setPositionSize,
    setCostRate, setEntryConditions, setExitConditions, setUniverse, setRankBy, setTopN,
    단일지금, 유니버스지금, 매매칸넣기,
  } = 설정;
  const [불러오기열림, set불러오기열림] = useState(false);

  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  /** 결과가 나와 설정을 접은 탭 — 탭마다 따로 기억한다 */
  const [접힌탭, set접힌탭] = useState<string | null>(null);
  const 접힘 = 접힌탭 === pageTab && !나란히;
  const [결과자리, 결과로] = use결과로();
  const 판 = useRef<HTMLDivElement>(null);
  const 실행 = use신호돌리기(설정, (종류) => { setErrorMsg(null); set접힌탭(종류); });
  const { runMutation, universeMutation, 돌린단일, 돌린유니버스 } = 실행;
  const 저장 = use전략저장({
    종류: pageTab === "single" ? "single" : "universe", 설정, 실행, 보이기, 오류적기: setErrorMsg,
  });

  const { data: strategies } = useQuery({ queryKey: ["strategies"], queryFn: backtestApi.getStrategies });

  /* 메뉴의 전략 저장소에서 고른 자산배분 실험·매매 전략 — 자산배분 실험은 그 탭에 넘긴다 */
  const [불러올실험, set불러올실험] = useState<number | null>(null);
  const [고른실험, set고른실험] = useState<저장된실험 | null>(null);
  const [공유받은배분, set공유받은배분] = useState<배분설정 | null>(null);
  const [자동실행, set자동실행] = useState(false);

  /* 주소로 들어온 것을 한 번 읽고 지운다. 안 지우면 뒤로 갔다 오거나 새로고침할 때마다 같은 것이 다시 열려,
     고치던 설정이 통째로 되돌아간다. */
  useEffect(() => {
    const 실험번호 = Number(주소파라미터.get("experiment"));
    if (Number.isFinite(실험번호) && 실험번호 > 0) {
      set불러올실험(실험번호);
      setPageTab("alloc");
    }
    /* 공유받은 백테스트 — 같은 설정으로 바로 돌려 보여 준다(유니버스는 몇 분이 걸려 설정만 넣는다) */
    const 공유값 = 주소파라미터.get(공유열쇠);
    if (공유값) {
      const 것 = 공유읽기(공유값);
      if (!것) {
        보이기("공유 주소를 읽지 못했어요. 주소가 잘리지 않았는지 확인해 주세요", "error");
      } else if (것.탭 === "alloc") {
        setPageTab("alloc"); set공유받은배분(것.설정);
      } else if (것.탭 === "single") {
        setPageTab("single");
        set종목({ symbol: 것.설정.symbol, market: 것.설정.market, name: 것.설정.name });
        매매칸넣기(것.설정);
        set자동실행(true);
      } else {
        setPageTab("universe");
        setUniverse(것.설정.universe); setRankBy(것.설정.rank_by); setTopN(것.설정.top_n);
        매매칸넣기(것.설정);
        보이기("공유받은 설정을 넣었어요. ‘유니버스 백테스트’ 를 누르면 돌아가요", "info");
      }
    }
    for (const k of ["experiment", 공유열쇠]) 주소파라미터.delete(k);
    set주소파라미터(주소파라미터, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* 메뉴의 전략 저장소에서 '백테스트 실행' 을 누르면 전략 번호가 실려 온다 — 전략 목록이 온 뒤에 연다 */
  useEffect(() => {
    const 번호 = Number(주소파라미터.get("strategy"));
    if (!번호 || !strategies) return;
    const s = strategies.find((x) => x.id === 번호);
    if (s) loadStrategy(s);
    주소파라미터.delete("strategy");
    set주소파라미터(주소파라미터, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [strategies]);

  /* 공유받은 단일 종목·불러온 전략·유니버스에서 고른 종목 — 칸이 다 들어간 다음 그림에서 돌린다
     (같은 그림에서 돌리면 앞 설정으로 돈다) */
  useEffect(() => {
    if (!자동실행) return;
    set자동실행(false);
    runMutation.mutate();
    결과로();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [자동실행]);

  /* 결과가 나와 설정을 접으면 그 자리(요약 + 결과)로 — 위에서 화면 두세 장이 빠지므로 보던 자리가 어긋난다 */
  useEffect(() => {
    if (접힘) 부드럽게가기(판.current);
  }, [접힘]);

  /* 저장한 매매 전략을 불러온다.
     · 결과 화면에서 저장한 것(돌린 설정이 있다) — 종목·기간·자본까지 되살린다. 단일 종목은 바로 돌려 결과까지
       보여 준다(사용자: "결과나오면 저장을 어떻게해" — 저장한 결과를 다시 보는 길). 유니버스는 몇 분 걸려 설정만
     · 예전에 저장한 것(조건만) — 단일 종목 탭에서 연다(유니버스 탭에서 불렀으면 그대로). 지금 종목의 시장이
       다르면 그 시장의 대표 종목으로 바꿔 넣는다(국내 전략을 미국 종목으로 돌리면 안 맞는다) */
  const loadStrategy = (s: 저장한전략) => {
    setEntryConditions(s.entry_conditions);
    setExitConditions(s.exit_conditions);
    setStopLoss(s.stop_loss || "");
    setTakeProfit(s.take_profit || "");
    const 돌린것 = 돌린설정읽기(s.run_settings);
    if (돌린것) {
      setStartDate(돌린것.start_date); setEndDate(돌린것.end_date); set고른기간(null);
      setCapital(돌린것.capital); setPositionSize(돌린것.position_size); setCostRate(돌린것.cost_rate);
      if (돌린것.kind === "single") {
        set종목({ symbol: 돌린것.symbol!, market: 돌린것.market as 고른종목["market"], name: 돌린것.name ?? 돌린것.symbol! });
        setPageTab("single");
        set자동실행(true);
      } else {
        setUniverse(돌린것.universe!); setRankBy(돌린것.rank_by ?? "total_return"); setTopN(돌린것.top_n ?? 20);
        setPageTab("universe");
        보이기("저장한 설정을 넣었어요. ‘유니버스 백테스트’ 를 누르면 돌아가요", "info");
      }
      return;
    }
    const 국내 = s.market === "KR";
    if (국내 !== (종목.market === "KR")) set종목(국내 ? 기본종목.KR : 기본종목.US);
    setPageTab((지금) => (지금 === "universe" ? "universe" : "single"));
  };

  /* 불러오기 창에서 고른 자산배분 실험 — 자산배분 탭이 받아 설정에 넣는다 */
  const 실험열기 = (x: 저장된실험) => { set고른실험(x); setPageTab("alloc"); };

  /** 유니버스에서 종목을 누르면 — 그 결과를 낸 조건 그대로 그 종목 하나를 단일 종목 탭에서 돌린다 */
  const 자세히 = (줄: 유니버스줄) => {
    if (돌린유니버스) 매매칸넣기(돌린유니버스);
    const 시장 = 줄.market === "KR" ? "KR" : 줄.market === "ETF" ? "ETF" : "US";
    set종목({ symbol: 단일꼴(줄.symbol, 시장), market: 시장, name: 줄.name ?? 줄.symbol });
    setPageTab("single");
    set자동실행(true);
  };

  const 신호탭 = pageTab === "single" || pageTab === "universe";
  /** 밑줄 탭에서 켜진 것 — 단일 종목·유니버스·팩터는 모두 '종목 전략' */
  const 윗탭 = pageTab === "alloc" ? "alloc" : "strategy";
  const 도는중 = pageTab === "single" ? runMutation.isPending : universeMutation.isPending;
  const 결과있음 = pageTab === "single" ? !!실행.result : !!실행.universeResult;

  const 돌리기 = () => {
    if (pageTab === "single") runMutation.mutate(); else universeMutation.mutate();
    결과로();
  };

  /* 접힌 요약도 펼친 목록처럼 **결과를 낸 설정**으로 — 편집 칸을 열어 고치다 접으면 결과와 다른 설정이 그 위에
     적혔다(자산배분·팩터는 처음부터 돌린 설정). 목록 이름의 '(오늘 기준)' 은 뺀다 — 폰 한 줄에서 '국내 시가총액
     상위 100 (오늘 기…' 로 잘렸다(결과 바로 아래 노란 줄이 오늘 기준임을 말한다) */
  const 요약단일 = 돌린단일 ?? 단일지금();
  const 요약유니버스 = 돌린유니버스 ?? 유니버스지금();
  const 지금요약 = pageTab === "single"
    ? 요약줄(요약단일, `${요약단일.name} · ${요약단일.symbol}`)
    : 요약줄(요약유니버스,
        `${짧은목록이름(요약유니버스.universe)} · 상위 ${요약유니버스.top_n}개`);

  return (
    <div className="flex flex-col gap-4">
      {/* 큰 제목·설명 줄을 뺐다 — 화면 이름은 아래 메뉴·사이드바가 이미 말한다(피드와 같은 위쪽). 읽어 주는
          사람에게는 제목이 있어야 해서 남긴다 */}
      <h1 className="sr-only">백테스트</h1>

      <UnderlineTabs
        ariaLabel="백테스트 종류"
        idPrefix="bt"
        tabs={PAGE_TABS}
        active={윗탭}
        onChange={(id) => setPageTab(id === "alloc" ? "alloc" : 마지막전략.current)}
        끝={(
          <button type="button" onClick={() => set불러오기열림(true)}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-sm font-medium text-text-secondary hover:text-text-primary hover:bg-bg-elevated transition-colors">
            <FolderOpen size={16} />
            불러오기
          </button>
        )}
      />

      {/* 탭과 **내용**을 이어 준다. 칸을 탭마다 따로 두지 않고 하나로 둔다 — 탭에 따라 같은 자리의 내용이
          통째로 바뀌는 구조라, 지금 켜진 탭을 가리키게만 해 두면 바뀔 때마다 제대로 읽힌다. */}
      <div role="tabpanel" id="bt-panel" aria-labelledby={`bt-tab-${윗탭}`}
           className="flex flex-col gap-4">

      {/* ── 자산배분 ── 아래 종목 전략과 **다른 화면**이다. 한 화면에 섞으면 '진입 조건' 과 '리밸런싱 주기'
          가 나란히 놓여 둘 중 무엇을 하는 중인지 알 수 없다. 갈라 둔다.
          숨김 칸에는 display 를 주는 class 를 달지 않는다 — .flex 가 [hidden] 을 이겨 숨지 않는다 */}
      {(pageTab === "alloc" || 붙든탭.has("alloc")) && (
        <div hidden={pageTab !== "alloc"}>
          <자산배분탭 불러올실험={불러올실험} 고른실험={고른실험}
            불러옴={() => { set불러올실험(null); set고른실험(null); }}
            공유받은설정={공유받은배분} 공유받음={() => set공유받은배분(null)}
            돌림={() => 붙들기("alloc")} />
        </div>
      )}

      {/* ── 종목 전략 ── 셋 가운데 무엇을 시험하나 — 칩(밑줄 탭 아래 단계) + 무엇이 다른지 한 줄 */}
      {pageTab !== "alloc" && (
        <div className="flex flex-col gap-2">
          <ChipTabs ariaLabel="전략 종류" idPrefix="bt-kind" tabs={전략종류} active={pageTab}
            onChange={(id) => setPageTab(id as 전략탭)} />
          <p className="text-xs text-text-muted break-keep">{전략종류.find((x) => x.id === pageTab)?.설명}</p>
        </div>
      )}

      <div role="tabpanel" id="bt-kind-panel" aria-labelledby={`bt-kind-tab-${pageTab}`}
           hidden={pageTab === "alloc"}>
      {(pageTab === "factor" || 붙든탭.has("factor")) && (
        <div hidden={pageTab !== "factor"}>
          <팩터탭 돌림={() => 붙들기("factor")} />
        </div>
      )}

      {신호탭 && (
      <div ref={판} className={cn(설정판배치, "scroll-mt-3")}>
        {접힘 ? (
          /* 한 줄 요약 — 누르면 이 결과를 낸 설정이 펼쳐진다(사용자: "펼칠수도 있도록 해줘(결과와 설정을 같이
             볼 수도 있게)"). '설정 바꾸기' 는 편집 칸을 연다 */
          <설정요약 줄={지금요약} 펼치기={() => set접힌탭(null)}
            항목들={pageTab === "single" ? 펼칠것(돌린단일, "single") : 펼칠것(돌린유니버스, "universe")} />
        ) : (
        /* ── 설정 ── 자산배분 탭과 같은 모양: 한 장의 카드, 칸마다 제목, 아래에 붙는 저장·실행 */
        <div className="flex flex-col gap-2 min-w-0">
        {/* 결과가 있는데 편집 칸을 열어 둔 채면 다시 한 줄로 접는 길 — 예전엔 다시 돌리기 전까지 못 접었다 */}
        {결과있음 && !나란히 && !도는중 && <설정접기줄 접기={() => set접힌탭(pageTab)} />}
        <신호설정칸 종류={pageTab} 설정={설정} 저장={저장} 도는중={도는중} 돌리기={돌리기} errorMsg={errorMsg} />
        </div>
        )}

        {/* ── 결과 ── */}
        <div ref={결과자리} className="flex flex-col gap-4 min-w-0 scroll-mt-3">
          {pageTab === "single"
            ? <단일결과칸 실행={실행} 설정={설정} 보이기={보이기} 저장하기={() => 저장.결과저장누름("single")} />
            : <유니버스결과칸 실행={실행} 설정={설정} 보이기={보이기} 저장하기={() => 저장.결과저장누름("universe")}
                자세히={자세히} />}
        </div>
      </div>
      )}
      </div>

      </div>

      {저장.화면}

      {불러오기열림 && (
        <불러오기창 처음칸={pageTab === "alloc" ? "실험" : "전략"} 닫기={() => set불러오기열림(false)}
          실험열기={실험열기} 전략열기={loadStrategy} />
      )}
      {알림창}
    </div>
  );
}
