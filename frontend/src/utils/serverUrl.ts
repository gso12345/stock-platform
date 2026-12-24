/**
 * 서버 주소 — 배포할 때 적는 VITE_API_URL 에서 만든다. 비어 있으면 같은 주소의 /api 를 쓴다(내 컴퓨터).
 *
 * 적은 값 앞에 빈칸이 하나 섞여 있었다. 보통 요청은 브라우저가 빈칸을 떼고 보내 주어 아무도 몰랐는데, 실시간 연결
 * 주소는 앞글자(https)를 보고 바꾸는 것이라 https 그대로 남았다. 새 브라우저는 그것도 받아 주지만 조금만 오래돼도
 * (크롬 124·사파리 17.2 이하) 오류를 내서, 대시보드와 종목 화면이 통째로 '화면을 그리지 못했어요' 가 됐다.
 */

/** 앞뒤 빈칸과 끝의 / 를 떼어 낸다 */
export function 주소다듬기(적힌것: string | undefined): string {
  return (적힌것 ?? "").trim().replace(/\/+$/, "");
}

/** 실시간 연결(WebSocket) 주소의 앞부분 — https → wss, http → ws */
export function 실시간주소(서버: string): string {
  return 서버 ? 서버.replace(/^http(s?)/i, (_, s) => (s ? "wss" : "ws")) : "ws://localhost:8000";
}

export const 서버주소 = 주소다듬기(import.meta.env.VITE_API_URL);
