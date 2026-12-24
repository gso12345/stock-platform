import { useState, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { Card, Tabs, UnderlineTabs } from "@/components/ui";
import { ASSET_PAGE_TABS } from "@/constants/tabs";
import { TrendingUp } from "lucide-react";
import { useAuthStore } from "@/store/authStore";
import { useExchangeRate, useExchangeRateChange } from "@/hooks/useExchangeRate";
import { type AssetClass, resolveAssetClass } from "@/utils/assetClass";
import type { EnrichedItem } from "@/types/portfolio";
import AssetHistory from "@/components/portfolio/AssetHistory";
import DividendCalendar from "@/components/portfolio/DividendCalendar";
import 수익기여 from "@/components/portfolio/ProfitContribution";
import 보유뉴스 from "@/components/portfolio/HoldingNews";
import { use미리보기흐름, use미리보기배당, use미리보기뉴스 } from "@/hooks/portfolio/usePortfolioPreview";
import { PortfolioModal } from "@/components/portfolio/HoldingModal";
import { ConfirmDeleteModal, PortfolioManagerModal } from "@/components/portfolio/PortfolioModals";
import TradeModal from "@/components/portfolio/TradeModal";
import TradeHistory from "@/components/portfolio/TradeHistory";
import { type SortField } from "@/components/portfolio/HoldingRow";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { use포트폴리오들 } from "@/hooks/portfolio/usePortfolioGroups";
import { use포트폴리오순서 } from "@/hooks/portfolio/usePortfolioReorder";
import { use보유고치기 } from "@/hooks/portfolio/useHoldingEdits";
import { use보유현황 } from "@/hooks/portfolio/useHoldingValues";
import { use탭미리받기 } from "@/hooks/portfolio/usePrefetchPortfolioTabs";
import { use예시보유 } from "@/hooks/portfolio/usePreviewHoldings";
import { use보유배당 } from "@/hooks/portfolio/useHoldingDividends";
import { 포트폴리오칩줄 } from "@/components/portfolio/PortfolioBar";
import { 미리보기알림, 자산머리 } from "@/components/portfolio/PortfolioHeader";
import { 요약뼈대, 요약카드 } from "@/components/portfolio/SummaryCard";
import { 비중탭 } from "@/components/portfolio/WeightsTab";
import { 보유종목 } from "@/components/portfolio/HoldingsTable";
import { 합계내기, 정렬하기 } from "@/components/portfolio/holdingsSummary";


/* ── 내 자산 안 탭 ────────────────────────────────────────
 *
 * 예전에는 전부 세로로 쌓여 있었다 — 요약 → 자산 흐름 그래프 → 배당
 * 달력 → 구성 차트 → 자산유형 필터 → 그제서야 보유 종목. 휴대폰에서
 * **내 종목을 보려면 화면을 네다섯 번 넘겨야** 했다. 정작 이 화면을
 * 여는 가장 흔한 이유가 그 목록인데.
 *
 * 눈에 안 보이는 값도 컸다. 자산 흐름과 배당 달력이 화면이 뜨자마자
 * /portfolio/history 와 /portfolio/dividends 를 부른다. 즉 **보유
 * 종목이 보이기 전에 요청 두 개를 더 기다리는** 구조였다 —
 * Render 무료 등급은 0.15 CPU 다.
 *
 * 탭으로 나누면 둘 다 풀린다. 안 연 탭은 mount 되지 않으므로 그 탭의
 * 요청도 안 나간다. recharts(gzip 132KB)도 '비중' 을 열 때만 받는다.
 *
 * 총 평가금액은 탭 위에 남긴다 — 어느 탭에 있든 '지금 얼마인가' 는
 * 늘 보여야 한다. 참고한 자산 앱들도 그 배치다.
 */
type 자산탭 = "자산" | "추이" | "배당" | "비중" | "뉴스" | "매매";

/** 화면 안 탭 다섯.
 *
 *  한때 추이·배당·뉴스는 로그인해야만 보였다. 기록도 배당도 '내 것' 이
 *  있어야 나오는 값이라, 안 그러면 늘 "아직 없어요" 만 보였기 때문이다.
 *
 *  그런데 그러면 **이 화면이 무엇을 할 수 있는지**가 가입 전에는 안
 *  보인다 — 자산 흐름 그래프도, 배당 달력도, 종목 뉴스도 이 앱을 쓸
 *  이유 그 자체인데 존재조차 모르게 된다.
 *
 *  그래서 다섯 탭을 다 열고, 로그인 전에는 예시로 채운다. 예시는
 *  서버를 안 부르고(constants/portfolioPreview) 탭마다 '예시' 라고
 *  적는다. */
/* '매매' — 사고판 기록·실현 손익·해외주식 양도세 어림. 맨 뒤에 둔다(매일 보는 것이 아니다) */
const 모든탭: 자산탭[] = ["자산", "추이", "배당", "비중", "뉴스", "매매"];


/* ── Main Page ──────────────────────────────────────────── */
export default function Portfolio() {
  use문서제목("내 자산");
  const navigate = useNavigate();
  /** 사고팔기 창을 연 보유 */
  const [tradeTarget,     setTradeTarget]     = useState<EnrichedItem | null>(null);
  const [viewMode,        setViewMode]        = useState<"table" | "card">(
    () => (typeof window !== "undefined" && window.innerWidth < 640) ? "card" : "table"
  );
  const [currencyMode,    setCurrencyMode]    = useState<"krw" | "native">("krw"); // 해외종목 원화/외화 표시 모드
  const [assetFilterTab,  setAssetFilterTab]  = useState<AssetClass | "전체">("전체");
  const [속탭,            set속탭]            = useState<자산탭>("자산");

  const { isLoggedIn } = useAuthStore();
  const [sortField, setSortField] = useState<SortField | null>(null);
  const [sortDir,   setSortDir]   = useState<"asc" | "desc">("desc");

  const toggleSort = (field: SortField) => {
    if (sortField === field) setSortDir((d) => d === "desc" ? "asc" : "desc");
    else { setSortField(field); setSortDir("desc"); }
  };

  const 묶음 = use포트폴리오들(isLoggedIn);
  const {
    portfolios, selectedPortfolioId, setSelectedPortfolioId, isAllView, 고른하나, excludedPortfolioIds, toggleExcludedPortfolio,
    createPortfolioMutation, renamePortfolioMutation, deletePortfolioTarget, setDeletePortfolioTarget, deletePortfolioMutation,
    handleConfirmDeletePortfolio,
  } = 묶음;
  const [showPortfolioManager, setShowPortfolioManager] = useState(false);

  const 순서 = use포트폴리오순서(portfolios, setSelectedPortfolioId);

  const 고치기 = use보유고치기(고른하나);
  const {
    modalOpen, setModalOpen, editItem, setEditItem, deleteTarget, setDeleteTarget, modalError, setModalError,
    addMutation, editMutation, deleteMutation, handleAdd, handleEdit, handleConfirmDelete,
  } = 고치기;

  /* ── 환율 — 공용 훅 (전용 엔드포인트 우선, 실패 시 금리 목록 폴백) ── */
  const exchangeRate = useExchangeRate();
  /* 환율이 오늘 얼마나 움직였나 — 해외 종목의 원화 평가금액은 주가와
     환율 둘이 같이 정한다. 예전에는 주가만 봤다(utils/holdings 주석) */
  const 환율등락 = useExchangeRateChange();

  /* 이 화면은 항상 '내 자산' 쪽이고, '관심종목'은 누르면 다른 페이지로
     넘어간다. 그래서 고를 상태가 따로 없다 */
  const handleTabChange = (tab: string) => {
    if (tab === "watchlist") navigate("/watchlist");
  };

  const 현황 = use보유현황(isLoggedIn, 묶음, exchangeRate, 환율등락);
  const { items, enriched, itemsLoading, pricesLoading, isLoading, 시세전부실패 } = 현황;

  use탭미리받기(isLoggedIn && items.length > 0, 고른하나);

  const { previewLoaded, previewEnrichedLive } = use예시보유(isLoggedIn, exchangeRate, 환율등락);

  const 보일탭들 = useMemo(() => 모든탭.map((t) => ({ id: t, label: t })), []);

  /* ── 미리보기 vs 실데이터 ── */
  const allDisplayEnriched = useMemo(
    () => 정렬하기(isLoggedIn ? enriched : previewEnrichedLive, sortField, sortDir),
    [isLoggedIn, enriched, previewEnrichedLive, sortField, sortDir],
  );
  const displayEnriched = useMemo(
    () => assetFilterTab === "전체"
      ? allDisplayEnriched
      : allDisplayEnriched.filter((e) => resolveAssetClass(e) === assetFilterTab),
    [allDisplayEnriched, assetFilterTab],
  );

  const { 보유몫들, 배당정보 } = use보유배당(isLoggedIn && items.length > 0, 고른하나, allDisplayEnriched);

  /* ── 로그인 전 미리보기 ──
     보유 수량만 예시고, 시세·시세이력·배당·뉴스는 **실제 값**이다.
     지어낸 값을 진짜처럼 보여 주면 화면이 무엇을 할 수 있는지 알리려다
     거짓말을 하는 셈이 된다(hooks/portfolio/usePortfolioPreview 주석 참고).

     탭을 눌렀을 때만 받는다 — 안 그러면 로그인 안 한 방문자 때문에
     0.15 CPU 서버가 느려진다. */
  const 미리보기중 = !isLoggedIn;
  const 예시흐름 = use미리보기흐름(allDisplayEnriched, exchangeRate, 미리보기중 && 속탭 === "추이");
  const 예시배당 = use미리보기배당(allDisplayEnriched, 미리보기중 && 속탭 === "배당");
  const 예시뉴스 = use미리보기뉴스(allDisplayEnriched, 미리보기중 && 속탭 === "뉴스");

  /** 전체 합계 — 자산유형 탭과 상관없이 센다(추이 그래프의 오늘 점) */
  const summary = useMemo(() => 합계내기(enriched), [enriched]);
  /* 자산유형 탭을 고르면 합계도 그 유형만 센다 — '국내주식'을 누르면
     국내주식 합계, '채권'을 누르면 채권 합계. '전체'일 때만 통째로 센다.

     미리보기도 로그인했을 때와 같은 방법으로 센다. 예전에는 미리보기의
     오늘 등락만 0 으로 눌러 뒀는데, 시세는 실제로 받아 오므로 그럴 이유가
     없었다. 그 탓에 로그인해야 비로소 '오늘' 칸이 살아나는 화면이 됐다. */
  const displaySummary = useMemo(() => 합계내기(displayEnriched), [displayEnriched]);

  // 로그인/비로그인 모두 현재가를 다 불러오기 전까지 추정치를 보여주지 않음
  // 구성 차트는 자산유형 필터와 무관하게 전체 보유종목 기준으로 항상 표시
  const hasDisplay      = allDisplayEnriched.length > 0 && (isLoggedIn ? !isLoading : previewLoaded);

  return (
    <div className="flex flex-col gap-4 fade-in pb-20">

      {/* ── 상단 탭 ── */}
      <UnderlineTabs
        ariaLabel="자산 화면"
        tabs={ASSET_PAGE_TABS}
        active="portfolio"
        onChange={handleTabChange}
      />

      {/* ── 포트폴리오 칩 ──
          위의 화면 탭(내 자산 | 관심종목)과 같은 상자 탭이라 두 줄이 똑같아 보였다 — 칩으로 한 단계 내린다
          (관심종목 폴더·공모주 증권사 칩과 같은 모양). 끝의 '관리' 하나가 예전의 '포트폴리오 선택'(전체에 넣을
          것 고르기)과 '포트폴리오 관리'(이름·순서·추가·삭제)를 함께 맡는다. 로그인 전에도 같은 모양으로 둔다 —
          관리를 누르면 로그인으로 보낸다 */}
      <포트폴리오칩줄
        isLoggedIn={isLoggedIn} 묶음={묶음} 순서={순서} 종목수={displayEnriched.length}
        관리열기={() => setShowPortfolioManager(true)} />

      {/* ── 로그인 배너 (미리보기 모드) ── */}
      {!isLoggedIn && (
        <미리보기알림 />
      )}

      {/* ── 헤더 ── */}
      {/* 좁은 화면에서는 제목과 버튼을 세로로 쌓는다.
          한 줄에 나란히 두면 버튼 개수(포트폴리오 수에 따라 늘어남)에 밀려 제목이
          찌그러지고, 한글은 글자 사이에서도 줄바꿈돼 세로로 쪼개진다. */}
      {/* 제목과 버튼을 한 줄에 둔다.
          예전에는 두 줄이었다. 상단바·탭·미리보기 배너까지 더하면 요약이
          나오기 전에 다섯 줄을 지나야 했고, 휴대폰에서는 그것만으로 화면
          절반이었다. 제목은 줄바꿈되지 않게 고정하고 버튼만 줄인다. */}
      {/* flex-wrap — 큰 글씨 등으로 버튼이 한 줄에 못 들어가면 버튼만 아래 줄로 내려간다(제목이 찌그러지지 않게) */}
      {/* 큰 '내 자산' 제목은 두지 않는다 — 아래 탭·위 탭·제목으로 같은 말이 세 번 나왔다. 화면 읽기용으로만 */}
      <자산머리
        isLoggedIn={isLoggedIn} 받는중={itemsLoading} 종목수={displayEnriched.length} 담을수있나={!isAllView}
        담기={() => { setEditItem(undefined); setModalOpen(true); }} />

      {/* ── 요약 카드 ── */}
      {/* 보유종목이 실제로 연동(로그인 + 종목 추가)되기 전에는 미리보기 수치를 보여주지 않음 */}
      {/* 로그인 상태에서는 현재가를 다 불러오기 전까지 매입가 기반 추정치를 보여주지 않고 로딩 표시만 함 */}
      {/* 로딩 뼈대 — 실제로 그려질 모양과 같아야 값이 도착할 때 안 튄다 */}
      {((isLoggedIn && items.length > 0 && pricesLoading) || (!isLoggedIn && !previewLoaded)) && (
        /* 뼈대는 실제로 그려질 모양과 같아야 한다. 예전에는 여기가 카드
           넷이었는데 본체는 카드 하나라, 값이 도착할 때 화면이 크게 튀었다 */
        <요약뼈대 displaySummary={displaySummary} exchangeRate={exchangeRate} />
      )}

      {((isLoggedIn && items.length > 0 && !pricesLoading) || (!isLoggedIn && previewLoaded)) && (
        /* 요약은 카드 하나로 모은다.
           예전에는 같은 크기 카드 넷이 2×2 로 놓여, 휴대폰에서 화면 3분의 1을
           쓰면서도 무엇이 제일 중요한지 알 수 없었다. 여기 들어와서 제일 먼저
           보고 싶은 건 '지금 얼마인가' 하나다.

           그 아래는 줄마다 하나씩 —
             평가손익  +5,000,000 (+12.34%)
             오늘      +123,000 (+0.21%)
           예전에는 총수익률이 평가금액 옆에 붙고 오늘치가 손익과 한 줄에
           끼어 있었다. 셋이 뒤엉켜서 어느 %가 무엇의 %인지 읽기 어려웠다.
           금액과 그 비율은 붙이고, 성격이 다른 줄은 나눈다. */
        /* 넓은 화면에서는 세 칸으로 나란히 — 평가금액 | 손익·오늘 | 참고값.
           한 줄로 쌓아 두면 PC 에서는 '평가손익' 이름과 그 금액이 1,200px
           떨어져 양 끝에 놓여, 무엇의 숫자인지 눈으로 이어 읽기 어려웠다. */
        <요약카드
          isLoggedIn={isLoggedIn} displaySummary={displaySummary} allDisplayEnriched={allDisplayEnriched}
          assetFilterTab={assetFilterTab} 시세전부실패={시세전부실패} exchangeRate={exchangeRate} />
      )}

      {/* ── 내 자산 안 탭 ──
          요약(위)은 어느 탭에 있든 남는다 — '지금 얼마인가' 는 늘 보여야
          한다. 아래만 갈아 끼운다. 파일 위쪽 자산탭 주석에 왜 나눴는지가
          적혀 있다(첫 화면 스크롤과 요청 수). */}
      {/* 시세가 오기 전에도 그린다. previewLoaded 를 기다리게 했더니
          탭 줄이 뒤늦게 끼어들면서 아래가 통째로 밀려 내려갔다 */}
      {(!isLoggedIn || items.length > 0) && (
        /* 넓은 화면에서는 버튼을 늘리지 않는다 — 탭 다섯 개가 1,200px 를
           나눠 가지면 한 칸이 240px 짜리 막대가 되어 탭으로 안 읽힌다 */
        <Tabs
          ariaLabel="내 자산 화면"
          tabs={보일탭들}
          active={속탭}
          onChange={(id) => set속탭(id as 자산탭)}
          className="lg:w-fit lg:[&>button]:flex-none lg:[&>button]:px-6"
        />
      )}

      {/* ── 추이 ──
          '지금 얼마인가' 다음에 오는 질문이 '어떻게 변해 왔나' 다.

          로그인 안 한 미리보기에서는 탭 자체가 없다 — 남의 기록이 아니라
          아무 기록도 없어서, 늘 "아직 없어요" 만 보이게 된다. */}
      {속탭 === "추이" && (isLoggedIn ? items.length > 0 : previewLoaded) && (
        /* 아주 넓은 화면(xl)에서는 그래프 | 수익 기여 두 칸. 한 줄로 쌓으면 PC 에서 수익 기여의 종목 이름과
           금액이 1,000px 떨어져 놓이고 아래가 통째로 빈다(사용자: "내자산 … PC버전에서도 최적화된 화면") */
        <div className="flex flex-col gap-4 xl:grid xl:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)] xl:items-start">
          {/* 위쪽 포트폴리오 칩을 그래프도 따라간다. 예전에는 보유 목록만
              갈리고 그래프는 늘 전체여서, 포트폴리오를 바꿔도 선이 그대로라
              칩이 안 눌린 것처럼 보였다 */}
          {/* 오늘 점은 **화면이 들고 있는 값**으로 맞춘다.
              화면 총액은 실시간 시세로, 서버의 오늘 점은 시세 캐시로
              낸다 — 장중에는 둘이 달라서 그래프 오른쪽 끝이 바로 위
              큰 숫자와 어긋난다. 같은 화면에서 같은 것을 두 숫자로
              말하지 않는다. */}
          <AssetHistory 미리보기={미리보기중 ? (예시흐름.점들 ?? undefined) : undefined}
                        받는중={예시흐름.받는중}
                        오늘평가={미리보기중 ? undefined : summary.totalValue}
                        오늘원금={미리보기중 ? undefined : summary.totalCost}
                        portfolioId={고른하나} />
          {/* 그래프가 '얼마나' 를 말하면, 이건 '누가' 를 말한다.
              합계가 +512만원일 때 그게 한 종목이 혼자 번 것인지 열 종목이
              조금씩 모은 것인지는 완전히 다른 상황인데 합계로는 같아 보인다 */}
          <Card className="flex flex-col gap-3">
            <div className="flex items-center gap-1.5">
              <TrendingUp size={14} className="text-accent-blue" />
              <span className="text-sm font-semibold text-text-primary">수익 기여</span>
            </div>
            {/* 위 그래프의 기간 칩과 기준이 다르다. 안 적으면 기간을 바꿨을 때
                이 숫자도 따라 바뀔 것으로 읽는다 — 종목별 기간 기록은 서버에
                없다(스냅샷은 하루에 사용자당 합계 한 줄이다).

                '누적 손익' 이라고만 적었더니 아래 '오늘' 칩에는 안 맞는
                말이 됐다. 두 칩의 기준을 각각 적는다. */}
            <p className="text-2xs text-text-dim break-keep -mt-1.5">
              ‘총’ 은 매입가 대비, ‘오늘’ 은 어제 종가 대비예요. 위 그래프의 기간과는 다른 기준이에요.
            </p>
            <수익기여 항목={allDisplayEnriched} onSelect={(r) =>
              navigate(`/stocks/${r.market}/${encodeURIComponent(r.symbol)}`)} />
          </Card>
        </div>
      )}

      {/* ── 배당 ── */}
      {속탭 === "배당" && (isLoggedIn ? items.length > 0 : previewLoaded) && (
        <DividendCalendar
          portfolioId={고른하나}
          이름={isAllView ? undefined : portfolios.find((p) => p.id === selectedPortfolioId)?.name}
          보유={보유몫들}
          미리보기={예시배당}
        />
      )}

      {/* ── 뉴스 ──
          내 종목 얘기가 어디에 흩어져 있는지 찾아다닐 이유가 없다 */}
      {속탭 === "뉴스" && (isLoggedIn ? items.length > 0 : previewLoaded) && (
        <보유뉴스
          portfolioId={고른하나}
          미리보기={예시뉴스}
        />
      )}

      {/* ── 매매 ── 사고판 기록·실현 손익·해외주식 양도세 어림 */}
      {속탭 === "매매" && (
        <TradeHistory 로그인={isLoggedIn} portfolioId={고른하나} />
      )}

      {/* ── 비중 ── */}
      {속탭 === "비중" && ((isLoggedIn && items.length > 0 && isLoading) || (!isLoggedIn && !previewLoaded)) && (
        <Card className="flex items-center justify-center h-[180px] text-text-muted text-sm">
          가격 불러오는 중
        </Card>
      )}
      {속탭 === "비중" && hasDisplay && (
        <비중탭
          isLoggedIn={isLoggedIn} isAllView={isAllView} portfolios={portfolios} enriched={enriched}
          previewEnrichedLive={previewEnrichedLive} allDisplayEnriched={allDisplayEnriched} />
      )}

      {/* ── 보유 종목 ──
          바깥 상자를 되돌렸다.
          안쪽 종목 카드와 테두리가 겹쳐 보인다는 이유로 뺐는데, 없애고
          보니 보유 종목 묶음이 어디서 시작하고 끝나는지가 흐릿해졌다.
          겹쳐 보이는 것보다 경계가 없는 쪽이 더 불편하다.

          '자산' 탭에만 둔다. 이 화면을 여는 가장 흔한 이유라 기본 탭이다. */}
      {속탭 === "자산" && (
      <보유종목
        isLoggedIn={isLoggedIn} isAllView={isAllView} 현황={현황} 고치기={고치기} setTradeTarget={setTradeTarget}
        displayEnriched={displayEnriched} displaySummary={displaySummary} 배당정보={배당정보}
        previewLoaded={previewLoaded} exchangeRate={exchangeRate} assetFilterTab={assetFilterTab}
        setAssetFilterTab={setAssetFilterTab} viewMode={viewMode} setViewMode={setViewMode}
        currencyMode={currencyMode} setCurrencyMode={setCurrencyMode} sortField={sortField} sortDir={sortDir}
        toggleSort={toggleSort} />
      )}

      {/* ── 종목 추가/수정 모달 ── */}
      {isLoggedIn && (modalOpen || editItem) && (
        <PortfolioModal
          item={editItem}
          defaultFx={exchangeRate}
          onClose={() => { setModalOpen(false); setEditItem(undefined); setModalError(null); }}
          onSave={editItem ? handleEdit : handleAdd}
          isSaving={addMutation.isPending || editMutation.isPending}
          saveError={modalError}
        />
      )}

      {/* ── 사고팔기 ── */}
      {isLoggedIn && tradeTarget && (
        <TradeModal item={tradeTarget} exchangeRate={exchangeRate} onClose={() => setTradeTarget(null)} />
      )}

      {/* ── 종목 삭제 확인 모달 ── */}
      {deleteTarget && (
        <ConfirmDeleteModal
          title="종목을 삭제할까요?" aria-label="종목을 삭제할까요?"
          description={
            <>
              <span className="font-semibold text-text-primary">{deleteTarget.name || deleteTarget.symbol}</span>
              <span className="font-mono text-text-dim"> ({deleteTarget.symbol})</span> 보유 내역을 삭제합니다. 이 작업은 되돌릴 수 없어요.
            </>
          }
          onClose={() => setDeleteTarget(null)}
          onConfirm={handleConfirmDelete}
          isDeleting={deleteMutation.isPending}
        />
      )}

      {/* ── 포트폴리오 삭제 확인 모달 ── */}
      {deletePortfolioTarget && (
        <ConfirmDeleteModal
          title="포트폴리오를 삭제할까요?" aria-label="포트폴리오를 삭제할까요?"
          description={
            <>
              <span className="font-semibold text-text-primary">{deletePortfolioTarget.name}</span>
              <span className="text-text-dim"> ({deletePortfolioTarget.count}개 종목)</span> 포트폴리오를 삭제합니다. 포함된 보유 종목도 함께 삭제되며, 이 작업은 되돌릴 수 없어요.
            </>
          }
          onClose={() => setDeletePortfolioTarget(null)}
          onConfirm={handleConfirmDeletePortfolio}
          isDeleting={deletePortfolioMutation.isPending}
        />
      )}

      {/* ── 포트폴리오 관리 모달 ── */}
      {showPortfolioManager && (
        <PortfolioManagerModal
          portfolios={portfolios}
          onClose={() => setShowPortfolioManager(false)}
          onRename={(id, name) => renamePortfolioMutation.mutate({ id, name })}
          onDelete={(pf) => { setDeletePortfolioTarget(pf); setShowPortfolioManager(false); }}
          onReorder={(order) => 순서.reorderPortfoliosMutation.mutate(order)}
          onAdd={(name) => createPortfolioMutation.mutate(name)}
          excludedIds={excludedPortfolioIds}
          onToggleInclude={toggleExcludedPortfolio}
        />
      )}

    </div>
  );
}
