/** 종목 상세의 머리 — 이름과 단추(관심종목·알림·담기·공유), 그 아래 배지 줄(종목코드·시장·업종·내 보유). */
import { useState, useCallback } from "react";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { Star, Wallet, Share2, Check } from "lucide-react";
import AlertButton from "./AlertButton";
import { 관심폴더메뉴 } from "@/components/watchlist/WatchlistStar";
import { BackButton } from "@/components/ui/BackButton";
import { useNavigate } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import type { Market, StockDetail as 종목상세 } from "@/types";
import { use관심담기 } from "@/hooks/stock/useWatchlistToggle";
import { use내보유 } from "@/hooks/stock/useMyHolding";
import type { 탭id } from "@/hooks/stock/useStockTabs";

export function 종목머리({ m, sym, d, 이름, isETF, mainTab, 담기열기 }: {
  m: Market;
  sym: string;
  d: 종목상세 | undefined;
  이름: string;
  isETF: boolean;
  mainTab: 탭id;
  담기열기: () => void;
}) {
  const navigate = useNavigate();
  const { isLoggedIn } = useAuthStore();
  const isKR = m === "KR";
  const {
    inWatchlist, watchlistItemId, watchlistMsg, watchlistFolders, folderMenuOpen, setFolderMenuOpen, folderMenuRef,
    addMutation, removeMutation,
  } = use관심담기(m, sym, d?.name);
  const 내보유 = use내보유(m, sym);
  const [배지줄, 배지줄흐림] = use끝흐림<HTMLDivElement>();
  const [복사됨, set복사됨] = useState(false);

  /* 지금 보고 있는 탭까지 주소에 남긴다 — 받은 사람이 같은 화면을 연다 */
  const 공유하기 = useCallback(async () => {
    const 주소 = `${window.location.origin}/stocks/${m}/${encodeURIComponent(sym)}`
      + (mainTab === "chart" ? "" : `?tab=${mainTab}`);
    try {
      await navigator.clipboard.writeText(주소);
      set복사됨(true);
      setTimeout(() => set복사됨(false), 2000);
    } catch {
      /* 클립보드를 막아 둔 환경이 있다. 실패해도 화면을 방해하지 않는다 */
    }
  }, [m, sym, mainTab]);
  /* 해외 종목은 이름이 한글이라(사용자: "해외종목들 회사이름 모두 한국어로") 그 아래에 티커와 영문 이름을 작게 —
     같은 한글 이름의 다른 종목(보통주·우선주)과 가르고, 영문으로 찾던 사람도 알아보게 */
  const 영문이름 = !isKR && d?.name_en && d.name_en !== 이름 ? d.name_en : null;

  return (
    <div className="flex flex-col gap-2">
      {/* 머리 — 휴대폰에서는 두 줄: 위에 뒤로·단추, 아래에 이름(한 줄 전체). 넓은 화면은 한 줄(뒤로·이름·단추).
          예전엔 휴대폰에서도 한 줄이라 단추 넷(44px 정사각)이 이름 자리를 반 가까이 먹어, 짧은 이름도 낱말 중간에서
          꺾였다(320px: '삼성전|자'). 칸 차례(뒤로 → 이름 → 단추)는 그대로라 화면 읽기 순서도 같다 */}
      <div className="grid grid-cols-[auto_minmax(0,1fr)] sm:grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2" data-testid="종목머리">
          {/* 앱 안에서 들어온 기록이 없으면(주소로 바로 열었으면) 첫 화면으로 — 예전엔 눌러도 앱을 벗어났다 */}
          <BackButton className="mt-0.5 col-start-1 row-start-1" />
          <div className="min-w-0 col-span-2 row-start-2 sm:col-span-1 sm:col-start-2 sm:row-start-1">
            {/* 긴 이름(미국 종목 'Berkshire Hathaway Inc. Class B')이 한 줄에서 잘려 무슨 종목인지 몰랐다 — 두 줄까지 */}
            {/* 띄어쓰기 없는 긴 한글 이름(크라우드스트라이크)은 낱말 안에서도 꺾는다 — 폰에서 끝이 잘려 보였다 */}
            <h1 className="text-2xl font-bold text-text-primary leading-tight line-clamp-2 break-keep [overflow-wrap:anywhere]" title={이름}>
              {이름}
            </h1>
            {/* 해외 종목은 한글 이름 아래 영문 이름 — 티커는 아래 줄(시장 배지 옆)에 이미 있다 */}
            {영문이름 && (
              <p className="mt-0.5 text-xs text-text-muted truncate" title={영문이름}>{영문이름}</p>
            )}
          </div>
        <div className="col-start-2 row-start-1 justify-self-end sm:col-start-3 flex flex-col items-end gap-1 relative" ref={folderMenuRef}>
          {/* 세 버튼을 한 줄에 눕힌다 — 좁은 화면에서는 관심종목 버튼의 글자를 숨겨 아이콘만(44×44) */}
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => {
                if (!isLoggedIn) {
                  navigate("/login");
                  return;
                }
                if (inWatchlist && watchlistItemId) {
                  removeMutation.mutate(watchlistItemId);
                } else if (!inWatchlist && !addMutation.isPending) {
                  setFolderMenuOpen((v) => !v);
                }
              }}
              disabled={addMutation.isPending || removeMutation.isPending}
              aria-label={inWatchlist ? "관심종목에서 빼기" : "관심종목에 넣기"}
              aria-pressed={inWatchlist}
              className={`flex items-center justify-center gap-1.5 w-11 h-11 sm:w-auto sm:h-auto sm:px-3 sm:py-2 rounded-xl border text-base font-medium transition-all ${
                inWatchlist
                  ? "border-accent-yellow/50 bg-accent-yellow/10 text-accent-yellow hover:bg-accent-red/10 hover:border-accent-red/50 hover:text-accent-red"
                  : "border-border text-text-muted hover:border-accent-yellow/60 hover:text-accent-yellow"
              }`}
            >
              <Star size={16} className="sm:hidden" fill={inWatchlist ? "currentColor" : "none"}/>
              <Star size={14} className="hidden sm:block" fill={inWatchlist ? "currentColor" : "none"}/>
              <span className="hidden sm:inline">
                {addMutation.isPending ? "추가 중..." : removeMutation.isPending ? "제거 중..." : inWatchlist ? "관심종목" : "추가"}
              </span>
            </button>

            {/* 가격 알림 — '이 값이 되면 알려 달라'. 관심종목(보고 싶다)과 하는 일이 다르다 */}
            <AlertButton
              market={m} symbol={sym} name={d?.name}
              price={d?.price} isLoggedIn={isLoggedIn}
            />

            {/* 담기 — 관심종목(보고 싶다)과 보유(샀다)는 다른 일이다 */}
            <button
              aria-label="보유종목에 담기"
              title="보유종목에 담기"
              onClick={() => { if (!isLoggedIn) { navigate("/login"); return; } 담기열기(); }}
              className="flex items-center justify-center w-11 h-11 rounded-xl border border-border text-text-muted hover:border-accent-green/60 hover:text-accent-green transition-all"
            >
              <Wallet size={16}/>
            </button>

            {/* 공유 — 지금 보고 있는 탭까지 주소에 남겨, 받은 사람이 같은 화면을 연다 */}
            <button
              aria-label={복사됨 ? "주소 복사됨" : "주소 복사"}
              title="주소 복사"
              onClick={공유하기}
              className="flex items-center justify-center w-11 h-11 rounded-xl border border-border text-text-muted hover:border-accent-blue/60 hover:text-accent-blue transition-all"
            >
              {복사됨 ? <Check size={16} className="text-accent-green"/> : <Share2 size={16}/>}
            </button>
          </div>

          {watchlistMsg && (
            <span role="status" className="text-xs text-text-muted animate-fade-in">{watchlistMsg}</span>
          )}
          {/* 폴더 목록은 스크리닝 표의 별과 같은 부품이다 */}
          {folderMenuOpen && !inWatchlist && (
            <div className="absolute top-full mt-1 right-0 z-20">
              <관심폴더메뉴 폴더들={watchlistFolders}
                고르기={(폴더) => { addMutation.mutate(폴더); setFolderMenuOpen(false); }} />
            </div>
          )}
        </div>
      </div>

      {/* 배지는 이름·버튼 줄 아래에 따로 둔다 — 넘치면 가로로 민다 */}
      <div ref={배지줄} className={`flex items-center gap-2 overflow-x-auto scrollbar-hide ${배지줄흐림}`}>
        <span className="text-base font-mono text-text-muted flex-shrink-0">{sym.replace(".KS", "").replace(".KQ", "")}</span>
        <span className={`text-xs px-1.5 py-0.5 rounded border font-bold flex-shrink-0 whitespace-nowrap ${
          isETF ? "border-accent-purple/50 text-accent-purple bg-accent-purple/10"
          : isKR ? "border-accent-blue/50 text-accent-blue bg-accent-blue/10"
          : "border-accent-green/50 text-accent-green bg-accent-green/10"}`}>
          {isETF ? "ETF" : (isKR ? (d?.market ?? "KR") : m)}
        </span>
        {d?.sector && <span className="text-xs px-1.5 py-0.5 rounded bg-bg-elevated border border-border text-text-muted flex-shrink-0 whitespace-nowrap">{d.sector}</span>}
        {내보유 && (
          <span className="text-xs px-1.5 py-0.5 rounded bg-accent-green/10 border border-accent-green/30 text-accent-green font-semibold flex-shrink-0 whitespace-nowrap">
            보유 {내보유.수량.toLocaleString("ko-KR")}주
            {/* 시장이 아니라 담을 때 고른 통화를 따른다. 계좌마다 통화가 다르면 평단을 안 적는다 */}
            {내보유.평단 != null && 내보유.통화 && (
              <> · 평단 {내보유.통화 === "KRW"
                ? `₩${Math.round(내보유.평단).toLocaleString("ko-KR")}`
                : `$${내보유.평단.toFixed(2)}`}</>
            )}
          </span>
        )}
      </div>
    </div>
  );
}
