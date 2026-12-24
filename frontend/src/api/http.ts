/**
 * 서버에 묻는 얇은 층 — 브라우저의 fetch 위에 이 앱이 쓰는 것만 얹었다(주소·params·시간 상한·오류 모양).
 *
 * 예전에는 axios 를 썼다. 첫 화면이 받는 JS 의 큰 덩어리였고 보안 권고가 잦아 그때마다 올려야 했는데, 쓰는 것은 이게
 * 전부였다. 오류의 모양(response.status · response.data · code · message)은 그대로 둔다 — 화면 곳곳이 그것을 읽는다.
 */
export interface 요청설정 {
  /** 주소 뒤에 붙일 값. null·undefined 는 빼고 보낸다 */
  params?: Record<string, string | number | boolean | null | undefined>;
  /** DELETE 에 실어 보낼 본문 */
  data?: unknown;
  headers?: Record<string, string>;
  /** 밀리초 — 넘기면 끊는다 */
  timeout?: number;
  signal?: AbortSignal;
}

export interface 응답<T> { data: T; status: number }

type 오류코드 =
  | "ECONNABORTED"        // 시간이 넘어 우리가 끊었다
  | "ERR_NETWORK"         // 서버에 닿지 못했다
  | "ERR_CANCELED"        // 부른 쪽이 그만뒀다(signal)
  | "ERR_BAD_REQUEST"     // 4xx
  | "ERR_BAD_RESPONSE";   // 5xx

/** 요청 실패. response 는 서버가 답을 했을 때만 있다 */
export class 요청오류<T = any> extends Error {
  constructor(말: string, readonly code: 오류코드, readonly response?: 응답<T>) {
    super(말);
    this.name = "요청오류";
  }
}

export function 물음붙이기(주소: string, params: 요청설정["params"]): string {
  const 물음 = new URLSearchParams();
  for (const [이름, 값] of Object.entries(params ?? {})) if (값 != null) 물음.append(이름, String(값));
  const 글 = 물음.toString();
  return 글 ? `${주소}${주소.includes("?") ? "&" : "?"}${글}` : 주소;
}

/** 본문 — JSON 이면 풀고, 아니면 글 그대로(빈 답은 빈 글) */
async function 읽기(r: Response): Promise<any> {
  const 글 = await r.text();
  try {
    return JSON.parse(글);
  } catch {
    return 글;
  }
}

/** 한 번 묻는다. 2xx 가 아니면 던진다 */
export async function 요청<T>(방식: string, 주소: string, 설정: 요청설정 = {}): Promise<응답<T>> {
  const { params, data, headers, timeout, signal } = 설정;
  const 끊개 = new AbortController();
  let 늦음 = false;
  const 시계 = timeout ? setTimeout(() => { 늦음 = true; 끊개.abort(); }, timeout) : undefined;
  const 그만 = () => 끊개.abort();
  if (signal?.aborted) 그만();
  signal?.addEventListener("abort", 그만);
  try {
    const r = await fetch(물음붙이기(주소, params), {
      method: 방식,
      headers: {
        Accept: "application/json, text/plain, */*",
        ...(data !== undefined ? { "Content-Type": "application/json" } : {}),
        ...headers,
      },
      body: data !== undefined ? JSON.stringify(data) : undefined,
      signal: 끊개.signal,
    });
    const 답: 응답<T> = { data: await 읽기(r), status: r.status };
    if (r.ok) return 답;
    throw new 요청오류(`Request failed with status code ${r.status}`,
      r.status >= 500 ? "ERR_BAD_RESPONSE" : "ERR_BAD_REQUEST", 답);
  } catch (e) {
    if (e instanceof 요청오류) throw e;
    if (늦음) throw new 요청오류(`timeout of ${timeout}ms exceeded`, "ECONNABORTED");
    if (signal?.aborted) throw new 요청오류("canceled", "ERR_CANCELED");
    throw new 요청오류("Network Error", "ERR_NETWORK");
  } finally {
    clearTimeout(시계);
    signal?.removeEventListener("abort", 그만);
  }
}
