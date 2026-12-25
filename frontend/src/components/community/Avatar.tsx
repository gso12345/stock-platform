/* 사용자를 구분하는 여덟 색.
 *
 * 디자인 토큰(accent-*, 일곱 개)을 쓰지 않는 유일한 자리다. 토큰으로
 * 접으면 서로 다른 사람이 같은 색이 되고, 그러면 이 색이 하는 일
 * 자체가 사라진다. 상태를 나타내는 색(성공·오류·경고)과 달리
 * 이건 분류용 팔레트라 의도적으로 따로 둔다. */
import { Link } from "react-router-dom";
import { API_BASE } from "@/api/client";

/** 목록(피드·댓글·알림)은 사진을 통째로 싣지 않고 주소만 보낸다 — API 주소
 *  기준의 상대 경로라 앞에 API 주소를 붙인다. 내 프로필처럼 사진을 그대로
 *  주는 곳(data:)은 그대로 쓴다 */
export function 사진주소(url?: string | null): string | null {
  if (!url) return null;
  return url.startsWith("/") ? `${API_BASE}${url}` : url;
}

const AVATAR_COLORS = [
  "bg-blue-500/20 text-blue-400 border-blue-500/30",
  "bg-purple-500/20 text-purple-400 border-purple-500/30",
  "bg-emerald-500/20 text-emerald-400 border-emerald-500/30",
  "bg-amber-500/20 text-amber-400 border-amber-500/30",
  "bg-rose-500/20 text-rose-400 border-rose-500/30",
  "bg-cyan-500/20 text-cyan-400 border-cyan-500/30",
  "bg-indigo-500/20 text-indigo-400 border-indigo-500/30",
  "bg-orange-500/20 text-orange-400 border-orange-500/30",
];

/** 프로필에서 고르는 색 — 차례가 곧 색 번호(avatar_color)다. 위의 색과 같은 색이라 고른 대로 피드에 나온다 */
export const 고를색들 = [
  { 이름: "파랑", 점: "bg-blue-500" },
  { 이름: "보라", 점: "bg-purple-500" },
  { 이름: "초록", 점: "bg-emerald-500" },
  { 이름: "황금", 점: "bg-amber-500" },
  { 이름: "빨강", 점: "bg-rose-500" },
  { 이름: "하늘", 점: "bg-cyan-500" },
  { 이름: "남색", 점: "bg-indigo-500" },
  { 이름: "주황", 점: "bg-orange-500" },
];

interface AvatarProps {
  username: string;
  colorIndex: number;
  avatarUrl?: string | null;
  userId?: number;
  isMine?: boolean;
  /** Tailwind 글자 크기와 같은 눈금 — base(28px)는 피드 카드가 쓰던 크기다 */
  size?: "xs" | "sm" | "base" | "md" | "lg" | "xl";
  onClick?: () => void;
}

export default function Avatar({ username, colorIndex, avatarUrl, userId, isMine, size = "md", onClick }: AvatarProps) {
  const cls = AVATAR_COLORS[(colorIndex ?? 0) % AVATAR_COLORS.length];
  const sz =
    size === "xl" ? "w-20 h-20 text-3xl border-2" :
    size === "lg" ? "w-10 h-10 text-sm border-2" :
    size === "md" ? "w-8 h-8 text-xs border-2" :
    size === "base" ? "w-7 h-7 text-xs border" :
    size === "sm" ? "w-6 h-6 text-xs border" :
                    "w-5 h-5 text-2xs border";

  const inner = avatarUrl ? (
    <img
      src={사진주소(avatarUrl) ?? undefined}
      alt={username}
      loading="lazy"
      decoding="async"
      // 사진 아바타에는 테두리 색이 지정돼 있지 않아 기본색으로 그려졌다.
      // 글자 아바타(cls에 테두리 색 포함)와 맞춘다
      className={`${sz} border-border rounded-full object-cover shrink-0`}
    />
  ) : (
    <div className={`rounded-full flex items-center justify-center font-bold shrink-0 ${sz} ${cls}`}>
      {(username ?? "?")[0]?.toUpperCase()}
    </div>
  );

  if (onClick) return <button onClick={onClick} className="shrink-0">{inner}</button>;
  if (userId == null) return inner;
  return <Link to={isMine ? "/mypage" : `/profile/${userId}`} className="shrink-0">{inner}</Link>;
}
