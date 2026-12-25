/** '새 글 3개' — 보는 동안 올라온 글이 있으면 위에 떠서 알린다. 누르면 새로 받고 맨 위로 간다. */
import { useQuery } from "@tanstack/react-query";
import { ArrowUp, Loader2 } from "lucide-react";
import { communityApi } from "@/api/stocks";

const 물어보는간격 = 60_000;

export default function 새글단추({ 맨위글, 시장, 받은때, 보기, 받는중 }: {
  /** 지금 목록에서 가장 새 글의 번호 */
  맨위글: number;
  시장?: string;
  /** 목록을 받은 때 — 그때는 새 글이 없었으니, 조금 지난 뒤부터 묻는다 */
  받은때: number;
  보기: () => void;
  받는중: boolean;
}) {
  const { data } = useQuery({
    queryKey: ["new-posts", 시장 ?? "ALL", 맨위글],
    queryFn: () => communityApi.getNewPostCount(맨위글, 시장),
    initialData: { count: 0, capped: false },
    initialDataUpdatedAt: 받은때,
    staleTime: 물어보는간격 - 10_000,
    refetchInterval: 물어보는간격,
  });
  if (!(data?.count > 0)) return null;
  return (
    /* 높이를 차지하지 않는다 — 단추가 뜨고 사라질 때 글이 밀리지 않게 */
    <div className="sticky top-2 z-20 h-0 -mb-3 flex justify-center" role="status">
      <button type="button" onClick={보기} disabled={받는중}
        className="h-9 px-4 rounded-full bg-accent-blue text-white text-sm font-semibold shadow-float flex items-center gap-1.5 fade-in active:scale-95 transition-transform">
        {받는중 ? <Loader2 size={15} className="animate-spin" /> : <ArrowUp size={15} />}
        새 글 {data.count}{data.capped ? "+" : ""}개
      </button>
    </div>
  );
}
