/** 차트 설정창 — 이동평균선·보조지표 켜고 끄기와 값. */
import { useEffect, useState, useCallback } from "react";
import { Plus, X } from "lucide-react";
import { MA_PALETTE, type ChartSettings } from "./settings";
import { 계열풀기 } from "./seriesData";

/* ── NumInput — SettingsPanel 외부에 정의해 리렌더시 재마운트 방지 ── */
function NumInput({ label, value, onChange: oc, min = 1, max = 500 }: {
  label: string; value: number; onChange: (v: number) => void; min?: number; max?: number;
}) {
  const [localVal, setLocalVal] = useState(String(value));
  useEffect(() => { setLocalVal(String(value)); }, [value]);
  const commit = useCallback(() => {
    const parsed = parseInt(localVal, 10);
    const clamped = isNaN(parsed) ? min : Math.max(min, Math.min(max, parsed));
    setLocalVal(String(clamped));
    oc(clamped);
  }, [localVal, min, max, oc]);
  return (
    <label className="flex items-center gap-2 text-xs">
      <span className="text-text-muted w-20 flex-shrink-0">{label}</span>
      <input
        type="number" min={min} max={max} value={localVal}
        onChange={e => setLocalVal(e.target.value)}
        onBlur={commit}
        onKeyDown={e => { if (e.key === "Enter") commit(); }}
        className="w-16 bg-bg-primary border border-border rounded px-2 py-0.5 text-text-primary font-mono text-center focus:outline-none focus:border-accent-blue"
      />
    </label>
  );
}

