import { useEffect } from "react";
import { 검색화면, 화면제목 } from "@/constants/searchPages";

/**
 * 브라우저 탭·방문 기록·홈 화면 바로가기에 보일 제목 — '워런 버핏 포트폴리오 — Integral'.
 * 예전엔 어느 화면이든 index.html 의 제목 하나라, 탭을 여럿 열면 무엇이 무엇인지 몰랐다(점검).
 * 제목을 아직 모르면(받는 중) 건드리지 않는다. 화면을 떠나면 첫 화면의 제목으로 되돌린다.
 */
export function use문서제목(제목: string | null | undefined) {
  useEffect(() => {
    if (!제목) return;
    document.title = 화면제목(제목);
    return () => {
      document.title = 검색화면.home.이름;
    };
  }, [제목]);
}
