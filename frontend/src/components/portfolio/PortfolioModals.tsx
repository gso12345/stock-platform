import { useState, useEffect, useRef } from "react";
import { Modal, 칩탭모양 } from "@/components/ui";
import { Plus, Pencil, Trash2, X, Check, AlertTriangle } from "lucide-react";
import type { PortfolioMeta } from "@/types/portfolio";
import { ReorderableList } from "@/components/common/ReorderableList";

/* 현금 추가/수정 창은 없앴다.
   담는 사람에게는 '종목을 넣는 일' 과 '현금을 넣는 일' 이 같은 일인데
   버튼이 둘로 나뉘어 있었다 — 현금 버튼을 못 찾아 종목 검색창에
   '현금' 을 쳐 보는 일이 생긴다. 위 PortfolioModal 이 종류(주식·ETF /
   현금)를 고르는 줄 하나로 둘 다 받는다. */

/* ── 삭제 확인 모달 (종목/포트폴리오 공용 — 디자인 통일) ──────────── */
export function ConfirmDeleteModal({
  title, description, onClose, onConfirm, isDeleting,
}: {
  title: string; description: React.ReactNode; onClose: () => void; onConfirm: () => void; isDeleting?: boolean;
}) {
  return (
    <Modal maxWidth="max-w-sm">
      <div className="p-5 flex flex-col gap-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-full bg-accent-red/10 flex items-center justify-center flex-shrink-0">
            <AlertTriangle size={16} className="text-accent-red" />
          </div>
          <h3 className="text-sm font-bold text-text-primary">{title}</h3>
        </div>
        <p className="text-xs text-text-muted leading-relaxed">{description}</p>
        <div className="flex gap-2 pt-1">
          <button
            onClick={onClose}
            disabled={isDeleting}
            className="flex-1 py-2 rounded-xl border border-border text-text-muted text-sm hover:border-accent-blue hover:text-text-primary transition-all disabled:opacity-40"
          >취소</button>
          <button
            onClick={onConfirm}
            disabled={isDeleting}
            className="flex-1 py-2 rounded-xl bg-accent-red text-white text-sm font-semibold hover:bg-accent-red transition-colors disabled:opacity-40"
          >{isDeleting ? "삭제 중..." : "삭제"}</button>
        </div>
      </div>
    </Modal>
  );
}

/* ── 포트폴리오 선택 탭 ──────────────────────────────────── */
export function PortfolioPill({
  portfolio, active, onSelect,
  draggable, isDragging, isDropTarget,
  onDragStart, onDragOver, onDrop, onTouchStart, onTouchMove, onTouchEnd,
}: {
  portfolio: PortfolioMeta; active: boolean;
  onSelect: () => void;
  draggable?: boolean; isDragging?: boolean; isDropTarget?: boolean;
  onDragStart?: () => void; onDragOver?: (e: React.DragEvent) => void; onDrop?: () => void;
  onTouchStart?: (e: React.TouchEvent) => void; onTouchMove?: (e: React.TouchEvent) => void; onTouchEnd?: () => void;
}) {
  /* 옆의 '전체' 는 <button> 인데 이것만 <div> 였다. 그래서 키보드로는
     포트폴리오를 아예 고를 수 없었고(탭 이동이 안 닿는다), 이름으로
     버튼을 찾는 검사도 이 탭을 집지 못해 보유목록 표의 '포트폴리오'
     칸과 헷갈렸다. 끌어서 순서 바꾸기는 button 에서도 그대로 된다. */
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={active}
      data-portfolio-id={portfolio.id}
      draggable={draggable}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDrop={onDrop}
      onTouchStart={onTouchStart}
      onTouchMove={onTouchMove}
      onTouchEnd={onTouchEnd}
      title={draggable ? "길게 눌러서 드래그하면 포트폴리오 순서를 바꿀 수 있어요" : undefined}
      style={{ touchAction: isDragging ? "none" : "auto" }}
      /* 칩 모양 — 위의 화면 탭(내 자산 | 관심종목)보다 한 단계 아래(관심종목 폴더·공모주 증권사 칩과 같은 모양) */
      className={`group cursor-pointer ${칩탭모양(active)} ${isDragging ? "opacity-40" : ""} ${isDropTarget ? "ring-1 ring-accent-blue ring-inset" : ""}`}
    >
      <span>{portfolio.name}</span>
      <span className="num text-2xs opacity-70">{portfolio.count ?? 0}</span>
    </button>
  );
}

