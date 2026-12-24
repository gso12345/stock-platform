/**
 * 퀀트 점수 — 앱처럼 보이게.
 *
 * ── 무엇이 문제였나 ──
 *
 * 숫자가 글자로만 놓여 있었다. "78 / 100  B" — 값은 다 있는데, 그게
 * 좋은 건지 나쁜 건지 한눈에 안 들어온다. 78이 100 중에 어디쯤인지
 * 알려면 머릿속에서 자를 대야 한다.
 *
 * 팩터 막대는 **늘 파랑**이었다. 20점짜리 팩터와 90점짜리 팩터가 같은
 * 색으로 그려졌다는 뜻이다 — 막대 길이만 다르고 색은 같으니, 색이
 * 아무 말도 안 하고 있었다. 바로 아래 점수 숫자는 색이 갈리는데
 * 막대만 안 갈려서, 같은 값을 두 규칙으로 칠하고 있었다.
 *
 * 그리고 '어디가 좋고 어디가 나쁜가' 를 다섯 칸을 눈으로 훑어
 * 비교해야 했다. 그건 화면이 할 일이다.
 *
 * ── 그래서 ──
 *
 *   · 반원 게이지로 점수의 위치를 그린다. 색은 점수를 따른다.
 *   · 강점·약점을 한 줄로 뽑는다.
 *   · 팩터 막대도 점수 색으로 칠한다.
 *   · 세부 지표에도 막대를 둔다 — 숫자만 있으면 어느 것이 발목을
 *     잡는지 안 보인다.
 *   · 기다리는 동안 '···' 대신 자리를 잡아 둔다.
 */
import type { QuantFactor, QuantScoreResult } from "@/api/stocks";
import type { QuantRankInfo } from "@/api/quant";
import { Card, 못불러옴 } from "@/components/ui";
import { SectionTitle } from "@/components/stock/DetailBits";
import { gradeColor, scoreColor, 상위글, 기준글 } from "@/utils/quant";
import { 지표글 } from "@/utils/stockFormat";

/** 점수에 맞는 막대·게이지 색값.
 *
 *  SVG 는 클래스로 못 칠한다(stroke 는 CSS 변수로 받아야 한다). 그래서
 *  CSS 변수로 돌려준다. 경계는 scoreColor(글자)와 같다 — 60·40.
 *
 *  예전엔 초록·노랑·빨강 hex 였다가(빨강=오름 설정에서 낮은 점수가 '올랐다' 로
 *  읽혔다) 좋음·주의(초록·호박)였다 — 다섯 칸이 거의 다 초록이고 약점만 노랑인
 *  신호등 같은 화면이었다(사용자: "퀀트점수 색깔 별로야 바꿔줘"). 이제 높낮이는
 *  앱의 파랑 한 색의 진하기(60 위 진하게, 40~59 옅게), 약한 것만 주황이다
 *  (index.css --score-*). */
export function 점수색값(s: number | null): string {
  if (s == null) return "var(--text-dim)";
  if (s >= 60) return "var(--score-hi)";
  if (s >= 40) return "var(--score-mid)";
  return "var(--score-lo)";
}

/**
 * 강점과 약점 한 줄.
 *
 * 다섯 칸을 눈으로 훑어 제일 높은 것과 제일 낮은 것을 찾는 일은
 * 화면이 해야 한다. 사람이 매번 하면 그게 곧 안 보는 이유가 된다.
 *
 * 점수가 없는 팩터는 뺀다 — '데이터가 없어서 0' 을 약점이라고 하면
 * 거짓말이다.
 */
export function 강점약점(factors: QuantFactor[] | undefined): {
  강점: QuantFactor | null; 약점: QuantFactor | null;
} {
  const 잰것 = (factors ?? []).filter((f) => f.score != null);
  if (잰것.length < 2) return { 강점: null, 약점: null };
  const 정렬 = [...잰것].sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
  const 강점 = 정렬[0];
  const 약점 = 정렬[정렬.length - 1];
  /* 다 똑같으면 강점도 약점도 아니다. '수익성이 강점(50점)' 인데
     나머지도 전부 50점이면 그 말은 아무 뜻이 없다 */
  if ((강점.score ?? 0) === (약점.score ?? 0)) return { 강점: null, 약점: null };
  return { 강점, 약점 };
}

/**
 * 반원 게이지의 호 길이.
 *
 * 0점이면 0, 100점이면 반원 전체. 반지름 r 인 반원의 길이는 πr 이다.
 * 점수가 없으면 null — 0으로 그리면 '0점' 과 구분이 안 된다.
 */
