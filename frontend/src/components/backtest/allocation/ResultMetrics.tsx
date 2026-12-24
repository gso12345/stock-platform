/** 성과와 지표 — 큰 숫자 칸, 모든 지표, 크게 떨어진 때. */
import { Fragment, useState } from "react";
import { Card } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors } from "@/hooks/usePnlColors";
import type { 자산배분결과 } from "@/api/stocks";
import { ChevronDown } from "lucide-react";
import { 과와, 은는 } from "@/utils/koreanParticles";
import { 큰지표, 작은지표, 짧은날 } from "@/components/backtest/ResultParts";
import { 눈금글, 수, 낙폭수, 돈, 낙폭글 } from "./resultText";
import { 비교줄 } from "./YearlyReturns";

/** ── 성과 ── 단일 종목 결과와 같은 모양(큰 숫자 셋 + 작은 숫자 줄). 예전엔 카드 셋(넣은 돈→최종·연환산·위험)에
 *  숫자마다 테두리 상자를 둘러 다른 메뉴와 모양이 달랐다(사용자: "디자인도 다른메뉴를 기준으로 통일시켜줘").
 *
 *  **넣은 돈은 최종 평가액 바로 아래** — 이 화면의 한 가지 원칙(맨 위 주석)을 그대로 지킨다. */
export function 성과칸({ r }: { r: 자산배분결과 }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor, gain, loss } = usePnlColors(배색);
  const 벌었나 = (r.profit ?? 0) >= 0;
  const 번색 = 벌었나 ? gain : loss;
  const 적립했나 = r.contributed > 0 && (r.curve[0]?.invested ?? r.contributed) < r.contributed;
  const 최종 = 돈(r.final_value, r.currency);
  return (
    <Card className="flex flex-col gap-4">
      <div className="flex items-baseline justify-between gap-2 flex-wrap">
        <span className="text-base font-semibold text-text-primary">성과</span>
        <span className="text-2xs text-text-dim num">{r.start_date} ~ {r.end_date} · {r.years}년</span>
      </div>
      <div className="flex flex-col gap-1">
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-xs text-text-muted">최종 평가액</span>
          <span className="text-2xs text-text-dim">{r.currency} 기준</span>
        </div>
        <span className={`${최종.length > 15 ? "text-lg" : "text-2xl"} font-bold font-mono tabular-nums text-text-primary break-all`}>
          {최종}
        </span>
        <span className="text-xs text-text-muted">
          넣은 돈 <span className="font-mono tabular-nums text-text-secondary">{돈(r.contributed, r.currency)}</span>
          {적립했나 && <span className="text-text-dim"> (초기 금액 + 추가 납입 전부)</span>}
        </span>
        {/* flex-wrap 이 없으면 금액이 길 때 옆의 퍼센트가 화면 밖으로 밀려 나간다 */}
        <span className={`flex items-baseline gap-1.5 flex-wrap text-sm font-semibold font-mono tabular-nums ${번색}`}>
          <span className="font-sans font-normal text-xs text-text-muted">수익</span>
          {(r.profit ?? 0) < 0 ? "-" : 벌었나 ? "+" : ""}{돈(r.profit == null ? null : Math.abs(r.profit), r.currency)}
          <span>({수(r.total_return, 2, 벌었나 ? "+" : "", "%")})</span>
        </span>
      </div>
      <div className="grid grid-cols-3 gap-3 pt-3 border-t border-border">
        <큰지표 이름="연환산 (TWR)" 값={수(r.twr_annual, 2, (r.twr_annual ?? 0) > 0 ? "+" : "", "%")}
          색={r.twr_annual == null ? undefined : pnlColor(r.twr_annual)} />
        <큰지표 이름="내 수익률 (IRR)" 값={수(r.irr_annual, 2, (r.irr_annual ?? 0) > 0 ? "+" : "", "%")}
          색={r.irr_annual == null ? undefined : pnlColor(r.irr_annual)} />
        <큰지표 이름="최대 낙폭" 값={낙폭수(r.mdd)} 색={r.mdd ? loss : undefined}
          밑={r.mdd_date ? `바닥 ${r.mdd_date}` : undefined} />
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-3 pt-3 border-t border-border">
        <작은지표 이름="연 변동성" 값={수(r.volatility, 1, "", "%")} />
        {/* 샤프는 '무위험으로 그냥 둬도 얻었을 것' 을 뺀 수다. 무엇을 뺐는지 안 적으면 자기 기준으로 읽는다 */}
        <작은지표 이름="샤프 비율" 값={수(r.sharpe, 2)} 밑={`무위험 ${r.risk_free_rate ?? 0}% 기준`} />
        <작은지표 이름="소티노" 값={수(r.sortino, 2)} 밑="내려간 흔들림만" />
        {/* 오른 달이 몇 달 중 몇 달인가 — 연 수익률만 보면 한 해 안의 출렁임이 사라진다 */}
        <작은지표 이름="오른 달" 값={r.total_months ? `${r.positive_months} / ${r.total_months}` : "—"} />
        {r.dividends != null && <작은지표 이름="배당 재투자" 값={돈(r.dividends, r.currency)} />}
        {/* 현금을 담아 이자를 받았을 때만 — 이자율은 아래 가정 줄에 늘 적는다 */}
        {(r.cash_interest ?? 0) > 0 && (
          <작은지표 이름="현금 이자" 값={돈(r.cash_interest, r.currency)} 밑={`연 ${r.cash_rate}%`} />
        )}
      </div>
      {/* **무엇을 가정하고 잰 수인가**를 적는다 — 가정을 감추는 것이 가정 자체보다 나쁘다 */}
      <p className="text-2xs text-text-dim break-keep">
        수익률은 <b>넣은 돈 전부</b>를 기준으로 잰 값이에요. 초기 금액만으로 재면 매달 넣은 돈이 수익으로 둔갑해요.
        TWR 은 넣은 때의 영향을 지운 값(다른 조합과 견줄 때), IRR 은 늦게 넣은 돈이 덜 굴렀다는 게 반영된 값이에요.
        낙폭은 넣은 돈을 뺀 기준이에요 · {(r.cash_rate ?? 0) > 0 ? `현금 이자 연 ${r.cash_rate}%` : "현금은 이자 없음"}.
      </p>
      {r.twr_annual == null && (
        <p className="text-2xs text-text-dim break-keep -mt-2">
          1년이 안 되는 기간은 연으로 늘리지 않아요. 짧은 성적을 연으로 부풀리면 터무니없는 수가 나와요.
        </p>
      )}
    </Card>
  );
}

