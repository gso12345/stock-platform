/**
 * 글 목록에서 글을 열었다가 뒤로 오면 보던 자리로 — 피드와 '내 글' 에서만.
 *
 * 화면마다 스크롤을 기억하던 것은 사용자가 원래대로 돌려 달라고 해서 뺐다(components/layout/Layout 의 본문 설명).
 * 여기서는 글 목록 하나만, '뒤로' 로 돌아왔을 때만 보던 글을 제자리에 놓는다. 아래 탭이나 메뉴로 새로 들어오면 맨 위다.
 * 길의 이름표(location.key)가 뒤로 오면 떠날 때와 같고 새로 들어오면 다르다.
 *
 * 높이(px)가 아니라 **글**을 기억한다 — 그사이 위에 새 글이 붙거나 사진 높이가 달라져도 보던 글이 그 자리에 있다.
 */
import { useEffect, useLayoutEffect, useRef, type RefObject } from "react";
import { useLocation } from "react-router-dom";

type 자리 = { 고름: unknown; 글?: { 번호: string; 위에서: number } };

const 자리들 = new Map<string, 자리>();
const 기억할수 = 20;
/** 이만큼(px)도 안 내려왔으면 맨 위에 있던 것으로 본다 */
const 맨위쯤 = 8;

/** 떠날 때 골라 둔 것(탭·시장·정렬·검색어) — 새로 들어왔으면 undefined. 상태의 처음 값으로 쓴다 */
export function use떠날때고름<T>(): T | undefined {
  return 자리들.get(useLocation().key)?.고름 as T | undefined;
}

const 글줄들 = (목록: HTMLElement) => [...목록.querySelectorAll<HTMLElement>("[data-post-id]")];

/** 목록 — 글 줄(data-post-id)들을 담은 칸. 준비됨 — 글이 화면에 그려졌나 */
export function use보던자리(목록: RefObject<HTMLElement>, 고름: unknown, 준비됨: boolean): void {
  const { key } = useLocation();
  const 지금고름 = useRef(고름);
  useEffect(() => { 지금고름.current = 고름; });

  const 놓았나 = useRef(false);
  useLayoutEffect(() => {
    const 본문 = 목록.current?.closest("main");
    if (!본문 || 놓았나.current) return;
    const 보던글 = 자리들.get(key)?.글;
    if (!보던글) {
      // 앞 화면에서 내려가 있던 만큼 내려간 채로 열리지 않게
      놓았나.current = true;
      본문.scrollTop = 0;
      return;
    }
    if (!준비됨) return;
    놓았나.current = true;
    const 줄 = 글줄들(목록.current!).find((el) => el.dataset.postId === 보던글.번호);
    if (줄) 본문.scrollTop += 줄.getBoundingClientRect().top - 본문.getBoundingClientRect().top - 보던글.위에서;
  }, [key, 목록, 준비됨]);

  /* 떠날 때 — 화면에 걸친 첫 글과 그 자리를 적어 둔다 */
  useLayoutEffect(() => {
    const 칸 = 목록.current;
    return () => {
      const 본문 = 칸?.closest("main");
      if (!칸 || !본문) return;
      const 위 = 본문.getBoundingClientRect().top;
      const 첫줄 = 본문.scrollTop > 맨위쯤
        ? 글줄들(칸).find((el) => el.getBoundingClientRect().bottom > 위) : undefined;
      자리들.delete(key);                     // 다시 넣어 맨 뒤로 — 오래된 것부터 버린다
      자리들.set(key, {
        고름: 지금고름.current,
        글: 첫줄 && { 번호: 첫줄.dataset.postId!, 위에서: 첫줄.getBoundingClientRect().top - 위 },
      });
      if (자리들.size > 기억할수) 자리들.delete(자리들.keys().next().value!);
    };
  }, [key, 목록]);
}
