/**
 * 종목 상세의 가격 줄 — 현재가·등락·원화 환산·NXT·시간외·장 상태, 미국 종목은 투자의견 요약까지.
 *
 * 실시간 시세(WebSocket)는 여기서 받는다. 예전엔 화면 본체가 받아 1초마다 본체 전체(탭·차트·통계)가 다시 그려졌다
 * (점검). 이제 시세가 들어오면 이 줄만 다시 그린다(memo). 연결 상태는 본체에 알린다 — 연결돼 있으면 본체가 상세를
 * 1분에 한 번만 묻는다.
 */
import { memo, useEffect, useState } from "react";
import { Minus, TrendingDown, TrendingUp } from "lucide-react";
import { usePricesStream } from "@/hooks/useWebSocket";
import { SESSION_LABEL, type MarketSession } from "@/hooks/useLivePrices";
import { useSettingsStore } from "@/store/settingsStore";
import { usePnlColors } from "@/hooks/usePnlColors";
import { 가격글, 합의이름, 합의쪽, 합의점수 } from "@/utils/종목표기";
import type { NXT시세, StockDetail, 투자의견응답 } from "@/types";

export interface 실시간값 { sym: string; price: number; change?: number; change_rate?: number }

/** 같은 값이면 앞의 것을 그대로 — 새 객체를 만들면 받는 쪽이 다시 그린다 */
export function 실시간합치기(앞: 실시간값 | null, 새: 실시간값): 실시간값 {
  if (앞 && 앞.sym === 새.sym && 앞.price === 새.price && 앞.change === 새.change && 앞.change_rate === 새.change_rate) return 앞;
  return 새;
}

/** 보합인가 — 적는 자리(소수 둘째)에서 0 이면 오름이 아니다. 예전엔 0.00% 를 '+0.00%'·오름 화살표·오름 색으로 그렸다 */
export const 보합인가 = (등락률: number | null | undefined) => Number((등락률 ?? 0).toFixed(2)) === 0;

