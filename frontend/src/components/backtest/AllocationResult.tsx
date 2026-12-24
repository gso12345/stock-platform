/**
 * 자산배분 백테스트 — 결과 화면.
 *
 * ── 이 화면이 지켜야 할 한 가지 ────────────────────────────
 *
 * **넣은 돈과 번 돈을 섞지 않는다.**
 *
 * 매달 넣는 사람에게 '초기 대비 몇 %' 는 새빨간 거짓말이다. 1,000만원으로
 * 시작해 8년간 매달 50만원씩 넣으면 원금만 5,800만원인데, 최종 7,000만원을
 * '초기 대비 600%' 로 적으면 수익이 열 배로 부풀려진다.
 *
 * 그래서 맨 위에 **총납입 → 최종평가액** 을 먼저 놓고, 수익률은 그
 * 아래에 둔다. 사람이 제일 먼저 보는 자리에 '내가 넣은 돈' 이 있어야
 * 뒤의 수를 제대로 읽는다.
 *
 * 연환산도 **두 개를 나란히** 적는다. 하나만 보여 주면 적립식의 핵심인
 * 그 차이가 통째로 사라진다.
 */
import { useState } from "react";
import { Card, ChipTabs } from "@/components/ui";
import type { 자산배분결과 } from "@/api/stocks";
import { Bookmark, Download, Share2 } from "lucide-react";
import { 은는 } from "@/utils/koreanParticles";
import { csv내려받기 } from "@/utils/csv";
import { 결과CSV } from "./exportResult";
import { 달마다표 } from "./AnalysisParts";
import { 머리단추 } from "./ResultParts";
import { 자산마다칸, 상관칸, 롤링칸 } from "./AllocationAnalysis";
import { 돈 } from "@/components/backtest/allocation/resultText";
import { 자산흐름 } from "@/components/backtest/allocation/AssetGrowth";
import { 낙폭칸 } from "@/components/backtest/allocation/Drawdown";
import { 해마다칸 } from "@/components/backtest/allocation/YearlyReturns";
import { 성과칸, 지표칸, 폭락표 } from "@/components/backtest/allocation/ResultMetrics";
import { 짧아진자산, 안내상자, 기간이짧아진이유, 담은자산 } from "@/components/backtest/allocation/ResultNotes";

