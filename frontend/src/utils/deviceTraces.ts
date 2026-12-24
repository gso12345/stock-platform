/**
 * 이 기기에 남은 그 사람의 흔적 — 탈퇴하면 치운다.
 *
 * 로그아웃은 서버에서 받아 둔 것과 쓰던 메시지(사람 칸, api/queryPersist)만 지운다. 최근 본 종목·최근 검색·관심종목
 * 탭 순서·쓰던 글은 다시 로그인할 사람을 위해 남겨 두는데, 탈퇴한 사람은 돌아오지 않는다.
 *
 * 화면이 쓰는 이름(열쇠)과 여기서 지우는 이름이 어긋나면 조용히 남으므로, 이름은 한 곳에만 적고 가져다 쓴다.
 */
import { 최근조회지우기 } from "./recentlyViewed";
import { 탭순서지우기 } from "./tabOrder";

/** 검색창의 최근 검색(components/layout/SearchBar) */
export const 최근검색_열쇠 = "sp_recent_v2";
/** 글쓰기 화면의 쓰던 글(pages/FeedWrite) */
export const 쓰던글_열쇠 = "feed-write-draft";

export function 기기흔적지우기(사용자: number): void {
  최근조회지우기(사용자);
  탭순서지우기(사용자);
  try {
    localStorage.removeItem(최근검색_열쇠);
    localStorage.removeItem(쓰던글_열쇠);
  } catch {
    /* 저장소를 못 쓰는 브라우저 — 남은 것도 없다 */
  }
}
