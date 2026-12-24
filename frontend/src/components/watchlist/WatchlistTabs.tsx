/** 폴더 칩 줄 — 전체·최근조회·폴더·계좌를 한 줄에. 길게 눌러 끌면 차례가 바뀐다. */
import { useRef, useMemo } from "react";
import { 칩탭모양, 칩줄모양, 칩자리표시 } from "@/components/ui";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { PREVIEW_WATCHLIST } from "./Preview";
import { useDragReorder } from "@/hooks/useDragReorder";
import { Wallet, Settings2, Clock } from "lucide-react";
import { useNavigate } from "react-router-dom";
import type { WatchlistItem } from "@/types";
import type { 탭차례, 탭칸 } from "@/hooks/watchlist/useTabOrder";

export function 폴더칩줄({ isLoggedIn, items, 차례, folderTab, setFolderTab, portfolioTab, setPortfolioTab, 이름받는중, 관리열기 }: {
  isLoggedIn: boolean;
  items: WatchlistItem[];
  차례: 탭차례;
  folderTab: number | "all" | "recent";
  setFolderTab: (t: number | "all" | "recent") => void;
  portfolioTab: number | null;
  setPortfolioTab: (id: number | null) => void;
  이름받는중: boolean;
  관리열기: () => void;
}) {
  const navigate = useNavigate();
  const isPreview = !isLoggedIn;
  const { 정렬된탭, 탭순서바꾸기 } = 차례;
  const [폴더줄, 폴더줄흐림] = use끝흐림<HTMLDivElement>();                       // 폴더 칩 줄 — 넘치면 끝을 흐린다

  // 길게 누르기(롱프레스) 후에만 드래그가 시작되도록 — 일반 탭/스크롤과 구분
  const LONG_PRESS_MS = 350;
  const LONG_PRESS_MOVE_TOLERANCE = 8;

  /* 폴더 탭에 붙는 개수 — 폴더마다 전체 목록을 훑으면 폴더수×종목수가 되므로 한 번만 센다.
     (itemsByFolder는 폴더탭 필터가 적용된 목록 기준이라 탭 개수용으로는 쓸 수 없다) */
  const folderCounts = useMemo(() => {
    const map = new Map<number, number>();
    const 셀것: { folder_id?: number | null }[] = isPreview
      ? PREVIEW_WATCHLIST.map((i) => ({ folder_id: i.folderId }))
      : items;
    for (const i of 셀것) {
      /* 폴더에 안 넣은 종목은 세지 않는다. 타입을 붙이고 나서야 보였는데,
         예전에는 folder_id 가 null 인 것들이 null 이라는 열쇠 하나에
         뭉쳐 담기고 있었다. 쓰이지는 않았지만 폴더 번호가 아닌 것이
         폴더 개수표에 앉아 있었던 셈이다 */
      if (typeof i.folder_id !== "number") continue;
      map.set(i.folder_id, (map.get(i.folder_id) ?? 0) + 1);
    }
    return map;
  }, [items, isPreview]);

  /* 탭 줄 드래그 — 종목 목록과 같은 훅을 쓴다. 예전에는 폴더 탭만 따로
     짜인 로직이 있었고 내계좌는 아예 못 옮겼다 */
  const 탭드래그 = useDragReorder<{ key: string; id: string }>({
    // 훅은 id 로 항목을 찾는다. 탭에서 그 역할은 key 다
    /* 드래그 훅은 id 로 항목을 짚는다. 탭의 id 는 폴더 번호라 최근조회
       칸이 null 이고 폴더·계좌끼리 번호가 겹칠 수도 있어서, 여기서만
       key(문자열)를 id 로 바꿔 넘긴다 */
    items: useMemo(() => 정렬된탭.map((t) => ({ ...t, id: t.key })), [정렬된탭]),
    onCommit: (keys) => 탭순서바꾸기(keys as string[]),
  });

  /* 탭은 눌러서 고르는 것이 본업이라, 잡자마자 끌기 시작하면 고를 수가 없다.
     0.35초 눌러야 시작하고, 그 전에 손가락이 움직이면 가로 스크롤로 본다 */
  const 탭꾹타이머 = useRef<number | null>(null);
  const 탭누른자리 = useRef<{ x: number; y: number } | null>(null);
  const 방금끌었다 = useRef(false);
  const 탭꾹취소 = () => {
    if (탭꾹타이머.current !== null) { window.clearTimeout(탭꾹타이머.current); 탭꾹타이머.current = null; }
  };

  const 탭터치시작 = (탭: 탭칸, e: React.TouchEvent) => {
    const t = e.touches[0];
    탭누른자리.current = { x: t.clientX, y: t.clientY };
    탭꾹취소();
    탭꾹타이머.current = window.setTimeout(() => 탭드래그.start({ ...탭, id: 탭.key }), LONG_PRESS_MS);
  };

  const 탭터치이동 = (e: React.TouchEvent) => {
    const t = e.touches[0];
    if (탭드래그.isDragging) {
      e.preventDefault();
      탭드래그.moveToPoint(t.clientX, t.clientY, "data-tab-key");
      return;
    }
    const 시작 = 탭누른자리.current;
    if (시작 && (Math.abs(t.clientX - 시작.x) > LONG_PRESS_MOVE_TOLERANCE ||
                 Math.abs(t.clientY - 시작.y) > LONG_PRESS_MOVE_TOLERANCE)) 탭꾹취소();
  };

  const 탭터치끝 = () => {
    탭꾹취소();
    if (탭드래그.isDragging) { 방금끌었다.current = true; 탭드래그.drop(); }
    탭누른자리.current = null;
  };

  /* 끌어서 놓은 직후의 click 은 무시한다 — 안 그러면 옮기자마자 그 탭이
     열려, 보고 있던 폴더가 바뀐다 */
  const 탭누름 = (탭: 탭칸) => {
    if (방금끌었다.current) { 방금끌었다.current = false; return; }
    if (탭.종류 === "recent") { setFolderTab("recent"); setPortfolioTab(null); }
    else if (탭.종류 === "folder") { setPortfolioTab(null); setFolderTab(folderTab === 탭.id ? "all" : 탭.id); }
    else { setPortfolioTab(탭.id); setFolderTab("all"); }
  };

  return (
    <div className="flex items-center gap-2">
      <div ref={폴더줄} className={`${칩줄모양} flex-1 min-w-0 ${폴더줄흐림}`}>
        {/* "전체"는 목록 그 자체라 맨 앞에 고정한다 */}
        <button onClick={() => { setFolderTab("all"); setPortfolioTab(null); }}
          aria-pressed={folderTab === "all" && portfolioTab === null}
          className={칩탭모양(folderTab === "all" && portfolioTab === null)}>
          전체 <span className="num text-2xs opacity-70">{isPreview ? PREVIEW_WATCHLIST.length : items.length}</span>
        </button>
        {정렬된탭.map((탭) => {
          const 켜짐 =
            탭.종류 === "recent"    ? folderTab === "recent" && portfolioTab === null :
            탭.종류 === "folder"    ? folderTab === 탭.id && portfolioTab === null :
                                      portfolioTab === 탭.id;
          const 끌리는중 = 탭드래그.dragId === 탭.key;
          return (
            <button
              key={탭.key}
              data-tab-key={탭.key}
              draggable={정렬된탭.length > 1}
              onDragStart={() => 탭드래그.start({ ...탭, id: 탭.key })}
              onDragEnd={탭드래그.cancel}
              onDragOver={(e) => 탭드래그.onDragOver(e, 탭.key)}
              onDrop={탭드래그.drop}
              onTouchStart={(e) => 탭터치시작(탭, e)}
              onTouchMove={탭터치이동}
              onTouchEnd={탭터치끝}
              onClick={() => 탭누름(탭)}
              aria-pressed={켜짐}
              title="길게 눌러서 드래그하면 탭 순서를 바꿀 수 있어요"
              style={{ touchAction: 끌리는중 ? "none" : "auto" }}
              className={`cursor-grab active:cursor-grabbing ${칩탭모양(켜짐)} ${
                끌리는중 ? "opacity-40" : ""
              } ${탭드래그.dropId === 탭.key ? "ring-1 ring-accent-blue ring-inset" : ""}`}
            >
              {탭.종류 === "recent"    && <Clock size={13} />}
              {탭.종류 === "portfolio" && <Wallet size={11} />}
              {탭.이름}
              {탭.종류 === "folder" && (
                <span className="num text-2xs opacity-70">{folderCounts.get(탭.id!) ?? 0}</span>
              )}
            </button>
          );
        })}
        {/* 폴더·계좌 이름을 처음 받는 중이면 그 자리 — 받기 전에는 '전체' 하나만 덩그러니 있었다 */}
        {!isPreview && 이름받는중 && <칩자리표시 />}
      </div>
      {/* 탭 관리 — 칩 줄 끝, 넘겨도 늘 보이게 줄 밖에 둔다 */}
      <button
        onClick={() => isLoggedIn ? 관리열기() : navigate("/login")}
        aria-label="탭 관리"
        className={`${칩탭모양(false)} border-dashed text-text-muted`}
        title={isLoggedIn ? "폴더 추가/편집, 탭 순서 바꾸기" : "로그인하면 폴더를 만들 수 있어요"}
      >
        <Settings2 size={13} />관리
      </button>
    </div>
  );
}
