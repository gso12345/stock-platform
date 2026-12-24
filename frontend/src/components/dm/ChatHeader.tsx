/** 대화방 위 띠 — ← · 상대(누르면 프로필) · ⋯ */
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import type { 대화상대 } from "@/api/dm";
import Avatar from "@/components/community/Avatar";
import 글메뉴, { type 메뉴항목 } from "@/components/community/PostMenu";

export function 대화방머리({ 상대, 메뉴 }: { 상대?: 대화상대; 메뉴: 메뉴항목[] }) {
  const navigate = useNavigate();
  /* 알림을 눌러 바로 들어왔으면 앱 안에 돌아갈 곳이 없다 — 그때는 목록으로 */
  const 뒤로 = () => {
    if ((window.history.state?.idx ?? 0) > 0) navigate(-1);
    else navigate("/messages");
  };

  return (
    <div data-dm-header="" className="sticky top-0 z-20 bg-bg-card/90 backdrop-blur-md border-b border-border">
      <div className="max-w-2xl mx-auto px-3 sm:px-4 h-12 flex items-center gap-2">
        <button type="button" aria-label="뒤로" onClick={뒤로}
          className="p-1.5 -ml-1 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors">
          <ArrowLeft size={20} />
        </button>
        {상대 ? (
          상대.active && 상대.id ? (
            <Link to={`/profile/${상대.id}`} className="flex-1 min-w-0 flex items-center gap-2">
              <Avatar username={상대.name} colorIndex={상대.avatar_color} avatarUrl={상대.avatar_url} size="base" />
              <span className="text-sm font-semibold text-text-primary truncate">{상대.name}</span>
            </Link>
          ) : (
            <div className="flex-1 min-w-0 flex items-center gap-2">
              <Avatar username={상대.name} colorIndex={상대.avatar_color} avatarUrl={상대.avatar_url} size="base" />
              <span className="text-sm font-semibold text-text-muted truncate">{상대.name}</span>
            </div>
          )
        ) : (
          <span className="flex-1" />
        )}
        <글메뉴 항목들={메뉴} 이름="대화방 메뉴" 크기={20} className="mr-0.5" />
      </div>
    </div>
  );
}