export default function 자산배분결과화면({ r, 공유하기, 저장하기 }: {
  r: 자산배분결과;
  /** 결과 머리의 공유 단추 — 설정을 주소에 실어 보낸다(있을 때만 그린다) */
  공유하기?: () => void;
  /** 결과 머리의 저장 단추 — 이름을 묻는 창은 부르는 쪽(자산배분탭)이 연다. 예전엔 저장이 설정 칸에만 있어서
   *  결과가 나와 설정이 접히면 저장할 길이 안 보였다(사용자: "결과나오면 저장을 어떻게해") */
  저장하기?: () => void;
}) {
  /* 결과를 넷으로 나눠 본다 — 단일 종목 결과와 **같은 순서**(요약·낙폭·기간별 + 그 화면만의 하나).
     예전엔 수익률·낙폭·지표·세부였고, '수익률' 칩 하나에 카드가 일곱 개라 폰에서 2,300px 을 내려야 했다 */
  const [보기, set보기] = useState("요약");
  const 짧은 = 짧아진자산(r);
  const 짧아짐 = 짧은.늦게시작.length > 0 || 짧은.일찍끝남.length > 0;
  const 이음 = Object.keys(r.extended_from ?? {}).length > 0;

  return (
    <div className="flex flex-col gap-4">
      {/* 서버가 무엇을 못 했는지 **먼저** 알린다.
          자산 하나를 조용히 빼고 계산하면 사용자는 다 담은 줄 알고
          덜 담긴 결과를 본다 — 백테스트에서 가장 나쁜 실패다 */}
      {(r.skipped.length > 0 || r.fx_skipped.length > 0) && (
        <Card className="flex flex-col gap-1 border-accent-yellow/40">
          <span className="text-sm font-semibold text-accent-yellow">일부 자산을 빼고 계산했어요</span>
          {r.skipped.length > 0 && (
            <span className="text-xs text-text-muted break-keep">
              시세를 못 받음: {r.skipped.join(", ")}
            </span>
          )}
          {r.fx_skipped.length > 0 && (
            <span className="text-xs text-text-muted break-keep">
              환율을 못 맞춤: {r.fx_skipped.join(", ")}
            </span>
          )}
        </Card>
      )}

      {/* ── 탭 ── 요약(얼마나 벌었나) · 낙폭(얼마나 아팠나) · 기간별(언제 벌고 잃었나) · 자산(누가 벌었나·같이
          움직였나). **경고는 탭 밖에 둔다** — 자산 하나를 빼고 계산한 사실이 탭 안에 숨으면, 그 탭을 안 연 사람은
          덜 담긴 결과를 온전한 것으로 읽는다. 칩 줄 오른쪽 끝에 저장·공유·CSV(단일 종목 결과와 같은 자리) */}
      <div className="flex items-center gap-1">
        <ChipTabs
          ariaLabel="결과 보기"
          idPrefix="결과"
          className="flex-1 min-w-0"
          tabs={[{ id: "요약", label: "요약" }, { id: "낙폭", label: "낙폭" },
                 { id: "기간별", label: "기간별" }, { id: "자산", label: "자산" }]}
          active={보기}
          onChange={set보기}
        />
        {저장하기 && <머리단추 이름="결과 저장" 누르기={저장하기}><Bookmark size={16} /></머리단추>}
        {공유하기 && <머리단추 이름="결과 공유" 누르기={공유하기}><Share2 size={16} /></머리단추>}
        {/* 엑셀에서 더 보고 싶은 사람을 위해. 화면의 숫자를 그대로 옮긴다 */}
        <머리단추 이름="CSV로 내보내기"
          누르기={() => csv내려받기(`자산배분_${r.start_date}_${r.end_date}.csv`, 결과CSV(r))}>
          <Download size={16} />
        </머리단추>
      </div>

      {/* 탭 내용은 한 칸 — 고른 탭의 것만 그린다(칩이 이 칸을 가리킨다) */}
      <div role="tabpanel" id="결과-panel" aria-labelledby={`결과-tab-${보기}`} className="flex flex-col gap-4">
        {보기 === "요약" && (<>
          <성과칸 r={r} />
          <지표칸 r={r} />
          {r.curve.length > 1 && <자산흐름 r={r} />}
        </>)}
        {보기 === "낙폭" && (<>
          {(r.drawdown?.length ?? 0) > 1 && <낙폭칸 r={r} />}
          <폭락표 r={r} />
        </>)}
        {보기 === "기간별" && (<>
          {/* 해마다(벤치마크가 있으면 해별로 나란히) · 달마다 · 언제 샀느냐에 따라 */}
          {r.yearly.length > 0 && <해마다칸 r={r} />}
          {(r.monthly?.length ?? 0) > 0 && <달마다표 monthly={r.monthly} yearly={r.yearly} />}
          <롤링칸 r={r} />
        </>)}
        {보기 === "자산" && (<>
          {/* 자산마다(비중·성적·번 돈) — 예전 응답(공유 주소로 연 옛 결과)에는 없으니 그때는 비중 원만 */}
          {(r.asset_stats?.length ?? 0) > 0 ? <자산마다칸 r={r} /> : <담은자산 r={r} />}
          <상관칸 r={r} />
        </>)}
      </div>

      {/* ── 무엇을 넣고 무엇을 뺐는지 ── **탭 밖에 둔다** ──

          이건 결과의 각주가 아니라 **보고 있는 숫자의 조건**이다.
          수수료를 안 넣고 잰 수익률을 '세부' 탭에 숨기면, 그 탭을 안 연
          사람은 수수료가 반영된 수로 읽는다. 월 데이터로 재서 낙폭이
          작게 나온 것도 마찬가지다.

          탭으로 나눈 것은 카드가 많아서지, 감추려는 것이 아니다. */}
      {/* 경고(노란 상자 + 느낌표)와 참고(흐린 상자 + i). 예전엔 노란 글자만 덩그러니 있어 결과의 일부인지 안내인지
          갈리지 않았다. 색만으로 말하지 않는다 — 아이콘이 같이 있다 */}
      <div className="flex flex-col gap-2">
        {(짧아짐 || 이음) && (
          <안내상자 경고>
            <기간이짧아진이유 r={r} />
            {/* 지수로 이은 구간이 있으면 **반드시** 말한다.
                조용히 이으면 사용자는 1980년치 SPY 자료가 있는 줄 안다 */}
            {이음 && (
              <p className="text-xs text-text-secondary break-keep">
                {Object.entries(r.extended_from).map(([s, d]) => `${은는(s)} ${d}`).join(", ")}부터
                지수로 이었어요. 그 구간은 <b className="text-text-primary">배당과 운용보수가 빠진 지수</b>라
                실제 ETF와 조금 달라요.
              </p>
            )}
          </안내상자>
        )}
        <안내상자>
          {r.costs_included ? (
            <p className="text-2xs text-text-dim break-keep">
              거래비용 {r.cost_rate != null ? `${+(r.cost_rate * 100).toFixed(3)}%` : ""} 반영 —
              모두 {돈(r.costs, r.currency)}를 수수료로 냈어요. 살 때도 팔 때도 매겼어요.
            </p>
          ) : (
            <p className="text-2xs text-text-dim break-keep">
              수수료·세금·슬리피지는 반영하지 않았어요. 실제 성과는 이보다 조금 낮아요 —
              설정에서 거래비용을 고르면 넣어 드려요.
            </p>
          )}
        </안내상자>
      </div>
    </div>
  );
}
