/**
 * 대가 한 사람의 보유 종목 — 걸러 보기 · 종목 찾기 · 정렬 · 펼치기.
 *
 * 걸러 보기: 전체 · 신규 · 추가 · 축소 · 매도 — 목록 카드의 '이번 분기 신규·추가·축소·매도' 와 같은 말, 같은 수(서버가 센
 * counts). 로그인했으면 내 자산에도 있는 종목만 보는 '내 보유' 도.
 * 3천 종목 넘게 굴리는 곳(시타델 …)은 서버가 큰 것만 보낸다(keep) — 첫 칩이 '전체' 가 아니라 '큰 종목' 이다.
 * 종목이 많은 곳(브리지워터 · 국민연금은 수백 종목)은 앞의 50개만 그리고 '더 보기' 로 늘린다 — 폰에서 수백 줄을 한 번에
 * 그리면 화면이 굳는다. 늘린 것은 '접기' 로 되돌린다.
 * 고른 것은 모두 주소에 남는다(?show= · ?sort= · ?q=) — 종목을 보고 뒤로 와도 보던 그대로다.
 */
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { ExternalLink, Search, X } from "lucide-react";
import type { 대가상세, 대가종목 } from "@/api/gurus";
import { Card, ChipTabs, INPUT_CLASS, cn } from "@/components/ui";
import { use보던것 } from "@/hooks/useViewState";
import { fmtUSD } from "@/utils/formatters";
import { 기호꼴, 종목주소 } from "@/utils/stockPath";
import { safeExternalUrl } from "@/utils/url";
import {
  변화칸, 변화표시, 분할표시, 비중글, 비중막대, 상장폐지표시, 정확한율, 종목수글, 줄이름,
} from "./GuruCommon";

const 한번에 = 50;
const 더수 = 한번에 * 4;
/** 찾는 말은 이만큼(ms) 멈추면 주소에 적는다 — 한글은 자모마다 입력이 와서, 그때마다 적으면 브라우저가 막는다 */
const 적기쉼 = 300;

type 순서 = "weight" | "change" | "name";
/** 평가액 순은 비중 순과 같다(비중 = 평가액 ÷ 합) — 그래서 따로 두지 않는다 */
const 순서들: { id: 순서; label: string }[] = [
  { id: "weight", label: "비중 큰 순" },
  { id: "change", label: "많이 늘린 순" },
  { id: "name", label: "이름 순" },
];

/** 많이 늘린 순의 열쇠 — 신규가 맨 위, 그다음 늘린 몫이 큰 것, 유지, 줄인 몫이 작은 것 */
function 변화열쇠(h: 대가종목): number {
  if (h.change === "new") return Number.POSITIVE_INFINITY;
  if (h.change === "add" || h.change === "reduce") return h.change_pct ?? 0;
  if (h.change === "same") return 0;
  return Number.NEGATIVE_INFINITY;           // 앞 분기를 모른다
}

/** 띄어쓰기·대소문자는 보지 않는다 */
const 찾는꼴 = (s: string) => s.toLowerCase().replace(/\s+/g, "");

/** 찾는 말에 맞나 — 이름(한글)·티커·영문 이름 */
function 맞나(h: 대가종목, 말: string): boolean {
  return !말 || 찾는꼴(`${h.display} ${h.symbol ?? ""} ${h.en ?? ""}`).includes(말);
}

