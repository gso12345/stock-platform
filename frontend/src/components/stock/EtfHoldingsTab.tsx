/** ETF 보유비중·공시 — 종목 상세의 꼬리에 붙어 있던 두 조각.
 *
 * 원래 StockDetail.tsx(2,082줄) 맨 아래에 있었다. 둘 다 자기 데이터를
 * 직접 받아 오는 독립 부품인데, 화면 본체와 한 파일에 있어서 종목
 * 상세를 열 때마다 같이 딸려 왔다.
 */
import type { KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BarChart2, FileText } from "lucide-react";
import api from "@/api/client";
import { stocksApi, type ETF구성종목 } from "@/api/stocks";
import { RowSkeleton, 못불러옴 } from "@/components/ui";
import 비중원그래프, { type 비중보기 } from "@/components/chart/WeightDonut";
import { safeExternalUrl } from "@/utils/url";
import { fmtDate } from "@/utils/formatters";
import { 종목주소 } from "@/utils/stockPath";
import type { Market } from "@/types";

/** 국내 종목 코드 — 6자리이고 숫자로 시작한다. 새로 상장하는 종목은 영문이 섞인다(0193W0·00680K).
 *  예전에는 숫자만 국내로 봐서, 이런 국내 ETF 가 비면 '구성종목이 공개되지 않습니다' 라고 잘못 말했다 */
export const 국내코드꼴 = /^\d[0-9A-Z]{5}(\.(KS|KQ))?$/i;

/** '2026-10-31' → '10.31' (올해가 아니면 '25.10.31'). 꼴이 다르면 그대로 */
export function 기준일(날: string, 오늘 = new Date()): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(날);
  if (!m) return 날;
  return Number(m[1]) === 오늘.getFullYear() ? `${m[2]}.${m[3]}` : `${m[1].slice(2)}.${m[2]}.${m[3]}`;
}

/* ── ETF 보유비중 탭 ──────────────────────────────────────── */
/* 앱의 업종 이름(스크리닝·투자 대가 — 서버 screening/table 의 나스닥업종_한글)과 같은 말. 국내 ETF 는 서버가 이미
   이 이름으로 보낸다(네이버 섹터 코드 → etf_holdings.국내섹터_한글) — 여기에 없으면 받은 그대로 */
const SECTOR_KO: Record<string, string> = {
  technology: "기술",
  financial_services: "금융",
  healthcare: "헬스케어",
  consumer_cyclical: "경기소비재",
  communication_services: "통신서비스",
  industrials: "산업재",
  consumer_defensive: "필수소비재",
  energy: "에너지",
  basic_materials: "소재",
  real_estate: "부동산",
  /* 야후(yfinance funds_data.sector_weightings)는 밑줄 없이 'realestate' 로 준다 — 영어 그대로 나왔다 */
  realestate: "부동산",
  utilities: "유틸리티",
};

/** 원으로 그려도 되는 비중인가 — 음수(공매도)가 있거나 합이 100% 를 넘으면(레버리지·스왑) 원은 거짓말이 된다.
 *  반올림으로 조금 넘는 것(100.4%)은 괜찮다 */
export function 원으로될비중(몫들: number[]): boolean {
  const 합 = 몫들.reduce((s, v) => s + (Number.isFinite(v) ? v : 0), 0);
  return 몫들.length > 0 && 몫들.every((v) => Number.isFinite(v) && v >= 0) && 합 > 0 && 합 <= 101;
}