export function AddPortfolioButton({ onAdd }: { onAdd: (name: string) => void }) {
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!adding) return;
    const t = setTimeout(() => inputRef.current?.focus(), 30);
    return () => clearTimeout(t);
  }, [adding]);

  const commit = () => {
    const trimmed = name.trim();
    if (trimmed) onAdd(trimmed);
    setName("");
    setAdding(false);
  };

  if (adding) {
    return (
      <div className="flex items-center gap-1 px-2 py-1.5 rounded-lg border border-accent-blue bg-bg-elevated flex-shrink-0">
        <input
          ref={inputRef}
          className="bg-transparent text-xs font-semibold text-text-primary focus:outline-none w-28"
          placeholder="포트폴리오 이름"
          value={name}
          maxLength={100}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit();
            if (e.key === "Escape") { setName(""); setAdding(false); }
          }}
        />
        <button aria-label="확인" onClick={commit} className="p-0.5 text-accent-blue hover:text-accent-blue"><Check size={13} /></button>
      </div>
    );
  }

  return (
    <button
      onClick={() => setAdding(true)}
      className="flex items-center gap-1 px-3 py-1.5 rounded-lg border border-dashed border-border text-text-muted hover:text-accent-blue hover:border-accent-blue/40 text-xs font-semibold transition-colors flex-shrink-0"
    >
      <Plus size={13} /> 포트폴리오
    </button>
  );
}

