/** 글 고치기 창 — 글쓰기와 같은 칸(제목·본문·사진·투표·종목 태그)을 지금 글로 채워 연다. 어느 화면에서든 그 자리에서 고친다. */
import { useId, useLayoutEffect, useRef, useState } from "react";
import { communityApi } from "@/api/stocks";
import { Modal } from "@/components/ui";
import ModalFooter from "@/components/ui/ModalFooter";
import { BODY_MAX, TITLE_MAX } from "@/constants/community";
import { use사진들 } from "@/hooks/community/usePhotos";
import { use투표 } from "@/hooks/community/usePoll";
import { use종목태그, type 종목태그 } from "@/hooks/community/useStockTags";
import { 요청실패말 } from "@/utils/errors";
import type { 글자료 } from "../types";
import { 붙인사진 } from "../write/PhotoFields";
import { 투표칸 } from "../write/PollFields";
import { 태그상자 } from "../write/TagFields";
import { 글도구들 } from "../write/WriteToolbar";

export default function 글고치기창({ 글, 닫기, 고쳤다 }: {
  글: 글자료;
  닫기: () => void;
  /** 서버가 돌려준 고친 글 — 목록과 같은 모양이다 */
  고쳤다: (새글: 글자료) => void;
}) {
  const 제목id = useId();
  const [제목, set제목] = useState(글.title ?? "");
  const [본문, set본문] = useState(글.body ?? "");
  const 사진 = use사진들(글.images);
  const 투표 = use투표();
  const 태그 = use종목태그((글.tags ?? []).map(({ symbol, market, name }): 종목태그 => ({ symbol, market, name: name ?? undefined })));
  const [태그열림, set태그열림] = useState(false);
  const [저장중, set저장중] = useState(false);
  const [못한까닭, set못한까닭] = useState("");
  const 본문칸 = useRef<HTMLTextAreaElement>(null);

  /* 본문 칸은 글 길이만큼 */
  useLayoutEffect(() => {
    const el = 본문칸.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [본문]);

  const 저장 = async () => {
    set저장중(true);
    set못한까닭("");
    try {
      고쳤다(await communityApi.updatePost(글.market, 글.symbol, 글.id, 제목.trim(), 본문.trim(), 태그.태그들,
        글.poll ? undefined : 투표.보낼것 ?? undefined, 사진.사진들));
    } catch (e) {
      set못한까닭(요청실패말(e, "고친 글을 저장하지 못했어요. 잠시 뒤 다시 해 주세요"));
      set저장중(false);
    }
  };

  return (
    /* 바깥을 눌러도 닫히지 않는다 — 고치던 글이 사라진다. 취소로만 닫는다 */
    <Modal maxWidth="max-w-lg">
      <div role="dialog" aria-modal="true" aria-labelledby={제목id} className="flex flex-col max-h-[85dvh]">
        <h2 id={제목id} className="px-4 py-3.5 text-sm font-bold text-text-primary border-b border-border">글 고치기</h2>
        <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain p-4 flex flex-col gap-3">
          <input value={제목} onChange={(e) => set제목(e.target.value)} aria-label="제목 고치기" placeholder="제목 (선택)" maxLength={TITLE_MAX}
            className="w-full bg-transparent text-base font-semibold text-text-primary placeholder:text-text-dim focus:outline-none" />
          <textarea ref={본문칸} value={본문} onChange={(e) => set본문(e.target.value)} aria-label="내용 고치기" placeholder="내용" maxLength={BODY_MAX}
            className="w-full shrink-0 bg-transparent text-sm text-text-primary placeholder:text-text-dim resize-none focus:outline-none leading-relaxed min-h-[6rem]" />
          <붙인사진 사진={사진} />
          {/* 투표 — 이미 붙어 있으면 못 바꾼다(고른 사람들이 있다) */}
          {글.poll ? <p className="text-2xs text-text-dim">투표는 고칠 수 없어요 — {글.poll.question}</p>
            : 투표.열림 && <투표칸 투표={투표} />}
          {태그열림 && <태그상자 태그={태그} 닫기={() => set태그열림(false)} />}
          {못한까닭 && <p role="alert" className="text-xs text-accent-red">{못한까닭}</p>}
        </div>
        <div className="px-3 py-1.5 border-t border-border flex">
          <글도구들 작게 사진={사진} 사진결과={(까닭) => set못한까닭(까닭 ?? "")} 글자수={본문.length}
            투표={글.poll ? undefined : { 켜짐: 투표.열림, 누르면: () => 투표.set열림((v) => !v) }}
            태그={{ 켜짐: 태그열림 || 태그.태그들.length > 0, 누르면: () => set태그열림((v) => !v) }} />
        </div>
        <ModalFooter onCancel={닫기} onConfirm={저장} 진행중={저장중} 확인가능={!!본문.trim() && !사진.줄이는중}
          확인글={저장중 ? "저장 중..." : "저장"} />
      </div>
    </Modal>
  );
}