export default function 보유종목({ data, 내것 }: { data: 대가상세; 내것: Set<string> | null }) {
  const { 값, 상태, 고치기 } = use보던것<{ 보일수: number }>();
  const 보유 = useMemo(() => data.holdings ?? [], [data]);
  const 판것 = useMemo(() => data.sold ?? [], [data]);
  const 내보유 = useMemo(
    () => 보유.filter((h) => h.symbol && 내것?.has(기호꼴(h.symbol))),
    [보유, 내것],
  );

  const 센수 = (c: "new" | "add" | "reduce") => data.counts?.[c] ?? 보유.filter((h) => h.change === c).length;
  const 판수 = data.counts?.sold ?? data.sold_count ?? 판것.length;
  const 탭들 = [
    { id: "all", label: data.keep ? "큰 종목" : "전체", count: data.counts?.all ?? 보유.length },
    ...(data.prev_period ? [
      { id: "new", label: "신규", count: 센수("new") },
      { id: "add", label: "추가", count: 센수("add") },
      { id: "reduce", label: "축소", count: 센수("reduce") },
      { id: "sold", label: "매도", count: 판수 },
    ] : []),
    ...(내보유.length ? [{ id: "mine", label: "내 보유", count: 내보유.length }] : []),
  ];
  const 고른것 = 탭들.find((t) => t.id === 값.get("show"))?.id ?? "all";
  const 다팜 = 고른것 === "sold";
  const 고를순서 = 순서들.filter((o) => !(다팜 && o.id === "change"));
  const 줄순서 = 고를순서.find((o) => o.id === 값.get("sort"))?.id ?? "weight";
  const 보일수 = 상태.보일수 ?? 한번에;

  /* 찾는 말 — 화면은 바로, 주소에는 멈춘 뒤에. 줄을 눌러 떠나면 그 전에 초점이 옮겨 가며 적힌다(blur) */
  const [찾기, set찾기] = useState(() => 값.get("q") ?? "");
  const 대기 = useRef<ReturnType<typeof setTimeout> | null>(null);
  const 멈추기 = () => { if (대기.current) clearTimeout(대기.current); 대기.current = null; };
  const 적기 = (말: string) => { 멈추기(); 고치기({ q: 말.trim() }, { 보일수: undefined }); };
  const 찾는글 = (말: string) => {
    set찾기(말);
    멈추기();
    대기.current = setTimeout(() => 적기(말), 적기쉼);
  };
  useEffect(() => () => { if (대기.current) clearTimeout(대기.current); }, []);
  const 찾는말 = useDeferredValue(찾는꼴(찾기));

  const 줄들: 대가종목[] = useMemo(() => {
    const 고른줄 = 고른것 === "sold" ? 판것 : 고른것 === "mine" ? 내보유
      : 고른것 === "all" ? 보유 : 보유.filter((h) => h.change === 고른것);
    const 걸린 = 고른줄.filter((h) => 맞나(h, 찾는말));
    if (줄순서 === "name") return [...걸린].sort((a, b) => a.display.localeCompare(b.display, "ko"));
    if (줄순서 === "change") return [...걸린].sort((a, b) => 변화열쇠(b) - 변화열쇠(a));
    return 걸린;                              // 서버가 평가액(비중) 큰 순으로 보낸다
  }, [고른것, 판것, 내보유, 보유, 찾는말, 줄순서]);
  const 최대 = Math.max(0, ...줄들.map((h) => (다팜 ? h.prev_weight : h.weight) ?? 0));
  const 남은 = 줄들.length - 보일수;
  const 접을것 = 보일수 > 한번에 && 줄들.length > 한번에;

  const 목록자리 = useRef<HTMLDivElement>(null);
  const 접기 = () => {
    // 줄이 줄면 보던 자리가 사라진다 — 목록의 첫 줄부터 보이게
    if ((목록자리.current?.getBoundingClientRect().top ?? 0) < 0) 목록자리.current?.scrollIntoView?.({ block: "start" });
    고치기({}, { 보일수: undefined });
  };

  const 뺀것 = [
    data.options?.count ? `옵션 ${data.options.count}건` : "",
    data.bonds?.count ? `전환사채 등 ${data.bonds.count}건` : "",
  ].filter(Boolean);
  const 원문 = safeExternalUrl(data.source_url);
  return (
    <div className="flex flex-col gap-3">
      <h2 className="sr-only">보유 종목</h2>
      {탭들.length > 1 && (
        /* 여섯이면 휴대폰에서 세 칸 두 줄로 — 옆으로 밀어야 나오면 '내 보유' 가 있는지 모른다 */
        <ChipTabs tabs={탭들} active={고른것} ariaLabel="보유 종목 거르기" idPrefix="대가-거름"
                  칸수={탭들.length > 5 ? 3 : undefined}
                  onChange={(t) => 고치기({ show: t === "all" ? "" : t }, { 보일수: undefined })} />
      )}
      <div className="flex gap-2">
        <div className="relative flex-1 min-w-0">
          <Search size={14} aria-hidden="true"
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-text-muted pointer-events-none" />
          <input type="search" value={찾기} maxLength={40} aria-label="보유 종목에서 찾기"
                 placeholder="종목 이름·티커로 찾기"
                 onChange={(e) => 찾는글(e.target.value)}
                 onBlur={() => { if (대기.current) 적기(찾기); }}
                 className={cn(INPUT_CLASS, "pl-9 pr-9 [&::-webkit-search-cancel-button]:hidden")} />
          {찾기 && (
            <button type="button" onClick={() => { set찾기(""); 적기(""); }} aria-label="찾는 말 지우기"
                    className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded text-text-muted hover:text-text-primary">
              <X size={14} />
            </button>
          )}
        </div>
        <select value={줄순서} aria-label="보유 종목 정렬"
                onChange={(e) => 고치기({ sort: e.target.value === "weight" ? "" : e.target.value }, { 보일수: undefined })}
                className={cn(INPUT_CLASS, "w-auto shrink-0")}>
          {고를순서.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
      </div>
      <div ref={목록자리} className="scroll-mt-3"
           {...(탭들.length > 1 ? { role: "tabpanel", id: "대가-거름-panel", "aria-labelledby": `대가-거름-tab-${고른것}` } : {})}>
        <Card className="p-0 overflow-hidden">
          {줄들.length === 0 ? (
            <p className="px-4 py-6 text-center text-xs text-text-dim">
              {찾는말 ? `${data.keep ? "큰 종목 가운데 " : ""}‘${찾기.trim()}’에 맞는 종목이 없어요`
                : "이번 분기에 해당하는 종목이 없어요"}
            </p>
          ) : (
            <>
              <div className="flex items-center gap-3 px-4 py-1.5 border-b border-border text-2xs text-text-dim whitespace-nowrap">
                <span className="flex-1">종목</span>
                <span className={cn(비중칸, "text-right")}>{다팜 ? "앞 분기 비중" : "비중 · 평가액"}</span>
                <span className={cn(변화칸, "text-right")} title="앞 분기보다 주식 수가 늘고 준 몫">증감</span>
              </div>
              <ol className="divide-y divide-border">
                {줄들.slice(0, 보일수).map((h, i) => (
                  <보유줄 key={i} h={h} 순위={i + 1} 최대={최대} 다팜={다팜}
                          내것={고른것 !== "mine" && !!h.symbol && !!내것?.has(기호꼴(h.symbol))} />
                ))}
              </ol>
            </>
          )}
          {(남은 > 0 || 접을것) && (
            <div className="flex divide-x divide-border border-t border-border">
              {남은 > 0 && (
                <button type="button" onClick={() => 고치기({}, { 보일수: 보일수 + 더수 })} className={끝단추}>
                  {Math.min(더수, 남은)}개 더 보기 ({남은}개 남음)
                </button>
              )}
              {접을것 && <button type="button" onClick={접기} className={끝단추}>접기</button>}
            </div>
          )}
        </Card>
      </div>
      <div className="flex flex-col gap-1 text-2xs text-text-dim break-keep">
        {!!data.keep && (
          <p>모두 {종목수글(data.count)} 가운데 이번이나 앞 분기에 평가액 상위 {data.keep}위에 든 종목만 보여요.</p>
        )}
        {다팜 && 판수 > 판것.length && <p>앞 분기 비중이 큰 {판것.length}종목만 보여요(모두 {판수}종목).</p>}
        {뺀것.length > 0 && <p>{뺀것.join(" · ")}은 비중에서 뺐어요.</p>}
        {원문 && (
          <a href={원문} target="_blank" rel="noopener noreferrer"
             className="inline-flex items-center gap-1 w-fit text-accent-blue hover:underline">
            SEC 원문 보기<ExternalLink size={11} aria-hidden="true" />
          </a>
        )}
      </div>
    </div>
  );
}

/** 줄과 머리가 같은 너비를 쓴다(증감은 변화칸) */
const 비중칸 = "w-[5.25rem] sm:w-28 shrink-0";
const 끝단추 = "flex-1 py-3 text-xs font-semibold text-accent-blue hover:bg-bg-elevated";

function 보유줄({ h, 순위, 최대, 다팜, 내것 }: { h: 대가종목; 순위: number; 최대: number; 다팜: boolean; 내것: boolean }) {
  const 주소 = 종목주소(h.market, h.symbol);
  const 비중 = (다팜 ? h.prev_weight : h.weight) ?? 0;
  return (
    <li className={cn("relative flex items-center gap-3 px-4 py-2.5", 주소 && "hover:bg-bg-elevated/60 transition-colors")}>
      <span className="w-6 text-2xs text-text-dim tabular-nums shrink-0">{순위}</span>
      <div className="min-w-0 flex-1 flex flex-col gap-1">
        <줄이름 이름={h.display} 기호={h.symbol} 주소={주소} 풍선말={정확한율(h.change, h.change_pct)}>
          {!다팜 && <분할표시 split={h.split} />}
          {h.gone && <상장폐지표시 />}
          {내것 && (
            <span className="text-2xs font-semibold text-accent-blue shrink-0 whitespace-nowrap" title="내 자산에도 있는 종목">
              내 보유
            </span>
          )}
        </줄이름>
        {/* 증권 번호가 바뀐 종목(본사 이전·회사를 다시 세움) — 예전엔 옛 번호는 '매도', 새 번호는 '신규' 로 갈렸다 */}
        {h.from_name && !다팜 && (
          <p className="text-2xs text-text-dim truncate" title="증권 번호가 바뀌었어요 — 앞 분기의 옛 번호 주식 수와 견줬어요">
            앞 분기 ‘{h.from_name}’에서 이어짐
          </p>
        )}
        <비중막대 weight={비중} 최대={최대} />
      </div>
      <div className={cn(비중칸, "text-right")}>
        <p className="text-sm font-semibold tabular-nums text-text-primary">{비중글(비중)}</p>
        <p className="text-2xs text-text-muted tabular-nums whitespace-nowrap">{fmtUSD(h.value)}</p>
      </div>
      <div className={cn(변화칸, "flex justify-end")}>
        <변화표시 change={h.change} pct={h.change_pct} 다팜={다팜} />
      </div>
    </li>
  );
}