/* ── 포트폴리오 관리 팝업 ── */
export function PortfolioManagerModal({
  portfolios, onClose, onRename, onDelete, onReorder, onAdd, excludedIds, onToggleInclude,
}: {
  portfolios: PortfolioMeta[];
  onClose: () => void;
  onRename: (id: number, name: string) => void;
  onDelete: (pf: PortfolioMeta) => void;
  onReorder: (order: number[]) => void;
  onAdd: (name: string) => void;
  /** '전체' 에서 빼 둔 포트폴리오 — 예전에는 내 자산 머리의 '포트폴리오 선택(n/n)' 이 따로 맡았다.
   *  같은 포트폴리오를 고르는 단추가 셋(탭·선택·관리)이라 이 창 하나로 모았다 */
  excludedIds?: Set<number>;
  onToggleInclude?: (id: number) => void;
}) {
  const [local, setLocal] = useState(portfolios);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [addingNew, setAddingNew] = useState(false);
  const [newName, setNewName] = useState("");
  useEffect(() => { setLocal(portfolios); }, [portfolios]);
  /* 둘 이상일 때만 고른다 — 하나뿐이면 '전체' 가 곧 그것이다 */
  const 고르기 = !!excludedIds && !!onToggleInclude && portfolios.length > 1;

  const commitRename = (id: number) => {
    const trimmed = editName.trim();
    if (trimmed) onRename(id, trimmed);
    setEditingId(null);
  };

  const commitAdd = () => {
    const trimmed = newName.trim();
    if (trimmed) { onAdd(trimmed); setNewName(""); setAddingNew(false); }
  };

  const handleReorder = (order: number[]) => {
    setLocal((prev) => order.map((id) => prev.find((p: any) => p.id === id)).filter(Boolean) as any[]);
    onReorder(order);
  };

  return (
    <Modal maxWidth="max-w-sm" onClose={onClose}>
      <div className="flex items-center justify-between px-4 py-3.5 border-b border-border">
        <h3 className="text-sm font-bold text-text-primary">포트폴리오 관리</h3>
        <button aria-label="닫기" onClick={onClose}><X size={14} className="text-text-muted hover:text-text-primary" /></button>
      </div>
      {고르기 && (
        <p className="px-4 pt-3 text-2xs text-text-muted break-keep">
          체크한 포트폴리오만 &lsquo;전체&rsquo;에 합쳐 보여요.
        </p>
      )}
      <ReorderableList
        items={local}
        onReorder={handleReorder}
        itemKey="data-portfolio-row"
        className="flex flex-col max-h-96 overflow-y-auto"
      >
        {(pf: any, { handle }) => (
          <div className="flex items-center gap-3 px-4 py-4 border-b border-border/40 select-none">
            {handle}
            {고르기 && (
              <input
                type="checkbox"
                draggable={false}
                checked={!excludedIds!.has(pf.id)}
                onChange={() => onToggleInclude!(pf.id)}
                aria-label={`${pf.name} — 전체에 넣기`}
                title="전체에 넣기"
                className="w-4 h-4 flex-shrink-0 accent-accent-blue cursor-pointer"
              />
            )}
            {editingId === pf.id ? (
              <input
                draggable={false}
                className="flex-1 bg-bg-primary border border-accent-blue rounded-lg px-3 py-1.5 text-sm text-text-primary focus:outline-none cursor-text select-text"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") commitRename(pf.id); if (e.key === "Escape") setEditingId(null); }}
                autoFocus
              />
            ) : (
              <span className="flex-1 text-sm font-medium text-text-primary truncate">{pf.name}</span>
            )}
            <span className="text-xs text-text-muted flex-shrink-0">{pf.count}개</span>
            {editingId === pf.id ? (
              <button aria-label="확인" draggable={false} onClick={(e) => { e.stopPropagation(); commitRename(pf.id); }} className="p-2 text-accent-blue hover:bg-accent-blue/10 rounded-lg"><Check size={14} /></button>
            ) : (
              <button aria-label="수정" draggable={false} onClick={(e) => { e.stopPropagation(); setEditingId(pf.id); setEditName(pf.name); }}
                className="p-2 text-text-muted hover:text-accent-blue hover:bg-accent-blue/10 rounded-lg transition-colors"><Pencil size={14} /></button>
            )}
            <button aria-label="삭제" draggable={false} onClick={(e) => { e.stopPropagation(); onDelete(pf); }}
              className="p-2 text-text-muted hover:text-accent-red hover:bg-accent-red/10 rounded-lg transition-colors"><Trash2 size={14} /></button>
          </div>
        )}
      </ReorderableList>
      <div className="p-4 border-t border-border">
        {addingNew ? (
          <div className="flex items-center gap-2">
            <input
              className="flex-1 bg-bg-primary border border-accent-blue rounded-lg px-3 py-1.5 text-sm text-text-primary focus:outline-none"
              placeholder="포트폴리오 이름"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") commitAdd(); if (e.key === "Escape") { setAddingNew(false); setNewName(""); } }}
              autoFocus
            />
            <button aria-label="확인" onClick={commitAdd} className="p-1.5 text-accent-blue hover:bg-accent-blue/10 rounded-lg"><Check size={14} /></button>
            <button aria-label="새 포트폴리오 만들기 취소" onClick={() => { setAddingNew(false); setNewName(""); }} className="p-1.5 text-text-muted hover:text-text-primary rounded-lg"><X size={14} /></button>
          </div>
        ) : (
          <button onClick={() => setAddingNew(true)}
            className="w-full flex items-center justify-center gap-2 py-2 rounded-lg border border-dashed border-border text-text-muted hover:text-accent-blue hover:border-accent-blue transition-colors text-sm">
            <Plus size={13} />새 포트폴리오 만들기
          </button>
        )}
      </div>
    </Modal>
  );
}
