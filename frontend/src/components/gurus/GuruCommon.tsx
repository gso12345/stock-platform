/** 투자 대가 화면(목록·한 사람·종목 상세의 카드) 이 함께 쓰는 것 — 분기 글, 사고판 표시, 13F 안내.
 *  돈은 앱의 다른 화면과 같은 꼴(utils/formatters 의 fmtUSD — $304.20B)로 쓴다. 예전엔 이 메뉴만 '3,042억 달러' 였다 */
import { useNavigate } from "react-router-dom";
import { Crown } from "lucide-react";
import { useSettingsStore } from "@/store/settingsStore";
import { useAuthStore } from "@/store/authStore";
import { usePnlColors } from "@/hooks/usePnlColors";
import { Card, 빈화면 } from "@/components/ui";
import type { 보유변화 } from "@/api/gurus";

/** SEC 에서 하나도 못 받았을 때. SEC 연락 이메일이 없어 막힌 것이면 관리자에게는 넣는 곳으로 가는 버튼을 준다 —
 *  예전엔 'SEC 가 잠시 응답하지 않아요' 라고만 해서, 기다려도 안 풀리는 설정 문제인 줄 몰랐다 */
export function 받지못함({ needsContact, 다시 }: { needsContact?: boolean; 다시: () => void }) {
  const isAdmin = useAuthStore((s) => s.isAdmin);
  const navigate = useNavigate();
  if (needsContact && isAdmin) {
    return (
      <빈화면 icon={Crown} title="SEC 연락 이메일이 필요해요"
              hint="SEC 는 연락받을 이메일이 없는 앱을 막아요. 관리자 화면 › 시스템에서 한 번만 넣으면 채워져요."
              action={{ label: "이메일 넣으러 가기", onClick: () => navigate("/admin?tab=system") }} />
    );
  }
  return (
    <빈화면 icon={Crown} title="SEC 공시를 받지 못했어요"
            hint={needsContact ? "서버 설정을 마치는 대로 채워져요. 조금 뒤에 다시 열어 주세요."
                               : "미국 SEC 가 잠시 응답하지 않아요. 조금 뒤에 다시 열어 주세요."}
            action={{ label: "다시 불러오기", onClick: 다시 }} />
  );
}

/** '2026-09-30' → '2026년 3분기' */
export function 분기이름(기간: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-\d{2}$/.exec(기간 ?? "");
  if (!m) return "";
  return `${m[1]}년 ${Math.ceil(Number(m[2]) / 3)}분기`;
}

/** '2026-11-14' → '2026년 11월 14일' */
export function 날짜글(d: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d ?? "");
  return m ? `${m[1]}년 ${Number(m[2])}월 ${Number(m[3])}일` : "";
}

/** 비중(%) — 작은 것은 소수 둘째 자리까지 */
export function 비중글(w: number | null | undefined): string {
  if (w == null || !Number.isFinite(w)) return "—";
  return `${w >= 10 ? w.toFixed(1) : w.toFixed(2)}%`;
}

/** 주식 수가 몇 % 바뀌었나 — '+17.8%' · '−34.5%' · '+250%' */
function 바뀐율(p: number): string {
  const a = Math.abs(p);
  const 수 = a >= 100 ? Math.round(a).toLocaleString("ko-KR") : a.toFixed(1);
  return `${p >= 0 ? "+" : "−"}${수}%`;
}

/** 산 쪽·판 쪽 색 — 설정의 색 묶음(빨강↑파랑↓ / 초록↑빨강↓)을 따른다 */
export function use사고판색() {
  const scheme = useSettingsStore((s) => s.colorScheme);
  const { gain, loss } = usePnlColors(scheme);
  return { 산색: gain, 판색: loss };
}

/** 이번 분기에 신규·추가·축소·매도한 수 — 대가 카드(종목 수)와 많이 고른 종목(사람 수)이 같은 모양으로 쓴다 */
export function 사고판수({ 신규 = 0, 추가 = 0, 축소 = 0, 매도 = 0, 앞말 }: {
  신규?: number; 추가?: number; 축소?: number; 매도?: number; 앞말?: string;
}) {
  const { 산색, 판색 } = use사고판색();
  return (
    <p className="text-2xs text-text-muted flex flex-wrap gap-x-2 tabular-nums">
      {앞말 && <span>{앞말}</span>}
      <span className={신규 ? 산색 : undefined}>신규 {신규}</span>
      <span className={추가 ? 산색 : undefined}>추가 {추가}</span>
      <span className={축소 ? 판색 : undefined}>축소 {축소}</span>
      <span className={매도 ? 판색 : undefined}>매도 {매도}</span>
    </p>
  );
}

/** 순매수 인원(신규·추가한 사람 − 축소·매도한 사람) — '+5명' · '−8명'. 이름을 붙이면 '순매수 5명' · '순매도 8명'.
 *  많이 고른 종목과 종목 화면이 같은 꼴로 쓴다 */
