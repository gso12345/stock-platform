/** 탈퇴하면 이 기기에 남은 그 사람의 흔적이 지워진다 — 남의 것과 화면 설정은 그대로. */
import { beforeEach, expect, it } from "vitest";
import { addRecentlyViewed, getRecentlyViewed } from "../recentlyViewed";
import { 탭순서쓰기, 탭순서읽기 } from "../tabOrder";
import { 기기흔적지우기, 쓰던글_열쇠, 최근검색_열쇠 } from "../deviceTraces";

const 로그인 = (id: number) => localStorage.setItem("stkplt_auth", JSON.stringify({ state: { userId: id, isLoggedIn: true } }));

beforeEach(() => localStorage.clear());

it("그 사람 것만 지운다", () => {
  for (const id of [7, 8]) {
    로그인(id);
    addRecentlyViewed("005930", "KR", "삼성전자");
    탭순서쓰기(id, ["recent", "folder:1"]);
  }
  localStorage.setItem(최근검색_열쇠, "[]");
  localStorage.setItem(쓰던글_열쇠, JSON.stringify({ 값: { title: "쓰다 만 글" }, 때: Date.now() }));
  localStorage.setItem("theme", "dark");

  기기흔적지우기(7);

  로그인(7);
  expect(getRecentlyViewed()).toEqual([]);
  expect(탭순서읽기(7)).toEqual([]);
  expect(localStorage.getItem(최근검색_열쇠)).toBeNull();
  expect(localStorage.getItem(쓰던글_열쇠)).toBeNull();
  // 같은 기기를 쓰는 다른 사람의 것과 화면 설정은 남는다
  로그인(8);
  expect(getRecentlyViewed()).toHaveLength(1);
  expect(탭순서읽기(8)).toEqual(["recent", "folder:1"]);
  expect(localStorage.getItem("theme")).toBe("dark");
});