/** ── 견주기 + 모든 지표 ── 예전엔 '견주기' 카드(요약 칩)와 '주요 지표' 카드(지표 칩)가 따로였다. 한 카드에 두고,
 *  견주기 넷을 먼저 · 나머지는 '지표 모두 보기' 로 편다(앱처럼 — 처음엔 요점만).
 *
 *  색이 두 가지 뜻이라 **두 칸으로 나눈다** — 견주기 줄은 '내 쪽이 나으면 오름 색'(차이로), 모든 지표 줄은
 *  '플러스면 오름 색'(값으로). 한 표에서 섞으면 같은 빨강이 두 뜻이 된다. */
export function 지표칸({ r }: { r: 자산배분결과 }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor } = usePnlColors(배색);
  const [다보기, set다보기] = useState(false);
  const b = r.benchmark;
  /* 벤치마크 자료가 내 조합보다 늦게 시작했나 — 그러면 '같은 기간' 이 아니다. 최종 평가액·연환산이 서로 다른 기간의
     수라 그대로 견주면 틀린 결론이 난다(1993년부터 잰 SPY 조합 대 2003년부터 잰 6040) */
  const 벤치짧음 = !!b?.start_date && b.start_date > r.start_date;
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between gap-2 flex-wrap">
        <span className="text-base font-semibold text-text-primary">
          {/* 조사는 이름의 받침에 맞춘다 — 'S&P500 와' 처럼 박아 두면 절반은 틀린다 */}
          {b ? `${과와(b.name)} 견주기` : "주요 지표"}
        </span>
        {/* 같은 기간·같은 납입·같은 비용으로 돌린 것이라고 말해 준다 — 기간이 다르면 그렇다고 */}
        {b && <span className="text-2xs text-text-dim">{벤치짧음 ? "같은 납입 · 기간은 다름" : "같은 기간 · 같은 납입"}</span>}
      </div>
      {b && 벤치짧음 && (
        <p className="text-2xs text-accent-yellow/90 break-keep">
          {은는(b.name)} 자료가 {b.start_date!.replace(/-/g, ".")}부터 있어서 그때부터 잰 값이에요
          {b.years != null && r.years != null && r.years - b.years >= 0.1
            ? ` — 내 조합보다 ${(r.years - b.years).toFixed(1)}년 짧아요` : ""}.
          최종 평가액·연환산은 기간이 달라 그대로 견주기 어려워요.
        </p>
      )}
      {b && (
        <div className="grid grid-cols-[1fr_1fr_1fr] gap-x-2 gap-y-1.5 items-baseline">
          <span className="text-2xs text-text-dim" />
          <span className="text-2xs text-text-muted font-medium text-right">내 조합</span>
          <span className="text-2xs text-text-dim text-right truncate">{b.name}</span>
          {([
            /* 견주는 칸에서는 금액을 **줄여서** 적는다 — 세 칸을 390px 에 나누면 20자리 수가 잘린다 */
            ["최종 평가액", 눈금글(r.final_value, r.currency), 눈금글(b.final_value, r.currency),
             (r.final_value ?? 0) - (b.final_value ?? 0)],
            ["연환산 (TWR)", 수(r.twr_annual, 2, "", "%"), 수(b.twr_annual, 2, "", "%"),
             (r.twr_annual ?? 0) - (b.twr_annual ?? 0)],
            /* 낙폭만 작을수록 좋다 — 부호를 뒤집어야 '내가 나음' 이 맞는다 */
            ["최대 낙폭", 낙폭수(r.mdd), 낙폭수(b.mdd), (b.mdd ?? 0) - (r.mdd ?? 0)],
            ["샤프", 수(r.sharpe, 2), 수(b.sharpe, 2), (r.sharpe ?? 0) - (b.sharpe ?? 0)],
          ] as [string, string, string, number][]).map(([이름, 내것, 벤것, 차]) => (
            <Fragment key={이름}>
              <span className="text-xs text-text-muted">{이름}</span>
              <span className={`text-xs font-mono tabular-nums text-right font-semibold truncate ${pnlColor(차)}`}>{내것}</span>
              <span className="text-xs font-mono tabular-nums text-right text-text-dim truncate">{벤것}</span>
            </Fragment>
          ))}
        </div>
      )}
      {b && (
        <p className="text-2xs text-text-dim break-keep">
          내 숫자가 오름 색이면 그 항목은 내 조합이 나아요. 낙폭은 작은 쪽이 나은 거예요.
        </p>
      )}
      {/* 지수는 **배당이 없다** — 토탈 리턴으로 잰 내 조합과 견주면 지수가 실제보다 나빠 보인다. 감추지 않고 적는다 */}
      {b?.index_only && r.dividends != null && (
        <p className="text-2xs text-accent-yellow/90 break-keep">
          {은는(b.name)} ETF 가 아니라 <b>지수</b>예요 — 배당이 안 들어 있어서 실제로 그 지수를 담았을 때보다 낮게 나와요.
        </p>
      )}
      {/* 견줄 것이 없으면 접을 것도 없다 — 제목(주요 지표) 바로 아래 표만 */}
      {(다보기 || !b) && <모든지표 r={r} 머리={!!b} />}
      {b && (
        <button type="button" onClick={() => set다보기((v) => !v)} aria-expanded={다보기}
          className="self-center inline-flex items-center gap-1 text-xs text-accent-blue py-1">
          {다보기 ? "접기" : "지표 모두 보기"}
          <ChevronDown size={14} className={`transition-transform ${다보기 ? "rotate-180" : ""}`} />
        </button>
      )}
    </Card>
  );
}

