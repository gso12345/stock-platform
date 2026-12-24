/** 보유 종목 넣기·고치기 창. */
import { useState, useEffect, useRef } from "react";
import { Modal, INPUT_CLASS, InlineSpinner } from "@/components/ui";
import { Plus, X, Search, ArrowLeft } from "lucide-react";
import { stocksApi } from "@/api/stocks";
import { useStockSearch, type SearchResult } from "@/hooks/useStockSearch";
import type { AssetClass } from "@/utils/assetClass";
import { BuyInfoFields, type BuyInfoValue } from "./BuyInfoFields";
import type { Market, Currency, PortfolioItem } from "@/types/portfolio";
import ModalFooter from "@/components/ui/ModalFooter";

export const MKTCOLOR: Record<string, string> = {
  KR:  "border-accent-blue/30 text-accent-blue bg-accent-blue/15",
  US:  "border-accent-green/30 text-accent-green bg-accent-green/15",
  ETF: "border-accent-purple/30 text-accent-purple bg-accent-purple/15",
};

/* ── Add/Edit Modal (Step 1: 검색 → Step 2: 매수 정보) ─── */
/** 내 자산에 담을 수 있는 것.
 *
 *  창을 둘로 나눠 뒀던 때는 '현금 추가' 버튼을 못 찾는 일이 있었다.
 *  담는 사람에게는 둘 다 같은 일이라 한 창에서 고르게 한다. */
export type 자산종류 = "종목" | "현금";

