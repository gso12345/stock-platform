/** 보여 줄 것이 없을 때 — 비어 있음(빈화면)과 못 받음(못불러옴). */
import { AlertTriangle, type LucideIcon } from "lucide-react";
import { 사람말로 } from "@/api/queryError";
import { Button } from "./Button";
import { cn } from "./classNames";

/* ── 빈 화면 ───────────────────────────────────────────
   '아직 게시글이 없어요' 에서 끝나면 막다른 길이다. 처음 온 사람은 거기서
   뒤로 가기를 누른다. 무엇을 하면 채워지는지와, 그리로 가는 버튼까지 줘야
   비로소 안내다.

   전략저장소에 이미 이 모양이 있었다(아이콘·설명·버튼). 그걸 부품으로 꺼내
   나머지 빈 화면에도 같은 대접을 한다. */
export function 빈화면({ icon: Icon, title, hint, action, compact }: {
  /* lucide 아이콘은 forwardRef 로 감싸여 있어 좁게 잡으면 안 들어온다.
     이 자리에 오는 건 항상 lucide 아이콘이므로 그쪽 타입에 맞춘다 */
  icon: LucideIcon;
  title: string;
  /** 무엇을 하면 채워지는지 */
  hint?: string;
  /** 그리로 가는 버튼. 없으면 안내만 한다 */
  action?: { label: string; onClick: () => void };
  /** 목록 안에 끼워 넣는 작은 자리용 */
  compact?: boolean;
}) {
  return (
    <div className={cn(
      "flex flex-col items-center justify-center text-center gap-3",
      compact ? "py-8" : "py-16",
    )}>
      <div className={cn(
        "rounded-full bg-bg-elevated flex items-center justify-center",
        compact ? "w-12 h-12" : "w-16 h-16",
      )}>
        <Icon size={compact ? 20 : 28} className="text-text-muted" />
      </div>
      <div className="flex flex-col gap-1">
        <p className={cn("font-semibold text-text-primary break-keep", compact ? "text-sm" : "text-base")}>
          {title}
        </p>
        {hint && <p className="text-xs text-text-muted break-keep max-w-[18rem]">{hint}</p>}
      </div>
      {action && (
        <Button size={compact ? "sm" : "md"} onClick={action.onClick}>
          {action.label}
        </Button>
      )}
    </div>
  );
}

/* ── 못 불러왔을 때 ────────────────────────────────────
   빈 화면과 반드시 갈라야 한다.

   조회가 102곳인데 화면 안에서 실패를 알려 주는 곳이 4곳뿐이었다.
   나머지 14개 화면은 실패해도 목록이 비어 보이기만 했다. 사용자는
   "아직 아무것도 없구나" 로 읽고 그냥 나간다 — 실제로는 한 번만
   다시 누르면 됐을 일이다.

   전역 오류 토스트가 '아무 말도 없는 것' 은 막지만 그건 바닥이다.
   토스트는 몇 초 뒤 사라지고, 그 뒤로 화면에 남는 것은 여전히
   빈 목록이다. 자리 자체가 무슨 일인지 말해야 한다.

   다시 시도 버튼이 핵심이다. 이 서버는 자다 깨는 데 20~45초가
   걸려서, 실패의 상당수가 '한 번 더 누르면 되는' 것이다. */
export function 못불러옴({ 사유, 다시, compact }: {
  /** useQuery 가 준 error — 사람 말로 바꿔서 보여 준다. **글**이면 이미 사람 말(서버가 말한 까닭 등)이라 그대로 */
  사유?: unknown;
  /** refetch. 없으면 안내만 한다 */
  다시?: () => void;
  compact?: boolean;
}) {
  /* 글을 오류 객체처럼 읽으면 상태 코드가 없어 늘 '서버에 연결하지 못했습니다' 가 됐다 — 자산배분 백테스트가
     '기간이 너무 짧아요' 같은 까닭을 넘겨도 그 말로 바뀌었다. 글이면 그대로 두고, '서버가 자고 있었다면…' 도
     뺀다(까닭이 이미 할 일을 말한다 — 입력을 고치라는 말 밑에 '잠시 뒤 다시' 는 틀린 안내다) */
  const 글인가 = typeof 사유 === "string" && 사유.trim() !== "";
  const 글 = 글인가 ? (사유 as string) : (사람말로(사유) || "불러오지 못했습니다");
  return (
    <div
      role="status"
      className={cn(
        "flex flex-col items-center justify-center text-center gap-3",
        compact ? "py-8" : "py-16",
      )}
    >
      <div className={cn(
        "rounded-full bg-accent-red/10 flex items-center justify-center",
        compact ? "w-12 h-12" : "w-16 h-16",
      )}>
        <AlertTriangle size={compact ? 20 : 28} className="text-accent-red" />
      </div>
      <div className="flex flex-col gap-1">
        <p className={cn("font-semibold text-text-primary break-keep max-w-[22rem]", compact ? "text-sm" : "text-base")}>
          {글}
        </p>
        {!글인가 && (
          <p className="text-xs text-text-muted break-keep max-w-[18rem]">
            잠시 뒤 다시 시도해 보세요. 서버가 자고 있었다면 깨어나는 데
            20~45초가 걸려요.
          </p>
        )}
      </div>
      {다시 && (
        <Button size={compact ? "sm" : "md"} variant="secondary" onClick={다시}>
          다시 시도
        </Button>
      )}
    </div>
  );
}
