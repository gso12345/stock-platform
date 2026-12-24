/** 글 고치기 — 글쓰기와 같은 칸(제목·본문·사진·투표·종목 태그). 여는 때의 글로 채워 시작한다. */
import { useEffect, useRef, useState } from "react";
import { BarChart2, Hash, Image as ImageIcon, Send, X } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { BODY_MAX, TITLE_MAX } from "@/constants/community";
import type { use알림 } from "@/hooks/useDialogs";
import { compressImage } from "@/utils/image";
import type { 글자료 } from "../types";
import { use투표 } from "@/hooks/community/usePoll";
import { use종목태그 } from "@/hooks/community/useStockTags";
import { 투표칸 } from "../write/PollFields";
import { 태그상자 } from "../write/TagFields";

export type 고친글 = Pick<글자료, "title" | "body" | "image" | "tags" | "poll">;

export function 글고치기({ 글, 닫기, 고쳤다, 보이기 }: {
  글: 글자료;
  닫기: () => void;
  고쳤다: (바뀐것: 고친글) => void;
  보이기: ReturnType<typeof use알림>["보이기"];
}) {
  const [editTitle, setEditTitle] = useState(글.title ?? "");
  const [editBody, setEditBody] = useState(글.body ?? "");
  const 투표 = use투표();
  const 태그 = use종목태그(글.tags ?? []);
  const [태그열림, set태그열림] = useState(false);
  const [editImage, setEditImage] = useState(글.image ?? "");
  const [savingEdit, setSavingEdit] = useState(false);
  const editBodyRef = useRef<HTMLTextAreaElement>(null);
  const editFileInputRef = useRef<HTMLInputElement>(null);

  /* 열자마자 본문 칸을 글 길이만큼 */
  useEffect(() => {
    if (!editBodyRef.current) return;
    editBodyRef.current.style.height = "auto";
    editBodyRef.current.style.height = editBodyRef.current.scrollHeight + "px";
  }, []);

  const saveEdit = async () => {
    if (savingEdit) return;
    setSavingEdit(true);
    try {
      const newPoll = 글.poll ? undefined : 투표.보낼것 ?? undefined;
      await communityApi.updatePost(글.market, 글.symbol, 글.id, editTitle, editBody, 태그.태그들, newPoll, editImage);
      const updatedPoll = newPoll
        ? { question: newPoll.question, options: newPoll.options, counts: newPoll.options.map(() => 0), total: 0, my_vote: null }
        : 글.poll;
      고쳤다({ title: editTitle, body: editBody, image: editImage, tags: 태그.태그들, poll: updatedPoll });
    } catch {
      보이기("고친 글을 저장하지 못했어요", "error");
    } finally {
      setSavingEdit(false);
    }
  };

  return (
    <div className="bg-bg-elevated border border-accent-blue/30 rounded-2xl p-4 flex flex-col gap-3">
      <input ref={editFileInputRef} type="file" accept="image/*" className="hidden"
        onChange={async e => {
          const file = e.target.files?.[0];
          if (!file) return;
          try { setEditImage(await compressImage(file)); }
          catch (err) { 보이기(err instanceof Error ? err.message : "사진을 붙이지 못했어요", "error"); }
          e.target.value = "";
        }} />
      {/* 제목 + 본문 */}
      <input value={editTitle} onChange={e => setEditTitle(e.target.value)} aria-label="제목 고치기"
        placeholder="제목 (선택사항)" maxLength={TITLE_MAX}
        className="w-full bg-transparent border-none text-sm font-semibold text-text-primary placeholder:text-text-dim focus:outline-none" />
      <div className="h-px bg-border/50" />
      <textarea ref={editBodyRef} value={editBody} aria-label="내용 고치기"
        onChange={e => { setEditBody(e.target.value); const el = e.target; el.style.height = "auto"; el.style.height = el.scrollHeight + "px"; }}
        placeholder="의견을 입력하세요..." maxLength={BODY_MAX}
        className="w-full bg-transparent border-none text-sm text-text-primary placeholder:text-text-dim resize-none focus:outline-none leading-relaxed"
        style={{ minHeight: "5rem" }} />

      {/* 이미지 미리보기 */}
      {editImage && (
        <div className="relative w-full">
          <img src={editImage} alt="미리보기" className="w-full max-h-48 object-cover rounded-xl" />
          <button aria-label="첨부 이미지 지우기" onClick={() => setEditImage("")}
            className="absolute top-1.5 right-1.5 p-1 rounded-full bg-black/60 text-white hover:bg-black/80 transition-colors">
            <X size={13} />
          </button>
        </div>
      )}

      {/* 투표 — 기존 있으면 읽기전용, 없으면 추가 가능 */}
      {글.poll ? (
        <div className="bg-bg-card rounded-xl p-3 border border-border/50">
          <p className="text-xs text-text-dim mb-1.5">투표 (수정 불가)</p>
          <p className="text-xs font-semibold text-text-primary mb-2">{글.poll.question}</p>
          <div className="flex flex-col gap-1">
            {글.poll.options.map((opt: string, i: number) => (
              <div key={i} className="text-xs px-2.5 py-1.5 bg-bg-elevated rounded-lg text-text-secondary">{opt}</div>
            ))}
          </div>
        </div>
      ) : 투표.열림 && <투표칸 투표={투표} 바탕="흰판" />}

      {태그열림 && <태그상자 태그={태그} 닫기={() => set태그열림(false)} 바탕="흰판" />}

      {/* 툴바 */}
      <div className="flex items-center justify-between pt-1 border-t border-border/50">
        <div className="flex items-center gap-1">
          <button onClick={() => editFileInputRef.current?.click()} title="사진 첨부" aria-label="사진 첨부"
            className={`p-1.5 rounded-lg transition-all ${editImage ? "text-accent-blue bg-accent-blue/10" : "text-text-dim hover:text-text-primary hover:bg-bg-elevated"}`}>
            <ImageIcon size={14} />
          </button>
          {!글.poll && (
            <button onClick={() => 투표.set열림(v => !v)} title="투표 만들기" aria-label="투표 만들기"
              className={`p-1.5 rounded-lg transition-all ${투표.열림 ? "text-accent-blue bg-accent-blue/10" : "text-text-dim hover:text-text-primary hover:bg-bg-elevated"}`}>
              <BarChart2 size={14} />
            </button>
          )}
          <button onClick={() => set태그열림(v => !v)} title="종목 태그" aria-label="종목 태그"
            className={`p-1.5 rounded-lg transition-all ${(태그열림 || 태그.태그들.length > 0) ? "text-accent-blue bg-accent-blue/10" : "text-text-dim hover:text-text-primary hover:bg-bg-elevated"}`}>
            <Hash size={14} />
          </button>
          <span className="text-2xs text-text-dim ml-1">{editBody.length}/{BODY_MAX}</span>
        </div>
        <div className="flex gap-2">
          <button onClick={닫기}
            className="px-3 py-1.5 rounded-xl text-xs text-text-dim hover:text-text-primary border border-border hover:bg-bg-elevated transition-colors">취소</button>
          <button onClick={saveEdit} disabled={savingEdit}
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue/90 disabled:opacity-50 transition-all">
            <Send size={13} />{savingEdit ? "저장 중..." : "저장"}
          </button>
        </div>
      </div>
    </div>
  );
}
