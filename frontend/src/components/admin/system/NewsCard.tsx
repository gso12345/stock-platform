/** 뉴스 수집 — 받은 기사 수, 지금 실패 중인 언론사와 그 까닭. */
import { Newspaper } from "lucide-react";
import { Card } from "./parts";
import type { Runtime } from "./types";

export function 뉴스수집({ d }: { d: Runtime }) {
  /* '최근 실패' 는 누적 실패 수(fail)가 아니라 연속 실패(streak)로 본다.
     예전에는 한참 전에 열 번 실패하고 그 뒤로 계속 성공한 곳도 "(10회)" 로
     남아서, 지금 멀쩡한 언론사가 목록에 계속 떠 있었다.
     ?? 로 적은 이유 — 서버가 아직 옛 버전이면 streak 이 안 온다.
     그때는 예전처럼 fail 로 보여 주고, 새 버전이 뜨면 저절로 정확해진다. */
  const 실패언론사 = d.health
    .filter((h) => h.name.startsWith("뉴스:") && (h.streak ?? h.fail) > 0)
    .sort((a, b) => (b.streak ?? b.fail) - (a.streak ?? a.fail));

  return (
    <Card icon={Newspaper} title="뉴스 수집">
      <div className="grid grid-cols-3 gap-2 text-center">
        {[
          { v: `${d.news.kr_cached.toLocaleString()}`, l: "국내 기사" },
          { v: `${d.news.us_cached.toLocaleString()}`, l: "미국 기사" },
          { v: `${d.news.kr_sources.length}/${d.news.kr_feeds}`, l: "수집된 언론사" },
        ].map((x) => (
          <div key={x.l} className="rounded-lg bg-bg-elevated py-2.5">
            <p className="text-base font-bold text-text-primary font-mono">{x.v}</p>
            <p className="text-2xs text-text-dim break-keep">{x.l}</p>
          </div>
        ))}
      </div>
      <p className="text-2xs text-text-dim break-keep">
        {/* batch 0 = 매 회차 살아 있는 곳을 전부. 0 으로 나누면 'Infinity분' 이 뜬다 */}
        {d.news.batch > 0
          ? <>회차당 {d.news.batch}곳씩 번갈아 가져옵니다 — 전체 한 바퀴에 약{" "}
              {Math.ceil(d.news.kr_feeds / d.news.batch) * 5}분</>
          : <>5분마다 모든 언론사를 한 번에 가져옵니다</>}
        {(d.news.resting?.length ?? 0) > 0 && (
          /* 계속 실패하는 곳은 칸을 거의 안 먹는다는 것을 적어 준다.
             안 적으면 '실패 중 36곳' 만 보고 서버가 매 회차 거기에
             시간을 쓰고 있다고 읽게 된다 */
          <> · 계속 실패한 {d.news.resting!.length}곳은 쉬는 중
            (회차당 {d.news.probe ?? 2}칸만 다시 시도)</>
        )}
      </p>
      {d.news.kr_sources.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {d.news.kr_sources.map((s) => (
            <span key={s} className="px-1.5 py-0.5 rounded bg-bg-elevated text-2xs text-text-muted break-keep">{s}</span>
          ))}
        </div>
      )}
      {실패언론사.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-2xs font-semibold text-accent-red">지금 실패 중인 언론사</p>
          {/* 이유를 칩 옆에 그대로 적는다.
              예전에는 title 툴팁에만 있어서 마우스를 올려야 보였고,
              휴대폰에서는 아예 볼 방법이 없었다. 무엇이 문제인지가
              이 목록의 존재 이유인데 그게 가려져 있었다. */}
          {/* 한 줄에 언론사 하나. 예전에는 flex-wrap 이라 이유가 다음
              줄로 넘어갔고, 넘어간 이유가 아래 언론사 것처럼 보였다.
              이유를 보여 주는 게 이 목록의 존재 이유인데 그게 어느
              언론사 것인지 헷갈리면 없는 것만 못하다. */}
          <div className="flex flex-col gap-1">
            {실패언론사.map((h) => {
              const 이름 = h.name.replace("뉴스:", "");
              const 쉬는중 = d.news.resting?.includes(이름);
              return (
                <div key={h.name} className="flex flex-col gap-0.5 pl-2 border-l-2 border-accent-red/30">
                  <div className="flex items-center gap-1 flex-wrap">
                    <span className="text-2xs font-semibold text-accent-red break-keep">{이름}</span>
                    <span className="text-2xs text-text-dim">{h.streak ?? h.fail}회 연속</span>
                    {쉬는중 && (
                      <span className="px-1 rounded bg-bg-elevated text-2xs text-text-muted">쉬는 중</span>
                    )}
                  </div>
                  {h.last_error && (
                    <span className="text-2xs text-text-dim break-keep">{h.last_error}</span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </Card>
  );
}
