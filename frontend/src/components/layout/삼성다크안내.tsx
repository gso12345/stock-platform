/**
 * 삼성 인터넷 덧칠 안내 — 사용자: "핸드폰 설정(화이트, 다크) 앱설정(화이트,다크) 경우의 수가 4개야. 2개로 줄여줘",
 * 고친 뒤에도 "아직도 4가지 색임", 그다음에도 "아직도 4가지색이어 사진은 다크모드 ×다크모드야".
 *
 * 삼성 인터넷은 휴대폰이 다크 모드면(기본 설정) 웹 화면 위에 제 다크 색을 덧칠한다. 사이트가 보내는 표시(메타
 * color-scheme 'light dark', CSS 'only light'·'only dark', prefers-color-scheme 규칙 — index.css·utils/테마.ts)를
 * 기본 설정에서는 무시해서, 사이트 쪽에서는 끌 수 없다(삼성 개발자 포럼의 삼성 쪽 답). 끄는 길은 그 브라우저의
 * 설정뿐이라 화면 위에서 한 번 알린다. 설정 창 테마 아래에도 같은 길을 적어 둔다.
 *
 * 예전에는 '삼성 인터넷 + 휴대폰 다크(prefers-color-scheme: dark)' 일 때만 띄웠다. 그런데 휴대폰 다크로 덧칠된 화면을
 * 보낸 사용자에게 이 띠가 없었다 — 삼성 인터넷의 기본 다크 모드는 제가 덧칠하는 대신 페이지에는 휴대폰 다크를 알리지
 * 않는다는 보고가 있다(MDN 호환표 이슈 "prefers-color-scheme doesn't work by default on Samsung Internet"). 그래서 휴대폰
 * 설정은 보지 않고 삼성 인터넷이면 띄운다 — 글은 '휴대폰이 다크 모드일 때 … 다르게 보이면' 으로 조건을 붙인다.
 *
 * 실제로 덧칠됐는지는 페이지에서 알 수 없다 — 칠은 화면에 그릴 때 입혀지고 계산된 스타일은 그대로다. 크롬의 감지
 * 방법(display:none 상자의 background-color: canvas)은 '덧칠 설정이 켜졌나' 만 알려 주고, 덧칠을 거절한 이 앱에도
 * 켜졌다고 답했다(크로미움으로 확인). 그래서 조건만 보고 띄우고, 닫으면 그 기기에서는 다시 띄우지 않는다.
 * 닫음 열쇠는 글을 고치며 새로 했다 — 예전 띠를 닫은 기기에도 고친 길을 한 번은 보여 준다.
 */
import { useState } from "react";
import { X } from "lucide-react";
import { 삼성인터넷인가, 삼성덧칠끄는길 } from "@/utils/테마";

export const 닫음열쇠 = "삼성다크안내_닫음_2";

function 닫았나(): boolean {
  try { return localStorage.getItem(닫음열쇠) === "1"; } catch { return false; }
}

export default function 삼성다크안내() {
  const [닫음, set닫음] = useState(닫았나);
  if (닫음 || !삼성인터넷인가()) return null;
  const 닫기 = () => {
    try { localStorage.setItem(닫음열쇠, "1"); } catch {}
    set닫음(true);
  };
  return (
    <div role="note" aria-label="삼성 인터넷 다크 모드 안내"
      className="flex-shrink-0 flex items-start gap-2 px-4 py-2 bg-accent-blue/10 border-b border-accent-blue/20">
      <p className="flex-1 text-xs leading-relaxed text-text-secondary">
        <b className="font-semibold text-text-primary">휴대폰이 다크 모드일 때 색이 앱 설정과 다르게(더 까맣게) 보이면, 삼성 인터넷이 앱 위에 다크 색을 덧칠하는 거예요.</b>{" "}
        앱에서는 끌 수 없어요. {삼성덧칠끄는길} 그러면 휴대폰 설정과 상관없이 앱에서 고른 색 그대로 보여요.
      </p>
      <button type="button" aria-label="안내 닫기" onClick={닫기}
        className="flex-shrink-0 p-1 -m-1 rounded text-text-muted hover:text-text-primary transition-colors">
        <X size={14} />
      </button>
    </div>
  );
}
