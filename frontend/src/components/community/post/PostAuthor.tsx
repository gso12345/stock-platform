/** 글의 작성자 줄 — 아바타 · 이름 · 언제 · 어느 종목, 남의 글이면 팔로우. */
import { Link } from "react-router-dom";
import AvatarComponent from "@/components/community/Avatar";
import 종목칩 from "@/components/community/StockChips";
import { timeAgo } from "@/utils/formatters";
import type { 글자료 } from "../types";

export function 글작성자({ 글, isLoggedIn, 팔로잉, 팔로우하기 }: {
  글: 글자료;
  isLoggedIn: boolean;
  팔로잉: boolean;
  팔로우하기: () => void;
}) {
  const 포트폴리오글 = (글.portfolio?.length ?? 0) > 0;
  return (
    <div className="flex items-start gap-3">
      <AvatarComponent username={글.username} colorIndex={글.avatar_color}
        avatarUrl={글.avatar_url} userId={글.user_id} isMine={글.is_mine} size="lg" />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 min-w-0">
          <Link to={글.is_mine ? "/mypage" : `/profile/${글.user_id}`}
            className="text-sm font-semibold text-text-primary hover:text-accent-blue transition-colors truncate">
            {글.username}
          </Link>
          <span className="text-2xs text-text-dim flex-shrink-0">{timeAgo(글.created_at)}</span>
        </div>
        <div className="mt-1">
          {포트폴리오글
            ? <span className="px-2 py-0.5 rounded-lg text-xs font-semibold bg-bg-elevated text-text-secondary">포트폴리오</span>
            : <종목칩 symbol={글.symbol} market={글.market} name={글.name} />}
        </div>
      </div>
      {!글.is_mine && isLoggedIn && (
        <button onClick={팔로우하기}
          className={`flex-shrink-0 text-xs px-3 py-1.5 rounded-full border font-semibold transition-all ${
            팔로잉
              ? "bg-bg-elevated border-border text-text-muted hover:border-accent-red/50 hover:text-accent-red"
              : "bg-accent-blue/10 border-accent-blue/30 text-accent-blue hover:bg-accent-blue hover:text-white"
          }`}>
          {팔로잉 ? "팔로잉" : "팔로우"}
        </button>
      )}
    </div>
  );
}
