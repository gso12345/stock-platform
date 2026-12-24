/** 잠든 서버를 깨워 가며 글 올리기.
 *
 *  Render 무료 플랜은 15분 비활성 후 슬립 → POST가 502/CORS 오류로 실패한다. 그래서 GET ping 으로 먼저 서버를 깨우고,
 *  충분히 기다린 뒤 POST 를 다시 해 본다. */

/** Authorization 헤더 없는 단순 GET → CORS preflight 없이 슬립 서버에 바로 전달된다 */
export function 서버깨우기() {
  const apiRoot = import.meta.env.VITE_API_URL || "";
  fetch(`${apiRoot}/api/v1/dashboard/indices`).catch(() => {});
}

/** Render가 깨어나는 데 보통 15~45초 소요. 3단계로 재시도 — 각 대기 초 */
const 대기들 = [20, 20, 20];

/** @param 알리기 기다리는 동안 보여 줄 글(null 이면 지운다) */
export async function 깨워서올리기(올리기: () => Promise<unknown>, 알리기: (글: string | null) => void): Promise<void> {
  try {
    await 올리기();
    return;
  } catch (firstErr: any) {
    if (firstErr?.response) throw firstErr; // 실제 HTTP 오류(401/422/500)는 재시도 안 함
  }

  // 네트워크 오류 → 서버 슬립 가능성
  알리기("서버를 깨우는 중...");
  서버깨우기();

  let 지난초 = 0;
  for (const 초 of 대기들) {
    지난초 += 초;
    알리기(`서버 연결 중... (${지난초}초 후 재시도)`);
    await new Promise((r) => setTimeout(r, 초 * 1000));
    알리기(null);
    try {
      await 올리기();
      return;
    } catch (retryErr: any) {
      if (retryErr?.response) throw retryErr;
      서버깨우기();
    }
  }
  throw new Error("network");
}