/** 모든 지표 — 예전 '주요 지표' 칩의 표 그대로. 색은 **값으로**(플러스면 오름 색).
 *  머리: 견주기 넷 아래에 펼 때만 줄을 긋고 '모든 지표' 라고 적는다(벤치마크가 없으면 카드 제목이 곧 이 표의 제목) */
function 모든지표({ r, 머리 }: { r: 자산배분결과; 머리: boolean }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { pnlColor, loss } = usePnlColors(배색);
  const b = r.benchmark;
  const 퍼 = (v: number | null | undefined) => 수(v, 2, "", "%");

  return (
    <div data-testid="모든지표" className={`flex flex-col gap-3 ${머리 ? "pt-3 border-t border-border" : ""}`}>
      {머리 && <span className="text-xs font-semibold text-text-secondary">모든 지표</span>}
      <div className="grid grid-cols-[1fr_auto_auto] gap-x-3 gap-y-2 items-baseline">
        <span className="text-2xs text-text-dim" />
        <span className="text-2xs text-text-muted font-medium text-right">내 조합</span>
        <span className="text-2xs text-text-dim text-right truncate max-w-[6rem]">
          {b?.name ?? "—"}
        </span>

        <비교줄 이름="기간 수익률" 내것={퍼(r.total_return)} 벤것={퍼(b?.total_return)}
                색={pnlColor(r.total_return ?? 0)} />
        <비교줄 이름="연환산 (TWR)" 내것={퍼(r.twr_annual)} 벤것={퍼(b?.twr_annual)}
                색={pnlColor(r.twr_annual ?? 0)} />
        <비교줄 이름="이번 달" 내것={퍼(r.this_month)} 벤것={퍼(b?.this_month)}
                색={pnlColor(r.this_month ?? 0)} />
        <비교줄 이름="올해" 내것={퍼(r.ytd)} 벤것={퍼(b?.ytd)} 색={pnlColor(r.ytd ?? 0)} />

        <div className="col-span-3 h-px bg-border my-0.5" />

        <비교줄 이름="월 최고" 내것={퍼(r.best_month)} 벤것={퍼(b?.best_month)}
                색={pnlColor(r.best_month ?? 0)} />
        <비교줄 이름="월 최저" 내것={퍼(r.worst_month)} 벤것={퍼(b?.worst_month)}
                색={pnlColor(r.worst_month ?? 0)} />
        {/* 오른 달이 몇 달 중 몇 달인가 — 연 수익률만 보면 한 해 안의
            출렁임이 통째로 사라진다. */}
        {/* 예전 응답(공유 주소로 연 옛 결과)에는 달 수가 없다 — 'undefined / undefined' 를 찍지 않는다 */}
        <비교줄 이름="오른 달"
                내것={r.total_months ? `${r.positive_months} / ${r.total_months}` : "—"}
                벤것={b?.total_months ? `${b.positive_months} / ${b.total_months}` : undefined} />

        <div className="col-span-3 h-px bg-border my-0.5" />

        <비교줄 이름="연 변동성" 내것={퍼(r.volatility)} 벤것={퍼(b?.volatility)} />
        <비교줄 이름="최대 낙폭" 내것={낙폭수(r.mdd)} 벤것={낙폭수(b?.mdd)}
                색={loss} />
        {/* 같은 -30% 라도 2008년이었는지 작년이었는지에 따라 읽는 뜻이
            전혀 다르다. */}
        <비교줄 이름="낙폭 바닥" 내것={r.mdd_date ?? "—"} 벤것={b?.mdd_date ?? undefined} />
        <비교줄 이름="샤프" 내것={수(r.sharpe, 2)} 벤것={수(b?.sharpe, 2)} />
        {/* 샤프는 오르내림을 가리지 않는다 — 크게 오르기만 해도 '위험' 으로
            잡힌다. 소티노는 내려간 흔들림만 센다. */}
        <비교줄 이름="소티노" 내것={수(r.sortino, 2)} 벤것={수(b?.sortino, 2)} />

        <div className="col-span-3 h-px bg-border my-0.5" />

        {([["1년", r.return_1y, b?.return_1y], ["3년", r.return_3y, b?.return_3y],
           ["5년", r.return_5y, b?.return_5y]] as const).map(([이름, a, c]) => (
          <비교줄 key={이름} 이름={`최근 ${이름}`} 내것={퍼(a)} 벤것={퍼(c)}
                  색={pnlColor(a ?? 0)} />
        ))}
        {([["1년", r.std_1y, b?.std_1y], ["3년", r.std_3y, b?.std_3y],
           ["5년", r.std_5y, b?.std_5y]] as const).map(([이름, a, c]) => (
          <비교줄 key={`s${이름}`} 이름={`${이름} 표준편차`} 내것={퍼(a)} 벤것={퍼(c)} />
        ))}
      </div>

      {/* 자료가 거기까지 없으면 '—' 다. 3개월치를 '1년 수익률' 이라
          적으면 안 되므로 억지로 채우지 않는다. */}
      <p className="text-2xs text-text-dim break-keep">
        '—' 는 잴 자료가 없다는 뜻이에요 — 없는 수를 지어내지 않아요.
      </p>
    </div>
  );
}

