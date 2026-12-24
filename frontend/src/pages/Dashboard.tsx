import { useState, useCallback, useMemo, useEffect, memo } from "react";
import { useQuery, useQueryClient, keepPreviousData, type Query } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { dashboardApi } from "@/api/stocks";
import { 빌때재촉 } from "@/utils/refetch";
import type { 뉴스항목, 순위행, 대시보드응답, 지표카드 } from "@/types";
import { Card, ChangeBadge, Tabs, ChipTabs, Badge, 고른칩, SectionTitle, RowSkeleton, 못불러옴} from "@/components/ui";
import LiveBadge from "@/components/ui/LiveBadge";
import { marketSession, SESSION_LABEL } from "@/hooks/useLivePrices";
import { useSettingsStore } from "@/store/settingsStore";
import { useIndicesStream } from "@/hooks/useWebSocket";
import { isUsdKrwRow } from "@/hooks/useExchangeRate";
import { use고른열 } from "@/hooks/useBalancedColumns";
import { safeExternalUrl } from "@/utils/url";
import { 같은기사빼기, 기사열쇠 } from "@/utils/news";
import { TrendingUp, TrendingDown, Minus, Newspaper, Globe, Flag, ExternalLink, ChevronRight, RefreshCw, Trophy } from "lucide-react";
import { fmtNewsDateTime, fmtKRWFull, fmtUSDFull, fmtKRW, fmtUSD, fmtVolume } from "@/utils/formatters";
import { 한가할때, 아껴쓰는중 } from "@/utils/whenIdle";
import { use문서제목 } from "@/hooks/useDocumentTitle";

/* ── 넓은 화면 배치 ─────────────────────────────────────────
   휴대폰에 맞춰 짠 화면이라 PC 에서 세 가지가 어색했다.
     · 지수 카드 넷이 왼쪽 절반에만 서고 오른쪽이 비었다.
     · 환율·금리 카드 줄이 오른쪽에서 잘렸다. 손가락으로 밀면 되는
       줄인데, 마우스에는 옆으로 미는 방법이 없고 스크롤바도 숨겨 두어
       VKOSPI·선물 카드는 PC 에서 아예 볼 수 없었다.
     · 순위·뉴스가 1,600px 폭을 통째로 써서 종목명과 가격이 화면 양 끝에
       떨어져 있었다 — 한 줄을 읽으려면 눈이 화면을 가로질러야 했다.
   휴대폰 모양은 그대로 두고(lg·xl 에서만 바뀐다) 넓은 화면에서만 —
     · 지수 카드는 줄을 꽉 채워 나눠 갖는다(개수가 몇이든).
     · 환율·금리는 밀지 않아도 다 보이게 여러 줄로 감싼다.
     · 아주 넓으면 순위와 뉴스를 나란히 둔다.
   두 카드 줄은 줄마다 같은 수로 나눈다(use고른열) — 그냥 감싸면
   10장이 9 + 1, 8장이 6 + 2 처럼 끝줄에 한두 장만 남았다.
   아래 class 의 최소 폭(180px·140px)은 use고른열 에 넘기는 값과 같아야
   한다. class 는 재기 전·잴 수 없는 곳에서 쓰는 기본값이다. */
const 지수카드최소폭 = 180;
const 지표카드최소폭 = 140;
const 지수줄 =
  "flex gap-3 overflow-x-auto p-2 -m-2 scrollbar-hide " +
  "lg:grid lg:grid-cols-[repeat(auto-fit,minmax(180px,1fr))] lg:overflow-visible";
const 지표줄 =
  "flex gap-3 overflow-x-auto p-2 -m-2 scrollbar-hide " +
  "lg:grid lg:grid-cols-[repeat(auto-fit,minmax(140px,1fr))] lg:overflow-visible";
const 순위뉴스칸 = "flex flex-col gap-5 xl:grid xl:grid-cols-2 xl:items-start";

/* ── 지수 카드 ───────────────────────────────────────────── */
/** 소수 둘째 자리까지 늘 적는다 — '745.1' 옆에 '2,612.34' 가 서고, 실시간 값이 들어올 때마다 폭이 흔들렸다(점검) */
const 두자리 = (v: number) => v.toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** 오름(1)·내림(-1)·보합(0) — 변동폭이 없으면 등락률로 본다. 예전엔 변동폭이 0 이고 등락률만 음수면 '+-3.10%' 에
 *  오름 화살표가 붙었다(점검) */
export function 방향(change?: number | null, change_rate?: number | null): number {
  const 폭 = typeof change === "number" && Number.isFinite(change) ? change : 0;
  const 률 = typeof change_rate === "number" && Number.isFinite(change_rate) ? change_rate : 0;
  return Math.sign(폭 || 률);
}

const IndexCard = memo(function IndexCard({ name, value, change, change_rate, onClick }: any) {
  // 색상 테마는 스토어에서 직접 읽는다. 예전에는 Dashboard → KRTab → IndexCard 로
  // prop 을 세 단계 넘겼는데, 같은 파일의 ChangeBadge 는 스토어를 직접 읽어
  // 한 화면 안에 두 방식이 섞여 있었다
  const colorScheme = useSettingsStore((st) => st.colorScheme);
  const 쪽 = 방향(change, change_rate);
  const upColor   = colorScheme === "red-blue" ? "text-accent-red"  : "text-accent-green";
  const downColor = colorScheme === "red-blue" ? "text-accent-blue" : "text-accent-red";
  return (
    <Card
      className="flex flex-col gap-1 min-w-[145px] cursor-pointer group"
      onClick={onClick}
    >
      <div className="flex items-center justify-between gap-1">
        <span className="text-xs text-text-secondary font-medium truncate classic:text-2xs classic:text-text-muted classic:font-semibold classic:uppercase classic:tracking-wide">{name}</span>
        <div className="flex items-center gap-1 flex-shrink-0">
          <ChevronRight size={11} className="text-text-dim group-hover:text-accent-blue transition-colors" />
        </div>
      </div>
      <span className="text-xl lg:text-2xl font-mono font-bold tracking-tight text-text-primary num classic:text-lg classic:lg:text-xl classic:tracking-normal">
        {value > 0 ? 두자리(value) : "—"}
      </span>
      <div className="flex items-center gap-1 flex-wrap">
        {쪽 > 0 ? <TrendingUp size={11} className={`${upColor} flex-shrink-0`} />
          : 쪽 < 0 ? <TrendingDown size={11} className={`${downColor} flex-shrink-0`} />
          : <Minus size={11} className="text-text-muted flex-shrink-0" />}
        {/* 포인트 변동도 같이 — 응답에 이미 있다 */}
        {typeof change === "number" && change !== 0 && (
          <span className={`text-xs font-mono font-semibold num classic:font-normal ${쪽 > 0 ? upColor : downColor}`}>
            {change > 0 ? "+" : ""}{두자리(change)}
          </span>
        )}
        {쪽 === 0
          ? <span className="text-xs font-mono num text-text-muted">0.00%</span>
          : <ChangeBadge value={change_rate ?? 0} className="text-xs" />}
      </div>
    </Card>
  );
});

