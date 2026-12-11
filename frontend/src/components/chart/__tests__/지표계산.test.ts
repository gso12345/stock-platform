/**
 * 이동평균·볼린저 밴드를 미끄러지는 합으로 바꿨다 — 값이 예전(창을 통째로 다시 더하던 것)과 같은가.
 *
 * 봉마다 창을 잘라 다시 더하면 봉 수 × 기간만큼 돈다. '최대' 일봉 수천 개에 선을 여럿 켜고 15초마다 다시
 * 셈하면 그만큼이 매번 든다. 합을 미끄러뜨리면 봉마다 더하기·빼기 한 번이다.
 *
 * 걱정은 정밀도다. 제곱합으로 분산을 내면 큰 두 수를 빼게 되는데, 원화 주가는 백만 원대라 제곱하면 10¹²
 * 이다. 그래서 첫 종가를 기준으로 빼고 셈한다 — 여기서 백만 원대 자료로 그것을 확인한다.
 */
import { describe, it, expect } from "vitest";
import { calcMA, calcBB, type OHLCV } from "@/components/chart/indicators";

/** 늘 같은 난수(mulberry32) — 실패가 다시 나야 고칠 수 있다 */
function 난수(씨앗: number) {
  return () => {
    씨앗 = (씨앗 + 0x6d2b79f5) | 0;
    let x = Math.imul(씨앗 ^ (씨앗 >>> 15), 1 | 씨앗);
    x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}

/** 시작값에서 조금씩 걷는 종가들 */
function 걷는봉들(길이: number, 시작: number, 걸음: number, 씨앗: number, 정수 = false): OHLCV[] {
  const r = 난수(씨앗);
  let c = 시작;
  return Array.from({ length: 길이 }, (_, i) => {
    c = Math.max(1, c + (r() - 0.5) * 2 * 걸음);
    const 종가 = 정수 ? Math.round(c) : c;
    return { date: `d${i}`, time: i, open: 종가, high: 종가, low: 종가, close: 종가, volume: 1 };
  });
}

/** 예전 방식 그대로 — 창을 통째로 다시 더하고, 표준편차는 평균을 먼저 낸 뒤 두 번째로 돈다 */
function 느린MA(data: OHLCV[], p: number): number[] {
  const out: number[] = [];
  for (let i = p - 1; i < data.length; i++) {
    let 합 = 0;
    for (let j = i - p + 1; j <= i; j++) 합 += data[j].close;
    out.push(합 / p);
  }
  return out;
}
function 느린BB(data: OHLCV[], p: number, k: number) {
  const 위: number[] = [], 가운데: number[] = [], 아래: number[] = [], 폭: number[] = [];
  for (let i = p - 1; i < data.length; i++) {
    const 창 = data.slice(i - p + 1, i + 1).map((d) => d.close);
    const 평균 = 창.reduce((a, b) => a + b, 0) / p;
    const 표준편차 = Math.sqrt(창.reduce((a, b) => a + (b - 평균) ** 2, 0) / p);
    가운데.push(평균); 위.push(평균 + k * 표준편차); 아래.push(평균 - k * 표준편차); 폭.push(k * 표준편차);
  }
  return { 위, 가운데, 아래, 폭 };
}

/** 상대 오차 1e-6 안인가. 처음 어긋난 칸을 알려 준다 — 수천 칸을 하나씩 expect 하면 느리고 읽기도 어렵다 */
function 같다(이름: string, 받은: number[], 기대: number[], 상대 = 1e-6) {
  expect(받은, 이름).toHaveLength(기대.length);
  const 어긋난 = 받은.findIndex((v, i) => !(Math.abs(v - 기대[i]) <= 상대 * Math.max(1, Math.abs(기대[i]))));
  expect(어긋난, 어긋난 < 0 ? 이름 : `${이름} ${어긋난}번째: ${받은[어긋난]} ≠ ${기대[어긋난]}`).toBe(-1);
}

const 자료들: [string, OHLCV[]][] = [
  ["달러 주가(100 언저리, 소수)", 걷는봉들(600, 100, 0.8, 1)],
  ["원화 백만 원대(정수, ±1,000)", 걷는봉들(2500, 1_000_000, 1_000, 2, true)],
  ["원화 백만 원대(소수, 아주 작은 움직임)", 걷는봉들(2500, 1_000_000, 0.5, 3)],
  ["천 원에서 수백만 원까지 오른 종목", 걷는봉들(3000, 1_000, 3_000, 4)],
];
const 기간들 = [1, 2, 5, 20, 60, 120];

describe("이동평균 — 미끄러지는 합", () => {
  it.each(자료들)("%s — 창을 다시 더한 값과 같다", (_, 자료) => {
    for (const p of 기간들) 같다(`MA${p}`, calcMA(자료, p).map((d) => d.value), 느린MA(자료, p));
  });

  it("시각은 창의 마지막 봉", () => {
    const 자료 = 걷는봉들(30, 100, 1, 5);
    const r = calcMA(자료, 20);
    expect(r[0].time).toBe(자료[19].time);
    expect(r[r.length - 1].time).toBe(자료[29].time);
  });

  it("기간 1 은 종가 그대로", () => {
    /* 더하고 빼며 미끄러지므로 소수 끝자리는 반올림만큼 다를 수 있다 — 정확히 같기를 바라지 않는다 */
    const 자료 = 걷는봉들(50, 100, 1, 6);
    같다("MA1", calcMA(자료, 1).map((d) => d.value), 자료.map((d) => d.close));
  });

  it("봉이 기간보다 적으면 없다 — 딱 기간만큼이면 하나", () => {
    const 자료 = 걷는봉들(19, 100, 1, 7);
    expect(calcMA(자료, 20)).toEqual([]);
    expect(calcMA([...자료, ...걷는봉들(1, 100, 1, 8)], 20)).toHaveLength(1);
    expect(calcMA([], 20)).toEqual([]);
  });

  it("기간이 0·음수·숫자가 아니면 없다 — 0 으로 나눠 NaN 선을 긋지 않는다", () => {
    const 자료 = 걷는봉들(30, 100, 1, 9);
    for (const p of [0, -3, NaN]) expect(calcMA(자료, p)).toEqual([]);
  });
});

describe("볼린저 밴드 — 미끄러지는 합과 제곱합", () => {
  it.each(자료들)("%s — 창을 다시 돈 값과 같다(가운데·위·아래)", (_, 자료) => {
    for (const p of 기간들) {
      const 빠른 = calcBB(자료, p, 2);
      const 느린 = 느린BB(자료, p, 2);
      같다(`BB${p} 가운데`, 빠른.middle.map((d) => d.value), 느린.가운데);
      같다(`BB${p} 위`, 빠른.upper.map((d) => d.value), 느린.위);
      같다(`BB${p} 아래`, 빠른.lower.map((d) => d.value), 느린.아래);
    }
  });

  /* 주가가 백만이면 값의 1e-6 은 1원이라 표준편차가 틀려도 위 검사에 묻힌다. 띠 폭(배수 × 표준편차) 자체를
     견준다 — 첫 종가를 기준으로 안 빼면 제곱이 10¹² 라 여기서 어긋난다.

     '천 원에서 수백만 원까지' 는 뺀다. 첫 종가에서 멀리 가면 기준을 빼도 수가 커서, 참 폭이 0 인 창(기간 1,
     거래정지로 값이 안 움직인 구간)에 반올림 찌꺼기가 sqrt 로 커져 남는다 — 수백만 원짜리에 1원도 안 되는
     폭이라 화면에서는 안 보이고, 값은 위 검사(1e-6) 안이다 */
  it.each(자료들.slice(0, 3))("%s — 띠 폭(표준편차)도 같다", (_, 자료) => {
    for (const p of 기간들) {
      const 빠른 = calcBB(자료, p, 2);
      같다(`BB${p} 폭`, 빠른.upper.map((d, i) => d.value - 빠른.middle[i].value), 느린BB(자료, p, 2).폭);
    }
  });

  it("값이 한 줄로 붙어 있으면 폭이 0 — 빼다 남은 음수로 NaN 이 되지 않는다", () => {
    const 평평 = 걷는봉들(40, 1_234_567, 0, 10);
    const r = calcBB(평평, 20, 2);
    expect(r.upper.every((d, i) => d.value === r.middle[i].value)).toBe(true);
    expect(r.lower.every((d) => Number.isFinite(d.value))).toBe(true);
  });

  it("기간 1 은 폭이 0 인 종가", () => {
    const 자료 = 걷는봉들(30, 100, 1, 11);
    const r = calcBB(자료, 1, 2);
    같다("가운데", r.middle.map((d) => d.value), 자료.map((d) => d.close));
    같다("위", r.upper.map((d) => d.value), 자료.map((d) => d.close));
  });

  it("봉이 기간보다 적으면 없다", () => {
    expect(calcBB(걷는봉들(19, 100, 1, 12), 20, 2)).toEqual({ upper: [], middle: [], lower: [] });
    expect(calcBB([], 20, 2)).toEqual({ upper: [], middle: [], lower: [] });
    expect(calcBB(걷는봉들(20, 100, 1, 13), 20, 2).middle).toHaveLength(1);
  });

  it("기간이 0 이하면 없다", () => {
    expect(calcBB(걷는봉들(30, 100, 1, 14), 0, 2).middle).toEqual([]);
  });
});