export function 폭락표({ r }: { r: 자산배분결과 }) {
  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { loss } = usePnlColors(배색);
  const 것들 = r.crises ?? [];
  if (!것들.length) return null;
  /* 벤치마크는 key 로 짝짓는다 — 차례로 짝지으면 한 구간이 비었을 때
     그 뒤가 통째로 밀려 코로나 줄에 금융위기 수가 들어간다. */
  const 벤치 = new Map((r.benchmark?.crises ?? []).map((x) => [x.key, x]));

  return (
    <Card className="p-0 overflow-hidden">
      <div className="px-4 py-3 border-b border-border">
        <span className="text-base font-semibold text-text-primary">폭락 때 어땠나</span>
        {/* '최대 낙폭 -30%' 만으로는 언제 어떤 일로 그랬는지 모른다.
            사람은 '코로나 때' 로 기억하므로, 기억에 걸리는 이름이
            붙어야 수가 읽힌다. */}
        <p className="text-2xs text-text-dim mt-0.5 break-keep">
          시장이 고점에서 바닥까지 간 구간마다, 그 구간을 지나는 동안
          제일 많이 빠졌을 때(최대 낙폭)예요.
        </p>
      </div>
      {/* 세 칸 — 언제(이름 아래 기간) · 내 조합 · 벤치마크. 예전엔 기간이 넷째 칸이라 폰에서 화면 밖으로 잘렸다 */}
      <table className="w-full text-xs">
        <thead className="bg-bg-secondary border-b border-border">
          <tr className="text-text-muted">
            <th className="text-left px-3 py-2 font-medium">언제</th>
            <th className="text-right px-3 py-2 font-medium whitespace-nowrap">내 조합</th>
            <th className="text-right px-3 py-2 font-medium max-w-[6rem] truncate">{r.benchmark?.name ?? "—"}</th>
          </tr>
        </thead>
        <tbody>
          {것들.map((x) => {
            const 벤 = 벤치.get(x.key);
            return (
              <tr key={x.key} className="border-b border-border/30 last:border-b-0">
                <td className="px-3 py-2">
                  <span className="block text-text-primary">
                    {x.name}
                    {/* 일부만 겹쳤으면 그렇다고 적는다 — 2020-02-19 부터라고 적어 놓고 3월 2일부터 쟀으면 그 차이가 곧
                        결과의 차이다 */}
                    {x.partial && <span className="text-accent-yellow text-2xs ml-1">일부</span>}
                  </span>
                  <span className="block text-2xs text-text-dim font-mono tabular-nums">
                    {x.partial ? `${짧은날(x.measured_start)} ~ ${짧은날(x.measured_end)}` : `${짧은날(x.start)} ~ ${짧은날(x.end)}`}
                  </span>
                </td>
                {/* 소수 둘째 자리로 맞춘다 — 서버의 -12.7 을 그대로 적으면 옆 줄의 -14.69% 와 자릿수가 어긋난다 */}
                <td className={`px-3 py-2 text-right font-mono font-semibold tabular-nums whitespace-nowrap ${loss}`}>
                  {낙폭글(x.mdd)}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-text-dim whitespace-nowrap">
                  {벤 == null ? "—" : 낙폭글(벤.mdd)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {것들.some((x) => x.partial) && (
        <p className="px-4 py-2.5 text-2xs text-text-dim break-keep">
          '일부' 는 그 구간에 자료가 일부만 걸쳤다는 뜻이에요 — 이름 아래 적힌 기간이
          실제로 잰 구간이에요.
        </p>
      )}
    </Card>
  );
}