/* ── 환율 / 금리 / 선물 카드 ─────────────────────────────── */
const ExtraCard = memo(function ExtraCard({ name, value, change, change_rate, unit, _demo, _static }: any) {
  const colorScheme = useSettingsStore((st) => st.colorScheme);
  const isRate = unit === "%";
  const numVal = typeof value === "number" ? value : parseFloat(String(value).replace(/,/g,"")) || 0;
  const chgVal = typeof change === "number" ? change : 0;
  const chgrVal = typeof change_rate === "number" ? change_rate : 0;
  // 금리는 변동(%p)만 본다 — 금리의 등락률(어제 금리 대비 %)은 뜻이 다르다
  const 쪽 = isRate ? Math.sign(chgVal) : 방향(chgVal, chgrVal);
  const upColor   = colorScheme === "red-blue" ? "text-accent-red"  : "text-accent-green";
  const downColor = colorScheme === "red-blue" ? "text-accent-blue" : "text-accent-red";

  const formatted = isRate
    ? numVal.toFixed(2) + "%"
    : numVal > 0
      ? 두자리(numVal) + (unit && unit !== "%" ? " " + unit : "")
      : "—";
  /* 금리 변동은 %p(서버: 오늘 − 어제)다. 예전엔 그 값에 'bp' 를 붙여 100배 작게 보였다 — 국고채 3년이 0.052%p
     오르면 '+0.05bp'(맞는 값 +5.2bp, 점검) */
  const 변동글 = isRate
    ? `${(chgVal * 100).toFixed(1)}bp`
    : chgVal !== 0 ? 두자리(chgVal) : `${chgrVal.toFixed(2)}%`;

  return (
    <Card className="flex flex-col gap-1 min-w-[135px] flex-shrink-0">
      <div className="flex items-center gap-1 flex-wrap">
        <span className="text-xs text-text-secondary font-medium truncate classic:text-2xs classic:text-text-muted classic:font-semibold classic:uppercase classic:tracking-wide">{name}</span>
        {_demo && <Badge variant="yellow">DEMO</Badge>}
        {/* '고정' 은 고정금리로 읽혔다 — 실시간 값을 못 받아 정해 둔 값이라는 뜻이다 */}
        {_static && <span title="실시간 값을 못 받아 정해 둔 값이에요"><Badge variant="blue">기본값</Badge></span>}
      </div>
      <span className="text-md font-mono font-bold text-text-primary num classic:text-base">{formatted}</span>
      {쪽 !== 0 && (
        <div className="flex items-center gap-1">
          {쪽 > 0 ? <TrendingUp size={11} className={upColor} /> : <TrendingDown size={11} className={downColor} />}
          <span className={`text-2xs font-mono font-semibold num classic:font-normal ${쪽 > 0 ? upColor : downColor}`}>
            {쪽 > 0 ? "+" : ""}{변동글}
          </span>
        </div>
      )}
    </Card>
  );
});

/* ── 스켈레톤 UI ─────────────────────────────────────────── */
const IndexCardSkeleton = memo(function IndexCardSkeleton() {
  return (
    <div className="flex flex-col gap-1.5 min-w-[145px] p-3 rounded-xl bg-bg-card classic:bg-bg-secondary border border-border animate-pulse">
      <div className="h-2 bg-bg-elevated rounded w-14" />
      <div className="h-6 bg-bg-elevated rounded w-24 mt-0.5" />
      <div className="h-2.5 bg-bg-elevated rounded w-12" />
    </div>
  );
});

const ExtraCardSkeleton = memo(function ExtraCardSkeleton() {
  return (
    <div className="flex flex-col gap-1.5 min-w-[135px] flex-shrink-0 p-3 rounded-xl bg-bg-card classic:bg-bg-secondary border border-border animate-pulse">
      <div className="h-2 bg-bg-elevated rounded w-20" />
      <div className="h-5 bg-bg-elevated rounded w-24 mt-0.5" />
      <div className="h-2 bg-bg-elevated rounded w-12" />
    </div>
  );
});

/* ── 뉴스 패널 ───────────────────────────────────────────── */
const NEWS_INITIAL = 10;

/** 기사 사진 한 칸.
 *
 *  주소가 살아 있는지는 받아 보기 전에는 알 수 없다. 서버는 주소가
 *  있는지까지만 볼 수 있고, 그 주소가 실제로 그림을 주는지는 브라우저가
 *  받아 봐야 안다. 언론사가 사진을 치우거나 핫링크를 막으면 주소는
 *  멀쩡한데 그림만 안 온다.
 *
 *  그래서 안 되는 것을 여기서 위로 알린다(onFail). 목록 쪽이 그 기사를
 *  통째로 뺀다 — "이미지 있는 기사만" 이라는 약속을 화면에서 끝까지
 *  지키려면 이 방법뿐이다. 대체 아이콘을 그려 두는 것으로는 부족했다.
 *  사용자에게는 그것도 '이미지가 안 나오는 기사' 로 보인다. */
export function 뉴스썸네일({ src, onFail }: { src?: string; onFail?: () => void }) {
  const [깨짐, set깨짐] = useState(false);
  const 자리 = "w-14 h-14 rounded-lg flex-shrink-0 bg-bg-elevated";
  if (!src || 깨짐) {
    /* 목록에서 빠지기 전 한 프레임 동안만 보이는 자리다. 자리를 지켜서
       그 순간에도 줄이 들쭉날쭉해 보이지 않게 한다. */
    return (
      <div className={`${자리} flex items-center justify-center`}>
        <Newspaper size={16} className="text-text-muted" />
      </div>
    );
  }
  return (
    <img
      src={src}
      alt=""
      loading="lazy"
      decoding="async"
      width={56}
      height={56}
      referrerPolicy="no-referrer"
      className={`${자리} object-cover`}
      onError={() => { set깨짐(true); onFail?.(); }}
    />
  );
}

