/** 자산 고르기 — 검색, 대표 자산·조합, 내 포트폴리오와 관심종목에서 담기. */
import { useMemo, useState } from "react";
import { X, Check } from "lucide-react";
import { 고른칩 } from "@/components/ui";
import { useQuery } from "@tanstack/react-query";
import { useStockSearch } from "@/hooks/useStockSearch";
import { useAuthStore } from "@/store/authStore";
import { watchlistApi, watchlistFolderApi, portfolioApi } from "@/api/stocks";
import type { 배분자산 } from "@/api/stocks";
import { useExchangeRateLive } from "@/hooks/useExchangeRate";
import { 시세수명, 재촉주기, 재촉_횟수 } from "@/constants/portfolioQuery";
import { indexPricesBySymbol, lookupPrice } from "@/utils/prices";
import { 대표자산, 종류들, 담았나, 줄을자산으로, 포트폴리오를자산으로, type 자산종류 } from "./assets";

/** 내 자산 / 관심종목에서 담기 — **어느 묶음에서** 가져올지 먼저 고른다.
 *
 *  포트폴리오를 여럿 두는 사람이 많다(연금·주식계좌·아이 계좌…).
 *  전부 섞어 보여 주면 '연금 계좌만 백테스트해 보기' 를 아예 못 한다.
 *  관심목록의 폴더도 같은 이유다.
 *
 *  묶음이 하나뿐이면 고르는 줄을 안 그린다 — 고를 것이 없는데 조작칸만
 *  있으면 화면만 복잡해진다. */
