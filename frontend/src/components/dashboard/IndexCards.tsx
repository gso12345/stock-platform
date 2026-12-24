/** 지수·환율·금리 카드와 그 자리표시. */
import { memo } from "react";
import { Card, ChangeBadge, Badge } from "@/components/ui";
import { useSettingsStore } from "@/store/settingsStore";
import { TrendingUp, TrendingDown, Minus, ChevronRight } from "lucide-react";

/* ── 넓은 화면 배치 ─────────────────────────────────────────
   휴대폰에 맞춰 짠 화면이라 PC 에서 세 가지가 어색했다.
     · 지수 카드 넷이 왼쪽 절반에만 서고 오른쪽이 비었다.
     · 환율·금리 카드 줄이 오른쪽에서 잘렸다. 손가락으로 밀면 되는
       줄인데, 마우스에는 옆으로 미는 방법이 없고 스크롤바도 숨겨 두어
       VKOSPI·선물 카드는 PC 에서 아예 볼 수 없었다.
     · 순위·뉴스가 1,600px 폭을 통째로 써서 종목명과 가격이 화면 양 끝에
       떨어져 있었다 — 한 줄을 읽으려면 눈이 화면을 가로질러야 했다.
   휴대폰 모양은 그대로 두고(lg·xl 에서만 바뀐다) 넓은 화면에서만 —
     · 지수 카드는 줄을 꽉 채워 나눠 갖는다(개수가 몇이든).
     · 환율·금리는 밀지 않아도 다 보이게 여러 줄로 감싼다.
     · 아주 넓으면 순위와 뉴스를 나란히 둔다.
   두 카드 줄은 줄마다 같은 수로 나눈다(use고른열) — 그냥 감싸면
   10장이 9 + 1, 8장이 6 + 2 처럼 끝줄에 한두 장만 남았다.
   아래 class 의 최소 폭(180px·140px)은 use고른열 에 넘기는 값과 같아야
   한다. class 는 재기 전·잴 수 없는 곳에서 쓰는 기본값이다. */
export const 지수카드최소폭 = 180;
export const 지표카드최소폭 = 140;
export const 지수줄 =
  "flex gap-3 overflow-x-auto p-2 -m-2 scrollbar-hide " +
  "lg:grid lg:grid-cols-[repeat(auto-fit,minmax(180px,1fr))] lg:overflow-visible";
export const 지표줄 =
  "flex gap-3 overflow-x-auto p-2 -m-2 scrollbar-hide " +
  "lg:grid lg:grid-cols-[repeat(auto-fit,minmax(140px,1fr))] lg:overflow-visible";

/* ── 지수 카드 ───────────────────────────────────────────── */
/** 소수 둘째 자리까지 늘 적는다 — '745.1' 옆에 '2,612.34' 가 서고, 실시간 값이 들어올 때마다 폭이 흔들렸다(점검) */
const 두자리 = (v: number) => v.toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** 오름(1)·내림(-1)·보합(0) — 변동폭이 없으면 등락률로 본다. 예전엔 변동폭이 0 이고 등락률만 음수면 '+-3.10%' 에
 *  오름 화살표가 붙었다(점검) */
export function 방향(change?: number | null, change_rate?: number | null): number {
  const 폭 = typeof change === "number" && Number.isFinite(change) ? change : 0;
  const 률 = typeof change_rate === "number" && Number.isFinite(change_rate) ? change_rate : 0;
  return Math.sign(폭 || 률);
}

export const IndexCard = memo(function IndexCard({ name, value, change, change_rate, onClick }: any) {
  // 색상 테마는 스토어에서 직접 읽는다. 예전에는 Dashboard → KRTab → IndexCard 로
  // prop 을 세 단계 넘겼는데, 같은 파일의 ChangeBadge 는 스토어를 직접 읽어
  // 한 화면 안에 두 방식이 섞여 있었다
  const colorScheme = useSettingsStore((st) => st.colorScheme);
  const 쪽 = 방향(change, change_rate);
  const upColor   = colorScheme === "red-blue" ? "text-accent-red"  : "text-accent-green";
  const downColor = colorScheme === "red-blue" ? "text-accent-blue" : "text-accent-red";
  return (
    <Card
      className="flex flex-col gap-1 min-w-[145px] cursor-pointer group"
      onClick={onClick}
    >
      <div className="flex items-center justify-between gap-1">
        <span className="text-xs text-text-secondary font-medium truncate classic:text-2xs classic:text-text-muted classic:font-semibold classic:uppercase classic:tracking-wide">{name}</span>
        <div className="flex items-center gap-1 flex-shrink-0">
          <ChevronRight size={11} className="text-text-dim group-hover:text-accent-blue transition-colors" />
        </div>
      </div>
      <span className="text-xl lg:text-2xl font-mono font-bold tracking-tight text-text-primary num classic:text-lg classic:lg:text-xl classic:tracking-normal">
        {value > 0 ? 두자리(value) : "—"}
      </span>
      <div className="flex items-center gap-1 flex-wrap">
        {쪽 > 0 ? <TrendingUp size={11} className={`${upColor} flex-shrink-0`} />
          : 쪽 < 0 ? <TrendingDown size={11} className={`${downColor} flex-shrink-0`} />
          : <Minus size={11} className="text-text-muted flex-shrink-0" />}
        {/* 포인트 변동도 같이 — 응답에 이미 있다 */}
        {typeof change === "number" && change !== 0 && (
          <span className={`text-xs font-mono font-semibold num classic:font-normal ${쪽 > 0 ? upColor : downColor}`}>
            {change > 0 ? "+" : ""}{두자리(change)}
          </span>
        )}
        {쪽 === 0
          ? <span className="text-xs font-mono num text-text-muted">0.00%</span>
          : <ChangeBadge value={change_rate ?? 0} className="text-xs" />}
      </div>
    </Card>
  );
});

