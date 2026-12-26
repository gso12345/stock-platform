import type { CSSProperties } from "react";
import { ArrowLeft } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import { cn } from "./classNames";

/**
 * 뒤로 가기 — 글자 없이 화살표만(앱들처럼).
 *
 * 로그인·이용약관·개인정보처리방침은 "← 뒤로가기" 글자 단추였다. 글자가 붙은 뒤로 단추는 웹페이지 티가 났다
 * (사용자: "로그인할 때 뒤로가기 글자 써져 있는 거 디자인적으로 안 좋은 것 같아"). 손가락 크기(44px)·모양은
 * 종목 상세의 뒤로 단추와 같다.
 *
 * 이 앱 안에서 들어온 기록이 없으면(주소로 바로 열었거나 회원가입에서 새 탭으로 연 약관) 뒤로 갈 곳이
 * 앱 밖이거나 없다 — 그때는 첫 화면으로 간다. 예전에는 눌러도 아무 일이 없거나 앱을 벗어났다.
 */
export function BackButton({ className, style, 갈곳 = "/" }: {
  className?: string;
  style?: CSSProperties;
  /** 앱 안에서 들어온 기록이 없을 때 갈 곳 — 투자 대가 한 사람 화면은 대가 목록으로 */
  갈곳?: string;
}) {
  const navigate = useNavigate();
  const { key } = useLocation();
  /* 앱에서 처음 연 화면인가 — 그 앞은 이 앱이 아니다. 처음 연 화면의 key 는 "default" 지만(react-router), 그 화면에서
     탭·거르기를 골라 주소를 고치면(replace) 새 key 가 붙는다. 몇 번째 기록인지(idx)는 그때도 0 그대로다 */
  const 처음연화면 = () => key === "default" || window.history.state?.idx === 0;
  return (
    <button
      type="button"
      aria-label="뒤로 가기"
      title="뒤로 가기"
      onClick={() => (처음연화면() ? navigate(갈곳, { replace: true }) : navigate(-1))}
      className={cn(
        "w-11 h-11 -ml-2 flex items-center justify-center rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors",
        className,
      )}
      style={style}
    >
      <ArrowLeft size={20} />
    </button>
  );
}
