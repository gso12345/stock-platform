import { 요청, 요청오류, type 요청설정, type 응답 } from "./http";
import { 사람칸_모두지우기 } from "./queryPersist";
import { 서버주소 } from "@/utils/serverUrl";

const BASE = `${서버주소}/api/v1`;

export const API_BASE = BASE;

export const AUTH_STORAGE_KEY = "stkplt_auth";

/** 보통 요청의 상한. 목록·시세 같은 것은 이보다 오래 걸리면 뭔가
 *  잘못된 것이므로, 오래 붙잡고 있느니 끊고 다시 묻는 편이 낫다. */
const 보통상한 = 30_000;

/** **무거운 요청**의 상한 — 백테스트처럼 원래 오래 걸리는 것.
 *
 *  ── 왜 따로 두나 ─────────────────────────────────────────
 *
 *  30초를 그대로 쓰면 백테스트는 **정상 동작 중에도 끊긴다.**
 *  화면이 스스로 어림하는 시간과 견줘 보면 바로 드러난다 —
 *
 *      자산  5개  깨어있는 서버  7.2초 · 자던 서버 32.2초  ← 끊김
 *      자산 12개               9.4초 ·          34.4초  ← 끊김
 *      자산 20개              13.8초 ·          38.8초  ← 끊김
 *
 *  무료 서버는 한동안 요청이 없으면 잠들고, 깨우는 데만 20~50초가
 *  든다(그래서 진행바도 첫 요청에 25초를 얹는다). 거기에 계산이 더해져
 *  30초를 넘기면 요청이 끊기는데, 화면에는 '서버에 연결하지
 *  못했습니다' 로 뜬다 — **서버는 멀쩡히 계산 중인데** 고장으로 읽힌다.
 *
 *  유니버스 백테스트도 같은 자리다. 엔진 쪽에 '계산만으로 23초가 걸려
 *  화면의 30초 시한을 넘겼다(실측)' 는 기록이 남아 있는데, 그때는
 *  서버를 빠르게 만들어 피했을 뿐 상한 자체는 그대로였다.
 *
 *  실제로 걸릴 수 있는 최악(깨우기 50초 + 자산 20개 계산 15초)의
 *  두 배쯤 둔다. 이보다 더 걸리면 그때는 정말 뭔가 잘못된 것이다. */
export const 무거운상한 = 180_000;

/**
 * 로그인 토큰 없이도 같은 답이 오는 공개 조회 — 종목 상세의 시세·차트·재무·뉴스와 대시보드, 투자 대가의 공시.
 *
 * 화면(vercel.app)과 서버(onrender.com)는 주소가 달라, Authorization 머리를 붙이면 브라우저가 요청마다 사전 확인
 * (OPTIONS)을 먼저 보낸다 — 종목 하나를 열면 10건 남짓이 20건이 됐다(점검). 이 길들은 토큰을 보지 않으므로 안
 * 붙인다. 퀀트 점수(내 가중치)·커뮤니티(내 좋아요)·내 자산처럼 사람마다 답이 다른 길은 여기 넣지 않는다 — 대가 쪽에서는
 * 내가 알림을 켠 대가(/gurus/follows)가 그렇다.
 */
