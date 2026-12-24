/**
 * 안드로이드 앱(저장소의 android/) 안에서 열렸나.
 *
 * 앱은 이 사이트를 그대로 띄우고, 브라우저가 못 하는 일을 받는 통로 window.StockApp 을 붙여 둔다
 * (android/app/src/main/assets/bridge.js). 공유 창·파일 저장·화면 방향은 웹의 이름 그대로 불러도 앱이 받으므로,
 * 여기서는 웹에 이름이 없는 것(홈 화면 위젯)만 부른다.
 */
interface 앱통로 {
  postMessage: (글: string) => void;
}

const 통로 = (): 앱통로 | undefined => (window as Window & { StockApp?: 앱통로 }).StockApp;

export const 앱안인가 = (): boolean => typeof 통로()?.postMessage === "function";

/** 홈 화면에 놓을 위젯을 고르는 창을 띄운다(관심종목·지수) */
export const 위젯추가 = (): void => 통로()?.postMessage(JSON.stringify({ type: "pin" }));