const NewsPanel = memo(function NewsPanel({
  news, sort, onSortChange, loading = false,
}: {
  news: any[];
  sort: "latest" | "popular";
  onSortChange: (s: "latest" | "popular") => void;
  /** 처음 받는 중 — 예전엔 받는 동안에도 '표시할 뉴스가 없어요' 가 떴다 */
  loading?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);

  /* 그림을 못 받은 기사 주소. 서버는 '주소가 있는지' 까지만 볼 수 있어서,
     실제로 안 뜨는 것은 브라우저가 받아 봐야 안다. 한 번 실패한 것은
     여기 담아 두고 목록에서 뺀다 — 그래야 "이미지 있는 기사만" 이
     화면에서도 지켜진다. */
  const [사진없음, set사진없음] = useState<Set<string>>(new Set());
  const 사진깨짐 = useCallback((키: string) => {
    set사진없음((이전) => (이전.has(키) ? 이전 : new Set(이전).add(키)));
  }, []);

  // 정렬은 서버가 처리한다 — 인기도 점수는 내부 계산값이라 응답에 실리지 않는다.
  // 같은 기사가 두 번 오면 하나만 — 겹친 이름표(key)가 국내·해외를 오갈 때 앞 목록의 기사를 남겼다(utils/news)
  // 사진 있는 기사만 — 단 사진 있는 기사가 하나도 없으면 서버가 일부러 글만 있는 기사를 보낸다(빈 화면은 고장으로
  // 보인다, dashboard._news_tab). 예전엔 화면이 그것까지 버려 머리에 '15건', 본문에 '표시할 뉴스가 없어요' 였다(점검)
  const 사진있음 = useMemo(() => news.some((a: any) => a?.image), [news]);
  const sorted = useMemo(
    () => 같은기사빼기(news).filter((a: any) => (!사진있음 || a?.image) && !사진없음.has(a.link || a.title)),
    [news, 사진있음, 사진없음],
  );

  const shown = expanded ? sorted : sorted.slice(0, NEWS_INITIAL);
  const remaining = sorted.length - NEWS_INITIAL;

  /* 정렬 단추는 목록이 비어도 둔다 — 예전엔 빈 목록 쪽에 단추가 없어, 인기순을 누른 뒤 그 목록이 비면 최신순으로
     돌아갈 길이 없었다(점검). 고른 것을 소리로도 알린다(aria-pressed — 고른칩) */
  const 정렬줄 = (
    <div className="flex items-center gap-1 p-0.5 mb-1">
      {(["latest", "popular"] as const).map((s) => (
        <고른칩 key={s} 고름={sort === s} onClick={() => onSortChange(s)} 작게>
          {s === "latest" ? "최신순" : "인기순"}
        </고른칩>
      ))}
      {sorted.length > 0 && <span className="ml-auto text-2xs text-text-muted num">{sorted.length}건</span>}
    </div>
  );

  /* 빈 상태 모양을 다른 화면과 맞춘다. 예전에는 '뉴스 로딩 중...' 한 줄이라
     로딩인지 정말 없는 건지 구분이 안 됐다 */
  if (!sorted.length) {
    return (
      <div className="flex flex-col">
        {정렬줄}
        {loading ? (
          <div className="py-2"><RowSkeleton rows={5} /></div>
        ) : (
          <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
            <Newspaper size={24} className="text-text-muted/40" />
            <p className="text-text-secondary text-sm">표시할 뉴스가 없어요</p>
            <p className="text-text-muted text-xs">잠시 후 다시 확인해 주세요</p>
          </div>
        )}
      </div>
    );
  }
  return (
    <div className="flex flex-col">
      {정렬줄}
      {shown.map((item: any) => (
        <a key={기사열쇠(item)} href={safeExternalUrl(item.link)} target="_blank" rel="noopener noreferrer nofollow"
          className="flex items-start gap-2.5 py-2.5 px-1 border-b border-border/40 hover:bg-bg-hover transition-colors group">
          <뉴스썸네일 src={safeExternalUrl(item.image)}
            onFail={() => 사진깨짐(item.link || item.title)} />
          <div className="flex-1 min-w-0 flex flex-col gap-0.5">
            <div className="flex items-start gap-2">
              <span className="flex-1 text-xs text-text-primary group-hover:text-accent-blue transition-colors line-clamp-2 leading-relaxed">
                {item.title}
              </span>
              <ExternalLink size={11} className="text-text-muted mt-0.5 flex-shrink-0 opacity-0 group-hover:opacity-100 transition-opacity" />
            </div>
            <div className="flex items-center gap-2 text-2xs text-text-muted">
              <span className="font-medium text-text-secondary">{item.source}</span>
              {item.published && <><span>·</span><span>{fmtNewsDateTime(item.published)}</span></>}
            </div>
          </div>
        </a>
      ))}
      {remaining > 0 && (
        <button onClick={() => setExpanded(!expanded)}
          className="py-2 text-2xs text-accent-blue hover:underline transition-colors text-center">
          {expanded ? "접기 ▲" : `더보기 ${remaining}건 ▼`}
        </button>
      )}
    </div>
  );
});

/* ── 순위 ────────────────────────────────────────────────────
   서버는 원래부터 이 값을 응답에 실어 보냈지만 화면에 표시하지 않았다.
   요청마다 24KB 를 받아서 버렸고, 심지어 '비어 있으면 5초마다 다시 받기'의
   판정 기준으로만 쓰였다. 이제 실제로 보여준다. */
const RANK_CATEGORIES = [
  { id: "시가총액", label: "시가총액" },
  { id: "상승률",   label: "상승률"   },
  { id: "하락률",   label: "하락률"   },
  { id: "거래대금", label: "거래대금" },
  { id: "거래량",   label: "거래량"   },
] as const;

const RANK_SHOWN = 10;

/** 무엇으로 줄 세운 순위인가 — 그 값을 줄마다 적는다.
 *
 *  예전에는 어느 탭이든 가격·등락만 보여서, 거래대금 순위가 정말 거래대금
 *  순인지 눈으로 확인할 방법이 없었다(실제로 틀리게 매겨져 있었다).
 *  상승률·하락률은 등락 배지가 곧 그 값이라 따로 안 적는다. */
export function 순위기준값(category: string, r: 순위행, isKR: boolean): string {
  if (category === "시가총액" && r.market_cap) return `시총 ${isKR ? fmtKRW(r.market_cap) : fmtUSD(r.market_cap)}`;
  if (category === "거래대금" && r.amount) return `거래대금 ${isKR ? fmtKRW(r.amount) : fmtUSD(r.amount)}`;
  if (category === "거래량" && r.volume) return `거래량 ${fmtVolume(r.volume, isKR)}`;
  return "";
}

/** 순위 줄의 종목 코드 — 국내는 꼬리(.KS·.KQ)를 뗀 6자리. 스크리닝·관심종목이 쓰는 꼴과 같아야 종목 상세가
 *  같은 자료를 본다 — 꼬리가 붙은 주소로 열면 상세가 따로 받아 둔 지표(캐시)를 써서, 같은 회사인데 대시보드에서
 *  연 상세에만 지표가 비는 일이 있었다(사용자: "메뉴마다 연동좀해줘") */
export function 순위코드(symbol: string, isKR: boolean): string {
  return isKR ? symbol.replace(/\.(KS|KQ)$/, "") : symbol;
}

/** 순위 줄을 열 시장 — 미국 ETF(서버가 kind='ETF' 로 적는다)는 ETF 화면으로. 예전엔 QQQ·SPY 를 /stocks/US 로 열어
 *  종목 상세가 ETF 를 못 알아보고 재무제표·투자의견 탭을 그렸다(검색·스크리닝은 ETF 로 연다, 점검) */
