/**
 * 퀀트 탭 — '모으는 중' 이면 몇 번만 다시 묻는다. 그 횟수는 질의가 스스로 센 '받은 횟수' 로 센다.
 *
 * 예전엔 refetchInterval 함수 안에서 바깥 카운터를 올렸다. react-query 는 그 함수를 그릴 때마다 부르므로, 실시간
 * 시세로 화면이 다시 그려질 때마다 횟수가 줄어 '네 번 다시 묻기' 가 한두 번에 끝났다(점검).
 */
import { describe, it, expect } from "vitest";
import { 모으는중인가, 퀀트재촉, 퀀트재촉횟수, 퀀트재촉간격 } from "@/components/stock/QuantTab";

const 점수 = (덧: Record<string, unknown> = {}) => ({
  total_score: 70, grade: "A", weights: {}, enabled_metrics: {},
  factors: [{ key: "value", label: "가치", weight: 20, score: 60, metrics: [{ key: "per", value: 10 }] }],
  ...덧,
}) as never;
const 빈점수 = (덧: Record<string, unknown> = {}) => 점수({
  factors: [{ key: "value", label: "가치", weight: 20, score: 60, metrics: [{ key: "per", value: null }] }], ...덧,
});
const 질의 = (data: unknown, dataUpdateCount = 1, status = "success") =>
  ({ state: { data, dataUpdateCount, status } }) as never;

describe("모으는중인가", () => {
  it("서버가 pending 을 주면 그것을 따른다", () => {
    expect(모으는중인가(빈점수({ pending: false }))).toBe(false);   // 원래 없는 지표일 뿐 — 기다려도 안 바뀐다
    expect(모으는중인가(점수({ pending: true }))).toBe(true);
  });
  it("예전 서버(pending 없음)면 빈 지표가 있나로 어림한다", () => {
    expect(모으는중인가(빈점수())).toBe(true);
    expect(모으는중인가(점수())).toBe(false);
    expect(모으는중인가(undefined)).toBe(false);
  });
});

describe("퀀트재촉 — 받은 횟수로만 센다", () => {
  it("모으는 중이면 정해진 횟수까지 간격대로", () => {
    for (let n = 1; n <= 퀀트재촉횟수; n++) expect(퀀트재촉(질의(빈점수(), n))).toBe(퀀트재촉간격);
    expect(퀀트재촉(질의(빈점수(), 퀀트재촉횟수 + 1))).toBe(false);
  });
  it("같은 상태로 몇 번을 불러도(다시 그리기) 답이 같다 — 바깥 카운터가 없다", () => {
    const q = 질의(빈점수(), 2);
    expect([1, 2, 3, 4, 5, 6].map(() => 퀀트재촉(q))).toEqual(Array(6).fill(퀀트재촉간격));
  });
  it("다 모였거나 실패하면 묻지 않는다", () => {
    expect(퀀트재촉(질의(점수(), 1))).toBe(false);
    expect(퀀트재촉(질의(빈점수(), 1, "error"))).toBe(false);
    expect(퀀트재촉(질의(undefined, 0))).toBe(false);
  });
});
