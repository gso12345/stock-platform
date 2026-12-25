/** 글에 붙이는 사진들 — 고른 차례대로, 네 장까지. 글쓰기·종목 토론·글 고치기가 같이 쓴다. */
import { useState } from "react";
import { PHOTO_MAX } from "@/constants/community";
import { compressImage } from "@/utils/image";

/** @param 처음 고치는 글에 이미 붙어 있던 사진의 주소들 — 그대로 두면 서버에도 주소로 보낸다 */
export function use사진들(처음: readonly string[] = []) {
  const [사진들, set사진들] = useState<string[]>([...처음]);
  const [줄이는중, set줄이는중] = useState(false);

  /** 고른 파일들을 줄여 붙인다. 못 붙인 것이 있으면 그 까닭을 돌려준다 */
  const 붙이기 = async (파일들: readonly File[]): Promise<string | null> => {
    const 남은자리 = PHOTO_MAX - 사진들.length;
    let 까닭 = 파일들.length > 남은자리 ? `사진은 ${PHOTO_MAX}장까지 붙일 수 있어요` : null;
    set줄이는중(true);
    for (const 파일 of 파일들.slice(0, 남은자리)) {
      try {
        const 줄인것 = await compressImage(파일);
        set사진들((앞) => (앞.includes(줄인것) ? 앞 : [...앞, 줄인것].slice(0, PHOTO_MAX)));   // 같은 사진은 한 번만
      } catch (e) {
        까닭 = e instanceof Error ? e.message : "사진을 붙이지 못했어요";
      }
    }
    set줄이는중(false);
    return 까닭;
  };
  const 빼기 = (몇번째: number) => set사진들((앞) => 앞.filter((_, i) => i !== 몇번째));
  const 비우기 = () => set사진들([]);

  return { 사진들, 붙이기, 빼기, 비우기, 줄이는중, 가득: 사진들.length >= PHOTO_MAX };
}
export type 사진칸 = ReturnType<typeof use사진들>;
