/**
 * 긴 선을 모양을 지키며 줄인다 — Largest-Triangle-Three-Buckets(LTTB).
 *
 * '전체' 기간 흐름은 오래된 종목이면 일봉이 만 개를 넘는다(애플 1980년~ · S&P 500 1985년~). 그 점을 다 그리면 SVG 길이
 * 하나가 수십만 글자가 되고, 마우스를 움직일 때마다 recharts 가 만 개를 훑어 가장 가까운 날을 찾느라 버벅였다.
 * 화면 너비는 많아야 천몇백 점이라 그보다 많은 점은 보이지도 않는다.
 *
 * 그냥 n 번째마다 뽑으면 하루짜리 급등·급락이 사라진다. LTTB 는 칸마다 앞뒤 점과 가장 큰 삼각형을 이루는 점을
 * 남겨 꼭짓점(봉우리·골짜기)을 지킨다. 처음과 끝 점은 늘 남긴다(기간 수익이 그대로다). 최고·최저 같은 숫자는
 * 줄이기 **전** 값으로 셈한다 — 줄인 선은 그림에만 쓴다.
 */
export function 선줄이기<T>(점들: readonly T[], 최대: number, 값: (p: T) => number): T[] {
  const n = 점들.length;
  if (!Number.isFinite(최대) || 최대 < 3 || n <= 최대) return [...점들];
  const 결과: T[] = [점들[0]];
  /* 처음·끝을 뺀 n-2 점을 최대-2 칸으로 나눈다 */
  const 칸 = (n - 2) / (최대 - 2);
  let 앞 = 0;
  for (let i = 0; i < 최대 - 2; i++) {
    /* 다음 칸의 평균 점 — 삼각형의 세 번째 꼭짓점 */
    const 다음시작 = Math.floor((i + 1) * 칸) + 1;
    const 다음끝 = Math.min(Math.floor((i + 2) * 칸) + 1, n);
    let 평x = 0;
    let 평y = 0;
    for (let j = 다음시작; j < 다음끝; j++) {
      평x += j;
      평y += 값(점들[j]);
    }
    const 수 = Math.max(다음끝 - 다음시작, 1);
    평x /= 수;
    평y /= 수;
    /* 이 칸에서 앞 점·다음 칸 평균과 가장 큰 삼각형을 이루는 점 */
    const 시작 = Math.floor(i * 칸) + 1;
    const 끝 = Math.min(Math.floor((i + 1) * 칸) + 1, n - 1);
    const ax = 앞;
    const ay = 값(점들[앞]);
    let 가장큰 = -1;
    let 고른 = 시작;
    for (let j = 시작; j < 끝; j++) {
      const 넓이 = Math.abs((ax - 평x) * (값(점들[j]) - ay) - (ax - j) * (평y - ay));
      if (넓이 > 가장큰) {
        가장큰 = 넓이;
        고른 = j;
      }
    }
    결과.push(점들[고른]);
    앞 = 고른;
  }
  결과.push(점들[n - 1]);
  return 결과;
}

/** 흐름 그래프가 그리는 점의 상한 — 넓은 화면 너비 남짓 */
export const 흐름점상한 = 1200;
