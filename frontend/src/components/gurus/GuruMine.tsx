/**
 * 내 종목 — 내 자산·관심종목의 해외 종목마다 어느 대가가 가졌고 이번 분기에 샀는지 팔았는지. 종목마다 화면을 열어 보지
 * 않아도 된다. 13F 는 미국에 상장된 주식·ETF 만 담아 국내 종목은 묻지 않는다.
 *
 * 서버에는 종목 기호만 보낸다 — 누구의 종목인지도, 몇 주 가졌는지도 보내지 않는다.
 */
import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Crown } from "lucide-react";
import { gurusApi, 물을종목최대, type 대가목록 } from "@/api/gurus";
import 로그인필요 from "@/components/account/LoginRequired";
import { ChipTabs, RowSkeleton, 못불러옴, 빈화면 } from "@/components/ui";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { use보던것 } from "@/hooks/useViewState";
import { use관심목록 } from "@/hooks/useWatchlistItems";
import { useAuthStore } from "@/store/authStore";
import { 기호꼴 } from "@/utils/stockPath";
import 종목목록 from "./GuruPickList";

const 곳들 = [
  { id: "own", label: "내 자산" },
  { id: "watch", label: "관심종목" },
];
/** 가진 대가가 없는 종목의 이름은 이만큼만 적는다 */
const 없는이름수 = 12;

/** 해외(미국 상장) 종목만, 겹치면 하나 → {견줄 기호: 이름}. 국내 ETF 는 시장이 'ETF' 여도 기호가 숫자로 시작한다.
 *  달러 현금도 시장이 'US' 다 */
export function 해외종목들(
  줄들: { symbol: string; market: string; name?: string | null; assetClass?: string | null }[],
): Map<string, string> {
  const 표 = new Map<string, string>();
  for (const x of 줄들) {
    const 기호 = 기호꼴(x.symbol);
    if (x.market === "KR" || x.assetClass === "현금" || !/^[A-Z]/.test(기호) || 표.has(기호)) continue;
    표.set(기호, x.name || 기호);
  }
  return 표;
}

export default function 내종목({ data }: { data: 대가목록 }) {
  const 로그인함 = useAuthStore((s) => s.isLoggedIn);
  if (!로그인함) return <로그인필요 icon={Crown} 글="내 종목을 어느 대가가 가졌는지 보려면 로그인이 필요합니다" />;
  return <내종목목록 data={data} />;
}

function 내종목목록({ data }: { data: 대가목록 }) {
  const { 값, 상태, 고치기 } = use보던것<{ 내종목펼침: boolean }>();
  const navigate = useNavigate();
  const 곳 = 값.get("mine") === "watch" ? "watch" : "own";

  const 보유 = use보유목록(곳 === "own");
  const 관심 = use관심목록(곳 === "watch");
  const 받은 = 곳 === "own" ? 보유 : 관심;
  const 내것 = useMemo(() => 해외종목들(받은.data ?? []), [받은.data]);
  const 기호들 = useMemo(() => [...내것.keys()].slice(0, 물을종목최대).sort(), [내것]);
  const 답 = useQuery({
    queryKey: ["guru-stocks", data.basis_period, 기호들.join(",")],
    queryFn: () => gurusApi.stocks(기호들),
    enabled: 기호들.length > 0,
    staleTime: 10 * 60_000,
  });

  const 이름 = new Map(data.gurus.map((g) => [g.id, g.name]));
  const 줄들 = 답.data?.rows ?? [];
  const 있는 = new Set(줄들.flatMap((x) => x.asked));
  const 없는 = 기호들.filter((s) => !있는.has(s)).map((s) => 내것.get(s) ?? s);

  let 내용: React.ReactNode;
  if (받은.isLoading || 답.isLoading) 내용 = <RowSkeleton rows={5} />;
  else if (받은.isError && !받은.data) 내용 = <못불러옴 사유={받은.error} 다시={() => 받은.refetch()} />;
  else if (답.isError && !답.data) 내용 = <못불러옴 사유={답.error} 다시={() => 답.refetch()} />;
  else if (!기호들.length) {
    내용 = (
      <빈화면 icon={Crown} title={곳 === "own" ? "내 자산에 해외 종목이 없어요" : "관심종목에 해외 종목이 없어요"}
        hint="대가들의 공시에는 미국에 상장된 주식·ETF 만 있어요."
        action={곳 === "own" ? { label: "내 자산으로", onClick: () => navigate("/portfolio") }
                            : { label: "관심종목으로", onClick: () => navigate("/watchlist") }} />
    );
  } else {
    내용 = (
      <>
        {줄들.length > 0 && (
          <종목목록 줄들={줄들} 볼것="mine" 이름={이름} 펼침={!!상태.내종목펼침}
                  펼치기={(켬) => 고치기({}, { 내종목펼침: 켬 })} />
        )}
        {없는.length > 0 && (
          <p className="text-2xs text-text-dim break-keep">
            가진 대가가 없는 종목 {없는.length}개 · {없는.slice(0, 없는이름수).join(" · ")}
            {없는.length > 없는이름수 && ` 외 ${없는.length - 없는이름수}개`}
          </p>
        )}
      </>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <ChipTabs tabs={곳들} active={곳} ariaLabel="어느 종목을 볼까" idPrefix="대가-내종목"
                onChange={(t) => 고치기({ mine: t === "watch" ? "watch" : "" }, { 내종목펼침: false })} />
      <div role="tabpanel" id="대가-내종목-panel" aria-labelledby={`대가-내종목-tab-${곳}`} className="flex flex-col gap-3 max-w-2xl">
        {내용}
      </div>
    </div>
  );
}
