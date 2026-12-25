/**
 * 켜고 끄는 단추(좋아요·저장) — 누른 즉시 바뀌고, 서버가 답한 값으로 맞추고, 실패하면 되돌린다. 빠르게 여러 번 눌러도
 * 마지막으로 누른 상태 하나만 남는다.
 */
import { describe, it, expect, vi } from "vitest";
import { 켜고끄기 } from "../lastPress";

type 값 = { liked: boolean; like_count: number };
const 꺼짐: 값 = { liked: false, like_count: 3 };
const 켜짐: 값 = { liked: true, like_count: 4 };

/** 손으로 풀었다 조였다 할 수 있는 약속 */
function 미룬약속<T>() {
  let 풀기!: (v: T) => void;
  let 깨기!: (e?: unknown) => void;
  const 약속 = new Promise<T>((res, rej) => { 풀기 = res; 깨기 = rej; });
  return { 약속, 풀기, 깨기 };
}

/** 화면 하나 — 지금 보이는 값을 들고 있다가, 누르면 반대로 바꾼다 */
function 화면(이름: string, 보내기: (켜기: boolean) => Promise<값 | null>, 처음 = 꺼짐) {
  let 지금 = 처음;
  return {
    지금: () => 지금,
    누르기: () => {
      const 앞 = 지금;
      return 켜고끄기(이름, !앞.liked, {
        앞, 뒤: { liked: !앞.liked, like_count: 앞.like_count + (앞.liked ? -1 : 1) },
        보내기, 두기: (v) => { 지금 = v; },
      });
    },
  };
}

describe("한 번 누르기", () => {
  it("서버 답을 기다리지 않고 바로 바뀌고, 답이 오면 그 값으로 맞춘다", async () => {
    const { 약속, 풀기 } = 미룬약속<값>();
    const 것 = 화면("a", () => 약속);
    const 끝 = 것.누르기();
    expect(것.지금()).toEqual(켜짐);                          // 아직 서버는 답하지 않았다
    풀기({ liked: true, like_count: 9 });                     // 그사이 다른 사람들도 눌렀다
    await 끝;
    expect(것.지금()).toEqual({ liked: true, like_count: 9 });
  });

  it("화면이 알던 것과 서버가 다르면 서버 값이 이긴다", async () => {
    const 것 = 화면("b", async () => ({ liked: false, like_count: 2 }));
    await 것.누르기();
    expect(것.지금()).toEqual({ liked: false, like_count: 2 });
  });

  it("서버 답을 읽을 수 없으면 바로 바꿔 둔 값을 그대로 둔다", async () => {
    const 것 = 화면("c", async () => null);
    await 것.누르기();
    expect(것.지금()).toEqual(켜짐);
  });

  it("실패하면 누르기 전으로 되돌리고 까닭을 던진다", async () => {
    const 것 = 화면("d", async () => { throw new Error("끊김"); });
    await expect(것.누르기()).rejects.toThrow("끊김");
    expect(것.지금()).toEqual(꺼짐);
  });

  it("한 번 되고 나서 실패하면 '누르기 직전' 으로 — 처음 값이 아니다", async () => {
    let 회차 = 0;
    const 것 = 화면("e", async () => { if (++회차 === 1) return 켜짐; throw new Error("끊김"); });
    await 것.누르기();
    await expect(것.누르기()).rejects.toThrow();
    expect(것.지금()).toEqual(켜짐);
  });
});

describe("빠르게 여러 번 누르기", () => {
  it("한 번에 하나만 보내고, 마지막으로 누른 상태를 이어서 보낸다", async () => {
    const 차례 = [미룬약속<값>(), 미룬약속<값>()];
    const 보내기 = vi.fn((_켜기: boolean) => 차례[보내기.mock.calls.length - 1].약속);
    const 것 = 화면("f", 보내기);
    const 처음누름 = 것.누르기();                             // 켬 — 보냈다
    const 둘째누름 = 것.누르기();                             // 끔 — 답을 기다리는 중이라 아직 안 보낸다
    expect(것.지금().liked).toBe(false);                      // 그래도 화면은 누른 대로
    expect(보내기.mock.calls).toEqual([[true]]);

    차례[0].풀기(켜짐);
    await vi.waitFor(() => expect(보내기.mock.calls).toEqual([[true], [false]]));
    expect(것.지금().liked).toBe(false);                      // 늦게 온 첫 답이 화면을 다시 켜지 않는다
    차례[1].풀기({ liked: false, like_count: 3 });
    await Promise.all([처음누름, 둘째누름]);
    expect(것.지금()).toEqual(꺼짐);
  });

  it("홀수 번 눌러 처음 보낸 것과 같아졌으면 더 보내지 않는다", async () => {
    const { 약속, 풀기 } = 미룬약속<값>();
    const 보내기 = vi.fn(() => 약속);
    const 것 = 화면("g", 보내기);
    const 누름들 = [것.누르기(), 것.누르기(), 것.누르기()];   // 켬 끔 켬
    풀기(켜짐);
    await Promise.all(누름들);
    expect(보내기).toHaveBeenCalledTimes(1);
    expect(것.지금()).toEqual(켜짐);
  });

  it("이어 보낸 것이 실패하면 서버가 마지막으로 답한 값으로 되돌린다", async () => {
    const 차례 = [미룬약속<값>(), 미룬약속<값>()];
    const 보내기 = vi.fn((_켜기: boolean) => 차례[보내기.mock.calls.length - 1].약속);
    const 것 = 화면("h", 보내기);
    const 처음누름 = 것.누르기();
    것.누르기();
    차례[0].풀기({ liked: true, like_count: 7 });
    await vi.waitFor(() => expect(보내기).toHaveBeenCalledTimes(2));
    차례[1].깨기(new Error("끊김"));
    await expect(처음누름).rejects.toThrow("끊김");
    expect(것.지금()).toEqual({ liked: true, like_count: 7 });
  });

  it("끝난 뒤에는(실패했어도) 다시 누를 수 있고, 다른 글의 단추를 막지 않는다", async () => {
    const { 약속, 깨기 } = 미룬약속<값>();
    const 안됨 = vi.fn<(켜기: boolean) => Promise<값 | null>>().mockImplementationOnce(() => 약속).mockResolvedValueOnce(켜짐);
    const 이글 = 화면("i", 안됨);
    const 누름 = 이글.누르기();
    const 저글 = 화면("j", async () => 켜짐);
    await 저글.누르기();
    expect(저글.지금()).toEqual(켜짐);
    깨기(new Error("끊김"));
    await expect(누름).rejects.toThrow();
    await 이글.누르기();
    expect(안됨).toHaveBeenCalledTimes(2);
    expect(이글.지금()).toEqual(켜짐);
  });
});
