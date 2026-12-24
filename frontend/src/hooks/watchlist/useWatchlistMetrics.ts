/** 넓은 화면 표의 지표 칸(시가총액·PER·배당·52주 위치·1개월) — 스크리닝 표의 값을 빌려 쓴다. */
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { screeningApi } from "@/api/stocks";
import { PRICEABLE_SYMBOL } from "@/utils/prices";
import { use넓은화면 } from "@/hooks/useWideScreen";

/** 서버가 스크리닝 표를 짓는 중일 때 넓은 화면 표의 지표를 다시 묻는 간격(ms) */
const 지표_다시묻기 = 5_000;
/** 그렇게 다시 묻는 것은 이만큼까지(5분) — 서버가 표를 끝내 못 지으면 열어 둔 화면이 5초마다 영영 묻는다 */
const 지표_다시묻기_최대 = 60;

export function use관심지표(보이는: { market: string; symbol: string }[]) {
  /* 넓은 화면의 표 칸(시가총액·PER·배당·52주 위치·1개월) — 스크리닝 표의 값. 휴대폰에서는 칸이 없으니
     묻지도 않는다. 같은 종목 목록이면 5분 동안 다시 묻지 않는다(서버가 표를 짓는 중이면 지표_다시묻기 마다) */
  const 넓음 = use넓은화면(1024);
  const 지표열쇠 = useMemo(() => {
    /* 시세 있는 종목만 — 포트폴리오 탭의 '현금'·금 같은 자산까지 물으면 서버가 예전엔 요청 전체를 거절해(422)
       표의 지표 칸이 통째로 '—' 였다(사용자: "관심종목에 기타데이터가 안나와") */
    return [...new Set(보이는
      .filter((i) => PRICEABLE_SYMBOL.test(i.symbol) && ["KR", "US", "ETF"].includes(i.market))
      .map((i) => `${i.market}:${i.symbol}`))].sort();
  }, [보이는]);
  const { data: 지표응답 } = useQuery({
    queryKey: ["watchlist-metrics", 지표열쇠],
    queryFn: () => screeningApi.rows(지표열쇠.slice(0, 200).map((k) => {
      const [market, ...나머지] = k.split(":");
      return { market, symbol: 나머지.join(":") };
    })),
    enabled: 넓음 && 지표열쇠.length > 0,
    staleTime: 5 * 60_000,
    /* 서버가 막 떠 스크리닝 표를 짓는 중이면 몇 초 뒤 다시 — 안 그러면 5분 동안 칸이 '—' 로 남는다 */
    refetchInterval: (q) =>
      (q.state.data?.building && q.state.dataUpdateCount < 지표_다시묻기_최대 ? 지표_다시묻기 : false),
  });
  return 지표응답?.rows;
}

/** '시장:종목코드' → 그 줄의 지표 */
export type 지표묶음 = ReturnType<typeof use관심지표>;