/** 구성 비중 원 — 종목별(상위 N개 + 목록에 없는 나머지는 기타로) · 섹터별. 원으로 그릴 수 없는 기준은 뺀다 */
export function ETF비중보기들(
  holdings: ETF구성종목[], sectors: { sector: string; pct: number }[], total: number | undefined,
  갈곳: (h: ETF구성종목) => string | null,
  섹터기준?: "holdings",
): 비중보기[] {
  const 보기들: 비중보기[] = [];
  const 몫들 = holdings.map((h) => h.pct ?? 0);
  if (원으로될비중(몫들)) {
    const 합 = 몫들.reduce((s, v) => s + v, 0);
    /* 상위 25개만 알려 주는 ETF(S&P500 은 504개)는 나머지가 크다 — 그것을 빼면 상위 종목이 실제보다 커 보인다.
       반올림 찌꺼기(0.3%p 아래)는 버린다 */
    const 남은 = 100 - 합;
    const 더있음 = !!total && total > holdings.length;
    /* 전체 개수를 모르는데 나머지가 있다(미국 ETF 는 네이버가 상위 10종목만 준다) — 몇 종목인지 모른다.
       예전에는 접힌 줄만 세어 QQQ 가 '그 밖 3종목' 이었다(사용자: "기타에 종목이 더 많을텐데 3종목이라고 나와") */
    보기들.push({
      id: "holdings",
      label: "종목별",
      단위: "종목",
      조각들: holdings.map((h, i) => ({
        id: `${h.symbol || h.name}-${i}`,
        name: h.name || h.symbol,
        value: h.pct ?? 0,
        덧: h.name && h.symbol ? h.symbol : null,
        주소: 갈곳(h),
      })),
      남은것: 남은 >= 0.3
        ? (더있음 ? { value: 남은, 개수: total! - holdings.length } : { value: 남은, 개수모름: !total })
        : null,
    });
  }
  if (원으로될비중(sectors.map((s) => s.pct))) {
    const 남은 = 100 - sectors.reduce((s, x) => s + x.pct, 0);
    /* 미국 ETF — 섹터 비중을 주는 곳이 없어 서버가 받은 구성종목(상위 10종목)을 업종으로 묶었다. ETF 전체가 아니라고
       밝히고, 나머지는 '나머지 종목' 으로 — 사용자: "ETF 종목상세탭 섹터별 비중이 안나와" */
    const 받은것으로 = 섹터기준 === "holdings";
    const 덮은 = holdings.reduce((s, h) => s + (Number.isFinite(h.pct) ? (h.pct ?? 0) : 0), 0);
    보기들.push({
      id: "sectors",
      label: "섹터별",
      목록최대: 12,
      조각들: sectors.map((s) => ({ name: SECTOR_KO[s.sector] ?? s.sector, value: s.pct })),
      /* 현금·채권처럼 섹터가 없는 몫 — 빼면 섹터가 실제보다 커 보인다 */
      남은것: 남은 >= 0.3 ? (받은것으로 ? { value: 남은, 이름: "나머지 종목" } : { value: 남은 }) : null,
      ...(받은것으로 ? {
        아래: (
          <p className="text-2xs text-text-dim break-keep">
            미국 ETF 는 섹터 비중을 주는 곳이 없어 상위 {holdings.length}종목(ETF의 {덮은.toFixed(1)}%)을 업종으로 묶었어요
          </p>
        ),
      } : {}),
    });
  }
  return 보기들;
}

