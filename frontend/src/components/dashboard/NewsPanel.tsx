/** 대시보드의 뉴스 칸. */
import { useState, useCallback, useMemo, memo } from "react";
import { 고른칩, RowSkeleton } from "@/components/ui";
import { safeExternalUrl } from "@/utils/url";
import { 같은기사빼기, 기사열쇠 } from "@/utils/news";
import { Newspaper, ExternalLink } from "lucide-react";
import { fmtNewsDateTime } from "@/utils/formatters";

/* ── 뉴스 패널 ───────────────────────────────────────────── */
const NEWS_INITIAL = 10;

/** 기사 사진 한 칸.
 *
 *  주소가 살아 있는지는 받아 보기 전에는 알 수 없다. 서버는 주소가
 *  있는지까지만 볼 수 있고, 그 주소가 실제로 그림을 주는지는 브라우저가
 *  받아 봐야 안다. 언론사가 사진을 치우거나 핫링크를 막으면 주소는
 *  멀쩡한데 그림만 안 온다.
 *
 *  그래서 안 되는 것을 여기서 위로 알린다(onFail). 목록 쪽이 그 기사를
 *  통째로 뺀다 — "이미지 있는 기사만" 이라는 약속을 화면에서 끝까지
 *  지키려면 이 방법뿐이다. 대체 아이콘을 그려 두는 것으로는 부족했다.
 *  사용자에게는 그것도 '이미지가 안 나오는 기사' 로 보인다. */
export function 뉴스썸네일({ src, onFail }: { src?: string; onFail?: () => void }) {
  const [깨짐, set깨짐] = useState(false);
  const 자리 = "w-14 h-14 rounded-lg flex-shrink-0 bg-bg-elevated";
  if (!src || 깨짐) {
    /* 목록에서 빠지기 전 한 프레임 동안만 보이는 자리다. 자리를 지켜서
       그 순간에도 줄이 들쭉날쭉해 보이지 않게 한다. */
    return (
      <div className={`${자리} flex items-center justify-center`}>
        <Newspaper size={16} className="text-text-muted" />
      </div>
    );
  }
  return (
    <img
      src={src}
      alt=""
      loading="lazy"
      decoding="async"
      width={56}
      height={56}
      referrerPolicy="no-referrer"
      className={`${자리} object-cover`}
      onError={() => { set깨짐(true); onFail?.(); }}
    />
  );
}

export const NewsPanel = memo(function NewsPanel({
  news, sort, onSortChange, loading = false,
}: {
  news: any[];
  sort: "latest" | "popular";
  onSortChange: (s: "latest" | "popular") => void;
  /** 처음 받는 중 — 예전엔 받는 동안에도 '표시할 뉴스가 없어요' 가 떴다 */
  loading?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);

  /* 그림을 못 받은 기사 주소. 서버는 '주소가 있는지' 까지만 볼 수 있어서,
     실제로 안 뜨는 것은 브라우저가 받아 봐야 안다. 한 번 실패한 것은
     여기 담아 두고 목록에서 뺀다 — 그래야 "이미지 있는 기사만" 이
     화면에서도 지켜진다. */
  const [사진없음, set사진없음] = useState<Set<string>>(new Set());
  const 사진깨짐 = useCallback((키: string) => {
    set사진없음((이전) => (이전.has(키) ? 이전 : new Set(이전).add(키)));
  }, []);

  // 정렬은 서버가 처리한다 — 인기도 점수는 내부 계산값이라 응답에 실리지 않는다.
  // 같은 기사가 두 번 오면 하나만 — 겹친 이름표(key)가 국내·해외를 오갈 때 앞 목록의 기사를 남겼다(utils/news)
  // 사진 있는 기사만 — 단 사진 있는 기사가 하나도 없으면 서버가 일부러 글만 있는 기사를 보낸다(빈 화면은 고장으로
  // 보인다, dashboard._news_tab). 예전엔 화면이 그것까지 버려 머리에 '15건', 본문에 '표시할 뉴스가 없어요' 였다(점검)
  const 사진있음 = useMemo(() => news.some((a: any) => a?.image), [news]);
  const sorted = useMemo(
    () => 같은기사빼기(news).filter((a: any) => (!사진있음 || a?.image) && !사진없음.has(a.link || a.title)),
    [news, 사진있음, 사진없음],
  );

  const shown = expanded ? sorted : sorted.slice(0, NEWS_INITIAL);
  const remaining = sorted.length - NEWS_INITIAL;

  /* 정렬 단추는 목록이 비어도 둔다 — 예전엔 빈 목록 쪽에 단추가 없어, 인기순을 누른 뒤 그 목록이 비면 최신순으로
     돌아갈 길이 없었다(점검). 고른 것을 소리로도 알린다(aria-pressed — 고른칩) */
  const 정렬줄 = (
    <div className="flex items-center gap-1 p-0.5 mb-1">
      {(["latest", "popular"] as const).map((s) => (
        <고른칩 key={s} 고름={sort === s} onClick={() => onSortChange(s)} 작게>
          {s === "latest" ? "최신순" : "인기순"}
        </고른칩>
      ))}
      {sorted.length > 0 && <span className="ml-auto text-2xs text-text-muted num">{sorted.length}건</span>}
    </div>
  );

  /* 빈 상태 모양을 다른 화면과 맞춘다. 예전에는 '뉴스 로딩 중...' 한 줄이라
     로딩인지 정말 없는 건지 구분이 안 됐다 */
  if (!sorted.length) {
    return (
      <div className="flex flex-col">
        {정렬줄}
        {loading ? (
          <div className="py-2"><RowSkeleton rows={5} /></div>
        ) : (
          <div className="flex flex-col items-center justify-center gap-2 py-10 text-center">
            <Newspaper size={24} className="text-text-muted/40" />
            <p className="text-text-secondary text-sm">표시할 뉴스가 없어요</p>
            <p className="text-text-muted text-xs">잠시 후 다시 확인해 주세요</p>
          </div>
        )}
      </div>
    );
  }
  return (
    <div className="flex flex-col">
      {정렬줄}
      {shown.map((item: any) => (
        <a key={기사열쇠(item)} href={safeExternalUrl(item.link)} target="_blank" rel="noopener noreferrer nofollow"
          className="flex items-start gap-2.5 py-2.5 px-1 border-b border-border/40 hover:bg-bg-hover transition-colors group">
          <뉴스썸네일 src={safeExternalUrl(item.image)}
            onFail={() => 사진깨짐(item.link || item.title)} />
          <div className="flex-1 min-w-0 flex flex-col gap-0.5">
            <div className="flex items-start gap-2">
              <span className="flex-1 text-xs text-text-primary group-hover:text-accent-blue transition-colors line-clamp-2 leading-relaxed">
                {item.title}
              </span>
              <ExternalLink size={11} className="text-text-muted mt-0.5 flex-shrink-0 opacity-0 group-hover:opacity-100 transition-opacity" />
            </div>
            <div className="flex items-center gap-2 text-2xs text-text-muted">
              <span className="font-medium text-text-secondary">{item.source}</span>
              {item.published && <><span>·</span><span>{fmtNewsDateTime(item.published)}</span></>}
            </div>
          </div>
        </a>
      ))}
      {remaining > 0 && (
        <button onClick={() => setExpanded(!expanded)}
          className="py-2 text-2xs text-accent-blue hover:underline transition-colors text-center">
          {expanded ? "접기 ▲" : `더보기 ${remaining}건 ▼`}
        </button>
      )}
    </div>
  );
});
