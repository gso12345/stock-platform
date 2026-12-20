import { useState, useEffect, useRef, useCallback, useMemo, lazy, Suspense } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useAuthStore } from "@/store/authStore";
import { useSettingsStore } from "@/store/settingsStore";
import api from "@/api/client";
import { stocksApi, watchlistApi, watchlistFolderApi, financialsApi } from "@/api/stocks";
import { marketSession } from "@/hooks/useLivePrices";
import {
  Star, TrendingUp, BarChart2, DollarSign, Newspaper, Users, List, MessageSquare,
  Gauge, Wallet, Share2, Check, ChevronDown,
} from "lucide-react";
import type { Market, StockDetail as 종목상세 } from "@/types";
import { fmtKRW, fmtUSD, fmtVolume } from "@/utils/formatters";
import { use관심목록 } from "@/hooks/useWatchlistItems";
import { isETFStock } from "@/utils/etf";
import { addRecentlyViewed } from "@/utils/recentlyViewed";
import RangeBar from "@/components/stock/RangeBar";
import AlertButton from "@/components/stock/AlertButton";
import { 관심폴더메뉴 } from "@/components/watchlist/WatchlistStar";
import { BackButton } from "@/components/ui/BackButton";
import { 못불러옴 } from "@/components/ui";
import ChartTab from "@/components/stock/ChartTab";
import { use차트높이 } from "@/hooks/use차트높이";
import 가격머리 from "@/components/stock/가격머리";
import 탭경계 from "@/components/stock/탭경계";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { 읽을수있는오류 } from "@/utils/errors";
import { usePnlColors } from "@/hooks/usePnlColors";
import { 유효, 기본지표채우기, 더찾을까 } from "@/utils/기본지표";
import { 가격글, 배수글, 전일대비색, 원화인가, 환산값 } from "@/utils/종목표기";
import { 종목꼴 } from "@/utils/종목주소";
import { use문서제목 } from "@/hooks/use문서제목";

/* 종목 기호의 꼴 — 서버(_공용._SYMBOL_PATTERN)와 같다. 여기서도 내보낸다(예전부터 이 파일에서 가져다 쓰는 곳이 있다) */
export { 종목꼴 };

/* ── 탭은 필요할 때 받는다 ──
   종목 상세는 차트 탭으로 열린다. 나머지 탭(재무·투자의견·퀀트·일별·뉴스·수급·커뮤니티·보유비중)과 담기 창까지
   처음부터 같이 받았다(점검: 종목 상세 묶음의 절반 남짓). 누를 때 받고, 받는 동안은 카드 자리를 잡아 둔다 */
const 재무제표탭 = lazy(() => import("@/components/stock/재무탭묶음"));
const 투자의견탭 = lazy(() => import("@/components/stock/투자의견탭묶음"));
const QuantTab = lazy(() => import("@/components/stock/QuantTab"));
const DailyTab = lazy(() => import("@/components/stock/DailyTab"));
const NewsTab = lazy(() => import("@/components/stock/NewsTab"));
const SupplyDemandTab = lazy(() => import("@/components/stock/SupplyDemandTab"));
const CommunityTab = lazy(() => import("@/components/community/CommunityTab"));
const EtfHoldingsTab = lazy(() => import("@/components/stock/EtfHoldingsTab").then((m) => ({ default: m.EtfHoldingsTab })));
const 이종목대가 = lazy(() => import("@/components/gurus/이종목대가"));
const AddToPortfolioModal = lazy(() => import("@/components/watchlist/WatchlistModals").then((m) => ({ default: m.AddToPortfolioModal })));


/** 기본정보(통계)의 한 칸.
 *
 *  `받는중` 은 '값이 없다' 와 '아직 오는 중이다' 를 가른다. 예전에는
 *  둘 다 '—' 였다 — 기다리면 나오는 것과 기다려도 안 나오는 것은
 *  완전히 다른 이야기인데 화면이 같은 말을 했다. */
type 지표칸 = { label: string; v: string | null; color?: string; 받는중?: boolean };

/** 값 대신 자리만 잡아 두는 띠 — 아직 오는 중이라는 뜻 */
function 오는중띠() {
  return (
    <span className="inline-block h-4 w-16 rounded bg-bg-elevated animate-pulse"
          role="status" aria-label="불러오는 중" />
  );
}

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

type 탭id = "chart" | "financial" | "quant" | "news" | "daily" | "analyst" | "supply" | "community" | "holdings";

