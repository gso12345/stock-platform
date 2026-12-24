/** 쓰다 만 글이 있으면 한 번 물어본다. 곧바로 채워 넣지 않는 이유 — 새 글을 쓰려고 들어왔는데 예전 글이 들어가 있으면
 *  그것대로 당황스럽다. 고르게 한다. */
import { FileText } from "lucide-react";
import { Button } from "@/components/ui";

export function 임시본알림({ 임시본, 이어쓰기, 버리기 }: {
  임시본: { title?: string; body?: string };
  이어쓰기: () => void;
  버리기: () => void;
}) {
  return (
    <div className="mt-3 flex items-center gap-2 rounded-xl border border-accent-blue/40 bg-accent-blue/10 px-3 py-2.5">
      <FileText size={14} className="text-accent-blue flex-shrink-0" />
      <p className="flex-1 text-xs text-text-secondary break-keep">
        쓰다 만 글이 있습니다
        {임시본.title?.trim() || 임시본.body?.trim()
          ? ` — "${(임시본.title?.trim() || 임시본.body?.trim() || "").slice(0, 24)}…"`
          : ""}
      </p>
      <Button size="sm" onClick={이어쓰기}>이어 쓰기</Button>
      <Button size="sm" variant="ghost" onClick={버리기}>버리기</Button>
    </div>
  );
}
