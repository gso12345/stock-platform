/**
 * 비어 있는 동안만 다시 물어보기.
 *
 * ── 왜 필요한가 ──
 *
 * 서버가 무거운 목록(해외 순위·뉴스)을 만들 때 쓰는 방식이 있다 —
 * 이번 요청은 **있는 것으로 답하고**, 만드는 일은 배경으로 넘긴다.
 * 0.15 CPU 서버에서 화면을 30초씩 붙잡지 않으려는 것이라 옳은 선택이다.
 *
 * 그런데 그러면 화면이 **다시 와서 받아 가야** 한다. 안 그러면 처음 연
 * 사람은 빈 화면을 본다. 실제로 그랬다 —
 *
 *   해외 순위 : staleTime 60초, 재촉 없음   → "아직 순위가 만들어지지 않았어요"
 *   해외 뉴스 : refetchInterval 5분         → "표시할 뉴스가 없어요"
 *
 * 배경 작업은 대개 몇 초면 끝나는데 화면은 1분·5분을 기다렸다. 배당
 * 달력과 보유 뉴스는 이미 pending 을 보고 몇 초 간격으로 다시 묻는다.
 * 같은 규칙을 순위·뉴스에도 쓴다.
 *
 * ── 끝이 있어야 한다 ──
 *
 * 영영 안 채워지는 경우가 있다(원천이 죽었거나, 그 시장이 쉬는 날).
 * 그때 몇 초마다 영원히 두드리면 서버를 제일 세게 때리는 짓이면서
 * 값이 생기지도 않는다. 몇 번만 재촉하고 평소 주기로 물러난다.
 */
import type { Query } from "@tanstack/react-query";

/** 기본 재촉 간격 — 내 자산 화면과 같은 값을 쓴다(constants/portfolioQuery) */
export const 기본재촉 = 4_000;

/** 몇 번까지 재촉할지. 이 뒤로는 평소 주기로 물러난다 */
export const 기본재촉_횟수 = 5;

/** 실패하는 동안의 간격 — 평소 주기가 없을 때(false)도 이만큼 뒤에는 다시 본다 */
export const 실패주기 = 60_000;

/**
 * "비어 있으면 재촉, 채워지면 평소대로" 를 돌려준다.
 *
 * react-query 의 refetchInterval 에 그대로 넣는다.
 *
 * @param 평소주기 채워진 뒤의 간격. false 면 그때는 아예 안 묻는다.
 * @param 비었나  무엇을 '비었다' 로 볼지. 안 주면 빈 배열을 뜻한다.
 */
export function 빌때재촉<T>(
  평소주기: number | false,
  비었나: (값: T | undefined) => boolean = (값) =>
    !값 || (Array.isArray(값) && 값.length === 0),
  재촉주기: number = 기본재촉,
  재촉횟수: number = 기본재촉_횟수,
) {
  return (q: Query<T, Error, T>): number | false => {
    /* 실패하는 동안에는 재촉하지 않는다. 실패하면 값이 없어 '비었다' 로 보이고, dataUpdateCount 는 성공만 세어
       아래 상한이 안 걸렸다 — 순위·뉴스가 503 인 동안 4초마다(대시보드 하나가 분당 75번) 두드렸고 오류 알림도
       그때마다 새로 떴다(점검). 0.15 CPU 서버가 아프거나 요청 제한(429)에 걸린 때가 바로 그때다 */
    if (q.state.status === "error") return 평소주기 || 실패주기;
    if (!비었나(q.state.data)) return 평소주기;
    /* 몇 번만 재촉한다.
       dataUpdateCount 는 '값이 도착한 횟수' 다. 빈 배열도 값이라
       한 번 셀 때마다 늘어난다 — 그래서 이 수로 끊을 수 있다. 실패한 횟수도 같이 센다 */
    return (q.state.dataUpdateCount ?? 0) + (q.state.errorUpdateCount ?? 0) <= 재촉횟수 ? 재촉주기 : 평소주기;
  };
}

/** 덜 온 답을 다시 묻는 간격 — 서버도 물을 때마다 4초까지 기다려 주므로 짧게 */
export const 덜온답_주기 = 2_000;
/** 몇 번까지 — 서버가 한 종목을 받는 시한(30초)을 넉넉히 덮는다 */
export const 덜온답_횟수 = 6;

type 물은상태 = { status?: string; data?: unknown; dataUpdateCount?: number };

/**
 * 서버가 답에 pending("아직 뒤에서 받는 중")을 달았을 때만 몇 번 다시 묻는다 — refetchInterval 에 그대로 넣는다.
 *
 * 처음 여는 종목은 서버가 야후에 물어 답한다. 늦으면 있는 것만 먼저 주고 뒤에서 마저 받는데, 화면은 그것을 다 온 것으로
 * 알았다 — 막 뜬 서버의 재무제표가 빈 표로 와서 15분 동안 '자료가 아직 없어요' 였다. 빌때재촉과 달리 '비었나' 를
 * 짐작하지 않는다(재무제표가 원래 없는 종목은 다시 안 묻는다). 실패하면 멈춘다 — 화면마다 '다시 시도' 가 있다.
 */
export function 받는중이면재촉(q: { state: 물은상태 }): number | false {
  const { status, data, dataUpdateCount = 0 } = q.state;
  if (status === "error" || !(data as { pending?: boolean } | undefined)?.pending) return false;
  return dataUpdateCount <= 덜온답_횟수 ? 덜온답_주기 : false;
}

/** 덜 온 답이라 아직 다시 묻는 중인가(qc.getQueryState 로 본다) — 그동안은 '자료 없음' 대신 뼈대를 둔다. 다 물어봤으면
 *  false 라 뼈대가 끝없이 돌지 않는다 */
export const 더올까 = (상태: 물은상태 | undefined): boolean => !!상태 && 받는중이면재촉({ state: 상태 }) !== false;