export function PortfolioModal({
  item,
  defaultFx,
  onClose,
  onSave,
  isSaving,
  saveError,
}: {
  item?: PortfolioItem;
  defaultFx: number;
  onClose: () => void;
  onSave: (data: Omit<PortfolioItem, "id">) => void;
  isSaving?: boolean;
  saveError?: string | null;
}) {
  /* ── 종목과 현금을 한 창에서 담는다 ──
     예전에는 창이 둘이었다('종목 추가' 와 '현금 추가'). 담으려는 사람
     입장에서는 둘 다 '내 자산에 뭘 넣는' 같은 일인데, 무엇을 넣느냐에
     따라 눌러야 할 버튼이 달랐다 — 현금 버튼을 못 찾아 종목 검색창에
     '현금' 을 쳐 보는 일이 생긴다. 한 창에서 종류만 고르게 한다. */
  const [종류, set종류] = useState<자산종류>(item?.assetClass === "현금" ? "현금" : "종목");
  const 현금인가 = 종류 === "현금";

  const [step, setStep] = useState<1 | 2>(item ? 2 : 1);
  const [selected, setSelected] = useState<{ symbol: string; market: Market; name: string } | null>(
    item && item.assetClass !== "현금"
      ? { symbol: item.symbol, market: item.market, name: item.name }
      : null
  );

  const { query, setQuery, results, searching } = useStockSearch();
  const inputRef    = useRef<HTMLInputElement>(null);
  const sharesRef   = useRef<HTMLInputElement>(null);

  const isForex = (m: Market) => m === "US" || m === "ETF";

  const [form, setForm] = useState<BuyInfoValue>({
    shares:       item ? String(item.shares)   : "",
    // 현금은 '금액' 을 여기에 담는다(수량 1 × 금액)
    avgPrice:     item ? String(item.avgPrice) : "",
    currency:     item?.currency ?? (item?.assetClass === "현금" ? "KRW" : "USD"),
    inputFx:      item?.inputExchangeRate ? String(item.inputExchangeRate) : "",
    purchaseDate: item?.purchaseDate ?? "",
    note:         item?.note ?? "",
    assetClass:   item?.assetClass ?? "",
  });
  const patchForm = (p: Partial<BuyInfoValue>) => setForm((prev) => ({ ...prev, ...p }));
  const { shares, avgPrice, currency, inputFx, purchaseDate, note, assetClass } = form;
  const [priceLoading, setPriceLoading] = useState(false);

  useEffect(() => {
    // 모달이 50ms 안에 닫히면 사라진 요소를 건드리므로 정리해 준다
    const t = setTimeout(() => {
      if (step === 1) inputRef.current?.focus();
      else sharesRef.current?.focus();
    }, 50);
    return () => clearTimeout(t);
  }, [step]);

  // 현재가 자동 입력: 신규 추가 시에만 (수정 모드 아님) 현재가 조회하여 평균매수가 초기값 설정
  useEffect(() => {
    if (!selected || item) return;
    setPriceLoading(true);
    stocksApi.getPrice(selected.market as Market, selected.symbol)
      .then((data) => {
        if (data?.price != null) {
          setForm((prev) => (prev.avgPrice === "" ? { ...prev, avgPrice: String(data.price) } : prev));
        }
      })
      .catch(() => { /* 조회 실패 시 빈칸 유지 */ })
      .finally(() => setPriceLoading(false));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected?.symbol, selected?.market]);

  const handleSelect = (r: SearchResult) => {
    const mkt = r.market as Market;
    setSelected({ symbol: r.symbol, market: mkt, name: r.name });
    patchForm({ currency: mkt === "KR" ? "KRW" : "USD" });
    setStep(2);
  };

  /** 종류를 바꾸면 화면도 따라간다.
   *
   *  현금 화면은 step 과 무관하게 그린다 — 고를 종목이 없어 단계가
   *  하나다. 대신 매수 정보 화면 쪽에 `!현금인가` 를 걸어 둔다.
   *  그게 없으면 종목을 고른 뒤 현금으로 바꿨을 때 두 화면이 같이
   *  그려지고 저장 버튼이 둘이 된다.
   *
   *  주식으로 되돌아올 때 고른 종목을 비우는 것은 지금 화면에 드러나지
   *  않는다(검색은 1단계라 고른 종목을 안 본다). 그래도 비운다 —
   *  '검색으로 돌아왔는데 이전 선택이 남아 있는' 상태를 두면, 나중에
   *  단계를 손볼 때 그게 되살아난다. */
  const 종류바꾸기 = (v: 자산종류) => {
    set종류(v);
    if (v === "현금") {
      patchForm({ currency: "KRW" });
      return;
    }
    setSelected(null);
    setStep(1);
  };

  const canSave = 현금인가
    ? Number(avgPrice) > 0
    : Number(shares) > 0 && Number(avgPrice) >= 0 && selected != null;

  const handleSave = () => {
    if (!canSave) return;
    if (현금인가) {
      onSave({
        symbol: "현금",
        market: currency === "USD" ? "US" : "KR",
        name: currency === "USD" ? "달러 현금" : "원화 현금",
        /* 수량 1 × 금액 으로 담는다. 현금에는 '몇 주' 가 없지만,
           보유 종목과 같은 표에 들어가야 합계가 한 규칙으로 난다 */
        shares: 1,
        avgPrice: Number(avgPrice),
        currency,
        note: note || undefined,
        assetClass: "현금",
      });
      return;
    }
    if (!selected) return;
    onSave({
      symbol: selected.symbol,
      market: selected.market,
      name: selected.name,
      shares: Number(shares),
      avgPrice: Number(avgPrice),
      currency,
      inputExchangeRate: currency === "USD" && inputFx ? Number(inputFx) : undefined,
      purchaseDate: purchaseDate || undefined,
      note: note || undefined,
      assetClass: (assetClass || null) as AssetClass | null,
    });
  };


  return (
    <Modal align="start" padTop="pt-16" backdropOpacity={70} maxWidth="max-w-md" onClose={onClose}>

      {/* 헤더 */}
      <div className="flex items-center gap-2 px-4 py-3.5 border-b border-border">
        {step === 2 && !item && !현금인가 && (
          <button aria-label="뒤로" onClick={() => setStep(1)} className="p-1 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
            <ArrowLeft size={14} />
          </button>
        )}
        <h3 className="flex-1 text-sm font-bold text-text-primary">
          {item
            ? (현금인가 ? "현금 수정" : "보유 수정")
            : 현금인가 ? "현금 담기"
            : step === 1 ? "자산 추가" : "매수 정보 입력"}
        </h3>
        <button aria-label="닫기" onClick={onClose} className="p-1 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
          <X size={14} />
        </button>
      </div>

      {/* 무엇을 담을까 — 새로 담을 때만 고른다.
          수정할 때는 이미 정해져 있고, 바꾸려면 지우고 다시 담는 편이
          맞다(종목을 현금으로 바꾸면 수량·평단이 갈 곳이 없다) */}
      {!item && (
        <div className="flex gap-2 px-4 pt-3">
          {(["종목", "현금"] as 자산종류[]).map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => 종류바꾸기(v)}
              aria-pressed={종류 === v}
              className={`flex-1 py-2 text-xs font-bold rounded-lg border transition-all ${
                종류 === v
                  ? "bg-accent-blue/15 border-accent-blue/30 text-accent-blue"
                  : "border-border text-text-muted hover:text-text-primary"
              }`}
            >
              {v === "종목" ? "주식·ETF" : "현금"}
            </button>
          ))}
        </div>
      )}

      {/* 현금 — 고를 종목이 없으니 검색 단계를 건너뛴다 */}
      {현금인가 && (
        <>
          <div className="px-5 py-4 flex flex-col gap-3.5">
            <div className="flex flex-col gap-1.5">
              <label className="text-2xs font-semibold text-text-muted">통화 *</label>
              <div className="flex gap-2">
                {(["KRW", "USD"] as Currency[]).map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => patchForm({ currency: c })}
                    aria-pressed={currency === c}
                    className={`flex-1 py-2 text-xs font-bold rounded-lg border transition-all ${
                      currency === c
                        ? c === "USD"
                          ? "bg-accent-green/15 border-accent-green/30 text-accent-green"
                          : "bg-accent-blue/15 border-accent-blue/30 text-accent-blue"
                        : "border-border text-text-muted hover:text-text-primary"
                    }`}
                  >
                    {c === "USD" ? "달러 ($)" : "원화 (₩)"}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-2xs font-semibold text-text-muted">
                금액 * {currency === "USD" ? "($)" : "(₩)"}
              </label>
              <input
                ref={sharesRef}
                className={INPUT_CLASS}
                type="number" min="0" step="any" placeholder="0"
                value={avgPrice}
                onChange={(e) => patchForm({ avgPrice: e.target.value })}
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-2xs font-semibold text-text-muted">
                메모<span className="ml-1 text-text-dim font-normal">({note.length}/100)</span>
              </label>
              <input
                className={INPUT_CLASS}
                maxLength={100}
                placeholder="예: 비상금, 매수 대기"
                value={note}
                onChange={(e) => patchForm({ note: e.target.value })}
              />
            </div>
          </div>

          {saveError && (
            <p className="mx-5 mb-2 text-xs text-accent-red bg-accent-red/15 rounded-lg px-3 py-2">
              오류: {saveError}
            </p>
          )}
          <ModalFooter
            onCancel={onClose} onConfirm={handleSave}
            진행중={isSaving} 확인가능={canSave}
            확인글={isSaving ? "저장 중..." : "저장"}
          />
        </>
      )}

      {/* Step 1: 검색 */}
        {!현금인가 && step === 1 && (
          <>
            <div className="flex items-center gap-2.5 px-4 py-3 border-b border-border">
              <Search size={14} className="text-text-muted flex-shrink-0" />
              <input
                ref={inputRef}
                className="flex-1 bg-transparent text-sm text-text-primary placeholder:text-text-muted focus:outline-none"
                placeholder="종목명 또는 코드 검색 (예: AAPL, 005930, 삼성)"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                autoComplete="off"
              />
              {searching && <InlineSpinner />}
            </div>
            <div className="max-h-72 overflow-y-auto">
              {!query && (
                <div className="px-4 py-8 text-center text-text-muted text-xs">종목명·코드·한글로 검색하세요</div>
              )}
              {query && !searching && results.length === 0 && (
                <div className="px-4 py-8 text-center text-text-muted text-sm">검색 결과 없음</div>
              )}
              {results.map((r) => (
                <button
                  key={r.symbol + r.market}
                  className="w-full flex items-center gap-3 px-4 py-3 border-b border-border/30 hover:bg-bg-hover text-left transition-colors"
                  onClick={() => handleSelect(r)}
                >
                  <span className={`text-2xs px-1.5 py-0.5 rounded border font-bold flex-shrink-0 ${MKTCOLOR[r.market] ?? ""}`}>
                    {r.market}
                  </span>
                  <div className="flex-1 min-w-0">
                    <div className="font-mono font-bold text-sm text-text-primary">{r.symbol}</div>
                    <div className="text-xs text-text-muted truncate">{r.name}</div>
                  </div>
                  <span className="text-xs text-text-muted flex-shrink-0">{r.exchange}</span>
                  <Plus size={13} className="text-accent-blue flex-shrink-0" />
                </button>
              ))}
            </div>
          </>
        )}

        {/* Step 2: 매수 정보 */}
        {!현금인가 && step === 2 && selected && (
          <>
            {/* 선택된 종목 */}
            <div className="flex items-center gap-3 px-4 py-3 border-b border-border bg-bg-elevated/50">
              <span className={`text-2xs px-1.5 py-0.5 rounded border font-bold flex-shrink-0 ${MKTCOLOR[selected.market] ?? ""}`}>
                {selected.market}
              </span>
              <div className="flex-1 min-w-0">
                <div className="font-mono font-bold text-sm text-text-primary">{selected.symbol}</div>
                <div className="text-xs text-text-muted truncate">{selected.name}</div>
              </div>
            </div>

            <div className="px-5 py-4 flex flex-col gap-3.5">
              <BuyInfoFields
                value={form}
                onChange={patchForm}
                isForex={isForex(selected.market)}
                priceLoading={priceLoading}
                defaultFx={defaultFx}
              />
            </div>

            {saveError && (
              <p className="mx-5 mb-2 text-xs text-accent-red bg-accent-red/15 rounded-lg px-3 py-2">
                오류: {saveError}
              </p>
            )}
            <ModalFooter
              onCancel={onClose} onConfirm={handleSave}
              진행중={isSaving} 확인가능={canSave}
              확인글={isSaving ? "저장 중..." : "저장"}
            />
          </>
        )}
    </Modal>
  );
}