export function 순매수글({ net, 이름붙여 = false }: { net: number; 이름붙여?: boolean }) {
  const { 산색, 판색 } = use사고판색();
  const 앞 = 이름붙여 ? (net < 0 ? "순매도 " : "순매수 ") : net > 0 ? "+" : net < 0 ? "−" : "";
  return <span className={net > 0 ? 산색 : net < 0 ? 판색 : "text-text-muted"}>{앞}{Math.abs(net)}명</span>;
}

/** 액면분할 비율 → '2:1 분할' · '1:10 병합'. 비율이 없거나 1 이면 빈 글 */
export function 분할글(split: number | null | undefined): string {
  if (split == null || !Number.isFinite(split) || split <= 0 || Math.abs(split - 1) < 1e-6) return "";
  return split > 1 ? `${Math.round(split)}:1 분할` : `1:${Math.round(1 / split)} 병합`;
}

/** 액면분할·병합한 종목 표시 — 앞 분기 주식 수를 비율에 맞춰 견줬다는 것. 예전엔 2:1 분할이 '추가 +100%' 로 보였다 */
export function 분할표시({ split }: { split?: number | null }) {
  const 글 = 분할글(split);
  if (!글) return null;
  return (
    <span className="text-2xs text-accent-yellow shrink-0 whitespace-nowrap"
          title={`${글.endsWith("분할") ? "액면분할" : "주식 병합"} — 앞 분기 주식 수를 비율에 맞춰 견줬어요`}>
      {글}
    </span>
  );
}

/** 앞 분기보다 — 신규 · +17.8% · −34.5% · 유지 · 매도(다 팜). 말은 목록 카드(신규·추가·축소·매도)와 같다.
 *  글은 한 줄로만 — 휴대폰의 좁은 칸에서 '−12.1' 과 '%' 가 두 줄로 갈렸다 */
export function 변화표시({ change, pct, 다팜 = false }: {
  change?: 보유변화;
  pct?: number | null;
  다팜?: boolean;
}) {
  const { 산색, 판색 } = use사고판색();
  if (다팜) return <span className={`text-xs font-semibold whitespace-nowrap ${판색}`} title="이번 분기에 다 팔았어요">매도</span>;
  if (change === "new") return <span className={`text-xs font-semibold whitespace-nowrap ${산색}`}>신규</span>;
  if ((change === "add" || change === "reduce") && pct != null) {
    return (
      <span className={`text-xs font-semibold tabular-nums whitespace-nowrap ${change === "add" ? 산색 : 판색}`}
            title="앞 분기보다 주식 수가 늘고 준 몫">
        {바뀐율(pct)}
      </span>
    );
  }
  if (change === "same") return <span className="text-xs whitespace-nowrap text-text-dim">유지</span>;
  return <span className="text-xs text-text-dim">—</span>;
}

/** 비중 막대 — 가장 큰 종목을 꽉 찬 길이로 */
export function 비중막대({ weight, 최대 }: { weight: number; 최대: number }) {
  const 몫 = 최대 > 0 ? Math.max(1.5, Math.min(100, (weight / 최대) * 100)) : 0;
  return (
    <div className="h-2 rounded-full bg-bg-elevated overflow-hidden" aria-hidden="true">
      <div className="h-full rounded-full bg-accent-blue/80" style={{ width: `${몫}%` }} />
    </div>
  );
}

/** 13F 로 알 수 있는 것과 없는 것 — 두 화면 아래에 */
export function 공시안내() {
  return (
    <Card className="flex flex-col gap-2">
      <h2 className="text-sm font-bold text-text-primary">13F 공시를 볼 때 알아 둘 것</h2>
      <ul className="flex flex-col gap-1.5 text-xs text-text-secondary break-keep list-disc pl-4">
        <li>미국에서 주식을 1억 달러 넘게 굴리는 곳이 분기마다 SEC(미국 증권거래위원회)에 내는 보유 내역이에요.</li>
        <li>미국에 상장된 주식·ETF 중 <b>산 것</b>만 담겨요. 공매도·현금·채권·해외 주식은 없어요.</li>
        <li>분기 마지막 날 하루의 보유이고, 분기가 끝나고 최대 45일 뒤에 나와요. 지금은 이미 사고팔았을 수 있어요.</li>
        <li>액면분할·병합한 종목은 앞 분기 주식 수를 비율에 맞춰 견줘요(&lsquo;2:1 분할&rsquo; 표시).</li>
        <li>옵션(콜·풋)과 전환사채는 비중에서 뺐어요.</li>
        <li>사람 이름은 그 사람이 이끌거나 세운 회사의 공시예요(레이 달리오 → 브리지워터).</li>
      </ul>
      <p className="text-2xs text-text-dim break-keep">투자 권유가 아니에요. 원문은 SEC EDGAR 에서 볼 수 있어요.</p>
    </Card>
  );
}
