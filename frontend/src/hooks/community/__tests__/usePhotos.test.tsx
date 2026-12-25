/** 글에 붙이는 사진들 — 네 장까지, 고른 차례대로, 같은 사진은 한 번만. 못 붙인 까닭은 말해 준다. */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";

const 줄이기 = vi.fn();
vi.mock("@/utils/image", () => ({ compressImage: (...a: unknown[]) => 줄이기(...a) }));
import { use사진들 } from "../usePhotos";

const 파일 = (이름: string) => new File(["x"], 이름, { type: "image/jpeg" });

beforeEach(() => {
  줄이기.mockReset();
  줄이기.mockImplementation((f: File) => Promise.resolve(`data:${f.name}`));
});

describe("use사진들", () => {
  it("고른 차례대로 붙고, 하나씩 뺄 수 있다", async () => {
    const { result } = renderHook(() => use사진들());
    let 까닭: string | null = "?";
    await act(async () => { 까닭 = await result.current.붙이기([파일("a"), 파일("b"), 파일("c")]); });
    expect(까닭).toBeNull();
    expect(result.current.사진들).toEqual(["data:a", "data:b", "data:c"]);
    act(() => result.current.빼기(1));
    expect(result.current.사진들).toEqual(["data:a", "data:c"]);
    act(() => result.current.비우기());
    expect(result.current.사진들).toEqual([]);
  });

  it("네 장이 넘으면 앞의 넉 장만 붙이고 까닭을 말한다", async () => {
    const { result } = renderHook(() => use사진들(["/community/posts/1/images/a"]));
    let 까닭: string | null = null;
    await act(async () => { 까닭 = await result.current.붙이기([..."bcde"].map(파일)); });
    expect(까닭).toBe("사진은 4장까지 붙일 수 있어요");
    expect(result.current.사진들).toEqual(["/community/posts/1/images/a", "data:b", "data:c", "data:d"]);
    expect(result.current.가득).toBe(true);
    expect(줄이기).toHaveBeenCalledTimes(3);         // 붙이지 않을 사진은 줄이지도 않는다
  });

  it("같은 사진을 두 번 고르면 한 번만", async () => {
    const { result } = renderHook(() => use사진들());
    await act(async () => { await result.current.붙이기([파일("a"), 파일("a")]); });
    expect(result.current.사진들).toEqual(["data:a"]);
  });

  it("하나가 안 되면 그것만 빼고 붙이고, 왜 안 됐는지 말한다", async () => {
    줄이기.mockImplementation((f: File) => (f.name === "b" ? Promise.reject(new Error("이미지를 읽을 수 없습니다")) : Promise.resolve(`data:${f.name}`)));
    const { result } = renderHook(() => use사진들());
    let 까닭: string | null = null;
    await act(async () => { 까닭 = await result.current.붙이기([파일("a"), 파일("b"), 파일("c")]); });
    expect(까닭).toBe("이미지를 읽을 수 없습니다");
    expect(result.current.사진들).toEqual(["data:a", "data:c"]);
    expect(result.current.줄이는중).toBe(false);
  });
});
