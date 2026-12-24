/**
 * 탭 하나가 고장 나도 종목 상세 전체가 하얘지지 않게 — 탭 자리만 막는 오류 경계.
 *
 * 예전엔 앱 전체의 경계 하나뿐이라, 재무 탭이 이상한 응답 하나로 그리다 터지면 가격·차트·다른 탭까지 통째로 사라졌다.
 * 탭을 필요할 때 받게(lazy) 바꾸면서 생긴 새 실패도 있다 — 배포 뒤에 옛 화면을 띄워 둔 사람이 탭을 누르면 지워진
 * 조각(chunk)을 찾다 실패한다. 그때는 '다시 시도' 로는 안 되고 새로고침이 맞다.
 */
import { Component, type ErrorInfo, type ReactNode } from "react";
import { 오류보내기 } from "@/utils/reportError";

/** 배포로 조각 파일이 바뀌어 못 받은 것인가 — 브라우저마다 문구가 다르다 */
export function 조각실패인가(e: unknown): boolean {
  const 글 = String((e as Error)?.message ?? e ?? "");
  return /dynamically imported module|Importing a module script failed|Loading chunk|ChunkLoadError|error loading dynamically/i.test(글);
}

interface 속성 { children: ReactNode; /** 바뀌면(다른 탭·다른 종목) 지난 오류를 풀어 준다 */ 열쇠: string }
interface 상태 { 터짐: Error | null }

export default class 탭경계 extends Component<속성, 상태> {
  state: 상태 = { 터짐: null };

  static getDerivedStateFromError(error: Error): 상태 {
    return { 터짐: error };
  }

  componentDidUpdate(이전: 속성) {
    if (this.state.터짐 && 이전.열쇠 !== this.props.열쇠) this.setState({ 터짐: null });
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    /* 조각 실패는 배포 때마다 생기는 일이라 알릴 것이 아니다 — 고장이 아닌 것으로 오류함이 차면 진짜를 못 본다 */
    if (!조각실패인가(error)) 오류보내기(error.name, `${error.message}\n${error.stack ?? ""}\n${info.componentStack ?? ""}`, "종목 상세 탭");
  }

  render() {
    const { 터짐 } = this.state;
    if (!터짐) return this.props.children;
    const 조각 = 조각실패인가(터짐);
    return (
      <div role="alert" className="rounded-xl border border-border bg-bg-card flex flex-col items-center justify-center gap-3 py-12 px-6 text-center">
        <p className="text-sm font-semibold text-text-primary">
          {조각 ? "이 탭을 불러오지 못했어요" : "이 탭을 그리지 못했어요"}
        </p>
        <p className="text-xs text-text-muted break-keep max-w-[20rem]">
          {조각 ? "새 버전이 올라와 화면을 새로 받아야 해요." : "다른 탭은 그대로 쓸 수 있어요. 문제는 알려 두었어요."}
        </p>
        <button
          onClick={() => (조각 ? window.location.reload() : this.setState({ 터짐: null }))}
          className="px-3 py-2 rounded-lg border border-border text-sm font-semibold text-text-muted hover:text-accent-blue hover:border-accent-blue/40 transition-colors"
        >
          {조각 ? "새로고침" : "다시 시도"}
        </button>
      </div>
    );
  }
}
