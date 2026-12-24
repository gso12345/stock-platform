/** /admin/system 자료에서 화면이 쓰는 셈 — 메모리를 무엇이 얼마나 쓰나, 종목 목록이 줄지 않았나. */
import type { Runtime } from "./types";

export function 메모리나눔(d: Runtime) {
  // 오랫동안 '나머지 약 411MB' 한 줄이었던 것을 실제 측정값으로 쪼갠다.
  // 라이브러리 값은 각자가 처음 로드될 때 늘어난 메모리를 직접 잰 것이라,
  // 항목을 다 더하면 measured_mb 가 되고 중복해서 세지 않는다.
  const 라이브러리 = d.libraries;
  const 상주데이터 = (d.data_stores ?? []).filter((s) => s.name !== "응답 캐시");
  const 라이브러리MB = 라이브러리?.measured_mb ?? 0;
  const 데이터MB = Math.round(상주데이터.reduce((a, s) => a + s.mb, 0) * 10) / 10;
  const 나머지MB = Math.max(
    0,
    Math.round(((d.memory.used_mb ?? 0) - d.memory.cache_mb - 라이브러리MB - 데이터MB) * 10) / 10,
  );
  const 최대라이브러리 = Math.max(1, ...(라이브러리?.items ?? []).map((i) => i.mb));
  const 최대데이터 = Math.max(0.01, ...상주데이터.map((s) => s.mb));

  return { 라이브러리, 상주데이터, 라이브러리MB, 데이터MB, 나머지MB, 최대라이브러리, 최대데이터 };
}

export function 종목목록상태(d: Runtime) {
  // 종목 목록이 내장 폴백으로 떨어졌는지 — 이건 메모리보다 급한 문제다.
  // 그 상태에서는 내장 목록에 없는 종목이 검색도 시세 조회도 되지 않는다
  const 종목 = d.kr_tickers;
  const 종목축소 = 종목?.degraded === true;
  // 저장이 안 되면 재시작마다 밖으로 나가고, 그때마다 무거운 라이브러리를 문다.
  // 프로덕션에서 이걸 화면으로 확인할 방법이 없어 저장 실패를 의심만 했다
  const 종목저장실패 = !!종목?.db_error || (종목 != null && 종목.db_rows === 0);

  // 미국도 마찬가지. 내장 128개로 도는 동안 화면에 아무 표시가 없었다
  const 미국종목 = d.us_tickers;
  const 미국축소 = 미국종목?.degraded === true;

  return { 종목, 종목축소, 종목저장실패, 미국종목, 미국축소 };
}