export const 공개조회길 = /^\/(stocks\/(KR|US|ETF)\/[^/?#]+\/(detail|ohlcv|price|nxt|fundamentals|financials|metrics-history|forecasts|analyst|earnings|news|holdings|supply-demand|disclosures|valuation-position|dividends)(\?|$)|dashboard\/|gurus(\/holders\/[^/?#]+|\/(?!follows(\?|$))[^/?#]+)?(\?|$))/;

/** 내 종목을 가진 대가 묻기 — 종목 기호 목록을 몸에 실어 POST 지만 읽기만 한다. 서버는 누구인지 알 까닭이 없어 토큰을
 *  붙이지 않는다 */
const 이름없이묻는길 = "/gurus/stocks";

/** 이 요청에 토큰을 붙일까 — GET 이고 공개 조회 길이면 안 붙인다 */
export function 토큰붙일까(method: string | undefined, url: string | undefined): boolean {
  const 방식 = (method ?? "get").toLowerCase();
  if (방식 === "post") return url !== 이름없이묻는길;
  return !(방식 === "get" && 공개조회길.test(url ?? ""));
}

/** 지금 로그인 토큰 — 없거나 못 읽으면 null */
function 지금토큰(): string | null {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    return (raw && (JSON.parse(raw) as { state?: { token?: string } })?.state?.token) || null;
  } catch {
    return null;
  }
}

/**
 * 토큰을 새 것으로 바꾸는 일(비밀번호 변경·다른 기기 로그아웃)을 감싼다.
 *
 * 서버가 옛 토큰을 막은 순간부터 새 토큰을 받기까지, 옛 토큰으로 이미 나가 있던 요청(알림 수 확인 등)은 401 을 받는다.
 * 그것을 '로그인이 끊겼다' 로 읽으면 방금 비밀번호를 바꾼 사람이 로그인 화면으로 쫓겨난다.
 */
let 토큰교체중 = 0;
export async function 토큰교체<T>(일: () => Promise<T>): Promise<T> {
  토큰교체중 += 1;
  try {
    return await 일();
  } finally {
    토큰교체중 -= 1;
  }
}

/** 옛 토큰으로 보낸 요청이 받은 401 인가 — 지금은 다른(새) 토큰을 쓰고 있으면 로그인이 끊긴 것이 아니다 */
function 옛토큰의401(보낸토큰: string | null): boolean {
  if (토큰교체중 > 0) return true;
  const 지금 = 지금토큰();
  return !!보낸토큰 && !!지금 && 보낸토큰 !== 지금;
}

function 로그인끊김(): void {
  try {
    localStorage.removeItem(AUTH_STORAGE_KEY);
  } catch {}
  /* 로그인이 끊겼다 — 디스크에 남겨 둔 그 사람의 목록도 같이 지운다 */
  사람칸_모두지우기();
  /* 로그인/회원가입 페이지가 아닐 때만 리다이렉트.
     왜 갑자기 로그인 화면인지 알려주지 않으면, 사용자는 '데이터가
     사라졌다'거나 '앱이 고장났다'고 읽는다. 실제로 그런 문의가 있었다. */
  const path = window.location.pathname;
  if (!path.includes("/login") && !path.includes("/register")) {
    window.location.href = "/login?reason=expired";
  }
}

async function 묻기<T>(방식: string, 길: string, 설정?: 요청설정): Promise<응답<T>> {
  const 토큰 = 토큰붙일까(방식, 길) ? 지금토큰() : null;
  try {
    return await 요청<T>(방식, BASE + 길, {
      timeout: 보통상한, ...설정, headers: 토큰 ? { Authorization: `Bearer ${토큰}` } : undefined,
    });
  } catch (e) {
    if (e instanceof 요청오류 && e.response?.status === 401 && !옛토큰의401(토큰)) 로그인끊김();
    throw e;
  }
}

/** 우리 서버에 묻는 길. 로그인 토큰과 시간 상한을 붙이고, 로그인이 끊겼으면(401) 로그인 화면으로 보낸다 */
const api = {
  get: <T = any>(길: string, 설정?: 요청설정) => 묻기<T>("GET", 길, 설정),
  post: <T = any>(길: string, data?: unknown, 설정?: 요청설정) => 묻기<T>("POST", 길, { ...설정, data }),
  put: <T = any>(길: string, data?: unknown, 설정?: 요청설정) => 묻기<T>("PUT", 길, { ...설정, data }),
  patch: <T = any>(길: string, data?: unknown, 설정?: 요청설정) => 묻기<T>("PATCH", 길, { ...설정, data }),
  delete: <T = any>(길: string, 설정?: 요청설정) => 묻기<T>("DELETE", 길, 설정),
};

export default api;
