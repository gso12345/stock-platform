/** 내 자산 화면의 머리 — 로그인 전 알림, 종목 수, 금액 가리기·새로고침·자산 추가. */
import { Link, useNavigate } from "react-router-dom";
import { Plus, LogIn, RefreshCw, Eye, EyeOff } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { useSettingsStore } from "@/store/settingsStore";

export function 미리보기알림() {
  return (
    <div className="flex items-center gap-3 px-4 py-3.5 rounded-xl bg-accent-blue/10 border border-accent-blue/20">
      <div className="w-8 h-8 rounded-lg bg-accent-blue/20 flex items-center justify-center flex-shrink-0">
        <LogIn size={14} className="text-accent-blue" />
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-xs font-semibold text-text-primary">미리보기 모드</p>
        <p className="text-xs text-text-muted mt-0.5">아래는 예시 데이터입니다. 로그인하면 내 종목을 직접 추가·관리할 수 있어요.</p>
      </div>
      <Link to="/login"
        className="flex-shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue transition-colors"
      >
        <LogIn size={13} /> 로그인
      </Link>
    </div>
  );
}

export function 자산머리({ isLoggedIn, 받는중, 종목수, 담을수있나, 담기 }: {
  isLoggedIn: boolean;
  받는중: boolean;
  종목수: number;
  담을수있나: boolean;
  담기: () => void;
}) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { 금액가리기, 토글금액가리기 } = useSettingsStore();
  return (
    <div className="flex items-center justify-between flex-wrap gap-2">
      <div className="min-w-0">
        <h1 className="sr-only">내 자산</h1>
        <p className="text-text-muted text-xs truncate">
          {isLoggedIn && 받는중 ? "불러오는 중" : `${종목수}개 종목`}
        </p>
      </div>
      <div className="flex items-center gap-1.5 flex-shrink-0">
        {/* 금액 가리기 —
            지하철에서 내 자산을 열면 옆자리가 평가금액을 그대로 본다.
            설정 창에도 같은 스위치가 있지만, 급할 때 설정을 찾아 들어갈
            수는 없다. 자산 앱들이 하나같이 여기에 눈을 다는 이유다. */}
        <button
          onClick={토글금액가리기}
          aria-pressed={금액가리기}
          aria-label={금액가리기 ? "금액 보이기" : "금액 가리기"}
          title={금액가리기 ? "금액 보이기" : "금액 가리기"}
          className={`p-2 rounded-lg border transition-all ${
            금액가리기
              ? "border-accent-blue/40 text-accent-blue bg-accent-blue/10"
              : "border-border text-text-muted hover:text-accent-blue hover:border-accent-blue/40"
          }`}
        >
          {금액가리기 ? <EyeOff size={13} /> : <Eye size={13} />}
        </button>
        <button
          onClick={() => { queryClient.invalidateQueries({ queryKey: ["portfolios"] }); queryClient.invalidateQueries({ queryKey: ["portfolio-items-all"] }); queryClient.invalidateQueries({ queryKey: ["portfolio-prices"] }); }}
          className="p-2 rounded-lg border border-border text-text-muted hover:text-accent-blue hover:border-accent-blue/40 transition-all"
          title="내 자산 업데이트"
        >
          <RefreshCw size={13} />
        </button>
        {/* "전체"는 여러 포트폴리오를 모아 보는 화면이라 어디에 담을지가 모호하다.
            종목 추가는 특정 포트폴리오를 고른 상태에서만 노출한다 */}
        {(!isLoggedIn || 담을수있나) && (
          <button
            onClick={() => {
              if (!isLoggedIn) { navigate("/login"); return; }
              담기();
            }}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue/90 transition-all whitespace-nowrap"
            title={isLoggedIn ? undefined : "로그인하면 내 종목을 담을 수 있어요"}
          >
            <Plus size={13} />자산 추가
          </button>
        )}
      </div>
    </div>
  );
}
