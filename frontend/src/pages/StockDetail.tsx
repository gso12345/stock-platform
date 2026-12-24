import { useState, useEffect, lazy, Suspense } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { useAuthStore } from "@/store/authStore";
import type { Market } from "@/types";
import { addRecentlyViewed } from "@/utils/recentlyViewed";
import { BackButton } from "@/components/ui/BackButton";
import { 못불러옴 } from "@/components/ui";
import ChartTab from "@/components/stock/ChartTab";
import { use차트높이 } from "@/hooks/useChartHeight";
import 가격머리 from "@/components/stock/PriceHeader";
import 탭경계 from "@/components/stock/TabErrorBoundary";
import { 종목꼴 } from "@/utils/stockPath";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { use종목자료 } from "@/hooks/stock/useStockData";
import { use기본지표 } from "@/hooks/stock/useBasicMetrics";
import { use원화보기 } from "@/hooks/stock/useWonView";
import { use종목탭 } from "@/hooks/stock/useStockTabs";
import { 종목머리 } from "@/components/stock/StockHeader";
import { 통계기다리기, 종목통계 } from "@/components/stock/StockStats";
import { 기업정보 } from "@/components/stock/CompanyInfo";

/* 종목 기호의 꼴 — 서버(_공용._SYMBOL_PATTERN)와 같다. 여기서도 내보낸다(예전부터 이 파일에서 가져다 쓰는 곳이 있다) */
export { 종목꼴 };

/* ── 탭은 필요할 때 받는다 ──
   종목 상세는 차트 탭으로 열린다. 나머지 탭(재무·투자의견·퀀트·일별·뉴스·수급·커뮤니티·보유비중)과 담기 창까지
   처음부터 같이 받았다(점검: 종목 상세 묶음의 절반 남짓). 누를 때 받고, 받는 동안은 카드 자리를 잡아 둔다 */
const 재무제표탭 = lazy(() => import("@/components/stock/FinancialTabContainer"));
const 투자의견탭 = lazy(() => import("@/components/stock/AnalystTabContainer"));
const QuantTab = lazy(() => import("@/components/stock/QuantTab"));
const DailyTab = lazy(() => import("@/components/stock/DailyTab"));
const NewsTab = lazy(() => import("@/components/stock/NewsTab"));
const SupplyDemandTab = lazy(() => import("@/components/stock/SupplyDemandTab"));
const CommunityTab = lazy(() => import("@/components/community/CommunityTab"));
const EtfHoldingsTab = lazy(() => import("@/components/stock/EtfHoldingsTab").then((m) => ({ default: m.EtfHoldingsTab })));
const 이종목대가 = lazy(() => import("@/components/gurus/StockGuruHolders"));
const AddToPortfolioModal = lazy(() => import("@/components/watchlist/WatchlistModals").then((m) => ({ default: m.AddToPortfolioModal })));

/* 탭을 받아오는 잠깐. 카드 자리를 미리 잡아 둬야 표가 뜰 때 화면이 밀리지 않는다 */
function 탭기다리기() {
  return (
    <div className="flex flex-col gap-3" role="status" aria-label="탭 불러오는 중">
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="bg-bg-card border border-border rounded-xl p-4 animate-pulse flex flex-col gap-3">
          <div className="h-3 w-28 rounded bg-bg-elevated" />
          <div className="h-24 rounded bg-bg-elevated" />
        </div>
      ))}
    </div>
  );
}

