/** 본문의 폴더 묶음을 끌어 차례 바꾸기 — 마우스 끌기와 손가락 끌기. */
import { useState, useRef } from "react";
import type { 관심폴더 } from "@/types";
import type { 탭차례 } from "./useTabOrder";

export function use폴더끌기(folders: 관심폴더[], 차례: 탭차례) {
  const { setLocalFolderOrder, 폴더순서바꾸기 } = 차례;
  // 폴더 드래그 상태
  const [dragFolderId, setDragFolderId] = useState<number | null>(null);
  const [dropFolderId, setDropFolderId] = useState<number | null>(null);
  const dragFolderIdRef      = useRef<number | null>(null); // onDragOver 즉시 접근용
  const localFolderOrderRef  = useRef<관심폴더[] | null>(null);

  const handleFolderDragStart = (folder: 관심폴더) => {
    dragFolderIdRef.current = folder.id;
    localFolderOrderRef.current = folders;
    setDragFolderId(folder.id);
    setLocalFolderOrder(folders);
  };


  const moveFolderTo = (targetId: number) => {
    const fromId = dragFolderIdRef.current;
    if (fromId === null || fromId === targetId) return;
    setDropFolderId(targetId);
    const base = localFolderOrderRef.current ?? folders;
    const from = base.findIndex((f) => f.id === fromId);
    const to   = base.findIndex((f) => f.id === targetId);
    if (from === -1 || to === -1) return;
    const next = [...base];
    const [moved] = next.splice(from, 1);
    next.splice(to, 0, moved);
    localFolderOrderRef.current = next;
    setLocalFolderOrder(next);
  };

  const handleFolderDragOver = (e: React.DragEvent, targetId: number) => {
    e.preventDefault();
    moveFolderTo(targetId);
  };

  // 모바일 터치 드래그 (폴더 순서 변경)
  const handleFolderTouchMove = (clientX: number, clientY: number) => {
    if (dragFolderIdRef.current === null) return;
    const el = (document.elementFromPoint(clientX, clientY) as HTMLElement | null)?.closest("[data-folder-id]") as HTMLElement | null;
    if (!el) return;
    const targetId = Number(el.dataset.folderId);
    if (targetId) moveFolderTo(targetId);
  };

  const handleFolderDrop = () => {
    const order = localFolderOrderRef.current;
    if (dragFolderIdRef.current !== null && order) {
      폴더순서바꾸기(order.map((f) => f.id));
    }
    dragFolderIdRef.current = null;
    localFolderOrderRef.current = null;
    setDragFolderId(null); setDropFolderId(null); setLocalFolderOrder(null);
  };

  return {
    dragFolderId, dropFolderId, handleFolderDragStart, handleFolderDragOver, handleFolderTouchMove,
    handleFolderDrop,
  };
}
