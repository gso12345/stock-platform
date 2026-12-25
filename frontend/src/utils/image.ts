/**
 * 첨부 사진 줄이기 — 글쓰기·종목 토론·글 고치기·프로필이 같은 규칙을 쓴다.
 *
 * 휴대폰 사진은 한 장에 몇 MB 다. 그대로 보내면 서버가 받지 않으니(요청 하나에 1MB) 올리기 전에 이 자리에서 줄인다.
 */
import { PHOTO_MAX } from "@/constants/community";

/** 글 하나에 붙이는 사진을 모두 합친 크기(글자 수). 서버는 요청 하나를 1MB 까지 받는다(core/body_limit) — 글이 쓸 자리를 남긴다 */
export const PHOTOS_MAX_CHARS = 900_000;
/** 사진 한 장 — 네 장을 다 붙여도 위를 넘지 않게 */
export const PHOTO_MAX_CHARS = Math.floor(PHOTOS_MAX_CHARS / PHOTO_MAX);

/** [긴 변(px), JPEG 품질] — 크기 안에 들 때까지 차례로 낮춰 본다. 대부분 첫 번째에 든다 */
const 해볼것 = [[800, 0.7], [800, 0.6], [800, 0.5], [640, 0.6], [480, 0.6]] as const;

function 그리기(img: HTMLImageElement, 긴변: number, 품질: number): string {
  const 비율 = Math.min(1, 긴변 / img.width, 긴변 / img.height);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(img.width * 비율);
  canvas.height = Math.round(img.height * 비율);
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("이미지를 처리할 수 없습니다");
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL("image/jpeg", 품질);
}

export async function compressImage(file: File): Promise<string> {
  if (!file.type.startsWith("image/")) throw new Error("이미지 파일만 첨부할 수 있습니다");
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const 그림 = new Image();
      그림.onload = () => resolve(그림);
      그림.onerror = () => reject(new Error("이미지를 읽을 수 없습니다"));
      그림.src = url;
    });
    for (const [긴변, 품질] of 해볼것) {
      const 줄인것 = 그리기(img, 긴변, 품질);
      if (줄인것.length <= PHOTO_MAX_CHARS) return 줄인것;
    }
    throw new Error("이미지가 너무 큽니다. 더 작은 사진을 선택해 주세요");
  } finally {
    URL.revokeObjectURL(url);
  }
}
