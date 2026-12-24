import { useEffect, useState } from "react";

/** 창 크기에 맞는 차트 높이.
 *
 *  화면과 떼어 놔야 검사할 수 있다. 휴대폰은 손에 쥐고 보므로 낮게,
 *  큰 화면은 창 높이의 절반쯤. 위아래에 종목명·가격·탭·통계가 붙으므로
 *  다 먹으면 스크롤 없이는 아무것도 못 본다 — 640 에서 끊는다. */
export function 차트높이계산(가로: number, 세로: number): number {
  if (가로 < 640) return Math.max(280, Math.min(340, Math.round(세로 * 0.42)));
  return Math.max(360, Math.min(640, Math.round(세로 * 0.52)));
}

/** 다시 잴까 — 좁은 화면(폰)에서 **높이만** 바뀐 것은 따르지 않는다.
 *
 *  폰은 화면을 내릴 때마다 주소창이 숨었다 나오며 창 높이가 50~100px 씩 바뀐다(자판이 올라와도). 그때마다 차트
 *  높이를 다시 재면 차트가 늘었다 줄었다 해서, 보고 있던 봉이 갑자기 커졌다 작아졌다(사용자: "모바일에서 차트 봉
 *  갑자기 확대되는거 하지 말아줘, PC 처럼"). PC 는 창을 내릴 때 높이가 안 바뀐다 — 폰도 가로가 바뀔 때(돌렸을 때)만
 *  다시 잰다. 넓은 화면은 창 크기를 바꿀 때마다 예전처럼 */
export function 차트높이다시잴까(앞가로: number, 가로: number): boolean {
  return 가로 >= 640 || 가로 !== 앞가로;
}

/** 종목 상세·지수 상세의 차트 높이 — 두 화면이 같은 규칙을 쓴다 */
export function use차트높이(): number {
  const [높이, set높이] = useState(() =>
    typeof window === "undefined" ? 420 : 차트높이계산(window.innerWidth, window.innerHeight));
  useEffect(() => {
    let 앞가로 = window.innerWidth;
    const 재기 = () => {
      const 가로 = window.innerWidth;
      if (!차트높이다시잴까(앞가로, 가로)) return;
      앞가로 = 가로;
      /* 창을 줄였다 늘렸을 때 차트만 옛 높이로 남으면, 큰 화면에서 띠처럼 납작한 그대로다 */
      set높이(차트높이계산(가로, window.innerHeight));
    };
    window.addEventListener("resize", 재기);
    return () => window.removeEventListener("resize", 재기);
  }, []);
  return 높이;
}