export default function StockDetail() {
  const { market, symbol: rawSymbol } = useParams<{ market: string; symbol: string }>();
  /* 옆으로 넘치는 줄 — 더 있는 쪽 끝을 흐린다(hooks/useEdgeFade). 탭이 화면 끝에서 뚝 잘려 옆에 더 있는지 몰랐다 */
  const [탭줄, 탭줄흐림] = use끝흐림<HTMLDivElement>();
  const navigate = useNavigate();

  const m = (market?.toUpperCase() || "US") as Market;
  /* 주소의 기호는 라우터가 이미 한 번 풀어 준다(useParams). 예전엔 여기서 한 번 더 풀어서(decodeURIComponent)
     '%25' 같은 기호가 두 번 풀려 다른 종목이 되거나, 깨진 % 에서 던졌다(점검). 풀지 않고 꼴만 본다 —
     서버와 같은 꼴(글자·숫자로 시작, 글자·숫자·점·하이픈, 20자까지)이 아니면 API 를 부르지 않는다 */
  const sym = (rawSymbol ?? "").trim().toUpperCase();
  const 올바른종목 = 종목꼴.test(sym) && ["KR", "US", "ETF"].includes(m);
  const isKR = m === "KR";
  const { isLoggedIn } = useAuthStore();
  const [isMobile, setIsMobile] = useState(typeof window !== "undefined" && window.innerWidth < 640);

  /** 차트를 얼마나 높게 그릴까 — 창 높이의 절반쯤을 쓰되 360~640 안에 가둔다. 폰은 주소창이 숨고 나와도
   *  그대로(use차트높이 — 지수 상세와 같은 규칙) */
  const 차트높이 = use차트높이();
  /* 차트 탭이 분봉 캔들을 보는 중인가(그동안은 그 질의가 시세를 실어 온다)·실시간 시세가 붙어 있나 —
     둘 다 상세를 얼마나 자주 물을지 정한다(아래 detail주기) */
  const [분봉보는중, set분봉보는중] = useState(false);
  const [실시간연결, set실시간연결] = useState(false);
  const [회사정보펼침, set회사정보펼침] = useState(false);

  useEffect(() => {
    const h = () => setIsMobile(window.innerWidth < 640);
    window.addEventListener("resize", h);
    return () => window.removeEventListener("resize", h);
  }, []);

  const {
    장세션, 시세주기, detail, loadingDetail, detailError, refetchDetail, dataUpdatedAt, d, nxtData, isETF, analystData,
  } = use종목자료(m, sym, 올바른종목, 분봉보는중, 실시간연결);

  const { 기본, 지표오는중 } = use기본지표(m, sym, 올바른종목, detail, isETF);

  const { showKRW, setShowKRW, exchangeRate, 돈 } = use원화보기(isKR);

  const { mainTab, setMainTab, prefetchSecondaryData, 탭목록 } = use종목탭(m, sym, 올바른종목, isETF);

  useEffect(() => {
    if (d?.name) addRecentlyViewed(sym, m, d.name);
  }, [sym, m, d?.name]);

  const [담기열림, set담기열림] = useState(false);

  const 이름 = d?.name && d.name !== sym ? d.name : sym.replace(".KS", "").replace(".KQ", "");
  /* 브라우저 탭 제목 — '엔비디아 (NVDA) — StockPlatform'. 이름을 받기 전엔 기호만 */
  const 탭기호 = sym.replace(".KS", "").replace(".KQ", "");
  use문서제목(올바른종목 ? (이름 && 이름 !== 탭기호 ? `${이름} (${탭기호})` : 탭기호) : null);

  if (!올바른종목) {
    /* 주소의 종목 기호가 꼴에 안 맞는다 — API 를 부르지 않고 여기서 멈춘다 */
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-4 text-center">
        <p className="text-text-primary font-semibold">종목 주소가 올바르지 않아요</p>
        <button onClick={() => navigate("/", { replace: true })}
          className="px-4 py-2 bg-accent-blue text-white text-sm font-semibold rounded-lg">홈으로</button>
      </div>
    );
  }

  if (detailError && !detail) {
    return (
      <div className="flex flex-col gap-4">
        <BackButton />
        <못불러옴 사유={detailError} 다시={() => refetchDetail()} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4 fade-in">
      {/* 헤더 */}
      <종목머리 m={m} sym={sym} d={d} 이름={이름} isETF={isETF} mainTab={mainTab} 담기열기={() => set담기열림(true)} />

      {/* 현재가 — 실시간 시세는 가격머리가 받는다(시세가 들어오면 이 줄만 다시 그린다) */}
      {d ? (
        <가격머리 market={m} sym={sym} isKR={isKR} detail={d}
          showKRW={showKRW} setShowKRW={setShowKRW} exchangeRate={exchangeRate}
          nxt={nxtData} 장세션={장세션} dataUpdatedAt={dataUpdatedAt}
          투자의견={!isKR ? analystData : null} on실시간={set실시간연결} />
      ) : loadingDetail ? (
        <div className="overflow-hidden">
          <div className="px-1 pb-3 flex flex-col gap-2">
            <span className="text-[2.125rem] leading-none font-mono font-bold text-text-dim">—</span>
            <div className="flex items-center gap-3 h-6">
              <span className="h-4 w-28 rounded bg-bg-elevated"/>
              <span role="status" aria-label="시세 불러오는 중" className="ml-auto w-4 h-4 border-2 border-accent-blue border-t-transparent rounded-full animate-spin"/>
            </div>
          </div>
          {/* 뼈대는 실제로 그려질 모양과 같아야 한다. 지표는 이제 차트 아래 '통계' 로 내려갔으므로 여기서는 가격만
              자리를 잡는다 — 가격 머리처럼 두 줄(현재가 / 등락·시간) */}
        </div>
      ) : null}

      {/* 탭 네비게이션 — 한 줄 + 가로 스크롤 */}
      <div ref={탭줄} role="tablist" aria-label="종목 정보"
           className={`flex border-b border-border bg-bg-card rounded-t-xl overflow-x-auto scrollbar-hide ${탭줄흐림}`}>
        {탭목록.map(({ id, Icon, label }, i) => (
          <button key={id} role="tab" id={`종목탭-${id}`} aria-selected={mainTab === id} aria-controls="종목탭내용"
            /* 숫자키 단축키와 같은 순서다 — 눌러 보기 전에 알 수 있게 적어 둔다 */
            title={`${label} (${i + 1})`}
            onClick={() => { setMainTab(id); prefetchSecondaryData(id); }}
            className={`flex items-center gap-1.5 px-4 py-3 text-sm font-semibold transition-all border-b-2 -mb-px whitespace-nowrap flex-shrink-0 ${
              mainTab === id
                ? "border-accent-blue text-accent-blue bg-accent-blue/5"
                : "border-transparent text-text-muted hover:text-text-primary hover:bg-bg-elevated"
            }`}
          >
            <Icon size={13}/>{label}
          </button>
        ))}
      </div>

      <div role="tabpanel" id="종목탭내용" aria-labelledby={`종목탭-${mainTab}`} className="flex flex-col gap-4">
        <탭경계 열쇠={`${m}:${sym}:${mainTab}`}>
          <Suspense fallback={<탭기다리기 />}>
            {/* ── 차트 탭 — 기본은 '흐름', '자세히' 를 누르면 캔들(기억한다) ── */}
            {mainTab === "chart" && (
              <ChartTab key={`${m}:${sym}`} market={m} symbol={sym} isKR={isKR} 이름={이름}
                        차트높이={차트높이} 시세주기={시세주기} 전일종가={d?.prev_close}
                        통화={isKR || showKRW ? "KRW" : "USD"} 환율={!isKR && showKRW ? exchangeRate : undefined}
                        on분봉={set분봉보는중} />
            )}

            {mainTab === "financial" && (
              <재무제표탭 market={m} symbol={sym} isKR={isKR} isMobile={isMobile} d={d}
                         showKRW={showKRW} setShowKRW={setShowKRW} exchangeRate={exchangeRate} />
            )}

            {/* 퀀트점수 탭 — 그리기는 QuantScoreView, 받기·다시 묻기·기준 수정은 QuantTab */}
            {mainTab === "quant" && !isETF && <QuantTab market={m} symbol={sym} isLoggedIn={isLoggedIn} />}

            {mainTab === "analyst" && (
              <투자의견탭 market={m} symbol={sym} isKR={isKR} isMobile={isMobile}
                         showKRW={showKRW} setShowKRW={setShowKRW} exchangeRate={exchangeRate} />
            )}

            {mainTab === "news" && <NewsTab market={m} symbol={sym} isKR={isKR} isETF={isETF} 돈={돈} />}

            {mainTab === "daily" && <DailyTab market={m} symbol={sym} isKR={isKR} 돈={돈} />}

            {/* 수급 탭 — 국내 종목만(서버가 KR 로 박아 두었다) */}
            {mainTab === "supply" && isKR && <SupplyDemandTab symbol={sym} isMobile={isMobile} />}

            {/* 보유비중 탭 — ETF 전용 */}
            {mainTab === "holdings" && isETF && <EtfHoldingsTab symbol={sym} market={m} />}
            {/* 이 ETF 를 가진 투자 대가(13F) — 종목은 투자의견 탭에 있는데 ETF 는 그 탭이 없다. 아무도 없으면 안 그린다 */}
            {mainTab === "holdings" && isETF && !isKR && <이종목대가 symbol={sym} />}

            {mainTab === "community" && <CommunityTab market={m} symbol={sym} />}
          </Suspense>
        </탭경계>

        {/* 통계 한눈에 보기 — 차트 아래(가격 → 차트 → 통계). 칸선은 긋지 않는다 — 선을 그으면 표가 되고, 표는 앱이
            아니라 스프레드시트로 읽힌다. 상세를 받는 동안에도 이 자리가 보여야 한다 — 예전에는 d 가 올 때까지 통계
            묶음이 통째로 없어서, 아래에 숫자가 더 온다는 것을 알 방법이 없었다 */}
        {mainTab === "chart" && !d && loadingDetail && (
          <통계기다리기 />
        )}

        {mainTab === "chart" && d && (
          <종목통계 d={d} 기본={기본} 지표오는중={지표오는중} isKR={isKR} 돈={돈} />
        )}

        {/* 기업 정보 — 차트 탭에서만(다른 탭 아래에 늘 붙어 있어 탭의 내용으로 읽혔다). 긴 소개는 접어 두고 '더보기' */}
        {mainTab === "chart" && d && (d.industry || d.description) && (
          <기업정보 d={d} 펼침={회사정보펼침} set펼침={set회사정보펼침} />
        )}

      </div>

      {/* 담기 창 — 관심종목 화면이 쓰는 것을 그대로 쓴다(필요할 때 받는다) */}
      {담기열림 && (
        <Suspense fallback={null}>
          <AddToPortfolioModal
            item={{ symbol: sym, market: m, name: d?.name ?? sym }}
            currentPrice={d?.price}
            onClose={() => set담기열림(false)}
          />
        </Suspense>
      )}
    </div>
  );
}
