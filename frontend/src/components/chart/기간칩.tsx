/**
 * 그래프의 기간·보기 고르기 — 모든 그래프가 같은 모양을 쓴다(사용자: "차트부분 통일해주고 편의성, 디자인뿐만
 * 아니라 모든 요소에서 개선해줘").
 *
 * 예전엔 같은 일을 하는 단추 묶음이 화면마다 여섯 가지였다 — 흐름·자산 흐름은 옅은 파랑 글씨, 수급은 꽉 찬 파랑에
 * 큰 글씨, 재무 연간/분기는 바탕 상자, 캔들 봉은 또 다른 상자, 포트폴리오 그래프는 밑줄 탭. 무엇을 누를 수 있는지·
 * 지금 무엇이 골라졌는지를 화면마다 새로 읽어야 했다.
 *
 * 하나의 모양 — 옅은 바탕 묶음 안에 단추, 고른 것은 파랑 글씨에 옅은 파랑 바탕. 눌림 상태를 화면 읽기에 알리고
 * (aria-pressed), 묶음에 이름을 단다(role="group"). 화살표·Home·End 로 옆 단추로 옮겨 고른다 — 탭 키를 단추마다
 * 누르지 않아도 된다. 넘치면 잘리지 않고 옆으로 밀린다(잘린 칩은 있는 줄도 모른다).
 */
import { useRef, type ReactNode, type KeyboardEvent } from "react";
import { cn } from "@/components/ui";

export interface 칩항목<T extends string | number> {
  id: T;
  label: ReactNode;
  /** 글자 대신 아이콘만 그릴 때 읽어 줄 이름 */
  이름?: string;
  /** 아이콘(글자 앞) */
  아이콘?: ReactNode;
  /** 마우스를 올리면 보일 풀이 */
  풀이?: string;
}

export default function 기간칩<T extends string | number>({
  항목, 값, 바꾸기, 이름, 크기 = "보통", 줄바꿈 = false, className,
}: {
  항목: readonly 칩항목<T>[];
  값: T;
  바꾸기: (id: T) => void;
  /** 묶음의 이름 — 화면 읽기가 "기간, 단추 묶음" 처럼 읽는다 */
  이름: string;
  /** 작음 — 카드 머리줄에 다른 것과 한 줄로 놓일 때 */
  크기?: "작음" | "보통";
  /** 고를 것이 많을 때(재무 지표 아홉 가지) — 옆으로 밀지 않고 다음 줄로. 밀려 숨은 칩은 있는 줄 모른다 */
  줄바꿈?: boolean;
  className?: string;
}) {
  const 묶음 = useRef<HTMLDivElement>(null);

  /* 화살표로 옆 단추를 골라 그리로 초점을 옮긴다 — 끝에서 처음으로 돈다 */
  const 키 = (e: KeyboardEvent<HTMLButtonElement>, 자리: number) => {
    const 끝 = 항목.length - 1;
    const 다음 =
      e.key === "ArrowRight" || e.key === "ArrowDown" ? (자리 >= 끝 ? 0 : 자리 + 1)
      : e.key === "ArrowLeft" || e.key === "ArrowUp" ? (자리 <= 0 ? 끝 : 자리 - 1)
      : e.key === "Home" ? 0
      : e.key === "End" ? 끝
      : null;
    if (다음 == null || 다음 === 자리) return;
    e.preventDefault();
    바꾸기(항목[다음].id);
    묶음.current?.querySelectorAll<HTMLButtonElement>("button")[다음]?.focus();
  };

  /* 골라진 것만 탭 차례에 둔다 — 묶음 하나가 탭 한 번. 고른 값이 목록에 없으면 첫 단추 */
  const 탭자리 = Math.max(0, 항목.findIndex((h) => h.id === 값));

  return (
    <div
      ref={묶음}
      role="group"
      aria-label={이름}
      className={cn(
        "inline-flex max-w-full items-center gap-0.5 rounded-lg border border-border bg-bg-elevated/60 p-0.5",
        줄바꿈 ? "flex-wrap" : "overflow-x-auto scrollbar-hide",
        className,
      )}
    >
      {항목.map((h, i) => {
        const 켬 = h.id === 값;
        return (
          <button
            key={String(h.id)}
            type="button"
            aria-pressed={켬}
            aria-label={h.이름}
            title={h.풀이}
            tabIndex={i === 탭자리 ? 0 : -1}
            onClick={() => 바꾸기(h.id)}
            onKeyDown={(e) => 키(e, i)}
            className={cn(
              "flex flex-shrink-0 items-center gap-1 whitespace-nowrap rounded-lg font-semibold transition-colors",
              크기 === "작음" ? "px-2 py-1 text-2xs" : "px-2.5 py-1 text-xs",
              켬 ? "bg-accent-blue/15 text-accent-blue"
                 : "text-text-muted hover:bg-bg-hover hover:text-text-primary",
            )}
          >
            {h.아이콘}
            {h.label}
          </button>
        );
      })}
    </div>
  );
}
