/**
 * 끝없이 붙는 목록을 첫 쪽만 남기기 — 이어 받은 목록은 받아 둔 쪽을 모두 차례로 다시 받은 뒤에야 화면이 바뀐다. 맨 위에서
 * 새로 볼 때(새 글 보기 · 당겨서 새로고침 · 메뉴로 새로 들어옴)는 첫 쪽만 두고 받는다.
 */
import { describe, it, expect } from "vitest";
import { QueryClient } from "@tanstack/react-query";
import { 첫쪽만, 첫쪽만남기기 } from "../firstPageOnly";

const 쪽 = (n: number) => ({ page: n, total: 60, items: [{ id: n }] });
const 세쪽 = () => ({ pages: [쪽(1), 쪽(2), 쪽(3)], pageParams: [1, 2, 3] });

describe("첫쪽만", () => {
  it("쪽이 여럿이면 첫 쪽만", () => {
    expect(첫쪽만(세쪽())).toEqual({ pages: [쪽(1)], pageParams: [1] });
  });

  it("쪽이 하나이거나 이어 받는 목록이 아니면 그대로(같은 것을 돌려준다)", () => {
    const 한쪽 = { pages: [쪽(1)], pageParams: [1] };
    expect(첫쪽만(한쪽)).toBe(한쪽);
    expect(첫쪽만(null)).toBeNull();
    const 다른것 = { a: 1 };
    expect(첫쪽만(다른것)).toBe(다른것);
  });
});

describe("첫쪽만남기기", () => {
  it("고른 목록만 자르고, 받은 때는 그대로 둔다 — 자른 순간을 새로 받은 때로 치면 다시 받을 때를 놓친다", () => {
    const qc = new QueryClient();
    const 받은때 = Date.now() - 600_000;
    qc.setQueryData(["feed", "latest"], 세쪽(), { updatedAt: 받은때 });
    qc.setQueryData(["my-posts", "likes"], 세쪽(), { updatedAt: 받은때 });
    첫쪽만남기기(qc, { queryKey: ["feed"] });
    expect(qc.getQueryData(["feed", "latest"])).toEqual({ pages: [쪽(1)], pageParams: [1] });
    expect(qc.getQueryState(["feed", "latest"])!.dataUpdatedAt).toBe(받은때);
    expect(qc.getQueryData(["my-posts", "likes"])).toEqual(세쪽());
  });
});
