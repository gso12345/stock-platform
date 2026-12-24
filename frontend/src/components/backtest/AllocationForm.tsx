/**
 * 자산배분 백테스트 — 설정 화면.
 *
 * 사진의 항목을 그대로 만든다: 테스트 기간(슬라이더 + 직접 입력),
 * 테스트 금액(통화 + 금액), 테스트 자산(여러 개 + 비중), 추가 납입
 * (주기 + 금액), 리밸런싱 주기, 토탈 리턴(배당 포함).
 *
 * ── 화면이 지켜야 할 것 ────────────────────────────────────
 *
 * 이 화면이 내는 수를 보고 사람이 실제 돈을 넣는다. 그래서 '못 잰 것' 과
 * '0' 을 반드시 갈라서 보여 줘야 하고, 서버가 자산을 빼고 계산했으면
 * 그 사실을 감추면 안 된다. 조용히 두 개짜리 결과를 세 개짜리인 척
 * 보여 주는 것이 이 기능에서 가장 나쁜 실패다.
 */
import { useMemo, useState } from "react";
import { Plus, X, Check } from "lucide-react";
import { Card, Button, 고른칩, NameDialog } from "@/components/ui";
import type { 주기, 벤치마크키 } from "@/api/stocks";
import { use확인 } from "@/hooks/useDialogs";
import { 기간칸, 금액칸, 고급설정, 실행줄 } from "./SettingParts";
import { 칸제목 } from "./SettingParts";
import { 주기표, 벤치마크표, 비용표, 날짜들, 첫설정, 못돌리는이유, type 설정 } from "@/components/backtest/allocation/settings";
import { 고르기, 퍼센트칸, 자산줄 } from "@/components/backtest/allocation/SettingInputs";
import { 대표조합, 조합을자산으로, 첫이름, 자산더하기 } from "@/components/backtest/allocation/assets";
import { 자산고르기 } from "@/components/backtest/allocation/AssetPicker";

const 통화기호 = { KRW: "₩", USD: "$" } as const;

