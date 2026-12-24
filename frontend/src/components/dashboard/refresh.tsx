/** 대시보드를 언제 다시 받나, 새로고침 단추. 순위와 뉴스를 나란히 놓는 틀도 여기 — 두 탭이 같이 쓴다. */
import { useQueryClient, type Query } from "@tanstack/react-query";
import type { 대시보드응답 } from "@/types";
import { RefreshCw } from "lucide-react";

export const 순위뉴스칸 = "flex flex-col gap-5 xl:grid xl:grid-cols-2 xl:items-start";

/** 덜 온 대시보드를 몇 번까지 5초마다 다시 물을지 — 그 뒤로는 1분 */
const 대시보드재촉_횟수 = 5;

/* 0 은 '0포인트' 가 아니라 '모른다' 는 뜻이다. 서버가 아직 0 을 실어 보내는 경로가 남아 있어(옛 캐시 등) 여기서 한 번
   더 거른다. 금융 화면에서 모르는 값을 숫자로 채우면 사람은 그걸 믿는다. */
export const 쓸모있는지수 = (r: any) => r && r.index && typeof r.value === "number" && r.value > 0;

/** 덜 온 대시보드를 5초 뒤 다시 물을 참인가. 서버가 막 깨면 지수·금리를 기다리지 않고 있는 것만 먼저 준다(뒤에서 채운다).
 *  예전엔 지수 목록이 통째로 빌 때만 봐서, 금리가 빠지거나 지수가 0 으로 온 화면은 1분을 그대로 있었다 */
export const 대시보드재촉중 = ({ data, dataUpdateCount }: { data?: 대시보드응답; dataUpdateCount: number }) =>
  (!data?.indices?.some(쓸모있는지수) || !data?.rates?.length) && dataUpdateCount <= 대시보드재촉_횟수;

/** 국내·해외 대시보드를 다시 묻는 간격.
 *
 *  못 받은 것이 있을 때만 잠깐 자주 시도한다. 예전에는 rankings 로 판정했는데, 그건 화면에 표시되지도 않는 값이라
 *  비어 있으면 영원히 5초마다 폴링했다.
 *
 *  실패했으면 평소 주기로 물러난다. 예전엔 조회가 실패하면 data 가 undefined 라 '비었다' 로 보여, 서버가 자고 있거나
 *  죽어 있는 동안(0.15 CPU) 5초마다 가장 세게 두드렸다. 자다 깨는 데 20~45초가 걸리므로 5초로 재촉해 봐야 얻는 것이
 *  없다. 받긴 했는데 덜 왔으면 몇 번만 재촉한다(예전엔 끝없이 5초마다, 점검) */
export const 대시보드주기 = (q: Query<대시보드응답>) =>
  q.state.status !== "error" && 대시보드재촉중(q.state) ? 5_000 : 60_000;

/** 그 탭 전부 새로 — 지수·환율·금리·순위·뉴스. 예전엔 11×11px 아이콘(누르기 힘든 크기)이 지수·금리만 다시 받았고,
 *  받는 중인지도 안 보였다(점검) */
export function 새로고침단추({ 시장, 받는중 }: { 시장: "kr" | "us"; 받는중: boolean }) {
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
