import { useEffect } from "react";

/** 처음 연 index.html 의 제목 — 화면을 떠나면 이걸로 되돌린다 */
const 기본제목 = typeof document !== "undefined" ? document.title : "";

/**
 * 브라우저 탭·방문 기록·홈 화면 바로가기에 보일 제목 — '투자 대가 — StockPlatform'.
 * 예전엔 어느 화면이든 index.html 의 제목 하나라, 탭을 여럿 열면 무엇이 무엇인지 몰랐다(점검).
 * 제목을 아직 모르면(받는 중) 건드리지 않는다.
 */
export function use문서제목(제목: string | null | undefined) {
  useEffect(() => {
    if (!제목) return;
    document.title = `${제목} — StockPlatform`;
    return () => {
      document.title = 기본제목 || "StockPlatform";
    };
  }, [제목]);
}