export default function 자산배분설정({
  값, 바꾸기, 돌리기, 도는중, 저장하기, 저장중 = false, 저장됨 = false,
}: {
  값: 설정;
  바꾸기: (다음: 설정) => void;
  돌리기: () => void;
  도는중: boolean;
  /** 이름을 받아 저장한다. 로그인 전에는 안 넘어온다 */
  저장하기?: (이름: string) => void;
  저장중?: boolean;
  /** 방금 저장했나 — 잠깐 초록 줄을 띄운다 */
  저장됨?: boolean;
}) {
  const [검색열림, set검색열림] = useState(false);
  const [로그인안내, set로그인안내] = useState(false);
  const [이름창, set이름창] = useState(false);
  /** 포트폴리오를 통째로 담을 때 열둘을 넘어 잘렸으면 **반드시 적는다.**
   *  조용히 자르면 스무 종목을 담은 줄 알고 열두 종목짜리 결과를 본다. */
  const [잘림, set잘림] = useState<
    { 전체수: number; 담은수: number; 담은비율: number; 심볼들: string } | null>(null);
  /* 그 담기로 들어온 종목들이 그대로일 때만 적는다 — 실험을 불러오거나 종목을 바꾼 뒤에도 '스무 개만 담았어요' 가
     남아 있었다(비중만 고친 것은 같은 담기다) */
  const 잘림보임 = !!잘림 && 잘림.심볼들 === 값.assets.map((a) => a.symbol).join(",");
  const { 묻기, 화면: 확인창 } = use확인();
  const 못하는이유 = 못돌리는이유(값);

  /** 비중 합. 100 이 아니어도 서버가 맞춰 주지만, 화면에 적어 주면
   *  사용자가 의도한 대로인지 바로 확인할 수 있다. */
  const 비중합 = useMemo(
    () => 값.assets.reduce((a, x) => a + (Number(x.weight) || 0), 0),
    [값.assets],
  );

  /** 비중이 0 인 자산 이름들 — 담겼는데 계산에는 안 들어가는 것들. '동일 비중' 이면 적은 비중을 안 보므로
   *  0% 여도 들어간다 — 그때 '안 들어가요' 라고 적으면 틀린 말이다 */
  const 비중없는것 = useMemo(
    () => 값.equal_weight ? [] : 값.assets.filter((x) => !(Number(x.weight) > 0))
                   .map((x) => x.name || x.symbol),
    [값.assets, 값.equal_weight],
  );

  /** 고급 설정 중 기본값(첫설정)에서 바꾼 수 — 접혀 있어도 제목 옆에 보인다 */
  const 기본 = 첫설정();
  const 바꾼수 = [
    값.rebalance_day !== 기본.rebalance_day, 값.benchmark !== 기본.benchmark, 값.cost_rate !== 기본.cost_rate,
    값.equal_weight !== 기본.equal_weight, 값.cash_rate !== 기본.cash_rate, 값.risk_free_rate !== 기본.risk_free_rate,
    값.extended !== 기본.extended, 값.total_return !== 기본.total_return,
  ].filter(Boolean).length;

  return (
    /* '신규 테스트' 제목과 밑줄을 뺐다 — 위의 탭 줄이 이미 무엇을 하는 화면인지 말한다(사용자가 고른 1번) */
    <Card className="flex flex-col gap-5">
      {/* ── 테스트 기간 ── 칩이 먼저, 날짜 두 칸은 한 줄에(SettingParts 의 기간칸). 날짜를 손으로 고치면 칩이 풀린다 */}
      <기간칸 시작={값.start_date} 끝={값.end_date} 고른년={값.years || null}
        바꾸기={({ 시작, 끝, 년 }) => 바꾸기({ ...값, start_date: 시작, end_date: 끝, years: 년 ?? 0 })} />

      {/* ── 테스트 금액 ── 통화는 알약이 아니라 금액 칸과 같은 칸 모양(둘 다 고치는 칸으로 읽히게) */}
      <금액칸 제목="테스트 금액" 이름="테스트 금액" 값={값.initial_amount} 통화={값.currency}
        바꾸기={(v) => 바꾸기({ ...값, initial_amount: v })}
        앞={(
          <select
            aria-label="통화"
            className="bg-bg-elevated border border-border rounded-xl px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent-blue"
            value={값.currency}
            onChange={(e) => 바꾸기({ ...값, currency: e.target.value as "KRW" | "USD" })}
          >
            <option value="KRW">KRW</option>
            <option value="USD">USD</option>
          </select>
        )} />

      {/* ── 테스트 자산 ── */}
      <div className="flex flex-col gap-3">
        <칸제목
          오른쪽={값.assets.length > 0 ? (
            <span className={`text-xs font-mono ${Math.round(비중합) === 100 ? "text-text-muted" : "text-accent-yellow"}`}>
              합 {비중합.toFixed(0)}%
            </span>
          ) : undefined}
        >테스트 자산</칸제목>

        {값.assets.length > 0 && (
          <div className="flex flex-col gap-2">
            {값.assets.map((a, i) => (
              <자산줄
                key={`${a.market}:${a.symbol}`}
                자산={a} 비중={a.weight}
                onWeight={(v) => {
                  const 다음 = [...값.assets];
                  다음[i] = { ...다음[i], weight: v };
                  바꾸기({ ...값, assets: 다음 });
                }}
                onRemove={() => 바꾸기({ ...값, assets: 값.assets.filter((_, j) => j !== i) })}
              />
            ))}
          </div>
        )}

        {/* **몇 개를 뺐는지 적는다.** 열둘이 상한이라 스무 종목짜리
            포트폴리오는 여덟이 빠진다. 조용히 자르면 스무 종목을 담은
            줄 알고 열두 종목짜리 결과를 보게 되는데, 그건 이 기능에서
            제일 나쁜 실패다. */}
        {잘림 && 잘림보임 && (
          <div className="flex items-start gap-2 px-3 py-2 rounded-lg bg-accent-yellow/10 border border-accent-yellow/30">
            <p className="text-2xs text-text-secondary break-keep flex-1">
              종목이 {잘림.전체수}개라 비중이 큰 {잘림.담은수}개만 담았어요
              (내 포트폴리오의 {잘림.담은비율.toFixed(1)}%).
              담은 것끼리 100%가 되게 다시 나눴어요.
            </p>
            <button
              aria-label="안내 닫기"
              className="text-text-dim hover:text-text-primary flex-shrink-0"
              onClick={() => set잘림(null)}
            ><X size={13} /></button>
          </div>
        )}

        {/* 한 번에 맞춰 주는 길을 **늘** 열어 둔다.
            예전에는 '합이 100 이 아닐 때만' 보여 줬다. 그런데 새 자산이
            0% 로 들어오면서 100/0/0 같은 조합이 생겼다 — 합은 100 이라
            단추가 숨는데 정작 제일 필요한 자리다. */}
        {값.assets.length > 1 && (
          <button
            className="self-start text-xs text-accent-blue hover:underline"
            onClick={() => 바꾸기({
              ...값,
              assets: 값.assets.map((a) => ({ ...a, weight: Math.round(1000 / 값.assets.length) / 10 })),
            })}
          >동일비중</button>
        )}

        {/* **0% 는 계산에 안 들어간다.** 담아 놓고 비중을 안 준 자산은
            목록에는 보이는데 결과에는 없다 — 조용히 빠지면 '세 개를
            담았는데 왜 두 개짜리 결과지' 가 된다. 적어 두면 비중을
            채우거나 동일비중을 누르면 된다는 것도 같이 알게 된다. */}
        {비중없는것.length > 0 && (
          <p className="text-2xs text-accent-yellow/90 break-keep px-1">
            <b>{비중없는것.join(" · ")}</b>는 비중이 0%라 결과에 안 들어가요.
            비중을 적거나 ‘동일비중’을 누르세요.
          </p>
        )}

        {/* ── 대표 조합 ── 빈 화면에서만. 하나씩 고르는 길(아래 '자산 추가')은 그대로 둔다 */}
        {값.assets.length === 0 && !검색열림 && (
          <div className="flex flex-col gap-2">
            <span className="text-2xs text-text-muted px-1">대표 조합으로 바로 시작</span>
            <div className="grid grid-cols-2 gap-2">
              {대표조합.map((p) => (
                <button key={p.이름} type="button" aria-label={`${p.이름} 담기`}
                  onClick={() => 바꾸기({ ...값, assets: 조합을자산으로(p.자산들), equal_weight: false })}
                  className="text-left px-3 py-2.5 rounded-xl border border-border bg-bg-elevated hover:border-accent-blue/50 active:scale-[0.98] transition min-w-0">
                  <span className="block text-sm font-medium text-text-primary truncate">{p.이름}</span>
                  <span className="block text-2xs text-text-dim truncate">{p.설명}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {검색열림 ? (
          <자산고르기
            담은것={값.assets}
            onClose={() => set검색열림(false)}
            onPick={(a) => {
              바꾸기({ ...값, assets: 자산더하기(값.assets, a) });
              set검색열림(false);
            }}
            onPickMany={(r) => {
              /* **갈아 끼운다.** 담겨 있던 것 위에 얹으면 비중이 뜻을
                 잃는다 — SPY 100% 위에 합이 100%인 포트폴리오를 더하면
                 무엇이 얼마인지 아무도 모른다. 대신 이미 담은 것이
                 있으면 반드시 먼저 묻는다. */
              const 넣기 = () => {
                /* **'동일 비중' 을 같이 끈다.** 켜져 있으면 서버가 비중을
                   무시하고 똑같이 나눈다 — 비중 그대로 담아 놓고 비중이
                   안 먹는, 화면에는 75/25 로 적혀 있는데 결과는 50/50 인
                   상태가 된다. 오류도 안 나고 표시도 없다. */
                바꾸기({ ...값, assets: r.자산들, equal_weight: false });
                set잘림(r.전체수 > r.자산들.length
                  ? { 전체수: r.전체수, 담은수: r.자산들.length, 담은비율: r.담은비율,
                      심볼들: r.자산들.map((a) => a.symbol).join(",") }
                  : null);
                set검색열림(false);
              };
              if (값.assets.length === 0) { 넣기(); return; }
              묻기({
                title: "담아 둔 자산을 바꿀까요?",
                message: `지금 담은 ${값.assets.length}개를 지우고 '${r.어디서}'의 ${r.자산들.length}개를 비중 그대로 넣어요.`,
                위험: false,
                확인글: "바꾸기",
                onConfirm: 넣기,
              });
            }}
          />
        ) : (
          /* '+' 하나만 있으면 무엇을 하는 상자인지 눌러 봐야 안다 — 글자를 붙이고, 빈 화면이면 어디서 고르는지도 */
          <button
            onClick={() => set검색열림(true)}
            aria-label="자산 추가"
            className="w-full py-4 rounded-xl border border-dashed border-border text-text-muted hover:text-text-primary hover:border-accent-blue/50 flex flex-col items-center justify-center gap-0.5"
          >
            <span className="flex items-center gap-1.5 text-sm font-medium"><Plus size={16} />자산 추가</span>
            {값.assets.length === 0 && (
              <span className="text-2xs text-text-dim">종류별 대표 · 내 자산 · 관심종목 · 검색</span>
            )}
          </button>
        )}
      </div>

      {/* ── 추가 납입 금액 ── */}
      <div className="flex flex-col gap-3">
        <칸제목>추가 납입 금액</칸제목>
        <div className="flex gap-3">
          <select
            aria-label="추가 납입 주기"
            className="bg-bg-elevated border border-border rounded-full px-4 py-2 text-sm text-text-primary focus:outline-none"
            value={값.contribution_period}
            onChange={(e) => 바꾸기({ ...값, contribution_period: e.target.value as 주기 })}
          >
            {주기표.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
          <div className="flex-1 flex items-center gap-2 bg-bg-elevated border border-border rounded-xl px-3">
            <span className="text-sm text-text-muted">{통화기호[값.currency]}</span>
            <input
              type="number" min={0} inputMode="numeric"
              aria-label="추가 납입 금액"
              placeholder="금액 입력"
              disabled={값.contribution_period === "none"}
              className="flex-1 bg-transparent py-2 text-sm text-text-primary focus:outline-none disabled:text-text-dim"
              value={값.contribution_amount}
              onChange={(e) => 바꾸기({ ...값, contribution_amount: e.target.value === "" ? "" : Number(e.target.value) })}
            />
          </div>
        </div>
      </div>

      {/* ── 리밸런싱 ── 주기만 앞에 둔다. 날짜(며칠에 할까)는 고급 설정으로 */}
      <div className="flex flex-col gap-3">
        <칸제목>리밸런싱</칸제목>
        <고르기 이름="리밸런싱 주기" 값={값.rebalance_period}
                바꾸기={(v) => 바꾸기({ ...값, rebalance_period: v as 주기 })}
                것들={주기표} />
      </div>

      {/* ── 고급 설정 ── 자주 안 바꾸는 여덟 칸(사용자가 고른 5번). 예전엔 전부 펼쳐져 있어 설정이 폰 화면
          세 장이었다. 기본값에서 바꾼 것이 있으면 접혀 있어도 '· n개 바꿈' 이 보인다 */}
      <고급설정 바꾼수={바꾼수}>
        <div className="flex flex-col gap-2">
          {/* 달의 며칠에 할까. 월급날에 맞춰 넣는 사람이 많다. 주기가 '없음' 이면 적립에만 쓰이므로 그때도 열어 둔다 */}
          <고르기 이름="리밸런싱 날짜" 값={String(값.rebalance_day)}
                  바꾸기={(v) => 바꾸기({ ...값, rebalance_day: Number(v) })}
                  것들={날짜들.map((d) => ({ value: String(d), label: `${d}일` }))} />
          <p className="text-2xs text-text-dim break-keep">
            고른 날이 휴장이면 그 뒤 첫 거래일에 해요. 날짜를 딱 맞춰 찾으면
            그 달이 통째로 빠져요.
          </p>
        </div>

        {/* '일/월 데이터' 고르기가 여기 있었다. 없앴다 — 월로 바꿔도 기다리는 시간은 거의 그대로인데 **답은
            달라졌다**(최종금액 2.7% 어긋남, 낙폭은 늘 작게). 0.13초 아끼자고 치를 값이 아니다. */}
        <고르기 이름="벤치 마크" 값={값.benchmark}
                바꾸기={(v) => 바꾸기({ ...값, benchmark: v as 벤치마크키 })}
                것들={벤치마크표} />

        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-3">
            {/* 증권사마다 수수료가 제각각이라 목록으로는 다 못 담는다 — 직접 친다 */}
            <퍼센트칸 id="bt-cost" 이름="거래비용" 값={값.cost_rate}
                      바꾸기={(v) => 바꾸기({ ...값, cost_rate: v })} />
            <고르기 이름="배분 기준" 값={값.equal_weight ? "equal" : "custom"}
                    바꾸기={(v) => 바꾸기({ ...값, equal_weight: v === "equal" })}
                    것들={[{ value: "custom", label: "직접 지정" },
                            { value: "equal", label: "동일 비중" }]} />
          </div>
          {/* '반영 안 함' 은 좁은 칩 안에서 잘렸다(사용자가 고른 9번) — 보이는 글자는 '없음', 읽어 주는 이름은 그대로 */}
          <div className="flex gap-2 flex-wrap">
            {비용표.map((c) => (
              <고른칩 key={c} 고름={값.cost_rate === c}
                      ariaLabel={c === 0 ? "거래비용 반영 안 함" : `거래비용 ${c}%`}
                      최소너비="3.5rem" className="flex-1"
                      onClick={() => 바꾸기({ ...값, cost_rate: c })}
              >{c === 0 ? "없음" : `${c}%`}</고른칩>
            ))}
          </div>
          {값.equal_weight && 값.assets.length > 1 && (
            <p className="text-2xs text-text-dim break-keep">
              위에 적은 비중을 무시하고 {값.assets.length}개로 똑같이 나눠요.
            </p>
          )}
        </div>

        {/* ── 현금 이자 · 무위험수익률 ── 둘 다 **말없이 0 으로 가정하던 것**이다. 기본값은 그대로 0 이지만
            고를 수 있게 하고 결과에 무엇을 가정했는지 적는다. */}
        <div className="grid grid-cols-2 gap-3">
          <퍼센트칸 id="bt-cash" 이름="현금 이자" 값={값.cash_rate} 최대={20}
                    설명="예금·MMF 에 두면 받는 연 이율"
                    바꾸기={(v) => 바꾸기({ ...값, cash_rate: v })} />
          <퍼센트칸 id="bt-rf" 이름="무위험수익률" 값={값.risk_free_rate} 최대={20}
                    설명="샤프를 잴 때 빼는 연 이율"
                    바꾸기={(v) => 바꾸기({ ...값, risk_free_rate: v })} />
        </div>

        {/* ── 확장 ETF 가격 ── 설명이 label 안에 같이 있으면 읽어 주는 이름이 길어진다 — 따로 붙인다 */}
        <label className="flex items-start gap-2 text-sm text-text-secondary cursor-pointer">
          <input
            type="checkbox" className="accent-accent-blue w-4 h-4 mt-0.5 flex-shrink-0"
            aria-label="확장된 ETF 가격 사용"
            checked={값.extended}
            onChange={(e) => 바꾸기({ ...값, extended: e.target.checked })}
          />
          <span className="flex flex-col gap-0.5">
            확장된 ETF 가격 사용
            {/* 공짜가 아니다 — 지수에는 배당도 운용보수도 없다. 켜기 전에 알고 켜야 한다 */}
            <span className="text-2xs text-text-dim break-keep">
              ETF가 생기기 전 구간을 그 ETF가 따라가는 지수로 이어요.
              SPY를 1980년까지 볼 수 있지만, 이은 구간은 <b>배당과 운용보수가
              빠진 지수</b>예요.
            </span>
          </span>
        </label>

        {/* ── 토탈 리턴 ── */}
        <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
          <input
            type="checkbox" className="accent-accent-yellow w-4 h-4"
            checked={값.total_return}
            onChange={(e) => 바꾸기({ ...값, total_return: e.target.checked })}
          />
          토탈 리턴(배당 포함) 반영
        </label>
      </고급설정>

      {/* 저장할 때 **이름을 묻는다.** 자동 이름만 쓰면 비슷한 실험이 전부 같은 줄이 된다 */}
      {이름창 && 저장하기 && (
        <NameDialog
          title="이 설정을 저장할까요?"
          설명="‘불러오기’ 에서 언제든 다시 열 수 있어요."
          첫값={첫이름(값.assets)}
          진행중={저장중}
          onConfirm={(이름) => { 저장하기(이름); set이름창(false); }}
          onClose={() => set이름창(false)}
        />
      )}

      {/* 담아 둔 자산을 갈아 끼우기 전에 묻는 창 */}
      {확인창}

      {/* 저장·결과 확인 — 화면 아래에 붙는다(사용자가 고른 4번). 못 돌리는 이유를 **말로** 단추 바로 위에 적는다 —
          버튼만 회색이면 무엇이 모자란지 모른 채 화면을 뒤지게 된다 */}
      <실행줄 이유={못하는이유} 알림={
        로그인안내 && !저장하기 ? (
          <p className="text-xs text-accent-yellow/90 break-keep">
            실험을 저장하려면 로그인이 필요해요. 결과 확인은 로그인 없이도 돼요.
          </p>
        ) : 저장됨 ? (
          /* 저장했다는 말을 **반드시** 한다 — 목록이 이 화면에 없어서, 이 한 줄이 없으면 저장이 됐는지 알 방법이
             없다. 어디로 갔는지도 같이 적어야 찾으러 갈 수 있다. */
          <p className="text-xs text-accent-green break-keep flex items-center gap-1.5">
            <Check size={14} className="flex-shrink-0" />
            저장했어요. ‘불러오기’ 에서 다시 열 수 있어요.
          </p>
        ) : null
      }>
        {/* 로그인 전에도 **버튼은 보여 준다.** 아예 안 그리면 '저장이 어디 있지' 가 된다 */}
        <Button variant="secondary" className="flex-1 py-3"
                onClick={저장하기 ? () => set이름창(true) : () => set로그인안내(true)}
                disabled={!!못하는이유 || 저장중}>
          {저장중 ? "저장 중…" : "저장"}
        </Button>
        <Button className="flex-1 py-3" onClick={돌리기} disabled={!!못하는이유 || 도는중}>
          {도는중 ? "계산 중…" : "결과 확인"}
        </Button>
      </실행줄>
    </Card>
  );
}
