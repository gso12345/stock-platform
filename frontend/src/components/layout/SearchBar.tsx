import { useState, useEffect, useRef, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { Search, X, Clock, TrendingUp, Plus, Check } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";
import { watchlistApi, watchlistFolderApi } from "@/api/stocks";
import { useAuthStore } from "@/store/authStore";
import { 시장글 } from "@/utils/etf";
import { 최근검색_열쇠 } from "@/utils/deviceTraces";

interface SR {
  symbol: string;
  /** 해외 종목은 한글 이름(서버가 별칭 → 네이버 순으로 바꿔 준다) */
  name: string;
  /** 해외 종목의 영문 이름 — 한글 이름을 모르면 없다 */
  name_en?: string | null;
  market: string;
  type: string;
  exchange: string;
  price?: number | null;
  change_rate?: number | null;
  currency?: string;
}

const MARKET_STYLE: Record<string, string> = {
  KR:  "bg-accent-blue/15 text-accent-blue border-accent-blue/30",
  US:  "bg-accent-green/15 text-accent-green border-accent-green/30",
  ETF: "bg-accent-purple/15 text-accent-purple border-accent-purple/30",
};

/* 해외 종목 이름은 서버의 한글 이름(ticker_service.KO_NAME_MAP 의 첫 이름)과 같게 — 검색 결과·종목 상세와 한 이름 */
const POPULAR: SR[] = [
  {symbol:"AAPL",     name:"애플",               market:"US",  type:"EQUITY",exchange:"NASDAQ"},
  {symbol:"NVDA",     name:"엔비디아",           market:"US",  type:"EQUITY",exchange:"NASDAQ"},
  {symbol:"TSLA",     name:"테슬라",             market:"US",  type:"EQUITY",exchange:"NASDAQ"},
  {symbol:"005930.KS",name:"삼성전자",           market:"KR",  type:"EQUITY",exchange:"KOSPI"},
  {symbol:"000660.KS",name:"SK하이닉스",         market:"KR",  type:"EQUITY",exchange:"KOSPI"},
  {symbol:"035420.KS",name:"NAVER",             market:"KR",  type:"EQUITY",exchange:"KOSPI"},
  {symbol:"SPY",      name:"S&P500 ETF",        market:"ETF", type:"ETF",   exchange:"NYSE"},
  {symbol:"035720.KQ",name:"카카오",             market:"KR",  type:"EQUITY",exchange:"KOSDAQ"},
];

const getRecent  = (): SR[] => { try { return JSON.parse(localStorage.getItem(최근검색_열쇠)??"[]"); } catch { return []; } };
const saveRecent = (i: SR)  => { const p=[i,...getRecent().filter(r=>r.symbol!==i.symbol)].slice(0,8); localStorage.setItem(최근검색_열쇠,JSON.stringify(p)); };

export default function SearchBar() {
  const navigate = useNavigate();
  const { isLoggedIn } = useAuthStore();
  const [open, setOpen]       = useState(false);
  const [query, setQuery]     = useState("");
  const [results, setResults] = useState<SR[]>([]);
  const [loading, setLoading] = useState(false);
  const [cursor, setCursor]   = useState(0);
  const [recent, setRecent]   = useState<SR[]>([]);
  const [added, setAdded]     = useState<Set<string>>(new Set());
  const [folderDropdown, setFolderDropdown] = useState<string | null>(null);

  const inputRef          = useRef<HTMLInputElement>(null);
  const containerRef      = useRef<HTMLDivElement>(null);
  const folderDropdownRef = useRef<HTMLDivElement>(null);
  const debounce          = useRef<ReturnType<typeof setTimeout>|null>(null);

  const { data: folders = [] } = useQuery({
    queryKey: ["watchlist-folders"],
    queryFn: () => watchlistFolderApi.getFolders(),
    enabled: isLoggedIn,
    staleTime: 60_000,
  });

  /* 폴더 드롭다운 외부 클릭 닫기 */
  useEffect(() => {
    if (!folderDropdown) return;
    const h = (e: MouseEvent) => {
      if (folderDropdownRef.current && !folderDropdownRef.current.contains(e.target as Node)) {
        setFolderDropdown(null);
      }
    };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [folderDropdown]);

  // 포커스 타이머는 ref로 들고 있다가 닫힐 때/언마운트 때 정리한다
  const focusTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const openSearch = () => {
    setRecent(getRecent());
    setOpen(true);
    if (focusTimer.current) clearTimeout(focusTimer.current);
    focusTimer.current = setTimeout(() => inputRef.current?.focus(), 10);
  };
  useEffect(() => () => { if (focusTimer.current) clearTimeout(focusTimer.current); }, []);

  const closeSearch = useCallback(() => {
    setOpen(false);
    setQuery("");
    setResults([]);
    setFolderDropdown(null);
    inputRef.current?.blur();
  }, []);

  /* Esc 닫기 */
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === "Escape" && open) closeSearch();
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, closeSearch]);

  /* 외부 클릭 닫기 */
  useEffect(() => {
    if (!open) return;
    const h = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) closeSearch();
    };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [open, closeSearch]);

  /* 검색 */
  useEffect(() => {
    if (debounce.current) clearTimeout(debounce.current);
    if (!query.trim()) { setResults([]); setLoading(false); return; }
    setLoading(true);
    debounce.current = setTimeout(async () => {
      try {
        const { data } = await api.get<{ results: SR[] }>("/search", { params: { q: query } });
        setResults(data.results ?? []);
        setCursor(0);
      } catch { setResults([]); }
      finally { setLoading(false); }
    }, 250);
  }, [query]);

  const goTo = useCallback((item: SR) => {
    saveRecent(item);
    /* 관리자 화면의 '검색 트렌드' 재료 — 무엇을 쳤나가 아니라 무엇을
       찾았나를 센다. 화면 이동을 붙잡으면 안 되므로 기다리지 않고,
       실패해도 사용자에게 알릴 것이 없다 */
    api.post("/search/picked", {
      symbol: item.symbol, market: item.market, name: item.name ?? "",
    }).catch(() => {});
    closeSearch();
    navigate(`/stocks/${item.market}/${encodeURIComponent(item.symbol)}`);
  }, [navigate, closeSearch]);

  const doAdd = useCallback(async (item: SR, folderId?: number | null) => {
    setFolderDropdown(null);
    try {
      await watchlistApi.addItem({ symbol: item.symbol, market: item.market as any, name: item.name, watchlist_id: 1, folder_id: folderId ?? undefined });
      setAdded(prev => new Set([...prev, item.symbol]));
      setTimeout(() => setAdded(prev => { const n = new Set(prev); n.delete(item.symbol); return n; }), 3000);
    } catch {}
  }, []);

  const handlePlusClick = useCallback((e: React.MouseEvent, item: SR) => {
    e.stopPropagation();
    if (!isLoggedIn) {
      closeSearch();
      navigate("/login");
      return;
    }
    const folderList = folders as any[];
    if (folderList.length > 0) {
      setFolderDropdown(prev => prev === item.symbol ? null : item.symbol);
      return;
    }
    doAdd(item, null);
  }, [isLoggedIn, navigate, folders, doAdd, closeSearch]);

  const activeList = query ? results : POPULAR;

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.nativeEvent.isComposing) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setCursor(c => Math.min(c + 1, activeList.length - 1)); }
    if (e.key === "ArrowUp")   { e.preventDefault(); setCursor(c => Math.max(c - 1, 0)); }
    if (e.key === "Enter" && activeList[cursor]) { e.preventDefault(); goTo(activeList[cursor]); }
  };

  const fmtPrice = (item: SR) => {
    if (!item.price) return null;
    return item.market === "KR" ? `₩${item.price.toLocaleString("ko-KR")}` : `$${item.price.toFixed(2)}`;
  };

  const dispSym = (s: string) => s.replace(".KS","").replace(".KQ","");

  return (
    /* min-w-0 — 검색창이 줄어든다. 없으면 입력칸의 제 폭(글자 20개)만큼 버텨서, 폭 360px 폰은 옆의 '로그인' 이 화면 밖으로
       38px 잘리고 320px 폰은 아예 안 보였다 */
    <div ref={containerRef} className="relative w-full min-w-0 max-w-xs md:max-w-sm">
      {/* 검색 입력창 */}
      {/* 새 디자인(A. 맑음) — 테두리 없이 머리 줄(바닥색) 위의 흰 칸. 펼치면 파란 테두리와 그림자 */}
      <div className={`flex items-center gap-2 px-3 py-2 rounded-xl border transition-all ${
        open ? "border-accent-blue/60 bg-bg-card shadow-float" : "border-transparent bg-bg-card hover:border-border-light classic:border-border classic:bg-bg-elevated"
      }`}>
        <Search size={16} className="text-text-muted flex-shrink-0 classic:w-[13px] classic:h-[13px]" />
        <input
          ref={inputRef}
          className="flex-1 bg-transparent text-sm text-text-primary placeholder-text-muted focus:outline-none min-w-0"
          placeholder="종목 검색..."
          value={query}
          onChange={(e) => { setQuery(e.target.value); if (!open) setOpen(true); }}
          onFocus={openSearch}
          onKeyDown={onKeyDown}
          autoComplete="off"
          spellCheck={false}
        />
        {loading && <div className="w-3.5 h-3.5 border border-accent-blue border-t-transparent rounded-full animate-spin flex-shrink-0"/>}
        {query && !loading && (
          <button aria-label="검색어 지우기" onMouseDown={(e) => { e.preventDefault(); setQuery(""); setResults([]); inputRef.current?.focus(); }}
            className="text-text-muted hover:text-text-primary transition-colors flex-shrink-0">
            <X size={13}/>
          </button>
        )}
      </div>

      {/* 드롭다운 */}
      {open && (
        /* 휴대폰은 화면 폭을 다 쓴다(머리 줄의 양옆 여백 0.75rem 씩만 뺀다) — 검색창 폭(224px)에 맞추면 종목 이름이 서너
           글자에서 잘렸다 */
        <div className="absolute top-full left-0 w-[calc(100vw-1.5rem)] md:w-full mt-2 rounded-xl border border-border bg-bg-card shadow-float z-50 overflow-hidden slide-up"
             style={{ maxHeight: 420 }}>

          {/* 검색 결과 없음 */}
          {query && !loading && results.length === 0 && (
            <div className="py-8 text-center">
              <p className="text-text-muted text-sm">"{query}"에 대한 결과 없음</p>
              <p className="text-text-dim text-xs mt-1">예: <span className="font-mono">005930</span> · <span className="font-mono">AAPL</span> · <span className="font-mono">삼성전자</span></p>
            </div>
          )}

          {/* 검색 결과 */}
          {query && results.length > 0 && (
            <ul className="overflow-y-auto" style={{ maxHeight: 380 }}>
              {results.map((item, i) => {
                const isAdded = added.has(item.symbol);
                const priceStr = fmtPrice(item);
                return (
                  <li key={item.symbol}>
                    <div className={`flex items-center gap-3 px-3 py-2.5 border-b border-border last:border-0 cursor-pointer transition-colors ${
                      i === cursor ? "bg-bg-elevated" : "hover:bg-bg-hover"
                    }`}
                      onMouseDown={(e) => { e.preventDefault(); goTo(item); }}
                      onMouseEnter={() => setCursor(i)}
                    >
                      <div className={`w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 text-2xs font-black border ${MARKET_STYLE[시장글(item.market, item.name)] ?? MARKET_STYLE.US}`}>
                        {시장글(item.market, item.name)}
                      </div>
                      <div className="flex-1 min-w-0">
                        {/* 이름이 먼저 — 검색은 특히 그렇다. 이름을 쳐서 찾은
                            결과인데 코드가 먼저 보이면 내가 찾던 게 맞는지
                            한 번 더 읽어야 한다 */}
                        <p className="text-base font-semibold text-text-primary truncate">{item.name}</p>
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="font-mono text-xs text-text-muted flex-shrink-0">{dispSym(item.symbol)}</span>
                          <span className="text-2xs text-text-dim flex-shrink-0">{item.exchange}</span>
                          {/* 영문으로 찾은 사람도 맞는 회사인지 알아보게 — 해외 종목 이름은 한글이다 */}
                          {item.name_en && <span className="text-2xs text-text-dim truncate">{item.name_en}</span>}
                        </div>
                      </div>
                      {priceStr && (
                        <div className="text-right flex-shrink-0 mr-1">
                          <div className="text-xs font-mono text-text-primary">{priceStr}</div>
                          {item.change_rate != null && (
                            <div className={`text-2xs font-mono ${item.change_rate >= 0 ? "text-accent-green" : "text-accent-red"}`}>
                              {item.change_rate >= 0 ? "+" : ""}{item.change_rate.toFixed(2)}%
                            </div>
                          )}
                        </div>
                      )}
                      <div className="relative flex-shrink-0" ref={folderDropdown === item.symbol ? folderDropdownRef : null}>
                        <button onMouseDown={(e) => { e.preventDefault(); handlePlusClick(e, item); }}
                          className={`w-6 h-6 rounded-lg flex items-center justify-center transition-all ${
                            isAdded ? "bg-accent-green/20 text-accent-green" : "bg-bg-elevated text-text-muted hover:bg-accent-blue/20 hover:text-accent-blue"
                          }`} title={isAdded ? "추가됨" : "관심종목 추가"}>
                          {isAdded ? <Check size={11}/> : <Plus size={11}/>}
                        </button>
                        {folderDropdown === item.symbol && (
                          <div className="absolute right-0 top-full mt-1 z-50 w-40 rounded-xl border border-border bg-bg-card shadow-float overflow-hidden">
                            {(folders as any[]).map((f: any, idx: number) => (
                              <button
                                key={f.id}
                                onMouseDown={(e) => { e.preventDefault(); e.stopPropagation(); doAdd(item, f.id); }}
                                className={`w-full text-left px-3 py-2 text-sm text-text-secondary hover:bg-bg-elevated transition-colors truncate ${idx > 0 ? "border-t border-border" : ""}`}
                              >
                                {f.name}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}

          {/* 기본 화면 (쿼리 없을 때) */}
          {!query && (
            <div className="overflow-y-auto" style={{ maxHeight: 400 }}>
              {/* 최근 검색 */}
              {recent.length > 0 && (
                <>
                  <div className="px-3 pt-3 pb-1.5 flex items-center justify-between">
                    <div className="flex items-center gap-1.5">
                      <Clock size={11} className="text-text-dim"/>
                      <span className="text-2xs font-semibold text-text-dim classic:uppercase classic:tracking-widest">최근 검색</span>
                    </div>
                    <button onMouseDown={(e) => { e.preventDefault(); localStorage.removeItem(최근검색_열쇠); setRecent([]); }}
                      className="text-2xs text-text-dim hover:text-text-muted transition-colors">전체 삭제</button>
                  </div>
                  {recent.map(item => (
                    <div key={item.symbol}
                      className="flex items-center gap-3 px-3 py-2.5 hover:bg-bg-hover cursor-pointer border-b border-border last:border-0 transition-colors"
                      onMouseDown={(e) => { e.preventDefault(); goTo(item); }}
                    >
                      <div className={`w-7 h-7 rounded-lg flex items-center justify-center flex-shrink-0 text-2xs font-black border ${MARKET_STYLE[시장글(item.market, item.name)] ?? MARKET_STYLE.US}`}>
                        {시장글(item.market, item.name) === "ETF" ? "E" : item.market}
                      </div>
                      <div className="flex-1 min-w-0">
                        <span className="font-mono font-bold text-sm text-text-primary">{dispSym(item.symbol)}</span>
                        <p className="text-xs text-text-muted truncate">{item.name}</p>
                      </div>
                      <button aria-label="최근 본 종목에서 빼기" onMouseDown={(e) => { e.stopPropagation(); e.preventDefault(); const n = getRecent().filter(r => r.symbol !== item.symbol); localStorage.setItem(최근검색_열쇠, JSON.stringify(n)); setRecent(n); }}
                        className="text-text-dim hover:text-text-muted p-1 flex-shrink-0 transition-colors"><X size={11}/></button>
                    </div>
                  ))}
                </>
              )}

              {/* 인기 종목 */}
              <div className="px-3 pt-3 pb-1.5">
                <div className="flex items-center gap-1.5">
                  <TrendingUp size={11} className="text-text-dim"/>
                  <span className="text-2xs font-semibold text-text-dim classic:uppercase classic:tracking-widest">인기 종목</span>
                </div>
              </div>
              {POPULAR.map((item, i) => {
                const isAdded = added.has(item.symbol);
                return (
                  <div key={item.symbol}
                    className={`flex items-center gap-3 px-3 py-2.5 border-b border-border last:border-0 cursor-pointer transition-colors ${i === cursor ? "bg-bg-elevated" : "hover:bg-bg-hover"}`}
                    onMouseDown={(e) => { e.preventDefault(); goTo(item); }}
                    onMouseEnter={() => setCursor(i)}
                  >
                    <div className={`w-7 h-7 rounded-lg flex items-center justify-center flex-shrink-0 text-2xs font-black border ${MARKET_STYLE[시장글(item.market, item.name)] ?? MARKET_STYLE.US}`}>
                      {시장글(item.market, item.name) === "ETF" ? "E" : item.market}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono font-bold text-sm text-text-primary">{dispSym(item.symbol)}</span>
                        <span className="text-2xs text-text-dim">{item.exchange}</span>
                      </div>
                      <p className="text-xs text-text-muted truncate">{item.name}</p>
                    </div>
                    <div className="relative flex-shrink-0" ref={folderDropdown === item.symbol ? folderDropdownRef : null}>
                      <button onMouseDown={(e) => { e.preventDefault(); handlePlusClick(e, item); }}
                        className={`w-6 h-6 rounded-lg flex items-center justify-center transition-all ${
                          isAdded ? "bg-accent-green/20 text-accent-green" : "bg-bg-elevated text-text-muted hover:bg-accent-blue/20 hover:text-accent-blue"
                        }`} title={isAdded ? "추가됨" : "관심종목 추가"}>
                        {isAdded ? <Check size={11}/> : <Plus size={11}/>}
                      </button>
                      {folderDropdown === item.symbol && (
                        <div className="absolute right-0 top-full mt-1 z-50 w-40 rounded-xl border border-border bg-bg-card shadow-float overflow-hidden">
                          {(folders as any[]).map((f: any, idx: number) => (
                            <button
                              key={f.id}
                              onMouseDown={(e) => { e.preventDefault(); e.stopPropagation(); doAdd(item, f.id); }}
                              className={`w-full text-left px-3 py-2 text-sm text-text-secondary hover:bg-bg-elevated transition-colors truncate ${idx > 0 ? "border-t border-border" : ""}`}
                            >
                              {f.name}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