/* ── 설정 패널 컴포넌트 ──────────────────────────────────── */
export function SettingsPanel({ settings, onChange, onClose, 계열 }: {
  settings: ChartSettings;
  onChange: (s: ChartSettings) => void;
  onClose: () => void;
  /** 이 테마의 계열 색 — 이동평균선 색 점을 그리는 선과 같은 색으로 */
  계열: readonly string[];
}) {
  const set = (patch: Partial<ChartSettings>) => onChange({ ...settings, ...patch });
  const [activeTab, setActiveTab] = useState<"trend" | "momentum" | "volatility" | "volume">("trend");

  const addMA = () => {
    const usedColors = settings.mas.map(m => m.color);
    const color = MA_PALETTE.find(c => !usedColors.includes(c)) ?? MA_PALETTE[0];
    set({ mas: [...settings.mas, { period: 10, color }] });
  };
  const removeMA = (i: number) => set({ mas: settings.mas.filter((_, j) => j !== i) });
  const updateMA = (i: number, period: number) =>
    set({ mas: settings.mas.map((m, j) => j === i ? { ...m, period } : m) });

  const addEMA = () => {
    const usedColors = settings.emas.map(e => e.color);
    const color = MA_PALETTE.find(c => !usedColors.includes(c)) ?? MA_PALETTE[5];
    set({ emas: [...settings.emas, { period: 20, color }] });
  };
  const removeEMA = (i: number) => set({ emas: settings.emas.filter((_, j) => j !== i) });
  const updateEMA = (i: number, period: number) =>
    set({ emas: settings.emas.map((e, j) => j === i ? { ...e, period } : e) });

  /* 창으로 띄우므로 Esc 로도 닫는다(휴대폰은 시트를 끌어내리거나 바깥을 누른다) */
  useEffect(() => {
    const 키 = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", 키);
    return () => document.removeEventListener("keydown", 키);
  }, [onClose]);

  /* 켜고 끄는 단추 — 켜면 그 지표가 그려지는 색 바탕 */
  const Toggle = ({ label, checked, onToggle, color }: { label: string; checked: boolean; onToggle: () => void; color?: string }) => (
    <button onClick={onToggle} aria-pressed={checked}
      className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold border transition-all ${
        checked ? "text-white border-transparent" : "border-border text-text-muted hover:text-text-primary"
      }`}
      style={checked ? { background: (color ?? "#3b82f6") + "cc", borderColor: color ?? "#3b82f6" } : {}}
    >{label}</button>
  );

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="지표설정제목" className="flex flex-col min-h-0 flex-1">
      {/* 헤더 */}
      <div className="flex items-center justify-between px-4 pt-3 pb-2 flex-shrink-0">
        <span id="지표설정제목" className="text-sm font-bold text-text-primary classic:uppercase classic:tracking-widest">지표 설정</span>
        <button aria-label="닫기" onClick={onClose} className="text-text-muted hover:text-text-primary"><X size={14}/></button>
      </div>

      {/* 탭 버튼 */}
      <div className="w-full grid grid-cols-4 border-b border-border flex-shrink-0">
        {([
          { key: "trend",      label: "추세" },
          { key: "momentum",   label: "모멘텀" },
          { key: "volatility", label: "변동성" },
          { key: "volume",     label: "거래량분석" },
        ] as const).map(tab => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={`py-2 text-xs font-semibold transition-all border-b-2 -mb-px ${
              activeTab === tab.key
                ? "border-accent-blue text-accent-blue bg-accent-blue/5"
                : "border-transparent text-text-muted hover:text-text-primary"
            }`}
          >{tab.label}</button>
        ))}
      </div>

      {/* 탭 컨텐츠 — 창 안에서 이 칸만 스크롤된다(머리·탭은 그대로) */}
      <div className="px-4 py-3 flex flex-col gap-3 min-h-0 flex-1 overflow-y-auto overscroll-contain">

        {/* ── 탭1: 추세 ── */}
        {activeTab === "trend" && (
          <>
            {/* 거래량 */}
            <div className="flex flex-col gap-2">
              <span className="text-2xs font-semibold text-text-muted border-b border-border pb-1 classic:uppercase classic:tracking-wide">거래량</span>
              <Toggle label="거래량" checked={settings.volume} onToggle={() => set({ volume: !settings.volume })} color="#3b82f6"/>
            </div>

            {/* MA */}
            <div className="flex flex-col gap-1.5">
              <span className="text-2xs font-semibold text-text-muted border-b border-border pb-1 classic:uppercase classic:tracking-wide">이동평균선 (MA)</span>
              <div className="flex items-center justify-end">
                <button onClick={addMA} className="flex items-center gap-1 text-2xs text-accent-blue hover:text-accent-blue">
                  <Plus size={11}/>추가
                </button>
              </div>
              {settings.mas.map((m, i) => (
                <div key={i} className="flex items-center gap-2">
                  <div className="w-3 h-1 rounded-full flex-shrink-0" style={{ background: 계열풀기(m.color, 계열) }}/>
                  <input type="number" min={2} max={500} value={m.period}
                    onChange={e => updateMA(i, parseInt(e.target.value) || 2)}
                    className="w-16 bg-bg-primary border border-border rounded px-2 py-0.5 text-text-primary font-mono text-center text-xs focus:outline-none focus:border-accent-blue"
                  />
                  <span className="text-2xs text-text-muted">기간</span>
                  <button aria-label="이동평균선 빼기" onClick={() => removeMA(i)} className="ml-auto text-text-dim hover:text-accent-red"><X size={13}/></button>
                </div>
              ))}
            </div>

            {/* EMA */}
            <div className="flex flex-col gap-1.5">
              <span className="text-2xs font-semibold text-text-muted border-b border-border pb-1 classic:uppercase classic:tracking-wide">지수이동평균 (EMA)</span>
              <div className="flex items-center justify-end">
                <button onClick={addEMA} className="flex items-center gap-1 text-2xs text-accent-blue hover:text-accent-blue">
                  <Plus size={11}/>추가
                </button>
              </div>
              {settings.emas.map((e, i) => (
                <div key={i} className="flex items-center gap-2">
                  <div className="w-3 h-1 rounded-full flex-shrink-0" style={{ background: 계열풀기(e.color, 계열) }}/>
                  <input type="number" min={2} max={500} value={e.period}
                    onChange={ev => updateEMA(i, parseInt(ev.target.value) || 2)}
                    className="w-16 bg-bg-primary border border-border rounded px-2 py-0.5 text-text-primary font-mono text-center text-xs focus:outline-none focus:border-accent-blue"
                  />
                  <span className="text-2xs text-text-muted">기간</span>
                  <button aria-label="지수이동평균선 빼기" onClick={() => removeEMA(i)} className="ml-auto text-text-dim hover:text-accent-red"><X size={13}/></button>
                </div>
              ))}
            </div>

            {/* 볼린저밴드 */}
            <div className="flex flex-col gap-1.5">
              <span className="text-2xs font-semibold text-text-muted border-b border-border pb-1 classic:uppercase classic:tracking-wide">볼린저밴드</span>
              <Toggle label="볼린저밴드" checked={settings.bb} onToggle={() => set({ bb: !settings.bb })} color="#94a3b8"/>
              {settings.bb && (
                <div className="pl-2 flex flex-col gap-1">
                  <NumInput label="기간" value={settings.bbPeriod} onChange={v => set({ bbPeriod: v })}/>
                  <NumInput label="표준편차" value={settings.bbMult} onChange={v => set({ bbMult: v })} min={1} max={5}/>
                </div>
              )}
            </div>

            {/* ── 추세 도구 ──
                일목균형표는 국내에서 제일 많이 쓰이는 추세 도구인데
                없었다. 다섯 선이 한꺼번에 지지·저항·추세·시점을 말한다.
                피보나치는 '어디까지 밀릴까' 를 보는 가장 흔한 자다. */}
            <div className="flex flex-col gap-1.5">
              <span className="text-2xs font-semibold text-text-muted border-b border-border pb-1 classic:uppercase classic:tracking-wide">추세 도구</span>
              <Toggle label="일목균형표" checked={settings.ichimoku} onToggle={() => set({ ichimoku: !settings.ichimoku })} color="#8b5cf6"/>
              <Toggle label="피보나치 되돌림" checked={settings.fib} onToggle={() => set({ fib: !settings.fib })} color="#f59e0b"/>
            </div>

            {/* VWAP */}
            <div className="flex flex-col gap-1.5">
              <span className="text-2xs font-semibold text-text-muted border-b border-border pb-1 classic:uppercase classic:tracking-wide">VWAP</span>
              <Toggle label="VWAP" checked={settings.vwap} onToggle={() => set({ vwap: !settings.vwap })} color={계열[6]}/>
            </div>

            {/* Parabolic SAR */}
            <div className="flex flex-col gap-1.5">
              <span className="text-2xs font-semibold text-text-muted border-b border-border pb-1 classic:uppercase classic:tracking-wide">Parabolic SAR</span>
              <Toggle label="SAR" checked={settings.sar} onToggle={() => set({ sar: !settings.sar })} color={계열[4]}/>
              {settings.sar && (
                <div className="pl-2 flex flex-col gap-1">
                  <NumInput label="가속계수" value={Math.round(settings.sarStep * 100)} onChange={v => set({ sarStep: v / 100 })} min={1} max={20}/>
                  <NumInput label="최대값" value={Math.round(settings.sarMax * 10)} onChange={v => set({ sarMax: v / 10 })} min={1} max={10}/>
                </div>
              )}
            </div>
          </>
        )}

        {/* ── 탭2: 모멘텀 ── */}
        {activeTab === "momentum" && (
          <>
            {/* RSI */}
            <div className="flex flex-col gap-1.5">
              <Toggle label="RSI" checked={settings.rsi} onToggle={() => set({ rsi: !settings.rsi })} color={계열[0]}/>
              {settings.rsi && <div className="pl-2"><NumInput label="기간" value={settings.rsiPeriod} onChange={v => set({ rsiPeriod: v })}/></div>}
            </div>

            {/* MACD */}
            <div className="flex flex-col gap-1.5">
              <Toggle label="MACD" checked={settings.macd} onToggle={() => set({ macd: !settings.macd })} color={계열[0]}/>
              {settings.macd && (
                <div className="pl-2 flex flex-col gap-1">
                  <NumInput label="단기(Fast)" value={settings.macdFast} onChange={v => set({ macdFast: v })}/>
                  <NumInput label="장기(Slow)" value={settings.macdSlow} onChange={v => set({ macdSlow: v })}/>
                  <NumInput label="시그널" value={settings.macdSignal} onChange={v => set({ macdSignal: v })}/>
                </div>
              )}
            </div>

            {/* 스토캐스틱 */}
            <div className="flex flex-col gap-1.5">
              <Toggle label="스토캐스틱" checked={settings.stoch} onToggle={() => set({ stoch: !settings.stoch })} color={계열[0]}/>
              {settings.stoch && (
                <div className="pl-2 flex flex-col gap-1">
                  <NumInput label="%K 기간" value={settings.stochK} onChange={v => set({ stochK: v })}/>
                  <NumInput label="%D 기간" value={settings.stochD} onChange={v => set({ stochD: v })}/>
                </div>
              )}
            </div>

            {/* CCI */}
            <div className="flex flex-col gap-1.5">
              <Toggle label="CCI" checked={settings.cci} onToggle={() => set({ cci: !settings.cci })} color={계열[0]}/>
              {settings.cci && <div className="pl-2"><NumInput label="기간" value={settings.cciPeriod} onChange={v => set({ cciPeriod: v })}/></div>}
            </div>

            {/* Williams %R */}
            <div className="flex flex-col gap-1.5">
              <Toggle label="Williams %R" checked={settings.williams} onToggle={() => set({ williams: !settings.williams })} color={계열[0]}/>
              {settings.williams && <div className="pl-2"><NumInput label="기간" value={settings.williamsPeriod} onChange={v => set({ williamsPeriod: v })}/></div>}
            </div>

            {/* ADX */}
            <div className="flex flex-col gap-1.5">
              <Toggle label="ADX" checked={settings.adx} onToggle={() => set({ adx: !settings.adx })} color={계열[3]}/>
              {settings.adx && <div className="pl-2"><NumInput label="기간" value={settings.adxPeriod} onChange={v => set({ adxPeriod: v })}/></div>}
            </div>

            {/* ROC */}
            <div className="flex flex-col gap-1.5">
              <Toggle label="ROC" checked={settings.roc} onToggle={() => set({ roc: !settings.roc })} color={계열[0]}/>
              {settings.roc && <div className="pl-2"><NumInput label="기간" value={settings.rocPeriod} onChange={v => set({ rocPeriod: v })}/></div>}
            </div>
          </>
        )}

        {/* ── 탭3: 변동성 ── */}
        {activeTab === "volatility" && (
          <div className="flex flex-col gap-1.5">
            <Toggle label="ATR" checked={settings.atr} onToggle={() => set({ atr: !settings.atr })} color={계열[0]}/>
            {settings.atr && <div className="pl-2"><NumInput label="기간" value={settings.atrPeriod} onChange={v => set({ atrPeriod: v })}/></div>}
          </div>
        )}

        {/* ── 탭4: 거래량분석 ── */}
        {activeTab === "volume" && (
          <div className="flex flex-col gap-3">
            <Toggle label="OBV (누적거래량)" checked={settings.obv} onToggle={() => set({ obv: !settings.obv })} color={계열[0]}/>
            <div className="flex flex-col gap-1.5">
              <Toggle label="MFI (자금흐름지수)" checked={settings.mfi} onToggle={() => set({ mfi: !settings.mfi })} color={계열[0]}/>
              {settings.mfi && <div className="pl-2"><NumInput label="기간" value={settings.mfiPeriod} onChange={v => set({ mfiPeriod: v })}/></div>}
            </div>
          </div>
        )}

      </div>
      {/* 고른 것은 곧바로 차트에 든다 — 이 단추는 창을 닫을 뿐이다(설정 창의 '확인' 과 같은 자리·모양) */}
      <div className="px-4 pb-4 pt-3 border-t border-border flex-shrink-0">
        <button onClick={onClose}
          className="w-full py-2 text-sm font-semibold rounded-lg bg-accent-blue text-white hover:bg-accent-blue/90 transition-colors">
          완료
        </button>
      </div>
    </div>
  );
}
