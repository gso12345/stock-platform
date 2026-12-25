/**
 * "더보기" 에 들어가는 메뉴.
 *
 * 두 곳에서 쓴다 — /more 화면이 이걸로 목록을 그리고, 하단 탭바는 지금 보는
 * 화면이 이 중 하나인지 보고 "더보기" 탭을 켠다.
 *
 * 한 벌로 둔 이유가 그거다. 예전에는 목록이 Layout 안에만 있었는데, 화면을
 * 따로 내면서 두 벌이 될 뻔했다. 두 벌이면 메뉴를 하나 추가할 때 화면에는
 * 나오는데 탭은 안 켜지는, 알아채기 어려운 어긋남이 생긴다.
 */
import { Star, Search, LineChart, BookMarked, Rocket, Award, Crown } from "lucide-react";

export interface 더보기메뉴 {
  to: string;
  icon: typeof Star;
  label: string;
  설명: string;
}

/* 관심종목을 여기서 뺐다.
 *
 * 두 곳에 동시에 속해 있었다 — "내 자산" 화면의 형제 탭이면서
 * ("내 자산 | 관심종목") 이 목록에도 들어 있었다. 그래서 내 자산에서
 * 관심종목 탭을 누르면 하단 탭이 "내 자산" 에서 "더보기" 로 바뀌었다.
 * 화면 위는 "내 자산 | 관심종목" 이라고 하는데 아래는 "더보기" 라고
 * 하니, 지금 어디 있는지 앱이 두 가지로 말하는 셈이었다.
 *
 * 소속을 하나로 정했다. 관심종목은 내 자산과 같이 보는 것이라
 * 형제 탭이 맞다. 하단 탭은 /watchlist 에서도 "내 자산" 을 켠다
 * (Layout.tsx 의 내자산_경로 참고). */
/* 퀀트는 하단 탭에 있다가 여기로 옮겼다(사용자: "퀀트페이지를 더보기에 넣어줘").
 * PC 옆 메뉴(Layout 의 NAV)에는 그대로 있다 — 거기는 자리가 넉넉하다. */
export const 더보기_메뉴: 더보기메뉴[] = [
  { to: "/quant",      icon: Award,      label: "퀀트",       설명: "관심종목 퀀트 점수 비교" },
  { to: "/screening",  icon: Search,     label: "스크리닝",   설명: "조건으로 종목 걸러내기" },
  { to: "/ipo",        icon: Rocket,     label: "공모주",     설명: "상장일 시초가 예측" },
  { to: "/gurus",      icon: Crown,      label: "투자 대가",  설명: "버핏·국민연금이 산 미국 주식" },
  { to: "/backtest",   icon: LineChart,  label: "백테스트",   설명: "과거 데이터로 전략 검증" },
  { to: "/strategies", icon: BookMarked, label: "전략저장소", 설명: "저장한 전략 다시 돌리기" },
];

/** 하단 탭의 "내 자산" 을 켤 경로. 관심종목은 내 자산의 형제 탭이라
 *  거기 있을 때도 "내 자산" 에 불이 켜져야 한다. */
export const 내자산_경로 = ["/portfolio", "/watchlist"];

/** '피드' 를 켤 경로 — 글과 사람은 피드에서 여는 화면인데 주소가 /feed 로 시작하지 않는다 */
const 피드_경로 = ["/post", "/profile"];

/** 메뉴(PC 옆 메뉴·아래 탭)의 to 가 가리키는 자리에 지금 있나. 주소가 to 로 시작하는지는 NavLink 가 본다 — 여기는
 *  다른 주소를 쓰는 형제 화면만 */
export function 메뉴의형제인가(to: string, 주소: string): boolean {
  if (to === "/portfolio") return 내자산_경로.includes(주소);
  if (to === "/feed") return 피드_경로.some((p) => 주소.startsWith(`${p}/`));
  return false;
}

/** 하단 탭의 "더보기" 를 켤지 판단할 경로들. 화면 자체(/more)와, 더보기 화면이 따로 그리는
 *  것(내 프로필 — 로그인 전에도 보이고, 누르면 그 화면이 로그인하라고 말한다)까지.
 *  알림·메시지는 더보기에서 뺐다 — 머리의 종·메시지 아이콘으로 간다(사용자: "더보기에 메시지, 알림메뉴는 삭제해주고") */
export const 더보기_경로 = [
  "/more",
  ...더보기_메뉴.map((m) => m.to),
  "/mypage",
];

/** 대화방(/messages/12)은 아래 탭을 숨긴다 — 그 자리에 입력칸이 붙는다(글쓰기 화면과 같은 까닭) */
export function 대화방인가(주소: string): boolean {
  return /^\/messages\/[^/]+\/?$/.test(주소);
}