export function 순위시장(r: { kind?: string }, isKR: boolean): string {
  return isKR ? "KR" : r.kind === "ETF" ? "ETF" : "US";
}

/** 언제의 순위인가 — 오늘이면 'HH:MM', 다른 날이면 'M/D HH:MM'(한국 시각).
 *  모르면 빈 문자열(그때는 아무것도 안 적는다).
 *
 *  순위는 기기에 저장해 두었다가 앱을 열자마자 먼저 보여 준다. 그게
 *  어제 것이어도 화면만 봐서는 알 수 없었다. 해외는 미국 정규장 마지막
 *  체결 시각이라, 한국 낮에 보면 새벽 5시(장 마감) 기준으로 나온다. */
export function 순위기준시각(rows: 순위행[], 지금: Date = new Date()): string {
  const t = rows.reduce((m, r) => Math.max(m, r.as_of ?? 0), 0);
  if (!t) return "";
  const 쪼개기 = (d: Date) => Object.fromEntries(
    new Intl.DateTimeFormat("ko-KR", {
      timeZone: "Asia/Seoul", month: "numeric", day: "numeric",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    }).formatToParts(d).map((p) => [p.type, p.value]),
  );
  const 그때 = 쪼개기(new Date(t * 1000));
  const 오늘 = 쪼개기(지금);
  const 시각 = `${그때.hour}:${그때.minute}`;
  return 그때.month === 오늘.month && 그때.day === 오늘.day ? 시각 : `${그때.month}/${그때.day} ${시각}`;
}

/** 순위를 다시 받는 간격 — 장이 열려 있을 때만(닫혀 있으면 종가라 안 바뀐다). 예전엔 받은 뒤로 다시 안 물어,
 *  09:05 의 상승률 순위가 오후까지 그대로였다(점검) */
const 순위갱신주기 = 120_000;

const RankingPanel = memo(function RankingPanel({
  market, navigate,
}: { market: "kr" | "us"; navigate: (p: string) => void }) {
  const qc = useQueryClient();
  /* 고른 순위 기준은 주소에 둔다 — 순위에서 종목을 열었다 '뒤로' 오면 시가총액·10위로 돌아가 있었다(점검).
     주소로 남에게 보낼 수도 있다 */
  const [주소, set주소] = useSearchParams();
  const category = RANK_CATEGORIES.find((c) => c.id === 주소.get("rank"))?.id ?? "시가총액";
  const setCategory = useCallback((c: string) => {
    set주소((이전) => {
      const 새 = new URLSearchParams(이전);
      if (c === "시가총액") 새.delete("rank"); else 새.set("rank", c);
      return 새;
    }, { replace: true });
  }, [set주소]);
  const [expanded, setExpanded] = useState(false);
  const 장열림 = marketSession(market === "kr" ? "KR" : "US") !== "closed";
  const { data, isLoading, isError: 못받음, error: 실패사유, refetch: 다시받기 } = useQuery({
    queryKey: ["rankings", market, category],
    queryFn: () => dashboardApi.getRankings(market, category),
    staleTime: 60_000,
    /* 비어 있으면 몇 초 뒤 다시 물어본다.
       서버는 순위표가 모자라면 **배경에서 다시 만들고 이번 요청은
       있는 것으로 답한다**(0.15 CPU 서버에서 화면을 붙잡지 않으려는
       것이라 옳은 선택이다). 그런데 화면이 다시 와서 받아 가질
       않았다 — 처음 연 사람은 "아직 순위가 만들어지지 않았어요" 를
       보고, 60초 뒤에나 채워졌다. */
    refetchInterval: 빌때재촉<순위행[]>(장열림 ? 순위갱신주기 : false),
    refetchIntervalInBackground: false,
  });

  const rows: 순위행[] = Array.isArray(data) ? data : [];
  const shown = expanded ? rows.slice(0, 50) : rows.slice(0, RANK_SHOWN);
  const isKR = market === "kr";
  const 기준시각 = 순위기준시각(rows);

  /* 다른 탭도 한가할 때 미리 받아 둔다. 탭을 누를 때마다 그제야 물어서,
     누를 때마다 빈 뼈대를 보고 기다렸다. 서버는 다섯 순위를 한꺼번에
     만들어 두므로 묻는 비용은 응답 전달뿐이다(staleTime 안이면 안 묻는다) */
  const 받음 = rows.length > 0;
  useEffect(() => {
    if (!받음 || 아껴쓰는중()) return;
    return 한가할때(() => {
      for (const c of RANK_CATEGORIES) {
        qc.prefetchQuery({
          queryKey: ["rankings", market, c.id],
          queryFn: () => dashboardApi.getRankings(market, c.id),
          staleTime: 60_000,
        });
      }
    });
  }, [받음, market, qc]);

  return (
    <Card className="p-0 overflow-hidden">
      {/* 카드 머리도 h2 — 지수·환율 구역과 같은 높이다. 예전엔 h3 라, 화면 읽기에서는 '환율·금리' 아래 소제목으로
          들렸다(점검) */}
      <div className="flex items-center gap-2 px-4 pt-4 pb-2 classic:py-3 classic:border-b classic:border-border">
        <Trophy size={16} className="text-text-muted classic:w-[14px] classic:h-[14px]" />
        <h2 className="text-lg font-bold tracking-tight text-text-primary classic:text-sm classic:font-semibold classic:tracking-normal">{isKR ? "국내" : "해외"} 순위</h2>
        {기준시각 && (
          <span className="ml-auto text-2xs text-text-muted font-mono" title={isKR ? "국내 시장 마지막 체결 시각" : "미국 정규장 마지막 체결 시각"}>
            {기준시각} 기준
          </span>
        )}
      </div>
      <div className="px-3 pt-2">
        {/* 둘째 단 고르기는 칩 탭 — 퀀트·스크리닝과 같다. 바로 위 시장(국내·해외) 탭과 같은 알약이라 두 단이 한
            단처럼 보였고, 휴대폰에서 글자를 키우면 '거래량' 이 잘려 누를 수 없었다(점검 — 칩 탭은 옆으로 민다) */}
        <ChipTabs
          ariaLabel="순위 기준"
          tabs={RANK_CATEGORIES.map((c) => ({ id: c.id, label: c.label }))}
          active={category}
          onChange={setCategory}
        />
      </div>
      {isLoading ? (
        <div className="p-3"><RowSkeleton rows={5} /></div>
      ) : 못받음 ? (
        /* 예전에는 실패든 빈 목록이든 '순위를 불러오지 못했어요' 한 줄이었다.
           다시 눌러 볼 방법도 없었다 */
        <못불러옴 compact 사유={실패사유} 다시={() => 다시받기()} />
      ) : rows.length === 0 ? (
        <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
          <Trophy size={24} className="text-text-muted/40" />
          <p className="text-text-muted text-xs">아직 순위가 만들어지지 않았어요</p>
        </div>
      ) : (
        <div className="flex flex-col">
          {shown.map((r, i) => (
            <button
              key={r.symbol ?? i}
              onClick={() => navigate(`/stocks/${순위시장(r, isKR)}/${encodeURIComponent(순위코드(r.symbol, isKR))}`)}
              className="flex items-center gap-3 px-3 py-2.5 rounded-lg hover:bg-bg-hover transition-colors text-left classic:gap-2.5 classic:py-2 classic:rounded-none classic:border-b classic:border-border/30 classic:last:border-b-0"
            >
              {/* 새 디자인(A. 맑음) — 줄 사이 선 대신 넉넉한 줄 높이, 순위 숫자는 파랑 굵게 */}
              <span className="w-5 text-sm font-mono font-bold text-accent-blue flex-shrink-0 classic:text-2xs classic:font-normal classic:text-text-muted">{r.rank ?? i + 1}</span>
              <div className="flex-1 min-w-0">
                <div className="text-base font-semibold text-text-primary truncate classic:text-xs" title={r.name_ko ? r.name : undefined}>
                  {r.name_ko || r.name}
                </div>
                <div className="text-xs text-text-muted font-mono truncate">
                  {순위코드(r.symbol, isKR)}
                  {순위기준값(category, r, isKR) && <span className="text-text-secondary"> · {순위기준값(category, r, isKR)}</span>}
                </div>
              </div>
              <div className="text-right flex-shrink-0">
                <div className="text-base font-mono font-bold text-text-primary classic:text-xs classic:font-semibold">
                  {r.price ? (isKR ? fmtKRWFull(r.price) : fmtUSDFull(r.price)) : "—"}
                </div>
                <ChangeBadge value={r.change_rate ?? 0} className="text-xs classic:text-2xs" />
              </div>
            </button>
          ))}
          {rows.length > RANK_SHOWN && (
            <button onClick={() => setExpanded((v) => !v)}
              className="py-2 text-2xs text-accent-blue hover:underline transition-colors text-center">
              {expanded ? "접기 ▲" : `더보기 ${Math.min(rows.length, 50) - RANK_SHOWN}건 ▼`}
            </button>
          )}
        </div>
      )}
    </Card>
  );
});