export default function StockDetail() {
  const { market, symbol: rawSymbol } = useParams<{ market: string; symbol: string }>();
  /* 옆으로 넘치는 줄 — 더 있는 쪽 끝을 흐린다(hooks/useEdgeFade). 탭이 화면 끝에서 뚝 잘려 옆에 더 있는지 몰랐다 */
  const [배지줄, 배지줄흐림] = use끝흐림<HTMLDivElement>();
  const [탭줄, 탭줄흐림] = use끝흐림<HTMLDivElement>();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const m = (market?.toUpperCase() || "US") as Market;
  /* 주소의 기호는 라우터가 이미 한 번 풀어 준다(useParams). 예전엔 여기서 한 번 더 풀어서(decodeURIComponent)
     '%25' 같은 기호가 두 번 풀려 다른 종목이 되거나, 깨진 % 에서 던졌다(점검). 풀지 않고 꼴만 본다 —
     서버와 같은 꼴(글자·숫자로 시작, 글자·숫자·점·하이픈, 20자까지)이 아니면 API 를 부르지 않는다 */
  const sym = (rawSymbol ?? "").trim().toUpperCase();
  const 올바른종목 = 종목꼴.test(sym) && ["KR", "US", "ETF"].includes(m);
  const isKR = m === "KR";
  const { isLoggedIn } = useAuthStore();

  const [mainTab, setMainTab] = useState<탭id>("chart");
  const [isMobile, setIsMobile] = useState(typeof window !== "undefined" && window.innerWidth < 640);

  /** 차트를 얼마나 높게 그릴까 — 창 높이의 절반쯤을 쓰되 360~640 안에 가둔다. 폰은 주소창이 숨고 나와도
   *  그대로(use차트높이 — 지수 상세와 같은 규칙) */
  const 차트높이 = use차트높이();
  const [showKRW, setShowKRW] = useState(false);
  const [inWatchlist, setInWatchlist] = useState(false);
  const [watchlistItemId, setWatchlistItemId] = useState<number | null>(null);
  const [watchlistMsg, setWatchlistMsg] = useState("");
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

  /* 탭별 데이터 선제 prefetch — 탭을 누르는 순간(그리기 전에) 받기 시작한다. 열쇠는 각 탭의 질의와 같아야 한다:
     예전엔 뉴스 열쇠에 정렬이 빠져 미리 받은 것을 아무도 안 읽었고, 일별은 '1mo' 를 받아 두고 탭은 다른 열쇠로
     다시 받았다(점검) */
  const prefetchSecondaryData = useCallback((tab: string) => {
    if (!올바른종목) return;
    if (tab === "financial") {
      qc.prefetchQuery({ queryKey: ["stock-financials",   m, sym], queryFn: () => financialsApi.get(m, sym),           staleTime: 900_000 });
      qc.prefetchQuery({ queryKey: ["stock-fundamentals", m, sym], queryFn: () => stocksApi.getFundamentals(m, sym),   staleTime: 900_000 });
      qc.prefetchQuery({ queryKey: ["metrics-history",    m, sym], queryFn: () => stocksApi.getMetricsHistory(m, sym), staleTime: 900_000 });
      /* 재무 표의 예상(…E) 열 — 이제 모든 항목이 쓴다(재무탭묶음 전망질의) */
      qc.prefetchQuery({ queryKey: ["forecasts",          m, sym], queryFn: () => stocksApi.getForecasts(m, sym),      staleTime: 900_000 });
    }
    if (tab === "analyst") {
      qc.prefetchQuery({ queryKey: ["analyst",   m, sym], queryFn: () => stocksApi.getAnalyst(m, sym),   staleTime: 900_000 });
      qc.prefetchQuery({ queryKey: ["forecasts", m, sym], queryFn: () => stocksApi.getForecasts(m, sym), staleTime: 900_000 });
    }
    if (tab === "news") {
      qc.prefetchQuery({ queryKey: ["stock-news", m, sym, "latest"], queryFn: () => stocksApi.getNews(m, sym, "latest"), staleTime: 300_000 });
    }
    if (tab === "daily") {
      /* 일별 탭의 첫 칸(3개월 일봉) — 흐름 차트 '3개월' 과 같은 열쇠라 대개 이미 있다 */
      qc.prefetchQuery({ queryKey: ["stock-ohlcv", m, sym, "1d", "3mo"], queryFn: () => stocksApi.getOHLCV(m, sym, "3mo", "1d"), staleTime: 300_000 });
    }
    if (tab === "quant") {
      qc.prefetchQuery({ queryKey: ["quant-score", m, sym, null, null], queryFn: () => stocksApi.getQuantScore(m, sym), staleTime: 60_000 });
    }
  }, [m, sym, qc, 올바른종목]);

  /* 얼마나 자주 다시 물어볼지는 장이 열려 있느냐에 달렸다 — 관심종목·내 자산과 같은 장 세션 판단(marketSession).
     시계는 늘 1분에 한 번 본다. 예전엔 휴장일 때만 봐서, 장이 열려 있다가 닫히는 순간을 못 알아채고 장 마감 뒤에도
     밤새 15초마다 물었다(점검) */
  const [세션틱, set세션틱] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const 장세션 = useMemo(() => marketSession(m), [m, 세션틱]);
  useEffect(() => {
    const t = setInterval(() => set세션틱((v) => v + 1), 60_000);
    return () => clearInterval(t);
  }, []);

  const 시세주기 = 장세션 === "closed" ? false      // 휴장·주말: 아예 안 묻는다
                 : 장세션 === "regular" ? 15_000
                 : 60_000;                          // 장전·장마감 후엔 느슨하게

  /* detail 은 시세·지표를 통째로 다시 받는 무거운 요청이다. 가격·등락은 실시간 시세(WebSocket)가 1초 안에 실어
     오므로, 연결돼 있으면 1분에 한 번만 — 예전엔 연결돼 있어도 15초마다 통째로 다시 받았다(점검: 요청 −75%).
     분봉 캔들을 보는 동안은 그 질의가 시세를 실어 오므로 쉰다 */
  const detail주기 = 분봉보는중 || 시세주기 === false ? false : 실시간연결 ? 60_000 : 시세주기;
  const { data: detail, isLoading: loadingDetail, error: detailError, refetch: refetchDetail, dataUpdatedAt } = useQuery({
    queryKey: ["stock-detail", m, sym],
    queryFn: () => stocksApi.getDetail(m, sym),
    enabled: 올바른종목, retry: 1, retryDelay: 3000,
    staleTime: 15_000,
    refetchInterval: detail주기,
  });
  const d: 종목상세 | undefined = detail;

  // 대체거래소(NXT/넥스트레이드) 시세 — KR 종목만 조회
  const { data: nxtData } = useQuery({
    queryKey: ["stock-nxt", m, sym],
    queryFn: () => stocksApi.getNXT(m, sym),
    enabled: 올바른종목 && m === "KR",
    retry: 1,
    staleTime: 15_000,
    /* NXT 는 취급 종목이 한정돼 있다. 한 번 아니라고(available=false) 하면 그만 묻는다 */
    refetchInterval: (query) => (query.state.data && query.state.data.available === false ? false : 시세주기),
  });

  /* 국내 ETF 감지 — 이름에 'ETF' 가 안 들어간다(KODEX 200). utils/etf 참고 */
  // 해외 종목 이름은 한글이다(서버가 바꿔 준다) — 영문 이름(name_en)에 'ETF' 가 적힌 미국 ETF 도 놓치지 않게 둘 다 본다
  const isETF = isETFStock(m, d?.name) || isETFStock(m, d?.name_en);
  const isKRETF = isKR && isETF;

  /* ── 기본정보(통계)의 PER·EPS — detail → fundamentals → metrics-history 를 차례로 메운다 ──
     앞 칸이 못 준 종목에서만 다음 칸을 부른다(0.15 CPU 서버). ETF 는 PER·EPS 가 원래 없고, 적자 기업은 PER 이 원래
     없다 — 그 둘은 더 찾지 않는다(utils/기본지표 더찾을까). 0 도 '없음' 이다(유효) */
  const 기본지표가_비었나 = !!detail && 더찾을까({ eps: 유효(detail.eps), per: 유효(detail.per) }, isETF);
  const { data: fundamentalsData, isFetching: 보완받는중 } = useQuery({
    queryKey: ["stock-fundamentals", m, sym],
    queryFn: () => stocksApi.getFundamentals(m, sym),
    enabled: 올바른종목 && 기본지표가_비었나,
    retry: 1, staleTime: 900_000,
  });
  /* 세 번째이자 마지막 출처 — 야후 재무제표를 여러 개 부르는 제일 비싼 요청(서버에 분당 제한)이라, 앞의 두 칸이
     모두 값을 못 준 것을 확인한 뒤에만 연다 */
  const 지표보완도_비었나 = 기본지표가_비었나 && !!fundamentalsData && 더찾을까({
    eps: 유효(detail?.eps) ?? 유효(fundamentalsData.eps),
    per: 유효(detail?.per) ?? 유효(fundamentalsData.per),
  }, isETF);
  const { data: metricsHistory, isFetching: 지표받는중 } = useQuery({
    queryKey: ["metrics-history", m, sym],
    queryFn: () => stocksApi.getMetricsHistory(m, sym),
    enabled: 올바른종목 && 지표보완도_비었나,
    retry: 1, staleTime: 900_000,
  });

  const { data: earningsData } = useQuery({
    queryKey: ["earnings", m, sym],
    queryFn: () => stocksApi.getEarnings(m, sym),
    /* 다음 실적발표 D-day 를 헤더 배지로 쓴다. ETF 는 실적이 없다 — 묻지 않는다 */
    enabled: 올바른종목 && !isETF,
    staleTime: 3_600_000,
  });

  /* 미국 종목 머리의 투자의견 요약 — 투자의견 탭과 같은 열쇠라 한쪽에서 받은 것을 같이 쓴다. 상세가 온 뒤에(ETF 가
     아니라는 것을 안 뒤에) 묻는다 */
  const { data: analystData } = useQuery({
    queryKey: ["analyst", m, sym],
    queryFn: () => stocksApi.getAnalyst(m, sym),
    enabled: 올바른종목 && !isKR && !!detail && !isETF,
    retry: 1, staleTime: 900_000,
  });

  const { data: exchangeRateData } = useQuery({
    queryKey: ["exchange-rate"],
    queryFn: () => api.get("/dashboard/exchange").then((r) => r.data),
    enabled: !isKR,
    staleTime: 300_000,
  });
  /** 원/달러. **0 을 걸러야 한다** — 서버는 환율을 못 받았을 때 `{value: 0}` 을 준다. 그대로 쓰면 '원화로 보기' 를
   *  켠 미국 종목의 모든 값이 ₩0 이 된다(값이 안 나오는 것보다 틀린 값이 더 나쁘다) */
  const 받은환율 = Number((exchangeRateData as { value?: number } | undefined)?.value);
  const exchangeRate: number = Number.isFinite(받은환율) && 받은환율 > 0 ? 받은환율 : 1350;
  const 돈 = useMemo(() => ({ isKR, 원화로: showKRW, 환율: exchangeRate }), [isKR, showKRW, exchangeRate]);
  /** 큰 금액(시가총액·거래대금) — 원화로 보면 원화 */
  const fmt = useCallback((v: number | null | undefined) =>
    v == null ? "—" : 원화인가(돈) ? fmtKRW(환산값(v, 돈)) : fmtUSD(v), [돈]);

  // 이미 추가된 종목인지 확인 — Watchlist/Quant와 동일 캐시 공유
  const { data: watchlistItems } = use관심목록(isLoggedIn);
  useEffect(() => {
    if (!isLoggedIn) {
      setInWatchlist(false);
      setWatchlistItemId(null);
      return;
    }
    if (watchlistItems) {
      const found = (watchlistItems as any[]).find((i: any) => i.symbol === sym);
      setInWatchlist(!!found);
      setWatchlistItemId(found?.id ?? null);
    }
  }, [watchlistItems, sym, isLoggedIn]);

  const { data: watchlistFolders = [] } = useQuery({
    queryKey: ["watchlist-folders"],
    queryFn: () => watchlistFolderApi.getFolders(),
    enabled: isLoggedIn,
    staleTime: 600_000,
  });
  const [folderMenuOpen, setFolderMenuOpen] = useState(false);
  const folderMenuRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (folderMenuRef.current && !folderMenuRef.current.contains(e.target as Node)) {
        setFolderMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const addMutation = useMutation({
    mutationFn: (folderId?: number | null) => watchlistApi.addItem({
      symbol: sym,
      market: m,
      name: detail?.name ?? sym,
      watchlist_id: 1,
      folder_id: folderId ?? null,
    }),
    /* 별을 누른 즉시 채운다. 예전에는 서버가 답할 때까지 빈 별이라 안 눌린 줄 알고 한 번 더 눌렀다 */
    onMutate: () => { setInWatchlist(true); setWatchlistMsg("관심종목에 추가됐어요"); },
    onSuccess: (data: any) => {
      setWatchlistItemId(data?.id ?? null);
      qc.invalidateQueries({ queryKey: ["watchlist-items"] });
      qc.invalidateQueries({ queryKey: ["watchlist-items-check"] });
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
    onError: (err: any) => {
      /* 낙관적으로 채워 둔 별을 되돌린다 */
      setInWatchlist(false);
      if (err?.response?.status === 401) {
        setWatchlistMsg("로그인이 필요해요");
        setTimeout(() => setWatchlistMsg(""), 2000);
        navigate("/login");
        return;
      }
      /* 서버 오류 본문은 문자열이 아닐 수 있다(422 는 객체 배열) — 사람이 읽을 한 줄로 */
      const msg = 읽을수있는오류(err?.response?.data?.detail);
      if (msg.includes("이미")) {
        setInWatchlist(true);
        setWatchlistMsg("이미 추가된 종목이에요");
      } else {
        setWatchlistMsg(msg);
      }
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
  });

  const removeMutation = useMutation({
    mutationFn: (id: number) => watchlistApi.removeItem(id),
    onMutate: () => { setInWatchlist(false); setWatchlistMsg("관심종목에서 제거됐어요"); },
    onSuccess: () => {
      setWatchlistItemId(null);
      qc.invalidateQueries({ queryKey: ["watchlist-items"] });
      qc.invalidateQueries({ queryKey: ["watchlist-items-check"] });
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
    onError: () => {
      setInWatchlist(true);                     // 되돌린다
      setWatchlistMsg("제거 중 오류가 발생했어요");
      setTimeout(() => setWatchlistMsg(""), 2000);
    },
  });

  /* 탭 목록은 한 곳에서만 만든다 — 그리는 곳과 숫자키 단축키가 같은 목록을 쓴다 */
  const 탭목록 = useMemo(() => [
    { id: "chart",     Icon: BarChart2,     label: "차트" },
    { id: "daily",     Icon: List,          label: "일별" },
    ...(!isETF ? [{ id: "financial", Icon: DollarSign, label: "재무제표" }] : []),
    /* ETF 는 퀀트 점수를 안 낸다 — 가치(PER·PBR)·성장·재무 품질이 회사의 것이라 ETF 에는 뜻이 없다(사용자: "ETF는
       퀀트점수 나오지 않도록 그냥 아예 없애줘") */
    ...(!isETF ? [{ id: "quant", Icon: Gauge, label: "퀀트점수" }] : []),
    ...(!isETF ? [{ id: "analyst", Icon: TrendingUp, label: "투자의견" }] : []),
    { id: "news",      Icon: Newspaper,     label: "뉴스/공시" },
    ...(isKR && !isKRETF ? [{ id: "supply", Icon: Users, label: "수급" }] : []),
    ...(isETF ? [{ id: "holdings", Icon: BarChart2, label: "보유비중" }] : []),
    { id: "community", Icon: MessageSquare, label: "커뮤니티" },
  ] as { id: 탭id; Icon: typeof BarChart2; label: string }[], [isETF, isKR, isKRETF]);

  /* 종목을 바꿔도 이 화면은 리마운트되지 않는다 — 없어진 탭에 서 있으면 차트로 되돌린다 */
  useEffect(() => {
    if (!탭목록.some((t) => t.id === mainTab)) setMainTab("chart");
  }, [탭목록, mainTab]);

  /* 공유받은 주소(?tab=financial)로 들어오면 그 탭을 연다 — 한 번만(그 뒤 사용자가 옮긴 탭을 주소가 되돌리면 안 된다) */
  const 주소탭적용됨 = useRef(false);
  useEffect(() => {
    if (주소탭적용됨.current || !탭목록.length) return;
    const 원하는탭 = new URLSearchParams(window.location.search).get("tab");
    if (원하는탭 && 탭목록.some((t) => t.id === 원하는탭)) {
      setMainTab(원하는탭 as 탭id);
      prefetchSecondaryData(원하는탭);
    }
    주소탭적용됨.current = true;
  }, [탭목록, prefetchSecondaryData]);

  /* 숫자키로 탭 이동 (1~9). 위에서 만든 목록을 그대로 쓴다. 창(전체화면·담기)이 떠 있으면 그 창의 것이다 */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) return;
      if ((e.target as HTMLElement | null)?.isContentEditable) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (document.querySelector('[role="dialog"]')) return;
      const 탭 = 탭목록[parseInt(e.key, 10) - 1];
      if (탭) setMainTab(탭.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [탭목록]);

  useEffect(() => {
    if (d?.name) addRecentlyViewed(sym, m, d.name);
  }, [sym, m, d?.name]);

  /* 기본정보에 쓸 PER·EPS — 재무제표 탭과 **같은 함수**로 셈한다(utils/기본지표). 한 화면에서 두 숫자가 다르면 어느
     쪽을 믿어야 할지 알 수 없다 */
  const 기본 = useMemo(() => 기본지표채우기(d, fundamentalsData, metricsHistory as any), [d, fundamentalsData, metricsHistory]);
  const 기본PER: number | null = 기본.per ?? null;
  const 기본EPS: number | null = 기본.eps ?? null;

  /** PER·EPS 는 아직 오는 중인가 — 앞 칸이 비면 다음 칸을 부르는 구조라 늦게 채워지는 것이 정상이다. 그동안 '—'
   *  만 있으면 '이 종목은 PER 이 없다' 와 구분이 안 된다 */
  const 지표오는중 = (보완받는중 || 지표받는중) && (기본PER == null || 기본EPS == null);

  const 배색 = useSettingsStore((s) => s.colorScheme);
  const { gain: upColor, loss: downColor } = usePnlColors(배색);

  const priceItems = useMemo(() => {
    if (!d) return [] as 지표칸[];
    const 값 = (v: number | null | undefined) => 가격글(v, 돈);
    /* 시가·고가·저가는 전일 종가와 견준 색 — 예전엔 고가는 늘 빨강, 저가는 늘 파랑이라 설정(초록=오름)을 안 따랐고,
       전일 종가보다 낮은 고가도 빨강이었다(점검) */
    const 견준색 = (v: number | null | undefined) => 전일대비색(v, d.prev_close, { 오름: upColor, 내림: downColor });
    return [
      { label: "시가",     v: 값(d.open), color: 견준색(d.open) },
      { label: "고가",     v: 값(d.high), color: 견준색(d.high) },
      { label: "저가",     v: 값(d.low),  color: 견준색(d.low) },
      { label: "전일종가", v: 값(d.prev_close) },
      { label: "거래량",   v: d.volume ? fmtVolume(d.volume, isKR) : null },
      /* 네이버의 실제 누적 거래대금(amount). 해외 종목에는 없어 그때만 종가×거래량으로 어림한다 */
      { label: "거래대금", v: fmt(d.amount ?? (d.price && d.volume ? d.price * d.volume : null)) },
      /* 0 은 '모른다' 다 — ETF 는 원천이 시가총액을 안 줘 0 이 그대로 '0' 으로 나왔다(서버가 ETF 표로 채운다) */
      { label: "시가총액", v: fmt(d.market_cap || null) },
      { label: "52주 고가", v: 값(d.week52_high) },
      { label: "52주 저가", v: 값(d.week52_low) },
      /* 배당수익률은 좋고 나쁨이 아니다 — 초록(=오름 색)으로 칠하면 '올랐다' 로 읽혔다 */
      { label: "배당수익률", v: d.dividend_yield != null ? `${d.dividend_yield.toFixed(2)}%` : null },
      /* PER·EPS — 재무제표 탭과 같은 값(기본지표채우기). EPS 는 주당 금액이라 원화 환산을 따른다 */
      { label: "PER",      v: 배수글(기본PER),
                           받는중: 기본PER == null && 지표오는중 },
      { label: "EPS",      v: 값(기본EPS),
                           받는중: 기본EPS == null && 지표오는중 },
      ...(d.shares_outstanding != null
        ? [{ label: "상장주식수", v: fmtVolume(d.shares_outstanding, isKR) }] : []),
      ...(d.float_shares != null && d.shares_outstanding
        ? [{ label: "유통비율", v: `${((d.float_shares / d.shares_outstanding) * 100).toFixed(1)}%` }] : []),
      // 이동평균 — 지금 값이 추세 위인지 아래인지 바로 읽힌다
      ...(d.ma50 != null  ? [{ label: "50일선",  v: 값(d.ma50) }] : []),
      ...(d.ma200 != null ? [{ label: "200일선", v: 값(d.ma200) }] : []),
    ] as 지표칸[];
  }, [d, 기본PER, 기본EPS, 지표오는중, isKR, 돈, fmt, upColor, downColor]);

  /* 다음 실적발표까지 며칠 — 헤더 배지. 이미 지난 날짜가 섞여 올 수 있어 오늘 이후 것 중 가장 가까운 것 */
  const 실적Dday = useMemo(() => {
    const 목록: string[] = (earningsData as any)?.upcoming?.filter(Boolean) ?? [];
    if (!목록.length) return null;
    const 오늘 = new Date(); 오늘.setHours(0, 0, 0, 0);
    const 앞으로 = 목록
      .map((s) => ({ s, t: new Date(s).getTime() }))
      .filter((x) => Number.isFinite(x.t) && x.t >= 오늘.getTime())
      .sort((a, b) => a.t - b.t)[0];
    if (!앞으로) return null;
    const 남은날 = Math.round((앞으로.t - 오늘.getTime()) / 86_400_000);
    return 남은날 === 0 ? "오늘" : `D-${남은날}`;
  }, [earningsData]);

  const [담기열림, set담기열림] = useState(false);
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

  /* 내가 이 종목을 갖고 있나 — 내 자산·퀀트·글쓰기가 이미 같은 키로 받아 둔 것을 읽으므로 요청이 늘지 않는다 */
  const { data: 보유목록 } = use보유목록(isLoggedIn);
  const 내보유 = useMemo(() => {
    const 것들 = (보유목록 as any[] | undefined) ?? [];
    const 맞는것 = 것들.filter((x) => (x.symbol ?? "").toUpperCase() === sym && x.market === m);
    if (!맞는것.length) return null;
    const 수량 = 맞는것.reduce((a, x) => a + (Number(x.shares) || 0), 0);
    if (!(수량 > 0)) return null;
    /* 담을 때 고른 통화를 본다(해외 종목도 원화로 넣을 수 있다). 계좌마다 통화가 다르면 평단을 합칠 수 없다 */
    const 통화들 = new Set(맞는것.map((x) =>
      String(x.currency ?? (x.market === "KR" ? "KRW" : "USD")).toUpperCase()));
    if (통화들.size > 1) return { 수량, 평단: null, 통화: null, 계좌수: 맞는것.length };
    const 총액 = 맞는것.reduce((a, x) => a + (Number(x.shares) || 0) * (Number(x.avg_price ?? x.avgPrice) || 0), 0);
    return { 수량, 평단: 총액 / 수량, 통화: [...통화들][0], 계좌수: 맞는것.length };
  }, [보유목록, sym, m]);

  const 이름 = d?.name && d.name !== sym ? d.name : sym.replace(".KS", "").replace(".KQ", "");
  /* 해외 종목은 이름이 한글이라(사용자: "해외종목들 회사이름 모두 한국어로") 그 아래에 티커와 영문 이름을 작게 —
     같은 한글 이름의 다른 종목(보통주·우선주)과 가르고, 영문으로 찾던 사람도 알아보게 */
  const 영문이름 = !isKR && d?.name_en && d.name_en !== 이름 ? d.name_en : null;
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
                onClick={() => { if (!isLoggedIn) { navigate("/login"); return; } set담기열림(true); }}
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
          {실적Dday && (
            <span className="text-xs px-1.5 py-0.5 rounded bg-accent-yellow/10 border border-accent-yellow/30 text-accent-yellow font-semibold flex-shrink-0 whitespace-nowrap">
              실적 {실적Dday}
            </span>
          )}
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

            {mainTab === "news" && <NewsTab market={m} symbol={sym} isKR={isKR} 돈={돈} />}

            {mainTab === "daily" && <DailyTab market={m} symbol={sym} isKR={isKR} 돈={돈} />}

            {/* 수급 탭 — 국내 종목만(서버가 KR 로 박아 두었다) */}
            {mainTab === "supply" && isKR && <SupplyDemandTab symbol={sym} isMobile={isMobile} />}

            {/* 보유비중 탭 — ETF 전용 */}
            {mainTab === "holdings" && isETF && <EtfHoldingsTab symbol={sym} market={m} />}

            {mainTab === "community" && <CommunityTab market={m} symbol={sym} />}
          </Suspense>
        </탭경계>

        {/* 통계 한눈에 보기 — 차트 아래(가격 → 차트 → 통계). 칸선은 긋지 않는다 — 선을 그으면 표가 되고, 표는 앱이
            아니라 스프레드시트로 읽힌다. 상세를 받는 동안에도 이 자리가 보여야 한다 — 예전에는 d 가 올 때까지 통계
            묶음이 통째로 없어서, 아래에 숫자가 더 온다는 것을 알 방법이 없었다 */}
        {mainTab === "chart" && !d && loadingDetail && (
          <div className="flex flex-col gap-2">
            <div className="flex items-center gap-2 px-1">
              <h2 className="text-base font-bold text-text-primary">통계</h2>
              <span className="w-3 h-3 border-2 border-accent-blue border-t-transparent rounded-full animate-spin"/>
              <span className="text-2xs text-text-dim">불러오는 중</span>
            </div>
            <div className="px-1 grid grid-cols-3 lg:grid-cols-6 gap-x-3 gap-y-3.5">
              {Array.from({ length: 12 }).map((_, i) => (
                <div key={i} className="flex flex-col gap-1 min-w-0">
                  <span className="h-2.5 w-10 rounded bg-bg-elevated animate-pulse" />
                  <span className="h-4 w-16 rounded bg-bg-elevated animate-pulse" />
                </div>
              ))}
            </div>
          </div>
        )}

        {mainTab === "chart" && d && (
          <div className="flex flex-col gap-2">
            <h2 className="text-base font-bold text-text-primary px-1">통계</h2>
            {/* 52주 밴드에서 지금이 어디쯤인가 — 숫자 두 개로만 놓여 있어 위치를 알려면 암산해야 했다 */}
            {d.week52_low != null && d.week52_high != null && d.price != null && (
              <div className="px-1 pb-1">
                <RangeBar
                  low={d.week52_low} high={d.week52_high} current={d.price}
                  lowLabel={`52주 최저 ${가격글(d.week52_low, 돈) ?? "—"}`}
                  highLabel={`52주 최고 ${가격글(d.week52_high, 돈) ?? "—"}`}
                  fmt={(v) => 가격글(v, 돈) ?? "—"}
                />
              </div>
            )}
            {/* 넓은 화면에서는 여섯 칸 — 세 칸이면 한 화면에 칸이 너무 성겨 표가 길게 늘어졌다 */}
            <div className="px-1 grid grid-cols-3 lg:grid-cols-6 gap-x-3 gap-y-3.5">
              {priceItems.map((item) => (
                <div key={item.label} className="flex flex-col gap-0.5 min-w-0">
                  <span className="text-xs text-text-dim whitespace-nowrap">{item.label}</span>
                  {item.받는중 ? <오는중띠 /> : (
                    <span className={`text-base font-mono font-semibold num truncate ${item.color ?? "text-text-primary"}`}>
                      {item.v ?? "—"}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 기업 정보 — 차트 탭에서만(다른 탭 아래에 늘 붙어 있어 탭의 내용으로 읽혔다). 긴 소개는 접어 두고 '더보기' */}
        {mainTab === "chart" && d && (d.industry || d.description) && (
          <div className="rounded-xl p-4 border border-border bg-bg-card">
            {d.sector && <div className="flex flex-col gap-0.5 mb-3"><span className="text-xs text-text-muted">섹터 · 산업</span><span className="text-base text-text-primary">{d.sector}{d.industry ? ` > ${d.industry}` : ""}</span></div>}
            {d.description && (
              <>
                <p className={`text-sm text-text-muted leading-relaxed ${회사정보펼침 ? "" : "line-clamp-4"}`}>{d.description}</p>
                {d.description.length > 160 && (
                  <button onClick={() => set회사정보펼침((v) => !v)} aria-expanded={회사정보펼침}
                    className="tap-y mt-2 inline-flex items-center gap-1 text-xs font-semibold text-text-muted hover:text-accent-blue">
                    {회사정보펼침 ? "접기" : "더보기"}
                    <ChevronDown size={13} className={`transition-transform ${회사정보펼침 ? "rotate-180" : ""}`} />
                  </button>
                )}
              </>
            )}
          </div>
        )}

        {/* 이 종목을 가진 투자 대가(13F) — 미국 종목·ETF 만. 아무도 없으면 그리지 않는다 */}
        {mainTab === "chart" && !isKR && !/^\d/.test(sym) && (
          <Suspense fallback={null}><이종목대가 symbol={sym} /></Suspense>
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