/* ── 환율 / 금리 / 선물 카드 ─────────────────────────────── */
export const ExtraCard = memo(function ExtraCard({ name, value, change, change_rate, unit, _demo, _static }: any) {
  const colorScheme = useSettingsStore((st) => st.colorScheme);
  const isRate = unit === "%";
  const numVal = typeof value === "number" ? value : parseFloat(String(value).replace(/,/g,"")) || 0;
  const chgVal = typeof change === "number" ? change : 0;
  const chgrVal = typeof change_rate === "number" ? change_rate : 0;
  // 금리는 변동(%p)만 본다 — 금리의 등락률(어제 금리 대비 %)은 뜻이 다르다
  const 쪽 = isRate ? Math.sign(chgVal) : 방향(chgVal, chgrVal);
  const upColor   = colorScheme === "red-blue" ? "text-accent-red"  : "text-accent-green";
  const downColor = colorScheme === "red-blue" ? "text-accent-blue" : "text-accent-red";

  const formatted = isRate
    ? numVal.toFixed(2) + "%"
    : numVal > 0
      ? 두자리(numVal) + (unit && unit !== "%" ? " " + unit : "")
      : "—";
  /* 금리 변동은 %p(서버: 오늘 − 어제)다. 예전엔 그 값에 'bp' 를 붙여 100배 작게 보였다 — 국고채 3년이 0.052%p
     오르면 '+0.05bp'(맞는 값 +5.2bp, 점검) */
  const 변동글 = isRate
    ? `${(chgVal * 100).toFixed(1)}bp`
    : chgVal !== 0 ? 두자리(chgVal) : `${chgrVal.toFixed(2)}%`;

  return (
    <Card className="flex flex-col gap-1 min-w-[135px] flex-shrink-0">
      <div className="flex items-center gap-1 flex-wrap">
        <span className="text-xs text-text-secondary font-medium truncate classic:text-2xs classic:text-text-muted classic:font-semibold classic:uppercase classic:tracking-wide">{name}</span>
        {_demo && <Badge variant="yellow">DEMO</Badge>}
        {/* '고정' 은 고정금리로 읽혔다 — 실시간 값을 못 받아 정해 둔 값이라는 뜻이다 */}
        {_static && <span title="실시간 값을 못 받아 정해 둔 값이에요"><Badge variant="blue">기본값</Badge></span>}
      </div>
      <span className="text-md font-mono font-bold text-text-primary num classic:text-base">{formatted}</span>
      {쪽 !== 0 && (
        <div className="flex items-center gap-1">
          {쪽 > 0 ? <TrendingUp size={11} className={upColor} /> : <TrendingDown size={11} className={downColor} />}
          <span className={`text-2xs font-mono font-semibold num classic:font-normal ${쪽 > 0 ? upColor : downColor}`}>
            {쪽 > 0 ? "+" : ""}{변동글}
          </span>
        </div>
      )}
    </Card>
  );
});

/* ── 스켈레톤 UI ─────────────────────────────────────────── */
export const IndexCardSkeleton = memo(function IndexCardSkeleton() {
  return (
    <div className="flex flex-col gap-1.5 min-w-[145px] p-3 rounded-xl bg-bg-card classic:bg-bg-secondary border border-border animate-pulse">
      <div className="h-2 bg-bg-elevated rounded w-14" />
      <div className="h-6 bg-bg-elevated rounded w-24 mt-0.5" />
      <div className="h-2.5 bg-bg-elevated rounded w-12" />
    </div>
  );
});

export const ExtraCardSkeleton = memo(function ExtraCardSkeleton() {
  return (
    <div className="flex flex-col gap-1.5 min-w-[135px] flex-shrink-0 p-3 rounded-xl bg-bg-card classic:bg-bg-secondary border border-border animate-pulse">
      <div className="h-2 bg-bg-elevated rounded w-20" />
      <div className="h-5 bg-bg-elevated rounded w-24 mt-0.5" />
      <div className="h-2 bg-bg-elevated rounded w-12" />
    </div>
  );
});

/** 지수를 받았는데 쓸 만한 값이 하나도 없을 때 — 예전엔 줄이 통째로 비어 아무 말도 없었다(점검) */
export function 지수없음({ 다시 }: { 다시: () => void }) {
  return (
    <div className="flex items-center gap-2 py-3 text-xs text-text-muted" role="status">
      <span>지수를 아직 못 받았어요</span>
      <button type="button" onClick={다시} className="text-accent-blue hover:underline">다시 받기</button>
    </div>
  );
}