/** 덜 온 대시보드를 몇 번까지 5초마다 다시 물을지 — 그 뒤로는 1분 */
const 대시보드재촉_횟수 = 5;

/* 0 은 '0포인트' 가 아니라 '모른다' 는 뜻이다. 서버가 아직 0 을 실어 보내는 경로가 남아 있어(옛 캐시 등) 여기서 한 번
   더 거른다. 금융 화면에서 모르는 값을 숫자로 채우면 사람은 그걸 믿는다. */
const 쓸모있는지수 = (r: any) => r && r.index && typeof r.value === "number" && r.value > 0;

/** 덜 온 대시보드를 5초 뒤 다시 물을 참인가. 서버가 막 깨면 지수·금리를 기다리지 않고 있는 것만 먼저 준다(뒤에서 채운다).
 *  예전엔 지수 목록이 통째로 빌 때만 봐서, 금리가 빠지거나 지수가 0 으로 온 화면은 1분을 그대로 있었다 */
const 대시보드재촉중 = ({ data, dataUpdateCount }: { data?: 대시보드응답; dataUpdateCount: number }) =>
  (!data?.indices?.some(쓸모있는지수) || !data?.rates?.length) && dataUpdateCount <= 대시보드재촉_횟수;

/** 국내·해외 대시보드를 다시 묻는 간격.
 *
 *  못 받은 것이 있을 때만 잠깐 자주 시도한다. 예전에는 rankings 로 판정했는데, 그건 화면에 표시되지도 않는 값이라
 *  비어 있으면 영원히 5초마다 폴링했다.
 *
 *  실패했으면 평소 주기로 물러난다. 예전엔 조회가 실패하면 data 가 undefined 라 '비었다' 로 보여, 서버가 자고 있거나
 *  죽어 있는 동안(0.15 CPU) 5초마다 가장 세게 두드렸다. 자다 깨는 데 20~45초가 걸리므로 5초로 재촉해 봐야 얻는 것이
 *  없다. 받긴 했는데 덜 왔으면 몇 번만 재촉한다(예전엔 끝없이 5초마다, 점검) */
const 대시보드주기 = (q: Query<대시보드응답>) =>
  q.state.status !== "error" && 대시보드재촉중(q.state) ? 5_000 : 60_000;

/** 그 탭 전부 새로 — 지수·환율·금리·순위·뉴스. 예전엔 11×11px 아이콘(누르기 힘든 크기)이 지수·금리만 다시 받았고,
 *  받는 중인지도 안 보였다(점검) */
function 새로고침단추({ 시장, 받는중 }: { 시장: "kr" | "us"; 받는중: boolean }) {
  const qc = useQueryClient();
  const 다시 = () => {
    for (const 열쇠 of [[시장 === "kr" ? "dashboard-kr" : "dashboard-us"], ["dashboard-us-rates"],
                        ["rankings", 시장], ["news", 시장]]) {
      qc.invalidateQueries({ queryKey: 열쇠 });
    }
  };
  return (
    <button type="button" onClick={다시} disabled={받는중}
      aria-label={`${시장 === "kr" ? "국내" : "해외"} 새로고침`}
      className="p-1.5 -m-1.5 rounded-lg text-text-muted hover:text-accent-blue hover:bg-bg-hover transition-colors disabled:opacity-60">
      <RefreshCw size={14} className={받는중 ? "animate-spin" : ""} />
    </button>
  );
}

/** 지수를 받았는데 쓸 만한 값이 하나도 없을 때 — 예전엔 줄이 통째로 비어 아무 말도 없었다(점검) */
function 지수없음({ 다시 }: { 다시: () => void }) {
  return (
    <div className="flex items-center gap-2 py-3 text-xs text-text-muted" role="status">
      <span>지수를 아직 못 받았어요</span>
      <button type="button" onClick={다시} className="text-accent-blue hover:underline">다시 받기</button>
    </div>
  );
}

