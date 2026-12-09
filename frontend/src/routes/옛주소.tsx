import { Navigate, useLocation } from "react-router-dom";

/** 주가예측 메뉴는 지웠다(사용자: "주가예측메뉴 완전히 삭제(가치 위치 기능만 종목상세탭에 추가)"). 예전에 공유한 주소
 *  (/predict?m=KR&s=005930)는 그 종목의 재무제표 탭으로 — 가치 위치가 거기(밸류에이션)로 옮겨 갔다. 종목 없이 오면 첫 화면 */
export function 옛주가예측() {
  const q = new URLSearchParams(useLocation().search);
  const 시장 = (q.get("m") || "").toUpperCase();
  const 종목 = (q.get("s") || "").trim();
  const 갈곳 = 종목 && ["KR", "US", "ETF"].includes(시장)
    ? `/stocks/${시장}/${encodeURIComponent(종목)}?tab=financial` : "/";
  return <Navigate to={갈곳} replace />;
}
