/** 추이·뉴스 탭의 자료를 화면이 한가할 때 미리 받아 둔다 — 누르면 곧바로 보이게. */
import { useEffect } from "react";
import { 흐름미리받기 } from "@/components/portfolio/historySeries";
import { 뉴스미리받기 } from "@/components/portfolio/HoldingNews";
import { useQueryClient } from "@tanstack/react-query";

export function use탭미리받기(미리받아둘까: boolean, 미리받을칸: number | undefined) {
  const queryClient = useQueryClient();
  /* ── 추이·배당·뉴스를 미리 받아 둔다 ──
   *
   * 이 셋은 **눌러야** 요청이 나갔다. 탭을 누른 사람은 매번 왕복을
   * 통째로 기다렸고, 배당은 캐시가 비어 있으면 그게 몇 초다(서버에서
   * 재 보니 3.8초). 화면이 이미 가진 것으로 그릴 수 있는 값이 아니라
   * 서버에만 있는 것이라, 기다림을 줄일 길은 미리 받는 것뿐이다.
   *
   * 첫 그림을 다 그린 **뒤** 한가할 때 시작한다. 같이 시작하면 정작
   * 사람이 보고 있는 총자산·보유 목록의 차례를 뺏는다 — 브라우저는
   * 한 호스트에 한 번에 여섯 개까지만 보낸다.
   *
   * 종목이 없으면 안 부른다. 받아 봐야 빈 답인데, 그 빈 답이 캐시에
   * 앉으면 종목을 담은 직후에도 '아직 없어요' 가 남는다.
   * 미리보기(비로그인)도 이 경로를 안 쓴다 — 로그인이 필요한 자리다. */
  useEffect(() => {
    if (!미리받아둘까) return;
    const 하기 = () => {
      흐름미리받기(queryClient, 미리받을칸);
      뉴스미리받기(queryClient, 미리받을칸);
      /* 배당은 여기 없다. 아래 use배당달력 이 **같은 열쇠로** 이미
         받고 있어서다 — 보유 종목 줄의 배당 배지가 그 값을 쓴다.
         한 번 더 부르면 캐시가 맞아 요청은 안 나가지만, 읽는 사람은
         '배당도 여기서 챙긴다' 고 읽는다. 그러다 배지를 걷어내면
         배당이 조용히 느려지고, 이 줄은 그대로 남아 아무 일도 안 한다.
         (뮤테이션으로 확인했다 — 이 줄을 지워도 아무 검사가 안 깨졌다.) */
    };
    /* 사파리에는 requestIdleCallback 이 없다(아이폰이 전부 그렇다).
       없으면 조금 기다렸다 그냥 한다 — 미리 받는 것이 아이폰에서만
       통째로 빠지면 고친 뜻이 반쯤 없어진다. */
    const 한가할때 = (window as unknown as {
      requestIdleCallback?: (f: () => void, o?: { timeout: number }) => number;
      cancelIdleCallback?: (id: number) => void;
    });
    if (typeof 한가할때.requestIdleCallback === "function") {
      const id = 한가할때.requestIdleCallback(하기, { timeout: 3_000 });
      return () => 한가할때.cancelIdleCallback?.(id);
    }
    const 예약 = setTimeout(하기, 1_200);
    return () => clearTimeout(예약);
  }, [미리받아둘까, 미리받을칸, queryClient]);
}