function 내목록칸({
  어디, 묶음들, 고른묶음, 묶음바꾸기, 종목들, 받는중, 담은것, onPick, 통째로,
}: {
  어디: "내자산" | "관심";
  묶음들: { id: number; name: string }[];
  고른묶음: number | null;
  묶음바꾸기: (v: number | null) => void;
  종목들: 배분자산[];
  받는중: boolean;
  담은것: 배분자산[];
  onPick: (a: 배분자산) => void;
  /** '비중 그대로 담기' — 내 자산에서만 뜬다. 관심종목에는 비중이 없다. */
  통째로?: {
    누르기: () => void; 준비됐나: boolean; 종목수: number;
    /** 아직 시세를 못 받은 종목 수. 0 이 아니면 그 종목은 매입금액으로 잡힌다 */
    시세없는수: number;
    /** 비중에 쓰는 원/달러. 달러 종목이 없으면 null — 비중에 영향이 없다 */
    환율: number | null;
    /** 그 환율이 실제로 받아 온 값인가(아니면 어림값 1350) */
    환율진짜: boolean;
  };
}) {
  const 묶음말 = 어디 === "내자산" ? "포트폴리오" : "폴더";
  const 고른이름 = 묶음들.find((x) => x.id === 고른묶음)?.name;

  return (
    <>
      {묶음들.length > 1 && (
        <div className="flex flex-col gap-1.5">
          <span className="text-2xs text-text-muted">{묶음말} 고르기</span>
          <div className="flex gap-1.5 flex-wrap">
            <고른칩 작게 고름={고른묶음 == null} onClick={() => 묶음바꾸기(null)}
                    ariaLabel={`${묶음말} 전체`}>전체</고른칩>
            {묶음들.map((x) => (
              <고른칩 key={x.id} 작게 고름={고른묶음 === x.id}
                      onClick={() => 묶음바꾸기(x.id)}
                      ariaLabel={`${묶음말} ${x.name}`}>{x.name}</고른칩>
            ))}
          </div>
        </div>
      )}

      {/* ── 비중 그대로 통째로 담기 ──
          종목을 하나씩 눌러 담으면 비중이 **똑같이 나뉜다**(자산더하기).
          그건 내가 굴리는 것과 다른 포트폴리오다. 이 단추 하나가
          '내 배분 그대로' 라는 이 기능의 본론이라 목록 위에 크게 둔다. */}
      {통째로 && !받는중 && 통째로.종목수 > 0 && (
        <div className="flex flex-col gap-1">
          <button
            onClick={통째로.누르기}
            disabled={!통째로.준비됐나}
            aria-label="이 포트폴리오를 비중 그대로 담기"
            className="w-full px-3 py-2 rounded-lg bg-accent-blue/10 border border-accent-blue/40
                       text-xs font-medium text-accent-blue hover:bg-accent-blue/20
                       disabled:opacity-50 transition-colors break-keep"
          >
            {통째로.준비됐나
              ? `이 ${묶음말} 비중 그대로 담기 (${통째로.종목수}개)`
              : "시세를 받는 중…"}
          </button>

          {/* **무엇을 기준으로 비중을 매겼는지 적는다.**
              비중은 평가금액 기준이라 시세와 환율이 정한다. 둘 중
              하나라도 어림값이면 비중이 그만큼 어긋난 채로 지난 20년을
              재게 되는데, 안 적으면 화면에는 아무 표시도 안 난다. */}
          {통째로.시세없는수 > 0 && (
            <p className="text-2xs text-accent-yellow/90 px-1 break-keep">
              {통째로.시세없는수}개는 아직 시세를 못 받았어요. 계속 받는 중이라
              잠시 뒤 누르면 지금 값으로 비중이 잡혀요
              (지금 담으면 그 종목만 매입금액 기준이에요).
            </p>
          )}
          {통째로.환율 != null && (
            <p className={`text-2xs px-1 break-keep ${
              통째로.환율진짜 ? "text-text-dim" : "text-accent-yellow/90"}`}>
              {통째로.환율진짜
                ? `달러 종목은 원/달러 ${Math.round(통째로.환율).toLocaleString()}원으로 환산해 비중을 매겨요.`
                : `환율을 못 받아 어림값 ${Math.round(통째로.환율).toLocaleString()}원을 써요 — 달러 종목 비중이 조금 어긋날 수 있어요.`}
            </p>
          )}
        </div>
      )}

      {받는중 ? (
        <p className="text-xs text-text-dim px-1 py-3">가져오는 중…</p>
      ) : 종목들.length === 0 ? (
        /* **어디가 비었는지** 적는다. '종목이 없어요' 만 있으면 고른
           묶음이 빈 것인지 전체가 빈 것인지 알 수 없다. */
        <p className="text-xs text-text-dim px-1 py-3 break-keep">
          {고른이름
            ? `'${고른이름}' ${묶음말}에 종목이 없어요.`
            : `${어디 === "내자산" ? "내 자산" : "관심종목"}에 종목이 없어요.`}
          {" '검색' 으로 찾아서 담을 수 있어요."}
        </p>
      ) : (
        <ul className="flex flex-col max-h-56 overflow-y-auto">
          {종목들.map((자산) => {
            const 이미 = 담았나(담은것, 자산.symbol);
            return (
              <li key={자산.symbol}>
                <button
                  disabled={이미}
                  aria-label={`${자산.name} 담기`}
                  className="w-full text-left px-2 py-2 rounded-lg hover:bg-bg-card flex items-center gap-2 disabled:opacity-40"
                  onClick={() => onPick(자산)}
                >
                  <span className="text-sm text-text-primary truncate flex-1">{자산.name}</span>
                  <span className="text-2xs text-text-dim flex-shrink-0">{자산.symbol}</span>
                  {이미 && <Check size={14} className="text-accent-green flex-shrink-0" />}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}

/** 자산 고르기 — 종류별 대표 · 내 자산 · 관심종목 · 검색 */
export function 자산고르기({ 담은것, onPick, onPickMany, onClose }: {
  담은것: 배분자산[];
  onPick: (a: 배분자산) => void;
  /** 포트폴리오를 비중 그대로 통째로 — 담은 목록을 **갈아 끼운다** */
  onPickMany: (r: { 자산들: 배분자산[]; 전체수: number; 담은비율: number;
                    어디서: string }) => void;
  onClose: () => void;
}) {
  const { query, setQuery, results, searching } = useStockSearch();
  const { isLoggedIn } = useAuthStore();
  const [칸, set칸] = useState<"대표" | "내자산" | "관심" | "검색">("대표");
  const [종류, set종류] = useState<자산종류>("주식");
  /* null 은 '아직 안 골랐다' 가 아니라 **전체**다. 포트폴리오가 하나뿐인
     사람에게 굳이 한 번 더 고르게 할 이유가 없어 전체로 시작한다. */
  const [고른포폴, set고른포폴] = useState<number | null>(null);
  const [고른폴더, set고른폴더] = useState<number | null>(null);

  /* 로그인 안 했으면 부르지 않는다. 서버가 빈 배열을 주더라도 안 쓸
     요청을 보낼 이유가 없다 — 0.15 CPU 짜리 서버다.
     칸을 열 때만 부르는 것도 같은 이유다. */
  const { data: 포폴들 = [] } = useQuery({
    queryKey: ["bt-portfolios"],
    queryFn: portfolioApi.getPortfolios,
    enabled: isLoggedIn && 칸 === "내자산",
    staleTime: 300_000,
  });
  const { data: 폴더들 = [] } = useQuery({
    queryKey: ["bt-folders"],
    queryFn: watchlistFolderApi.getFolders,
    enabled: isLoggedIn && 칸 === "관심",
    staleTime: 300_000,
  });
  const { data: 보유 = [], isLoading: 보유로딩 } = useQuery({
    /* 고른 포트폴리오가 열쇠에 들어간다 — 안 넣으면 바꿔도 캐시가
       옛 목록을 그대로 돌려준다. */
    queryKey: ["bt-holdings", 고른포폴],
    queryFn: () => portfolioApi.getItems(고른포폴 ?? undefined, 고른포폴 == null),
    enabled: isLoggedIn && 칸 === "내자산",
    staleTime: 300_000,
  });
  const { data: 관심 = [], isLoading: 관심로딩 } = useQuery({
    queryKey: ["bt-watchlist", 고른폴더],
    queryFn: () => watchlistApi.getItems(undefined, 고른폴더 ?? undefined),
    enabled: isLoggedIn && 칸 === "관심",
    staleTime: 300_000,
  });

  /** 줄들을 담을 수 있는 모양으로. 같은 종목이 두 번 있으면 한 번만
   *  보여 준다 — 두 줄이면 어느 쪽을 눌러야 하는지 고민하게 된다. */
  const 골라내기 = (줄들: any[]) => {
    const 나온것: 배분자산[] = [];
    const 본것 = new Set<string>();
    for (const x of 줄들 ?? []) {
      const a = 줄을자산으로(x);
      if (!a || 본것.has(a.symbol)) continue;
      본것.add(a.symbol);
      나온것.push(a);
    }
    return 나온것;
  };
  const 보유들 = useMemo(() => 골라내기(보유 as any[]), [보유]);
  const 관심들 = useMemo(() => 골라내기(관심 as any[]), [관심]);

  /* ── '비중 그대로 담기' 에 필요한 것 두 가지 ──
   *
   *  비중은 **평가금액** 기준이므로 시세와 환율이 있어야 한다. 목록만
   *  보는 사람에게는 필요 없어서, 내 자산 칸을 열고 종목이 있을 때만
   *  부른다 — 0.15 CPU 짜리 서버다.
   *
   *  못 받아도 담기는 된다. 시세가 없는 줄은 매입금액으로 대신 세므로
   *  (utils/holdings) 비중이 얼추 맞는다. 0 으로 두면 그 종목만 0% 가
   *  되고 나머지가 통째로 부풀려지는데, 그쪽이 훨씬 나쁘다. */
  const 시세볼것 = useMemo(
    () => (보유 as any[]).filter((x) => x?.assetClass !== "현금" && x?.symbol),
    [보유]);
  const { data: 시세들, isFetching: 시세받는중 } = useQuery({
    queryKey: ["bt-holding-prices",
               시세볼것.map((x: any) => `${x.market}:${x.symbol}`).join(",")],
    queryFn: () => watchlistApi.getPrices(
      시세볼것.map((x: any) => x.symbol), 시세볼것.map((x: any) => x.market)),
    enabled: isLoggedIn && 칸 === "내자산" && 시세볼것.length > 0,
    staleTime: 시세수명,
    /* ── 못 받은 종목은 **다시 받는다** ──
     *
     *  서버는 시세를 모으는 데 몇 초까지만 쓰고, 못 채운 종목은 price 를
     *  비운 채 돌려준다 — 화면이 통째로 멈추는 것을 막으려는 것이다.
     *  못 받은 것은 서버가 배경에서 마저 받아 캐시에 넣으므로, 몇 초 뒤
     *  한 번 더 물어보면 그때는 곧바로 나온다.
     *
     *  한 번만 묻고 말면 그 종목은 **매입금액**으로 비중이 매겨진다.
     *  10년 전에 산 종목이면 지금 가치와 크게 다르고, 그 차이가 그대로
     *  백테스트의 비중이 된다 — 화면에는 아무 표시도 안 난다.
     *
     *  내 자산 화면이 이미 같은 방식으로 재촉한다. 주기·횟수를 그
     *  상수에서 그대로 가져온다 — 여기서 따로 정하면 같은 '받는 중'
     *  인데 두 화면이 다른 속도로 깜빡인다. */
    refetchInterval: (q) => {
      const 아직 = ((q.state.data ?? []) as any[])
        .filter((p) => p?.price == null).length;
      if (아직 === 0) return false;         // 다 받았으면 그만 묻는다
      /* 몇 번만 재촉한다. 영영 못 받는 종목이 섞여 있으면(상장폐지·
         야후가 모르는 심볼) 영원히 두드리게 된다 — 그건 서버를 제일
         세게 때리는 짓이고, 그런다고 값이 생기지도 않는다. */
      return q.state.dataUpdateCount <= 재촉_횟수 ? 재촉주기 : false;
    },
    refetchIntervalInBackground: false,
  });
  const { 환율, 진짜인가: 환율진짜 } = useExchangeRateLive();
  const 시세표 = useMemo(() => indexPricesBySymbol(시세들), [시세들]);

  /** 아직 시세를 못 받은 종목 수 — 화면에 그대로 적는다. */
  const 시세없는수 = useMemo(
    () => 시세볼것.filter((x: any) => lookupPrice(시세표, x.symbol)?.price == null).length,
    [시세볼것, 시세표]);

  /** 달러 종목이 섞여 있나 — 없으면 환율이 비중에 아무 영향이 없다 */
  const 달러섞였나 = useMemo(
    () => (보유 as any[]).some((x) => x?.market === "US" || x?.market === "ETF"),
    [보유]);

  const 통째로담기 = () => {
    const 나온것 = 포트폴리오를자산으로(
      보유 as any[],
      (symbol) => {
        const d = lookupPrice(시세표, symbol);
        return d?.price ?? null;
      },
      환율,
    );
    if (!나온것.자산들.length) return;
    onPickMany({
      ...나온것,
      어디서: 포폴들.find((x: any) => x.id === 고른포폴)?.name ?? "내 자산 전체",
    });
  };

  return (
    <div className="flex flex-col gap-2 p-3 rounded-xl border border-accent-blue/40 bg-bg-elevated">
      <div className="flex items-center justify-between gap-2">
        <div className="flex gap-1.5 flex-wrap">
          {/* '내 목록' 하나였던 것을 **내 자산**과 **관심종목**으로 갈랐다.
              둘은 뜻이 다르다 — 하나는 실제로 가진 것, 하나는 지켜보는
              것이다. 섞어 놓으면 '이 종목을 내가 가진 건가' 를 표시로만
              구분해야 하고, 무엇보다 어느 포트폴리오·어느 폴더에서
              가져올지를 고를 수가 없다. */}
          {([["대표", "종류별", "종류별 대표"],
             ["내자산", "내 자산", "내 자산에서"],
             ["관심", "관심종목", "관심종목에서"],
             ["검색", "검색", "검색해서"]] as const).map(([k, 글, 읽기]) => (
            <고른칩 key={k} 작게 고름={칸 === k} onClick={() => set칸(k)} ariaLabel={읽기}>
              {글}
            </고른칩>
          ))}
        </div>
        <button onClick={onClose} aria-label="자산 고르기 닫기" className="p-1.5 text-text-dim hover:text-text-primary">
          <X size={16} />
        </button>
      </div>

      {/* ── 종류별 대표 ── */}
      {칸 === "대표" && (
        <>
          <div className="flex gap-1.5">
            {종류들.map((g) => (
              <고른칩 key={g} 작게 고름={종류 === g} className="flex-1"
                      onClick={() => set종류(g)} ariaLabel={`${g} 자산`}>{g}</고른칩>
            ))}
          </div>
          <ul className="flex flex-col max-h-56 overflow-y-auto">
            {대표자산.filter((x) => x.종류 === 종류).map((x) => {
              const 이미 = 담았나(담은것, x.symbol);
              return (
                <li key={x.symbol}>
                  <button
                    disabled={이미}
                    aria-label={`${x.name} 담기`}
                    className="w-full text-left px-2 py-2 rounded-lg hover:bg-bg-card flex items-center gap-2 disabled:opacity-40"
                    onClick={() => onPick({ symbol: x.symbol, market: x.market, name: x.name, weight: 0 })}
                  >
                    <div className="min-w-0 flex-1">
                      <p className="text-sm text-text-primary truncate">{x.name}</p>
                      <p className="text-2xs text-text-dim truncate">{x.설명} · {x.symbol}</p>
                    </div>
                    {/* 언제부터 있는 자산인지 적는다. 2020년에 생긴 것으로는
                        2008년을 재 볼 수 없는데, 그걸 모르면 '기간이 짧아졌다'
                        는 말만 보고 왜인지 알 수 없다. */}
                    <span className="text-2xs text-text-dim flex-shrink-0">{x.부터}~</span>
                    {이미 && <Check size={14} className="text-accent-green flex-shrink-0" />}
                  </button>
                </li>
              );
            })}
          </ul>
        </>
      )}

      {/* ── 내 목록 ── */}
      {/* ── 내 자산 · 관심종목 ── */}
      {(칸 === "내자산" || 칸 === "관심") && (
        !isLoggedIn ? (
          <p className="text-xs text-text-dim px-1 py-3 break-keep">
            로그인하면 {칸 === "내자산" ? "내 자산" : "관심종목"}에서 바로 담을 수 있어요.
          </p>
        ) : (
          <내목록칸
            어디={칸}
            묶음들={칸 === "내자산"
              ? (포폴들 as any[]).map((x) => ({ id: x.id, name: x.name }))
              : (폴더들 as any[]).map((x) => ({ id: x.id, name: x.name }))}
            고른묶음={칸 === "내자산" ? 고른포폴 : 고른폴더}
            묶음바꾸기={칸 === "내자산" ? set고른포폴 : set고른폴더}
            종목들={칸 === "내자산" ? 보유들 : 관심들}
            받는중={칸 === "내자산" ? 보유로딩 : 관심로딩}
            담은것={담은것}
            onPick={onPick}
            통째로={칸 === "내자산"
              ? { 누르기: 통째로담기,
                  //: 시세를 받는 동안에도 누를 수는 있게 두면 매입금액
                  //  기준 비중이 들어간다 — 잠깐 기다렸다 받는 쪽이 맞다.
                  준비됐나: !시세받는중,
                  종목수: 보유들.length,
                  시세없는수,
                  환율: 달러섞였나 ? 환율 : null,
                  환율진짜 }
              : undefined}
          />
        )
      )}

      {/* ── 검색 ── */}
      {칸 === "검색" && (
        <>
          <input
            autoFocus
            className="bg-bg-primary border border-border rounded-lg px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent-blue"
            placeholder="종목명 또는 코드 (예: AAPL, 005930, 삼성)"
            aria-label="자산 검색"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {searching && <p className="text-xs text-text-dim px-1">찾는 중…</p>}
          {!searching && query.trim() && results.length === 0 && (
            <p className="text-xs text-text-dim px-1">찾는 종목이 없어요</p>
          )}
          {results.length > 0 && (
            <ul className="flex flex-col max-h-56 overflow-y-auto">
              {results.slice(0, 20).map((x: any) => {
                const 이미 = 담았나(담은것, x.symbol);
                return (
                  <li key={`${x.market}:${x.symbol}`}>
                    <button
                      disabled={이미}
                      aria-label={`${x.name} 담기`}
                      className="w-full text-left px-2 py-2 rounded-lg hover:bg-bg-card flex items-center gap-2 disabled:opacity-40"
                      onClick={() => onPick({ symbol: x.symbol, market: x.market, name: x.name, weight: 0 })}
                    >
                      <span className="text-sm text-text-primary truncate flex-1">{x.name}</span>
                      <span className="text-2xs text-text-dim flex-shrink-0">{x.symbol} · {x.market}</span>
                      {이미 && <Check size={14} className="text-accent-green flex-shrink-0" />}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}

      {/* 현금은 어느 칸에서도 검색으로 안 나온다. 자산배분에서 '현금 20%'
          는 아주 흔한 구성이라 늘 보이는 자리에 둔다 — 없으면 그 조합을
          아예 못 만든다. */}
      <button
        onClick={() => onPick({ symbol: "현금", market: "KR", name: "현금", weight: 0 })}
        disabled={담았나(담은것, "현금")}
        className="self-start px-2.5 py-1 rounded-full text-2xs font-medium border border-border text-text-muted hover:text-text-primary disabled:opacity-40"
      >
        + 현금
      </button>
    </div>
  );
}
