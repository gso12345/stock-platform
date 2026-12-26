/**
 * 많이 고른 종목 — 대가 여럿이 함께 담은 종목과, 이번 분기에 여럿이 사고판 종목.
 *
 * 사용자: "모바일기준 많이 고른 종목을 볼려면 계속 내려야해서 불편해" → 대가 카드 27장 아래에 있던 것을 탭으로 뺐다.
 *         "순매수기준으로 몇명샀는지 궁금해 / 그종목에서 신규추가-축소매도해서 몇명인지" → 순매수 인원.
 *         "더보기하면 20위까지 나오도록 해줘" → 열 개를 먼저 보이고 '더 보기' 로 스무 개.
 *         "신규추가 축소매도도 다시 추가해줘(순매수 순매도는 계속 놔둔채)" → 산 사람만, 판 사람만 센 목록도 나란히.
 *
 * 순매수 인원 = 신규·추가한 사람 − 축소·매도한 사람. 서버가 회사마다 한 사람을 한 번만 세어 보낸다(구글 A·C 는 한 회사).
 *
 * 휴대폰은 칩으로 한 목록씩 — 여섯 칩을 세 칸 두 줄에 모두 보인다(옆으로 밀어야 나오면 '축소·매도' 가 있는지 모른다).
 * 가운데 칸이 산 쪽, 오른쪽 칸이 판 쪽이다. PC 는 그 자리 그대로 여섯 목록을 펼친다 — 한 목록의 너비가 휴대폰과 비슷해
 * 줄 모양이 같다. 폭 1280px 부터다 — 그보다 좁으면(태블릿 가로) 한 칸이 250px 남짓이라 '신규·추가·축소·매도' 줄이 꺾인다.
 */
import type { 고른목록들, 대가목록 } from "@/api/gurus";
import { ChipTabs } from "@/components/ui";
import { use보던것 } from "@/hooks/useViewState";
import { use넓은화면 } from "@/hooks/useWideScreen";
import { 분기이름, 섞인분기글 } from "./GuruCommon";
import 종목목록 from "./GuruPickList";

type 목록id = keyof 고른목록들;
const 목록들: { id: 목록id; label: string }[] = [
  { id: "held", label: "많이 담은" },
  { id: "bought", label: "순매수" },
  { id: "sold", label: "순매도" },
  { id: "fresh", label: "새로 크게 산" },
  { id: "added", label: "신규·추가" },
  { id: "cut", label: "축소·매도" },
];

export default function 많이고른종목({ data }: { data: 대가목록 }) {
  const 넓음 = use넓은화면(1280);
  const { 값, 상태, 고치기 } = use보던것<{ 펼친목록: 목록id[] }>();
  /* 예전 서버(배포가 엇갈린 몇 분)는 뒤의 세 목록을 보내지 않는다 — 없는 것은 감춘다 */
  const 있는목록 = 목록들.filter((x) => data.consensus[x.id]);
  const 고른것 = 있는목록.find((x) => x.id === 값.get("list"))?.id ?? "held";
  const 펼친 = 상태.펼친목록 ?? [];

  const 이름 = new Map(data.gurus.map((g) => [g.id, g.name]));
  const 센사람 = data.gurus.filter((g) => g.loaded && !g.stale);
  if (!센사람.length) return <p className="text-xs text-text-dim">아직 받은 공시가 없어요</p>;

  const 섞임 = 섞인분기글(센사람, data.basis_period);
  const 기준 = `${분기이름(data.basis_period)} 공시를 낸 ${센사람.length}명 기준${섞임 ? `(그중 ${섞임})` : ""}`;
  const 풀이 = [
    (넓음 || 고른것 !== "fresh") && "순매수 = 신규·추가 − 축소·매도",
    (넓음 ? !!data.consensus.fresh : 고른것 === "fresh") && "새로 크게 산 = 비중 1% 넘게 새로 담은 것",
  ].filter(Boolean);
  const 목록칸 = (id: 목록id) => (
    <종목목록 줄들={data.consensus[id] ?? []} 볼것={id} 이름={이름} 펼침={펼친.includes(id)}
      펼치기={(켬) => 고치기({}, { 펼친목록: 켬 ? [...펼친, id] : 펼친.filter((x) => x !== id) })} />
  );
  return (
    <div className="flex flex-col gap-3">
      {!넓음 && (
        <ChipTabs tabs={있는목록} active={고른것} onChange={(t) => 고치기({ list: t === "held" ? "" : t })} 칸수={3}
                  ariaLabel="많이 고른 종목 보기" idPrefix="대가-고른" />
      )}
      <p className="text-2xs text-text-dim break-keep">{[기준, ...풀이].join(" · ")}</p>
      {넓음 ? (
        <div className="grid grid-cols-3 gap-x-3 gap-y-5 items-start">
          {있는목록.map(({ id, label }) => (
            <section key={id} aria-labelledby={`대가-고른-${id}`} className="flex flex-col gap-2 min-w-0">
              <h2 id={`대가-고른-${id}`} className="text-sm font-bold text-text-primary">{label}</h2>
              {목록칸(id)}
            </section>
          ))}
        </div>
      ) : (
        <div role="tabpanel" id="대가-고른-panel" aria-labelledby={`대가-고른-tab-${고른것}`}>{목록칸(고른것)}</div>
      )}
    </div>
  );
}