/* ── 국내 탭 ─────────────────────────────────────────────── */
const KRTab = memo(function KRTab({ liveIndices, navigate }: { liveIndices: any; navigate: (p: string) => void }) {
  const qc = useQueryClient();
  const { data, refetch, isError: 못받음, error: 실패사유, isFetching: 지수받는중 } = useQuery({
    queryKey: ["dashboard-kr", "시가총액"],
    queryFn: () => dashboardApi.getKR(),
    staleTime: 60_000,
    refetchInterval: 대시보드주기,
    refetchIntervalInBackground: false,
  });

  // 환율: WebSocket 실시간 우선 → HTTP 폴백
  const { data: usRatesData } = useQuery({
    queryKey: ["dashboard-us-rates"],
    queryFn: () => dashboardApi.getUSRates(),
    staleTime: 300_000,
    refetchInterval: 빌때재촉<지표카드[]>(300_000),
  });
  const liveUsdkrw = liveIndices?.forex?.usdkrw ?? null;
  const usdkrwRate = useMemo(() => {
    if (liveUsdkrw) return liveUsdkrw;
    if (Array.isArray(usRatesData)) {
      return (usRatesData as any[]).find(isUsdKrwRow);
    }
    return null;
  }, [liveUsdkrw, usRatesData]);

  const prefetchIndex = useCallback((key: string) => {
    if (qc.getQueryData(["index-detail", key])) return;
    qc.prefetchQuery({ queryKey: ["index-detail", key], queryFn: () => dashboardApi.getIndexDetail(key), staleTime: 30_000 });
    // OHLCV는 실제 지수 상세 페이지 진입 시 로드 (대시보드 호버 프리페치 제거)
  }, [qc]);

  const [newsSort, setNewsSort] = useState<"latest" | "popular">("latest");
  const { data: newsData, isError: 뉴스못받음, error: 뉴스실패사유, refetch: 뉴스다시, isPending: 뉴스받는중 } = useQuery({
    queryKey: ["news", "kr", newsSort],
    queryFn: () => dashboardApi.getNews("kr", newsSort),
    // 정렬을 바꾸는 동안 앞 목록을 그대로 둔다 — 예전엔 인기순을 누르면 받는 동안 '표시할 뉴스가 없어요' 였다
    placeholderData: keepPreviousData,
    staleTime: 300_000,
    /* 기사가 없으면 몇 초 뒤 다시 물어본다.
       서버는 RSS 를 도는 데 시간이 걸리면 상한에서 끊고 배경에 넘긴다.
       5분 주기만 있으면 처음 연 사람은 "표시할 뉴스가 없어요" 를 보고
       **5분을 기다린다.** */
    refetchInterval: 빌때재촉<뉴스항목[]>(300_000),
    refetchIntervalInBackground: false,
  });

  /* 화면이 지수 목록을 들고 있지 않는다 — 서버가 준 것만 그린다.

     여기서 같은 일을 세 번 겪었다. 코스닥150 이 몇 달 동안 0 으로 떠
     있었고, 그걸 빼고 KRX 300 을 넣었더니 이번엔 KRX 300 이 안 나왔다.
     원인이 매번 달랐지만 되풀이되는 구조는 하나였다 —

       화면에 지수 이름을 적어 둔다 → 서버가 그 지수를 못 받는다
       → 화면은 적어 둔 이름대로 자리를 만든다 → 빈 카드/0 이 뜬다

     이름을 적어 두는 한 다음 후보에서 또 겪는다. 그래서 목록을
     서버 응답에서 만든다. 서버가 값을 못 받으면 응답에 안 실리고,
     그러면 화면에도 애초에 안 생긴다. 지수를 더 넣거나 뺄 때 화면을
     같이 고칠 일도 없어진다. */
  /* 지수 이름도 서버가 준 것을 쓴다 — 여기 따로 적어 둔 이름표는 카드에 넘기는 차례 탓에 한 번도 안 쓰였다(점검) */
  const 국내지수 = useMemo(() => {
    const 실시간 = new Map<string, any>();
    for (const r of liveIndices?.kr ?? []) if (쓸모있는지수(r)) 실시간.set(r.index, r);
    const 목록: any[] = [];
    const 본것 = new Set<string>();
    /* 순서는 서버가 준 차례를 따른다. 실시간 값이 있으면 그걸로 바꿔 끼운다 */
    for (const r of [...(data?.indices ?? []), ...(liveIndices?.kr ?? [])]) {
      const 쓸것 = 실시간.get(r?.index) ?? r;
      if (!쓸모있는지수(쓸것) || 본것.has(쓸것.index)) continue;
      본것.add(쓸것.index);
      목록.push(쓸것);
    }
    return 목록;
  }, [data?.indices, liveIndices?.kr]);

  const 지수칸 = use고른열(지수카드최소폭);
  const 지표칸 = use고른열(지표카드최소폭);

  return (
    <div className="flex flex-col gap-5">
      {/* 지수 */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <SectionTitle as="h2" className="mb-0">국내 지수</SectionTitle>
          <새로고침단추 시장="kr" 받는중={지수받는중} />
        </div>
        <div ref={지수칸.ref} style={지수칸.style} className={지수줄}>
          {못받음 && !data
            /* 실패하면 스켈레톤이 영원히 돌았다. 사용자에게는 '아직
               불러오는 중' 으로 보이는데 영영 안 온다 */
            ? <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            : !data
            ? [0, 1, 2, 3].map((i) => <div key={i} className="flex-shrink-0"><IndexCardSkeleton /></div>)
            : 국내지수.length === 0
            ? <지수없음 다시={() => refetch()} />
            : 국내지수.map((idx) => (
                <div key={idx.index} className="flex-shrink-0"
                  onMouseEnter={() => prefetchIndex(idx.index)}
                  onFocus={() => prefetchIndex(idx.index)}>
                  <IndexCard {...idx} name={idx.name ?? idx.index}
                    onClick={() => navigate(`/index/${idx.index}`)} />
                </div>
              ))
          }
        </div>
      </section>

      {/* 환율 / 금리 / 변동성 */}
      <section>
        {/* VKOSPI 가 이 줄에 들어오면서 제목이 내용과 안 맞게 됐다.
            해외 탭이 VIX 를 같은 자리에 두고 있어 짝을 맞춘 것이다 */}
        <SectionTitle as="h2" className="mb-3">환율 · 금리 · 변동성</SectionTitle>
        <div ref={지표칸.ref} style={지표칸.style} className={지표줄}>
          {!data && 못받음 ? (
            /* 못 받았으면 뼈대를 돌리지 않는다(예전엔 지수 줄만 고쳐 이 줄은 영원히 돌았다). 실시간으로 받은
               원/달러는 그래도 보인다 */
            <>
              {usdkrwRate && <ExtraCard name="원/달러" value={usdkrwRate.value} change={usdkrwRate.change}
                                        change_rate={usdkrwRate.change_rate} unit="원" />}
              <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            </>
          ) : !data ? (
            /* 뼈대는 평소 오는 장 수만큼(원/달러·금리 다섯·원/유로·원/100엔·
               VKOSPI·선물 = 10). PC 에서는 이 줄이 여러 줄로 감싸여서, 넉 장만
               깔면 값이 올 때 줄이 하나 늘며 아래 순위·뉴스가 밀려 내려갔다 */
            Array.from({ length: 10 }, (_, i) => <ExtraCardSkeleton key={i} />)
          ) : (
            <>
              {(usdkrwRate ?? data?.exchange) && (
                <ExtraCard
                  name="원/달러"
                  value={usdkrwRate?.value ?? data?.exchange?.value ?? data?.exchange?.usdkrw ?? 0}
                  change={usdkrwRate?.change ?? data?.exchange?.change ?? 0}
                  change_rate={usdkrwRate?.change_rate ?? data?.exchange?.change_rate ?? 0}
                  unit="원"
                  _demo={usdkrwRate ? undefined : data?.exchange?._demo}
                />
              )}
              {/* 막 깬 서버는 금리를 뒤에서 받는다 — 곧 다시 물어 채우는 동안 그 자리(원/달러·선물 뺀 여덟 장)를 비워 둔다.
                  안 그러면 값이 올 때 아래 순위·뉴스가 밀려 내려간다 */}
              {!data.rates?.length && 대시보드재촉중(qc.getQueryState(["dashboard-kr", "시가총액"])!)
                ? Array.from({ length: 8 }, (_, i) => <ExtraCardSkeleton key={i} />)
                : (data.rates ?? []).map((r: any, i: number) => (
                    <ExtraCard key={`${r.name}-${i}`} {...r} />
                  ))}
              {/* 선물 — 백엔드가 응답에 담아 보내는데 화면에서 안 쓰고
                  버리고 있었다. 대시보드를 열 때마다 KIS 선물 API 를
                  부르고 결과를 버린 셈이다.
                  값 이름이 price 라 ExtraCard 가 쓰는 value 로 옮긴다. */}
              {(data?.futures ?? []).map((f: any, i: number) => (
                <ExtraCard
                  key={`fut-${f.symbol ?? f.name}-${i}`}
                  name={f.name}
                  value={f.price ?? f.value ?? 0}
                  change={f.change ?? 0}
                  change_rate={f.change_rate ?? 0}
                  unit={f.unit ?? "pt"}
                />
              ))}
            </>
          )}
        </div>
      </section>

      <div className={순위뉴스칸}>
      <RankingPanel market="kr" navigate={navigate} />

      {/* 뉴스 */}
      <Card className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 pt-4 pb-2 classic:py-3 classic:border-b classic:border-border">
          <Newspaper size={16} className="text-text-muted classic:w-[14px] classic:h-[14px]" />
          <h2 className="text-lg font-bold tracking-tight text-text-primary classic:text-sm classic:font-semibold classic:tracking-normal">국내 금융뉴스</h2>
        </div>
        <div className="px-3 py-1">
          {뉴스못받음 && !newsData ? (
            /* 국내 언론사 49곳 중 상당수가 실패 중일 때가 있다.
               "기사가 없다" 와 "못 받았다" 는 사용자가 할 일이 다르다 */
            <못불러옴 compact 사유={뉴스실패사유} 다시={() => 뉴스다시()} />
          ) : (
            <NewsPanel news={newsData ?? []} sort={newsSort} onSortChange={setNewsSort} loading={뉴스받는중} />
          )}
        </div>
      </Card>
      </div>
    </div>
  );
});

/* ── 해외 탭 ─────────────────────────────────────────────── */
const USTab = memo(function USTab({ liveIndices, navigate }: { liveIndices: any; navigate: (p: string) => void }) {
  const qc = useQueryClient();
  const { data, refetch, isError: 못받음, error: 실패사유, isFetching: 지수받는중 } = useQuery({
    queryKey: ["dashboard-us", "시가총액"],
    queryFn: () => dashboardApi.getUS(),
    staleTime: 60_000,
    refetchInterval: 대시보드주기,
    refetchIntervalInBackground: false,
  });

  const { data: ratesData, isError: 금리못받음 } = useQuery({
    queryKey: ["dashboard-us-rates"],
    queryFn: () => dashboardApi.getUSRates(),
    staleTime: 300_000,
    refetchInterval: 빌때재촉<지표카드[]>(300_000),
  });

  const [newsSort, setNewsSort] = useState<"latest" | "popular">("latest");
  const { data: newsData, isError: 뉴스못받음, error: 뉴스실패사유, refetch: 뉴스다시, isPending: 뉴스받는중 } = useQuery({
    queryKey: ["news", "us", newsSort],
    queryFn: () => dashboardApi.getNews("us", newsSort),
    placeholderData: keepPreviousData,
    staleTime: 300_000,
    /* 기사가 없으면 몇 초 뒤 다시 물어본다.
       서버는 RSS 를 도는 데 시간이 걸리면 상한에서 끊고 배경에 넘긴다.
       5분 주기만 있으면 처음 연 사람은 "표시할 뉴스가 없어요" 를 보고
       **5분을 기다린다.** */
    refetchInterval: 빌때재촉<뉴스항목[]>(300_000),
    refetchIntervalInBackground: false,
  });

  const prefetchIndex = useCallback((key: string) => {
    if (qc.getQueryData(["index-detail", key])) return;
    qc.prefetchQuery({ queryKey: ["index-detail", key], queryFn: () => dashboardApi.getIndexDetail(key), staleTime: 30_000 });
  }, [qc]);

  /* 국내 탭과 같은 규칙 — 목록을 화면에 적어 두지 않고 서버가 준 것만 그린다 */
  const 해외지수 = useMemo(() => {
    const 실시간 = new Map<string, any>();
    for (const r of liveIndices?.us ?? []) if (쓸모있는지수(r)) 실시간.set(r.index, r);
    const 목록: any[] = [];
    const 본것 = new Set<string>();
    for (const r of [...(data?.indices ?? []), ...(liveIndices?.us ?? [])]) {
      const 쓸것 = 실시간.get(r?.index) ?? r;
      if (!쓸모있는지수(쓸것) || 본것.has(쓸것.index)) continue;
      본것.add(쓸것.index);
      목록.push(쓸것);
    }
    return 목록;
  }, [data?.indices, liveIndices?.us]);

  // rates: WebSocket 실시간 환율 반영 후 목록 구성
  const liveUsdkrwUS = liveIndices?.forex?.usdkrw ?? null;
  const rates: any[] = useMemo(() => {
    const base: any[] = ratesData?.length ? [...ratesData] : data?.rates?.length ? [...data.rates] :
      data?.exchange ? [{ name: "원/달러", value: data.exchange.value ?? data.exchange.usdkrw ?? 0, change: data.exchange.change ?? 0, change_rate: data.exchange.change_rate ?? 0, unit: "원" }] : [];
    // WebSocket으로 실시간 환율 덮어쓰기
    if (liveUsdkrwUS) {
      const idx = base.findIndex(isUsdKrwRow);
      // 실시간 값에는 단위가 없다 — 예전엔 해외 탭의 원/달러만 '원' 이 빠졌다(점검, 국내 탭·원/유로는 '원')
      const live = { unit: "원", ...liveUsdkrwUS, name: "원/달러" };
      if (idx >= 0) base[idx] = live; else base.unshift(live);
    }
    return base;
  }, [ratesData, data, liveUsdkrwUS]);

  const 지수칸 = use고른열(지수카드최소폭);
  const 지표칸 = use고른열(지표카드최소폭);

  return (
    <div className="flex flex-col gap-5">
      {/* 해외 지수 */}
      <section>
        <div className="flex items-center justify-between mb-3">
          <SectionTitle as="h2" className="mb-0">해외 지수</SectionTitle>
          <새로고침단추 시장="us" 받는중={지수받는중} />
        </div>
        <div ref={지수칸.ref} style={지수칸.style} className={지수줄}>
          {못받음 && !data
            ? <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            : !data
            ? [0, 1, 2, 3, 4].map((i) => <div key={i} className="flex-shrink-0"><IndexCardSkeleton /></div>)
            : 해외지수.length === 0
            ? <지수없음 다시={() => refetch()} />
            : 해외지수.map((idx) => (
                <div key={idx.index} className="flex-shrink-0"
                  onMouseEnter={() => prefetchIndex(idx.index)}
                  onFocus={() => prefetchIndex(idx.index)}>
                  <IndexCard {...idx} name={idx.name ?? idx.index}
                    onClick={() => navigate(`/index/${idx.index}`)} />
                </div>
              ))
          }
        </div>
      </section>

      {/* 환율 · 금리 · 국채 · 변동성(VIX) — 국내 탭의 '· 변동성' 과 짝 */}
      <section>
        <SectionTitle as="h2" className="mb-3">환율 · 금리 · 국채 · 변동성</SectionTitle>
        <div ref={지표칸.ref} style={지표칸.style} className={지표줄}>
          {!ratesData && !data && 금리못받음 && 못받음 ? (
            /* 둘 다 못 받았으면 뼈대를 영원히 돌리지 않는다 */
            <>
              {rates.map((r: any, i: number) => <ExtraCard key={`${r.name}-${i}`} {...r} />)}
              <못불러옴 compact 사유={실패사유} 다시={() => refetch()} />
            </>
          ) : !ratesData && !data ? (
            /* 국내 탭과 같은 까닭 — 평소 오는 여덟 장(환율 셋·미국 금리 넷·VIX)만큼 */
            Array.from({ length: 8 }, (_, i) => <ExtraCardSkeleton key={i} />)
          ) : (
            <>
              {rates.map((r: any, i: number) => <ExtraCard key={`${r.name}-${i}`} {...r} />)}
              {/* 국내 탭과 같은 까닭 — 원/달러만 온 동안 나머지 일곱 장 자리 */}
              {data && !ratesData?.length && !data.rates?.length && 대시보드재촉중(qc.getQueryState(["dashboard-us", "시가총액"])!)
                && Array.from({ length: 7 }, (_, i) => <ExtraCardSkeleton key={`뼈대-${i}`} />)}
            </>
          )}
        </div>
      </section>

      <div className={순위뉴스칸}>
      <RankingPanel market="us" navigate={navigate} />

      {/* 뉴스 */}
      <Card className="p-0 overflow-hidden">
        <div className="flex items-center gap-2 px-4 pt-4 pb-2 classic:py-3 classic:border-b classic:border-border">
          <Globe size={14} className="text-text-muted" />
          <h2 className="text-lg font-bold tracking-tight text-text-primary classic:text-sm classic:font-semibold classic:tracking-normal">해외 금융뉴스</h2>
        </div>
        <div className="px-3 py-1">
          {뉴스못받음 && !newsData ? (
            /* 국내 언론사 49곳 중 상당수가 실패 중일 때가 있다.
               "기사가 없다" 와 "못 받았다" 는 사용자가 할 일이 다르다 */
            <못불러옴 compact 사유={뉴스실패사유} 다시={() => 뉴스다시()} />
          ) : (
            <NewsPanel news={newsData ?? []} sort={newsSort} onSortChange={setNewsSort} loading={뉴스받는중} />
          )}
        </div>
      </Card>
      </div>
    </div>
  );
});

/* ── 메인 ────────────────────────────────────────────────── */
/** 실시간 연결이 이만큼 끊겨 있으면 받아 둔 값을 버린다 — 내 자산·관심종목과 같은 값(useLivePrices). 예전엔 끊긴
 *  뒤에도 마지막 실시간 값이 새로 받은 값을 계속 덮어, 머리에 '오프라인' 이 떠 있는데 지수가 그대로 멈춰 있었다(점검) */
export const 실시간_버림_ms = 45_000;

export default function Dashboard() {
  use문서제목("대시보드");
  const navigate = useNavigate();
  /* 국내·해외는 주소에 둔다 — 종목을 열었다 '뒤로' 오면 국내로 돌아가 있었다(점검) */
  const [주소, set주소] = useSearchParams();
  const tab: "kr" | "us" = 주소.get("m") === "us" ? "us" : "kr";
  const setTab = useCallback((t: "kr" | "us") => {
    set주소((이전) => {
      const 새 = new URLSearchParams(이전);
      if (t === "us") 새.set("m", "us"); else 새.delete("m");
      새.delete("rank");                       // 시장을 바꾸면 순위 기준은 처음(시가총액)부터
      return 새;
    }, { replace: true });
  }, [set주소]);
  const [liveIndices, setLiveIndices] = useState<any>(null);
  const [실시간때, set실시간때] = useState<number | null>(null);

  const { status: wsStatus } = useIndicesStream(
    useCallback((data: any) => { setLiveIndices(data); set실시간때(Date.now()); }, []),
    30,
  );
  useEffect(() => {
    if (wsStatus === "connected") return;
    const t = setTimeout(() => { setLiveIndices(null); set실시간때(null); }, 실시간_버림_ms);
    return () => clearTimeout(t);
  }, [wsStatus]);
  const 세션 = marketSession(tab === "kr" ? "KR" : "US");

  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        {/* 제목을 되돌렸다.
            하단 탭이 있으니 없어도 된다고 봤는데, 막상 지우니 화면이
            어디인지 알려 주는 것이 없어 어색했다. 하단 탭은 작고 화면
            맨 아래에 있어서 제목을 대신하지 못한다. */}
        <div>
          <h1 className="text-2xl font-bold text-text-primary">대시보드</h1>
        </div>
        <div className="flex items-center gap-3">
          {/* 다른 화면과 같은 실시간 표시 — 연결 중(노랑)·끊김(빨강)·휴장(회색)을 가른다. 예전엔 둘뿐이라 연결 중에도
              '오프라인'(빨강), 주말에도 '실시간' 이 깜빡였다(점검) */}
          <LiveBadge status={wsStatus} updatedAt={실시간때} session={세션} sessionLabel={SESSION_LABEL[세션]} />
          <Tabs
            fill={false}
            ariaLabel="시장 선택"
            idPrefix="dash"
            tabs={[
              { id: "kr", label: "국내", icon: Flag },
              { id: "us", label: "해외", icon: Globe },
            ]}
            active={tab}
            onChange={(id) => setTab(id as "kr" | "us")}
          />
        </div>
      </div>

      <div key={tab} className="tab-fade" id="dash-panel" role="tabpanel" aria-labelledby={`dash-tab-${tab}`}>
        {tab === "kr"
          ? <KRTab liveIndices={liveIndices} navigate={navigate} />
          : <USTab liveIndices={liveIndices} navigate={navigate} />
        }
      </div>
    </div>
  );
}