export function 게이지길이(score: number | null, 반지름: number): number | null {
  if (score == null) return null;
  const 갇힌점수 = Math.max(0, Math.min(100, score));
  return (갇힌점수 / 100) * Math.PI * 반지름;
}

/** 점수 반원 게이지 — 숫자 하나를 '어디쯤인가' 로 바꾼다 */
function 게이지({ score, grade, 받는중 }: {
  score: number | null; grade: string | null; 받는중?: boolean;
}) {
  const R = 56;
  const 둘레 = Math.PI * R;
  const 채움 = 게이지길이(score, R);
  return (
    <div className="relative flex-shrink-0" style={{ width: 140, height: 82 }}>
      <svg width="140" height="82" viewBox="0 0 140 82" aria-hidden>
        {/* 바탕 반원 */}
        <path d={`M 14 70 A ${R} ${R} 0 0 1 126 70`}
              fill="none" stroke="var(--bg-elevated)" strokeWidth="12" strokeLinecap="round" />
        {/* 점수만큼 */}
        {채움 != null && (
          <path d={`M 14 70 A ${R} ${R} 0 0 1 126 70`}
                fill="none" stroke={점수색값(score)} strokeWidth="12" strokeLinecap="round"
                strokeDasharray={`${채움} ${둘레}`}
                style={{ transition: "stroke-dasharray .5s ease" }} />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-end pb-1">
        {받는중 ? (
          <span className="h-9 w-16 rounded bg-bg-elevated animate-pulse"
                role="status" aria-label="불러오는 중" />
        ) : (
          /* 토큰에 없는 크기를 쓰면 안 된다. text-4xl 은 Tailwind 기본값
             (2.25rem = 31.5px)으로 새어 들어와, 이 앱에서 제일 큰 토큰
             (hero 26.2px)보다도 커진다 — 화면 하나에 그것보다 큰 글자가
             있을 이유가 없다. 게이지 안에 들어가는 숫자라 더 그렇다. */
          <span className="text-hero leading-none font-mono font-bold text-text-primary tabular-nums">
            {score ?? "—"}
          </span>
        )}
        {grade && !받는중 && (
          <span className={`text-lg leading-tight font-bold ${gradeColor(grade)}`}>{grade}</span>
        )}
      </div>
    </div>
  );
}

/** 순위·충분도·자본잠식 한두 줄 — 점수 하나만으로는 '그래서 시장에서 어디쯤인가' 를 모른다 */
export function 순위줄({ r }: { r: QuantRankInfo }) {
  const 위 = 상위글(r.rank_pct);
  const 무리 = r.universe?.label && r.universe?.n
    ? `${r.universe.label} ${r.universe.n.toLocaleString("ko-KR")}곳 중` : null;
  const 덮음 = r.coverage && r.coverage.total > 0 && r.coverage.used < r.coverage.total
    ? `지표 ${r.coverage.used}/${r.coverage.total}개로 냈어요` : null;
  if (!위 && !r.grade_note && !덮음 && !r.flags?.capital_impaired) return null;
  return (
    <div className="flex flex-col gap-1" data-testid="순위줄">
      {위 && (
        <div className="flex items-baseline gap-1.5 flex-wrap text-xs">
          <span className="px-1.5 py-0.5 rounded bg-accent-blue/15 text-accent-blue font-semibold">{위}</span>
          {무리 && <span className="text-text-muted">{무리}</span>}
        </div>
      )}
      {r.grade_note && <span className="text-2xs text-accent-yellow/90 break-keep">{r.grade_note}</span>}
      {/* 자본잠식은 '나쁘다' 이지 '내렸다' 가 아니다 — 오름·내림 색(빨강)이 아니라 warn */}
      {r.flags?.capital_impaired && (
        <span className="text-2xs text-warn break-keep">
          자본잠식이에요 — 자본이 0 이하라 ROE 는 빼고, PBR·부채비율은 최저점으로 매겼어요
        </span>
      )}
      {덮음 && <span className="text-2xs text-text-dim">{덮음}</span>}
    </div>
  );
}

/** 점수 막대 — 길이와 **색** 둘 다 점수를 따른다.
 *  바탕 줄은 카드와 다른 색이어야 '100 중 얼마' 가 보인다. 예전엔 bg-primary 라, 바탕이 같은 색인 칸(밝은 화면의
 *  팩터 칸, 두 화면의 세부 지표 칸)에서는 바탕 줄이 안 보여 채운 막대만 떠 있었다 */
function 막대({ score, 두껍게 }: { score: number | null; 두껍게?: boolean }) {
  return (
    <div className={`${두껍게 ? "h-2" : "h-1"} rounded-full bg-text-dim/20 overflow-hidden`} data-testid="점수막대">
      <div className="h-full rounded-full transition-all"
           style={{
             width: `${Math.max(0, Math.min(100, score ?? 0))}%`,
             background: 점수색값(score),
           }} />
    </div>
  );
}

export default function QuantScoreView({
  quantScore, 받는중, 모으는중, 설정버튼, 설정패널, 오류, 다시,
}: {
  quantScore: QuantScoreResult | undefined;
  받는중: boolean;
  /** 일부 지표를 아직 모으는 중 — 점수가 바뀔 수 있다 */
  모으는중: boolean;
  설정버튼: React.ReactNode;
  설정패널: React.ReactNode;
  /** 점수를 못 받았을 때의 error(useQuery) — 점수가 없으면 '못 불러왔다' 와 다시 시도를 보인다 */
  오류?: unknown;
  /** 다시 묻기(refetch) */
  다시?: () => void;
}) {
  const 기다림 = 받는중 || 모으는중;
  const factors = quantScore?.factors ?? [];
  const { 강점, 약점 } = 강점약점(factors);

  /* 못 받았는데 점수도 없으면 — 예전엔 게이지가 '—' 인 채 빈 칸 다섯으로 남아, 이 종목은 점수를 못 내는 줄
     알았다. 실제로는 서버가 자다 깨는 중이라 한 번 더 누르면 되는 일이 대부분이다. 기준 수정은 그대로 둔다 —
     기준을 바꾸면 다시 묻는다 */
  if (오류 && !quantScore) {
    return (
      <Card className="flex flex-col gap-2">
        <div className="flex items-start justify-between gap-2">
          <h2 className="text-sm font-semibold text-text-secondary">퀀트 점수</h2>
          {설정버튼}
        </div>
        {설정패널}
        <못불러옴 사유={오류} 다시={다시} />
      </Card>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <Card className="flex flex-col gap-4">
        <div className="flex items-start gap-4 flex-wrap">
          <게이지 score={기다림 ? null : quantScore?.total_score ?? null}
                 grade={quantScore?.grade ?? null} 받는중={기다림} />

          <div className="flex flex-col gap-2 flex-1 min-w-[180px]">
            <div className="flex items-start justify-between gap-2">
              {/* 탭 안의 제목 — 화면 읽기가 제목으로 건너뛸 수 있게(예전엔 그냥 글자였다) */}
              <h2 className="text-sm font-semibold text-text-secondary">퀀트 점수</h2>
              {설정버튼}
            </div>

            {/* ── 강점·약점 ──
                다섯 칸을 눈으로 훑어 제일 높은 것과 낮은 것을 찾는 일은
                화면이 해야 한다. 사람이 매번 하면 그게 곧 안 보는 이유다.
                칩은 파랑·주황 옅은 바탕에 같은 색 글자(퀀트 색, index.css --score-*) — 초록·빨강이면 빨강=오름
                설정에서 약점이 '오름' 으로 읽혔다 */}
            {!기다림 && 강점 && 약점 && (
              <div className="flex flex-col gap-1" data-testid="강점약점">
                <div className="flex items-center gap-1.5 text-xs">
                  <span className="px-1.5 py-0.5 rounded bg-score-hi/15 text-score-hi-ink font-semibold">강점</span>
                  <span className="text-text-secondary">{강점.label}</span>
                  <span className={`font-mono font-bold ${scoreColor(강점.score)}`}>{강점.score}</span>
                </div>
                <div className="flex items-center gap-1.5 text-xs">
                  <span className="px-1.5 py-0.5 rounded bg-score-lo/15 text-score-lo-ink font-semibold">약점</span>
                  <span className="text-text-secondary">{약점.label}</span>
                  <span className={`font-mono font-bold ${scoreColor(약점.score)}`}>{약점.score}</span>
                </div>
              </div>
            )}
            {기다림 && (
              <div className="flex flex-col gap-1.5">
                <span className="h-3 w-32 rounded bg-bg-elevated animate-pulse" />
                <span className="h-3 w-28 rounded bg-bg-elevated animate-pulse" />
              </div>
            )}
            {모으는중 && (
              <span className="text-2xs text-text-muted">일부 지표를 모으는 중이라 점수가 바뀔 수 있어요</span>
            )}
            {!기다림 && quantScore && <순위줄 r={quantScore} />}
          </div>
        </div>

        {설정패널}

        {/* ── 팩터 ──
            막대가 늘 파랑이었다. 20점과 90점이 같은 색이면 색이 아무
            말도 안 한다 — 바로 옆 숫자는 색이 갈리는데 막대만 안 갈려서
            같은 값을 두 규칙으로 칠하고 있었다 */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
          {기다림 && factors.length === 0
            ? Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="flex flex-col gap-2 p-3 rounded-xl border border-border bg-bg-elevated">
                  <span className="h-3 w-12 rounded bg-bg-primary animate-pulse" />
                  <span className="h-5 w-8 rounded bg-bg-primary animate-pulse" />
                  <span className="h-2 rounded bg-bg-primary animate-pulse" />
                </div>
              ))
            : factors.map((f) => (
                <div key={f.key} className="flex flex-col gap-1.5 p-3 rounded-xl border border-border bg-bg-elevated">
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-sm font-semibold text-text-secondary truncate">{f.label}</span>
                    <span className="text-2xs text-text-dim shrink-0">{f.weight}%</span>
                  </div>
                  <span className={`text-xl leading-none font-mono font-bold tabular-nums ${scoreColor(f.score)}`}>
                    {기다림 ? "—" : f.score ?? "—"}
                  </span>
                  <막대 score={기다림 ? null : f.score} 두껍게 />
                  {/* 지표 몇 개로 냈나 — 하나로 낸 팩터 점수는 덜 믿을 만하다 */}
                  {!기다림 && f.used != null && f.total != null && f.used < f.total && (
                    <span className="text-2xs text-text-dim">지표 {f.used}/{f.total}개</span>
                  )}
                </div>
              ))}
        </div>
      </Card>

      <Card className="flex flex-col gap-4">
        <SectionTitle>세부 지표</SectionTitle>
        {factors.map((f) => (
          <div key={f.key} className="flex flex-col gap-2">
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold text-text-secondary">{f.label}</span>
              <span className={`text-xs font-mono font-bold ${scoreColor(f.score)}`}>{f.score ?? "—"}</span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {f.metrics.map((mt) => (
                /* 값이 없는 칸은 흐리게. 있는 것과 같은 무게로 그리면
                   눈이 없는 값에도 똑같이 머문다 */
                <div key={mt.key}
                     className={`flex flex-col gap-1 p-2.5 rounded-lg border bg-bg-primary ${
                       mt.value == null ? "border-border/40 opacity-50" : "border-border/60"}`}>
                  <span className="text-2xs text-text-muted truncate" title={mt.label}>{mt.label}</span>
                  <span className="text-base font-mono text-text-primary tabular-nums truncate">
                    {mt.value != null ? 지표글(mt.value, mt.unit) : "—"}
                  </span>
                  {/* 숫자만 있으면 어느 지표가 발목을 잡는지 안 보인다 */}
                  <막대 score={mt.score} />
                  <span className={`text-2xs font-mono ${scoreColor(mt.score)}`}>
                    {mt.score != null ? `${mt.score}점` : mt.basis?.type === "excluded" ? "뺐어요" : "데이터 없음"}
                  </span>
                  {/* 무엇과 견줘 매겼나 — 같은 80점이라도 '기술 업종 812곳 중' 인지 '고정 기준' 인지에 따라 뜻이 다르다 */}
                  {기준글(mt.basis) && (
                    <span className="text-2xs text-text-dim truncate" title={기준글(mt.basis) ?? undefined}>
                      {기준글(mt.basis)}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        ))}
        {/* 예전 문구('업종 구분 없는 일반적인 기준 구간')는 실제와 달랐다 — 서버는 백분위로 매기고 있었다 */}
        <p className="text-2xs text-text-muted leading-relaxed pt-1">
          지표 점수는 같은 시장 전 종목 가운데 몇 % 위인지예요. PER·ROE·부채비율처럼 업종마다 보통 수준이 다른 지표는
          같은 업종 안에서 견줘요. 전 종목 자료가 모자란 지표는 고정 기준으로 매기고, 적자·자본잠식처럼 비율이 뜻을
          잃으면 최저점이에요. 은행·보험 같은 금융업은 부채비율을 안 봐요. 등급은 종합 점수의 시장 안 순위예요(S 상위
          5%·A 20%·B 50%·C 80%·D 95%·F 그 아래) — 전 종목도 같은 지표·가중치로 매겨 견줘요. 데이터가 없는 지표는 빼고
          그 몫을 나머지에 나눠요. 참고용 점수이며 투자 조언이 아니에요.
        </p>
      </Card>
    </div>
  );
}