export function EtfHoldingsTab({ symbol, market }: { symbol: string; market: Market }) {
  const navigate = useNavigate();
  /* 구성종목이 어느 시장인지는 서버가 알려 준다(market). 예전에는 ETF 의 시장으로 짐작했는데, 국내 ETF 도
     미국 주식을 담아서(TIGER 미국S&P500) /stocks/KR/NVDA 같은 없는 화면이 열렸다. market 이 없는 예전
     응답(캐시)만 예전처럼 짐작한다. 주소는 종목주소 한 규칙으로 — 기호가 종목 꼴이 아니면(현금·기타) 갈 곳이 없다 */
  const 갈곳 = (h: ETF구성종목): string | null =>
    h.symbol ? 종목주소(h.market ?? (market === "KR" ? "KR" : "US"), h.symbol) : null;
  /* 줄을 키보드로도 연다 — 예전엔 마우스로만 눌렀다(탭 키로는 닿지도 않았다) */
  const 키로열기 = (e: KeyboardEvent, 주소: string) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); navigate(주소); }
  };

  /* 이 탭이 제 조회를 가진다 — 한 번 더 묻고(retry: 1) 그래도 안 되면 다시 시도 단추 */
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["etf_holdings", symbol],
    queryFn: () => stocksApi.getEtfHoldings(symbol),
    staleTime: 3_600_000,
    retry: 1,
  });

  /* 받는 동안엔 줄 자리 — 예전엔 '불러오는 중' 글 한 줄이라 다 오면 아래가 한꺼번에 밀렸다 */
  if (isLoading) return (
    <div role="status" aria-label="보유비중 불러오는 중">
      <RowSkeleton rows={6} />
    </div>
  );

  /* 못 받았으면 '불러올 수 없다' 로 끝내지 않는다 — 서버가 자다 깨는 중이면 한 번 더 누르면 된다 */
  if (isError) return (
    <div className="rounded-xl border border-border bg-bg-card">
      <못불러옴 사유={error} 다시={() => refetch()} />
    </div>
  );

  const holdings = data?.holdings ?? [];
  const sectors = data?.sector_weights ?? [];

  const isKrEtf = 국내코드꼴.test(symbol);
  if (!holdings.length && !sectors.length) return (
    <div className="rounded-xl border border-border bg-bg-card flex flex-col items-center justify-center py-20 gap-4">
      <BarChart2 size={40} className="text-text-muted/30" />
      <div className="text-center px-6">
        <p className="text-text-muted text-base">보유비중 자료가 아직 없어요</p>
        <p className="text-2xs text-text-dim mt-2">
          {isKrEtf
            ? "국내 ETF 구성종목은 네이버 증권에서 가져와요"
            : "구성종목을 공개하지 않는 ETF 이거나 아직 받지 못했어요"}
        </p>
        {/* 왜 비었는지 서버가 알려 주면 보여 준다.
            단 서버가 주는 것은 사람이 읽는 한 문장이다 — 예외 이름이나
            스택 같은 내부 사정은 로그에만 남긴다. 화면에 그대로 뿌리면
            쓰는 사람에게는 뜻이 없고, 서버 안쪽 구조만 드러난다. */}
        {data?.reason && (
          <p className="text-2xs text-text-dim/70 mt-1">{data.reason}</p>
        )}
      </div>
    </div>
  );

  const maxPct = holdings.length ? Math.max(...holdings.map(h => h.pct ?? 0)) || 1 : 1;
  const 비중합 = holdings.reduce((s, h) => s + (Number.isFinite(h.pct) ? (h.pct ?? 0) : 0), 0);
  /* 원그래프 — 내 자산 비중과 같은 모양(사용자: "ETF 보유비중 … 원그래프가 없어서 보기 불편") */
  const 원보기들 = ETF비중보기들(holdings, sectors, data?.total, 갈곳, data?.sector_basis);
  const 섹터원있음 = 원보기들.some((v) => v.id === "sectors");

  return (
    <div className="flex flex-col gap-4">
      {원보기들.length > 0 && (
        <비중원그래프 보기들={원보기들} 제목글="구성 비중"
          제목={data?.as_of ? `${기준일(data.as_of)} 기준` : undefined} />
      )}

      {/* 상위 보유종목 */}
      {holdings.length > 0 && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-3">
            {/* 휴대폰에서 오른쪽 글이 길면 제목이 '상위 보유종 / 목' 으로 꺾였다 — 제목은 줄지 않고 오른쪽 글이 꺾인다 */}
            <h2 className="text-base font-semibold text-text-primary shrink-0">상위 보유종목</h2>
            {/* 출처·기준일도 같이. 전체가 더 많으면(S&P500 은 504개) 비중 큰 것만 보인다고 알린다 —
                '25종목' 만 적으면 ETF 가 25종목만 담은 줄 안다 */}
            <span className="text-xs text-text-muted text-right min-w-0 break-keep">
              {data?.total && data.total > holdings.length
                ? `전체 ${data.total.toLocaleString("ko-KR")}개 중 ${holdings.length}개`
                /* 전체 개수를 모르는데 비중 합이 한참 모자라면 더 있다 — QQQ 가 '10종목' 이라고 나왔다 */
                : !data?.total && 비중합 < 99 ? `상위 ${holdings.length}종목` : `${holdings.length}종목`}
              {data?.source && ` · ${data.source}`}
              {data?.as_of && ` · ${기준일(data.as_of)} 기준`}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-text-muted border-b border-border bg-bg-secondary">
                  <th className="text-left px-4 py-2.5 font-medium w-8">#</th>
                  <th className="text-left px-2 py-2.5 font-medium">종목</th>
                  <th className="text-right px-4 py-2.5 font-medium w-24">비중</th>
                </tr>
              </thead>
              <tbody>
                {holdings.map((h, i) => {
                  const 주소 = 갈곳(h);
                  return (
                  /* 심볼을 갖고 있으면서 글자로만 찍고 있었다. 앱의 다른
                     목록(관심종목·퀀트·대시보드 랭킹)은 전부 행을 눌러
                     그 종목으로 넘어간다 — 여기만 막다른 길이었다.
                     갈 곳이 없는 항목(현금·기타)은 그대로 둔다. 갈 곳이 있으면
                     키보드로도(탭으로 닿고 Enter·Space 로 연다) */
                  <tr key={i}
                      onClick={주소 ? () => navigate(주소) : undefined}
                      onKeyDown={주소 ? (e) => 키로열기(e, 주소) : undefined}
                      tabIndex={주소 ? 0 : undefined}
                      role={주소 ? "link" : undefined}
                      className={`border-b border-border/30 transition-colors ${
                        주소 ? "cursor-pointer hover:bg-bg-hover" : ""}`}>
                    <td className="px-4 py-2.5 text-text-muted font-mono text-xs">{i + 1}</td>
                    <td className="px-2 py-2.5">
                      <div className="flex flex-col gap-0.5">
                        <span className="text-text-primary font-medium truncate max-w-[180px] sm:max-w-none">{h.name || h.symbol}</span>
                        {h.symbol && h.name && (
                          <span className="text-xs text-text-muted font-mono">{h.symbol}</span>
                        )}
                        <div className="mt-1 h-1.5 bg-bg-elevated rounded-full overflow-hidden w-full max-w-[200px]">
                          <div
                            className="h-full bg-accent-blue rounded-full transition-all"
                            style={{ width: `${Math.min(((h.pct ?? 0) / maxPct) * 100, 100)}%` }}
                          />
                        </div>
                      </div>
                    </td>
                    {/* 숫자는 글자색 — 막대가 이미 파랗다. 파란 숫자는 다른 화면에서 '내림' 이나 '고른 것' 으로 읽힌다 */}
                    <td className="px-4 py-2.5 text-right font-mono font-semibold text-text-primary whitespace-nowrap">
                      {(h.pct ?? 0).toFixed(2)}%
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 섹터 비중 — 원(섹터별)으로 그렸으면 같은 것을 막대로 또 적지 않는다. 원으로 못 그릴 때만 막대로 */}
      {sectors.length > 0 && !섹터원있음 && (
        <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
          <div className="px-4 py-3 border-b border-border">
            <h2 className="text-base font-semibold text-text-primary">섹터 비중</h2>
          </div>
          <div className="p-4 flex flex-col gap-2.5">
            {sectors.map((s, i) => (
              <div key={i} className="flex items-center gap-3">
                <span className="text-sm text-text-muted w-28 flex-shrink-0 truncate">
                  {SECTOR_KO[s.sector] ?? s.sector}
                </span>
                <div className="flex-1 h-2 bg-bg-elevated rounded-full overflow-hidden">
                  <div
                    className="h-full bg-accent-purple rounded-full transition-all"
                    style={{ width: `${Math.min(s.pct, 100)}%` }}
                  />
                </div>
                <span className="text-sm font-mono font-semibold text-text-primary w-14 text-right flex-shrink-0">
                  {s.pct.toFixed(1)}%
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export function DisclosurePanel({ symbol }: { symbol: string }) {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["disclosures", symbol],
    queryFn: () => api.get(`/stocks/KR/${encodeURIComponent(symbol)}/disclosures`).then(r=>r.data),
    staleTime: 1_800_000,
  });
  if (isLoading) return <div className="rounded-xl border border-border bg-bg-card p-8 text-center text-text-muted text-base">공시 불러오는 중</div>;
  const items = Array.isArray(data) ? data : [];
  return (
    <div className="rounded-xl overflow-hidden border border-border bg-bg-card">
      <div className="px-4 py-3 border-b border-border flex items-center justify-between">
        <h2 className="text-base font-semibold text-text-primary">최근 공시</h2>
        <FileText size={14} className="text-text-muted"/>
      </div>
      {/* 못 받은 것과 없는 것을 가른다. 예전엔 둘 다 '공시 데이터가 없습니다 (OpenDART API 키 필요)' 였다 — 쓰는
          사람은 키를 넣을 수 없고, 실제로는 대개 그냥 최근 공시가 없거나 한 번 더 누르면 되는 일이었다 */}
      {isError && !items.length ? (
        <못불러옴 사유={error} 다시={() => refetch()} compact />
      ) : !items.length ? (
        <p className="py-8 text-center text-text-muted text-base">최근 공시가 없어요</p>
      ) : (
        <ul>{items.map((item: any, i: number) => (
          <li key={i} className="border-b border-border/30 last:border-0">
            {/* 같은 파일의 뉴스 링크는 safeExternalUrl 을 거치는데 여기만
                안 거치고 있었다. 지금은 서버가 DART·네이버 주소로 스킴을
                하드코딩해 만들므로 악용할 수 없지만, 한 화면에서 규칙이
                갈리면 다음에 고치는 사람이 어느 쪽을 따라야 할지 모른다. */}
            <a href={safeExternalUrl(item.url)} target="_blank" rel="noopener noreferrer" className="flex items-center gap-3 px-4 py-3 hover:bg-bg-hover transition-colors group">
              <div className="flex-1 min-w-0">
                <p className="text-base text-text-primary group-hover:text-accent-blue transition-colors">{item.title}</p>
                {/* 낸 곳은 DART 만 알려 준다(네이버는 비어 온다) */}
                <p className="text-xs text-text-muted mt-0.5">
                  {[item.reporter, fmtDate(item.date?.replace(/(\d{4})(\d{2})(\d{2})/, "$1-$2-$3"))].filter(Boolean).join(" · ")}
                </p>
              </div>
              <FileText size={13} className="text-text-muted flex-shrink-0"/>
            </a>
          </li>
        ))}</ul>
      )}
    </div>
  );
}
