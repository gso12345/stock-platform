/** 보유 종목 줄에 붙일 배당 정보와 배당 탭에 넘길 '내 몫'. */
import { useMemo } from "react";
import { use배당달력 } from "@/hooks/useDividendCalendar";
import { 내몫으로, 배당키 } from "@/components/portfolio/dividend/amounts";
import { resolveAssetClass } from "@/utils/assetClass";
import type { 보유몫 } from "@/components/portfolio/dividend/amounts";
import { type 배당몫 } from "@/components/portfolio/HoldingRow";
import type { EnrichedItem } from "@/types/portfolio";

export function use보유배당(받을까: boolean, portfolioId: number | undefined, allDisplayEnriched: EnrichedItem[]) {
  /* ── 보유 종목 줄에 붙일 배당 정보 ──
     배당 탭과 **같은 열쇠**를 쓴다. 탭을 열어 봤으면 캐시가 그대로
     쓰이고, 안 열어 봤으면 여기서 한 번 받아 배당 탭이 물려받는다.

     예전에는 여기에 !pricesLoading 이 걸려 있었다. '시세와 같이 나가면
     0.15 CPU 서버에서 서로 밀어낸다' 는 이유였는데, 그 대가가 컸다 —
     화면을 열면 요청이 **세 번 줄지어** 나갔다.

         보유 목록 → 시세 → 배당

     한 칸이 한국↔싱가포르 왕복이라, 서버가 아무리 빨라도 배지가 뜨기까지
     왕복 세 번이 그대로 쌓인다. 게다가 시세 쪽은 상한이 없어 실측 9초가
     나왔고, 그동안 배당은 시작조차 못 했다.

     시세에 상한을 걸었으니(서버 4초) 이제 나란히 보낸다. 둘은 서로
     기다릴 이유가 없는 값이다 — 배당은 보유 목록만 있으면 낸다. */
  const { data: 배당자료 } = use배당달력(
    portfolioId, 받을까,
  );

  /* ── 배당 화면에 넘길 '내 몫' ──
     배당금(분자)은 서버가 주지만 '얼마를 넣어서 그만큼 받나'(분모)는
     이 화면만 안다. 요청을 하나 더 보내는 대신 여기서 내려보낸다.
     자산유형 필터는 일부러 안 태운다 — 투자배당률은 '내 포트폴리오
     전체' 대비여야 뜻이 맞는다. */
  const 보유몫들 = useMemo<Record<string, 보유몫>>(() => {
    const 칸: Record<string, 보유몫> = {};
    /* 미리보기(비로그인)에서도 만든다. 안 그러면 예시 배당 화면의
       투자배당률·시가배당률이 '—' 로만 나와서, 그 두 칸이 무엇을
       말하는 자리인지 로그인 전에는 알 수가 없다 */
    for (const e of allDisplayEnriched) {
      if (resolveAssetClass(e) === "현금") continue;   // 현금에는 배당이 없다
      /* 심볼만으로 키를 잡고 있었다. 서버는 (심볼, 시장) 으로 나눠서
         보내므로, 같은 심볼을 두 시장에 담아 둔 사람은 배당 응답에 두 줄을
         받는다. 그 두 줄이 여기서 합쳐진 수량을 각각 다시 받아 두 배로
         세어졌다. 목록의 react key 는 이미 `market:symbol` 을 쓰고 있어서
         한 파일 안에서도 두 규칙이 섞여 있었다. */
      const 키 = 배당키(e.market, e.symbol);
      const 몫 = 칸[키] ?? (칸[키] = { 수량: 0, 원가: 0, 평가: 0 });
      몫.수량 += e.shares;
      몫.원가 += e.costKRW;
      몫.평가 += e.currentValueKRW;
    }
    return 칸;
  }, [allDisplayEnriched]);

  const 배당정보 = useMemo<Record<string, 배당몫>>(() => {
    const 칸: Record<string, 배당몫> = {};
    /* 배당 탭과 **같은 함수**를 거친다.
       예전에는 서버 응답을 그대로 돌았다. 그러면 전체 보기에서
       포트폴리오를 제외해도 이 배지만 제외 전 기준으로 남는다 —
       같은 화면의 두 자리가 서로 다른 모집단을 말하게 된다. */
    for (const r of 내몫으로(배당자료?.items ?? [], 보유몫들)) {
      /* plan_year(앞으로 한 해)를 쓴다. per_year 는 '지난 1년에 실제로
         받은 합' 이라 배당 탭의 월별 막대 합계와 다른 숫자가 나온다 —
         두 화면이 서로 다른 배당률을 말하게 된다. */
      칸[배당키(r.market, r.symbol)] = {
        months: r.months ?? [],
        perYear: r.plan_year ?? r.per_year ?? 0,
        currency: r.currency,
      };
    }
    return 칸;
  }, [배당자료, 보유몫들]);

  return { 보유몫들, 배당정보 };
}