function 가격머리({
  market, sym, isKR, detail, showKRW, setShowKRW, exchangeRate, nxt, 장세션, dataUpdatedAt, 투자의견, on실시간,
}: {
  market: string;
  sym: string;
  isKR: boolean;
  detail: StockDetail;
  showKRW: boolean;
  setShowKRW: React.Dispatch<React.SetStateAction<boolean>>;
  exchangeRate: number;
  nxt: NXT시세 | undefined;
  장세션: MarketSession;
  dataUpdatedAt: number;
  /** 미국 종목의 투자의견 — 있을 때만 요약 줄을 그린다 */
  투자의견?: 투자의견응답 | null;
  /** 실시간 연결 상태가 바뀌면 — 연결돼 있으면 본체가 detail 을 덜 자주 묻는다 */
  on실시간?: (연결: boolean) => void;
}) {
  const [실시간, set실시간] = useState<실시간값 | null>(null);
  const { status } = usePricesStream(sym ? [sym] : [], [market], (prices) => {
    const p = prices?.[0];
    if (p && typeof p.price === "number" && p.price > 0 && !p.stale) {
      set실시간((앞) => 실시간합치기(앞, { sym, price: p.price, change: p.change, change_rate: p.change_rate }));
    }
  });
  useEffect(() => { on실시간?.(status === "connected"); }, [status, on실시간]);

  /* 실시간 값이 있으면 가격·등락만 덮어쓴다 — 다른 종목으로 옮기면 쓰지 않는다 */
  const 쓸실시간 = 실시간 && 실시간.sym === sym ? 실시간 : null;
  const price = 쓸실시간?.price ?? detail.price;
  const change = 쓸실시간?.change ?? detail.change;
  const changeRate = 쓸실시간?.change_rate ?? detail.change_rate;

  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { gain: upColor, loss: downColor } = usePnlColors(배색);
  const 돈 = { isKR, 원화로: showKRW, 환율: exchangeRate };
  const 등락색 = (r: number | null | undefined) => (보합인가(r) ? "text-text-muted" : (r ?? 0) > 0 ? upColor : downColor);
  const 부호 = (r: number | null | undefined) => (보합인가(r) ? "" : (r ?? 0) > 0 ? "+" : "");

  const showNxt = isKR && nxt?.available && nxt?.price != null;
  // 미국 프리마켓/애프터마켓 시세 (정규장 외 시간대에 marketState로 구분됨)
  const extHoursPrice = detail.market_state === "PRE" ? detail.pre_market_price : detail.market_state === "POST" ? detail.post_market_price : null;
  const extHoursChangeRate = detail.market_state === "PRE" ? detail.pre_market_change_rate : detail.post_market_change_rate;
  const extHoursLabel = detail.market_state === "PRE" ? "프리마켓" : "애프터마켓";
  const 시간외 = !isKR && extHoursPrice != null;

  /* 투자의견 요약(미국) — 탭과 같은 함수·같은 경계(utils/종목표기). 예전엔 글자는 3.5·2.5, 색은 4·3 에서 갈려
     3.5~4점 '매수' 가 노랑, 2.5~3점 '보유' 가 빨강이었고, 오름·내림 색 설정을 안 따랐고, 목표가는 늘 '$' 에 소수점을
     버렸다(점검) */
  const pt = 투자의견?.price_targets;
  const { 점수, 표수 } = 합의점수(투자의견?.consensus);
  const 의견이름 = 합의이름(점수);
  const 의견쪽 = 합의쪽(점수);
  const 의견색 = 의견쪽 == null ? "text-text-muted" : 의견쪽 > 0 ? upColor : 의견쪽 < 0 ? downColor : "text-text-primary";
  const 여력 = pt?.current && pt?.mean ? ((pt.mean - pt.current) / pt.current) * 100 : null;

  /* 아주 긴 가격은 글씨를 줄인다 — BRK-A 를 원화로 보면 ₩10억이 넘는다(14자). 휴대폰 폭에서 단추와 한 줄에 못 들어가
     단추가 잘리거나 밀려나지 않게 한다. 보통 가격(₩254,183·$183.42)은 그대로 */
  const 가격문자 = 가격글(price, 돈) ?? "—";
  const 가격글씨 = 가격문자.length > 13 ? { fontSize: "1.5rem" } : 가격문자.length > 10 ? { fontSize: "1.75rem" } : undefined;

  return (
    <div className="overflow-hidden">
      {/* 현재가 + 등락 */}
      {/* 첫 줄은 현재가와 그 바로 옆 등락, (미국 종목) 오른쪽 끝에 원화환산 단추. 둘째 줄은 NXT·시간외 시세와 시각.
          예전엔 등락이 둘째 줄 맨 앞에 있었다 — 사용자: "+1200(+0.67%) 이거 가격 옆에 나오도록 해줘". 가격 옆 자리가
          모자라면(휴대폰에서 원화로 본 긴 가격) 등락이 금액 / 등락률 두 줄로 접힐 뿐 가격 아래로 내려가지 않는다.
          원화환산 단추는 늘 첫 줄 오른쪽 끝 — 누르면 가격이 길어져도 단추가 가격 아래로 떨어지지 않는다(사용자:
          "원화환산 누르면 버튼이 종목 밑으로 내려가는 거 별로야"). 환율은 단추 밑에 늘 작게 적는다 */}
      <div className="px-1 pb-3 flex flex-col gap-2">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-baseline gap-x-2.5 min-w-0" data-testid="가격줄">
            <span className="font-mono font-bold text-text-primary num text-[2.125rem] leading-none whitespace-nowrap flex-shrink-0" style={가격글씨}>{가격문자}</span>
            <div className={`flex flex-wrap items-baseline gap-x-1.5 min-w-0 ${등락색(changeRate)}`} data-testid="등락">
              <span className="self-center flex-shrink-0">
                {보합인가(changeRate) ? <Minus size={13}/> : (changeRate ?? 0) > 0 ? <TrendingUp size={13}/> : <TrendingDown size={13}/>}
              </span>
              {change != null && change !== 0 && (
                /* 등락 금액 — 현재가와 같은 자릿수 규칙(원은 정수, 달러는 소수 둘째), 기호는 빼고 부호만 */
                <span className="text-base font-mono font-semibold num whitespace-nowrap">
                  {change > 0 ? "+" : "-"}{(가격글(Math.abs(change), 돈) ?? "").replace(/^[₩$]/, "")}
                </span>
              )}
              <span className="text-base font-mono num whitespace-nowrap">({부호(changeRate)}{(changeRate ?? 0).toFixed(2)}%)</span>
            </div>
          </div>
          {!isKR && (
            <div className="flex flex-col items-end gap-0.5 flex-shrink-0">
              <button
                aria-pressed={showKRW} onClick={() => setShowKRW((v) => !v)}
                className={`flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg border transition-all whitespace-nowrap ${
                  showKRW
                    ? "bg-accent-blue/20 border-accent-blue/50 text-accent-blue"
                    : "border-border text-text-muted hover:text-text-primary hover:border-accent-blue/40"
                }`}
                title={`1USD≈${exchangeRate.toLocaleString("ko-KR")}₩`}
              >
                ₩ 원화환산
              </button>
              <span className="text-2xs text-text-dim num whitespace-nowrap" data-testid="환율">
                1달러 ≈ {exchangeRate.toLocaleString("ko-KR")}원
              </span>
            </div>
          )}
        </div>
        <div className="flex items-center gap-x-3 gap-y-1.5 flex-wrap">
          {showNxt && (
            <div className="flex items-center gap-1.5 px-2 py-1 rounded-lg border border-border bg-bg-elevated" title="대체거래소(넥스트레이드) 시세">
              <span className="text-xs font-bold px-1 py-0.5 rounded bg-accent-purple/15 text-accent-purple leading-none">NXT</span>
              <span className="text-base font-mono font-semibold text-text-primary num">{가격글(nxt!.price, 돈)}</span>
              <span className={`text-xs font-mono num ${등락색(nxt!.change_rate)}`}>
                ({부호(nxt!.change_rate)}{(nxt!.change_rate ?? 0).toFixed(2)}%)
              </span>
            </div>
          )}
          {시간외 && (
            <div className="flex items-center gap-1.5 px-2 py-1 rounded-lg border border-border bg-bg-elevated" title={`${extHoursLabel} 시세`}>
              <span className="text-xs font-bold px-1 py-0.5 rounded bg-accent-purple/15 text-accent-purple leading-none">{extHoursLabel}</span>
              <span className="text-base font-mono font-semibold text-text-primary num">{가격글(extHoursPrice, 돈)}</span>
              <span className={`text-xs font-mono num ${등락색(extHoursChangeRate)}`}>
                ({부호(extHoursChangeRate)}{(extHoursChangeRate ?? 0).toFixed(2)}%)
              </span>
            </div>
          )}
          {/* 예전에는 조건 없이 초록 점이 계속 뛰었다. 휴장이든, 값이 몇 시간 멈췄든 화면은 똑같이 '살아 있음' 이었다.
              시각은 24시간 꼴(23:47:12) — '오후 11:47:12' 는 길어서, 시간외 상자가 있으면 시각이 혼자 셋째 줄로
              떨어졌다. 시간외 상자가 있으면 장 이름도 뺀다(상자가 이미 '애프터마켓' 이라고 적는다) */}
          <div className={`${showNxt || 시간외 ? "ml-auto " : ""}flex items-center gap-1.5`} aria-live="polite" data-testid="시각">
            <span className={`w-1.5 h-1.5 rounded-full ${
              장세션 === "regular" ? "bg-accent-green animate-pulse"
              : 장세션 === "closed" ? "bg-text-dim"
              : "bg-accent-yellow"}`}/>
            <span className="text-xs text-text-muted num whitespace-nowrap">
              {장세션 === "regular" || 시간외 ? "" : SESSION_LABEL[장세션] + " · "}
              {dataUpdatedAt ? new Date(dataUpdatedAt).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }) : ""}
            </span>
          </div>
        </div>
      </div>

      {/* 투자의견 요약 행 (미국 종목, 자료 있을 때만) */}
      {!isKR && (pt?.mean != null || 의견이름) && (
        <div className="border-t border-border px-4 py-2.5 flex flex-wrap items-center gap-3 bg-bg-secondary/50" data-testid="의견요약">
          <span className="text-xs text-text-muted font-semibold flex-shrink-0">투자의견</span>
          {의견이름 && <span className={`text-sm font-bold ${의견색}`}>{의견이름}</span>}
          {pt?.mean != null && (
            <span className="text-sm text-text-muted font-mono">
              목표가 <span className="text-text-primary font-semibold">{가격글(pt.mean, 돈)}</span>
            </span>
          )}
          {여력 != null && (
            <span className={`text-sm font-bold px-1.5 py-0.5 rounded bg-bg-elevated ${여력 >= 0 ? upColor : downColor}`}>
              {여력 >= 0 ? "+" : ""}{여력.toFixed(1)}%
            </span>
          )}
          {표수 > 0 && <span className="text-xs text-text-muted ml-auto">{표수}명</span>}
        </div>
      )}
    </div>
  );
}

/* 화면 본체가 다시 그려져도 받는 값이 같으면 건너뛴다 — 시세가 들어올 때 이 줄만 다시 그린다 */
export default memo(가격머리);
