/** 관심종목 화면의 머리 — 로그인 전 알림, 종목 수와 시세 상태, 새로고침·종목 추가. */
import { Link, useNavigate } from "react-router-dom";
import LiveBadge from "@/components/ui/LiveBadge";
import { PREVIEW_WATCHLIST } from "./Preview";
import { Plus, LogIn, RefreshCw } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import type { useLivePrices } from "@/hooks/useLivePrices";

export function 예시알림() {
  return (
    <div className="flex items-center gap-3 px-4 py-3 rounded-xl bg-accent-blue/10 border border-accent-blue/20">
      <LogIn size={14} className="text-accent-blue flex-shrink-0" />
      <div className="flex-1 min-w-0">
        <p className="text-xs font-semibold text-text-primary">미리보기 모드</p>
        <p className="text-xs text-text-muted mt-0.5">아래는 예시 데이터입니다. 로그인하면 내 관심종목을 추가·관리할 수 있어요.</p>
      </div>
      <Link to="/login" className="flex-shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue transition-colors">
        <LogIn size={13} /> 로그인
      </Link>
    </div>
  );
}

export function 관심머리({ isLoggedIn, 종목수, 시세있음, live, 담기 }: {
  isLoggedIn: boolean;
  종목수: number;
  시세있음: boolean;
  live: ReturnType<typeof useLivePrices>;
  담기: () => void;
}) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  return (
    <div className="flex items-center justify-between flex-wrap gap-2">
      <div className="min-w-0">
        <h1 className="sr-only">관심종목</h1>
        <p className="text-text-muted text-xs truncate flex items-center gap-2">
          <span className="truncate">
            {!isLoggedIn ? `${PREVIEW_WATCHLIST.length}개 예시 종목` : `${종목수}개 종목`}
          </span>
          {isLoggedIn && 시세있음 && (
            <LiveBadge status={live.status} updatedAt={live.updatedAt}
                       session={live.session} sessionLabel={live.sessionLabel} />
          )}
        </p>
      </div>
      <div className="flex items-center gap-2 flex-shrink-0">
        <button
          onClick={() => { qc.invalidateQueries({ queryKey: ["watchlist-items"] }); qc.invalidateQueries({ queryKey: ["watchlist-prices"] }); qc.invalidateQueries({ queryKey: ["watchlist-folders"] }); }}
          className="p-2 rounded-lg border border-border text-text-muted hover:text-accent-blue hover:border-accent-blue/40 transition-all"
          title="관심종목 업데이트"
        >
          <RefreshCw size={13} />
        </button>
        {/* 로그인 전에도 버튼을 숨기지 않는다 — 버튼이 아예 없으면 이
            화면으로 무엇을 할 수 있는지 알 수가 없다. 누르면 로그인으로
            보내서, 왜 로그인이 필요한지가 그 자리에서 드러나게 한다.
            탭 관리는 폴더 칩 줄 끝으로 옮겼다 — 고치는 것 바로 옆에 */}
        <button
          onClick={() => isLoggedIn
            ? 담기()
            : navigate("/login")}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue/90 transition-all whitespace-nowrap"
          title={isLoggedIn ? undefined : "로그인하면 관심종목을 담을 수 있어요"}
        >
          <Plus size={13} />종목 추가
        </button>
      </div>
    </div>
  );
}
