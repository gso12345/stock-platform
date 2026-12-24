/**
 * 여러 화면이 같이 쓰는 모양 — 새 디자인(A. 맑음)과 예전 디자인을 한 줄에 같이 적는다.
 *
 * 사용자: "설정에서 전에 버전이랑 이번버전이랑 설정할 수 있도록 만들어주고". classic: 이 붙은 클래스는 설정에서
 * '예전 디자인' 을 고른 사람에게만 먹는다(html 에 design-classic — tailwind.config.js 의 classic 변형, utils/appTheme.ts).
 * 색·글꼴은 index.css 의 html.design-classic 이 바꾸고, 여기와 각 화면의 classic: 은 모양(테두리·크기·칠)을 되살린다.
 */

/** 머리 줄의 메시지·알림 아이콘 단추 — 새: 테두리 없는 동그란 자리 · 예전: 테두리 있는 작은 네모 */
export const 머리아이콘단추 =
  "relative w-9 h-9 flex items-center justify-center rounded-full text-text-secondary hover:bg-bg-hover hover:text-text-primary transition-colors " +
  "classic:block classic:w-auto classic:h-auto classic:p-1.5 classic:rounded-lg classic:border classic:border-border " +
  "classic:text-text-muted classic:hover:bg-bg-elevated";
/** 그 안의 아이콘(size 20) — 예전 크기 14px */
export const 머리아이콘 = "classic:w-[14px] classic:h-[14px]";
/** 안 읽은 수 배지 자리 — 새: 동그란 자리 안쪽 · 예전: 네모 모서리 밖 */
export const 머리배지자리 = "absolute top-0.5 right-0.5 classic:-top-1 classic:-right-1";

/** 켜고 끄는 스위치의 꺼진 바탕 — 새: 회색으로 채움 · 예전: 옅은 바탕에 테두리 */
export const 꺼진스위치 = "bg-text-dim/50 border border-transparent classic:bg-bg-elevated classic:border-border";

/** 두세 개 중 하나를 고르는 작은 구획(원화/외화 · 표/카드 · 기간 · 정렬)의 칸 — 새: 회색 홈 위 흰 알약(다크는 파랗게
 *  물든 알약 — index.css --select-*) · 예전: 파란 칸 */
export const 구획고름 = "bg-select-pill text-select-ink shadow-card classic:bg-accent-blue classic:text-white classic:shadow-none";
export const 구획안고름 = "text-text-secondary hover:text-text-primary classic:text-text-muted";
