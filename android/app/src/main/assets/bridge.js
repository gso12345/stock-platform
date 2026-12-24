/**
 * 사이트 안에서 도는 앱 쪽 글 — 사이트 문서가 열릴 때마다 사이트보다 먼저 돈다(Bridge.kt 가 넣는다).
 *
 * 앱 안의 창(WebView)이 못 하는 것만 앱에 넘긴다. window.StockApp 은 이 사이트의 맨 위 문서에서만 보인다.
 * 사이트는 웹의 정해진 이름(navigator.share, 파일 내려받기 …)을 그대로 쓰므로 앱이라고 따로 고칠 것이 없다.
 * __SERVER__ 는 서버 주소로 바뀐다.
 */
(() => {
  "use strict";
  const 앱 = window.StockApp;
  if (window.top !== window || !앱) return;
  const 넘기기 = (type, 담을것) => 앱.postMessage(JSON.stringify({ type, ...담을것 }));

  document.addEventListener("DOMContentLoaded", () => 넘기기("ready"));

  /* ── 공유 창 ── */
  navigator.share = (무엇) => {
    넘기기("share", {
      title: 무엇?.title ?? "", text: 무엇?.text ?? "",
      url: 무엇?.url == null ? "" : new URL(무엇.url, location.href).href,
    });
    return Promise.resolve();
  };

  /* ── 복사 — 옛 WebView 는 사이트가 복사하는 것을 거절한다 ── */
  if (navigator.clipboard) {
    navigator.clipboard.writeText = (글) => { 넘기기("copy", { text: String(글) }); return Promise.resolve(); };
  }

  /* ── 화면 방향 — 앱은 전체 화면이 아니어도 고정할 수 있다 ── */
  if (window.ScreenOrientation) {
    ScreenOrientation.prototype.lock = (value) => { 넘기기("orientation", { value }); return Promise.resolve(); };
    ScreenOrientation.prototype.unlock = () => 넘기기("orientation", { value: "any" });
  }

  /* ── 파일 저장 — 사이트는 받은 자료를 blob 주소로 만들어 <a download> 를 누른다. 앱 안의 창은 그것을 버린다 ── */
  const 만든것 = new Map();
  const 주소만들기 = URL.createObjectURL.bind(URL);
  URL.createObjectURL = (것) => {
    const 주소 = 주소만들기(것);
    if (것 instanceof Blob) {
      만든것.set(주소, 것);
      if (만든것.size > 5) 만든것.delete(만든것.keys().next().value);
    }
    return 주소;
  };
  const 저장 = (a) => {
    const 것 = a.hasAttribute("download") && 만든것.get(a.href);
    if (!것) return false;
    const 읽기 = new FileReader();
    읽기.onload = () => 넘기기("save", { name: a.download, mime: 것.type, data: String(읽기.result).split(",")[1] ?? "" });
    읽기.readAsDataURL(것);
    return true;
  };
  const 누르기 = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () { if (!저장(this)) 누르기.call(this); };
  document.addEventListener("click", (e) => {
    const a = e.target instanceof Element && e.target.closest("a[download]");
    if (a && 저장(a)) e.preventDefault();
  }, true);

  /* ── 위·아래 막대(상태 표시줄·내비게이션) — 맞닿은 화면의 색을 알려 글씨색을 맞춘다 ── */
  const 색읽기 = (글) => (글.match(/[\d.]+/g) ?? [0, 0, 0, 0]).map(Number);
  const 자리색 = (y) => {
    let 색 = [255, 255, 255];
    for (const 층 of document.elementsFromPoint(innerWidth / 2, y).reverse()) {   // 밑에서 위로 겹쳐 칠한다
      const [r, g, b, a = 1] = 색읽기(getComputedStyle(층).backgroundColor);
      색 = 색.map((전, i) => 전 + ([r, g, b][i] - 전) * a);
    }
    return "#" + 색.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
  };
  let 지난색 = "", 기다림 = 0;
  const 색알리기 = () => {
    const 지금 = { top: 자리색(1), bottom: 자리색(innerHeight - 2), dark: document.documentElement.classList.contains("dark") };
    const 글 = JSON.stringify(지금);
    if (글 !== 지난색) { 지난색 = 글; 넘기기("bars", 지금); }
  };
  const 곧 = () => {                                  // 창이 열리고 닫히는 움직임이 끝난 뒤 한 번 더
    clearTimeout(기다림);
    requestAnimationFrame(색알리기);
    기다림 = setTimeout(색알리기, 350);
  };
  addEventListener("DOMContentLoaded", () => {
    곧();
    new MutationObserver(곧).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    new MutationObserver(곧).observe(document.body, { childList: true });
  });
  for (const 일 of ["load", "popstate", "resize", "pointerup", "pageshow"]) addEventListener(일, 곧);

  /* ── 위젯에 보일 관심종목 — 종목 이름과 폴더만 넘긴다. 로그인 토큰은 넘기지 않는다 ── */
  const 저장값 = (열쇠) => { try { return JSON.parse(localStorage.getItem(열쇠)); } catch { return null; } };
  const 관심 = async () => {
    const colors = 저장값("portfolio_settings")?.colorScheme === "green-red" ? "green-red" : "red-blue";
    const 토큰 = 저장값("stkplt_auth")?.state?.token;
    if (!토큰) return 넘기기("watchlist", { colors, items: null });
    const 받기 = async (길) => {
      const 답 = await fetch("__SERVER__/api/v1/watchlist" + 길, { headers: { Authorization: `Bearer ${토큰}` } });
      if (!답.ok) throw new Error(String(답.status));
      return 답.json();
    };
    try {
      const [폴더, 종목] = await Promise.all([받기("/folders"), 받기("/items")]);
      넘기기("watchlist", {
        colors,
        folders: 폴더.map(({ id, name }) => ({ id, name })),
        items: 종목.map(({ symbol, market, name, folder_id }) => ({ symbol, market, name, folder: folder_id })),
      });
    } catch { /* 못 받으면 위젯은 전의 목록을 그대로 쓴다 */ }
  };
  addEventListener("load", () => setTimeout(관심, 4000));                             // 첫 화면이 다 뜬 뒤에
  document.addEventListener("visibilitychange", () => { if (document.hidden) 관심(); });   // 앱을 나갈 때

  /* ── 앱이 부르는 것 ── */
  window.__stockApp = {
    /** 위젯·바로가기로 들어왔을 때 — 새로 여는 대신 화면만 옮긴다 */
    go(길) {
      if (길 === location.pathname + location.search) return;
      history.pushState(null, "", 길);
      dispatchEvent(new PopStateEvent("popstate", { state: null }));
    },
  };
})();
