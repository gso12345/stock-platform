/**
 * 켜고 끄는 단추(좋아요·저장) — 누른 즉시 화면이 바뀌고, 서버가 답한 값으로 맞춘다. 실패하면 되돌린다.
 *
 * 빠르게 여러 번 눌러도 **마지막으로 누른 상태** 하나만 남는다. 답을 기다리는 동안의 누름을 무시하면 눌러도 반응이
 * 없는 것처럼 보이고, 그대로 다 보내면 늦게 온 답이 화면을 다시 뒤집는다. 그래서 한 번에 하나만 보내고, 그사이 바란
 * 상태가 달라졌으면 끝난 뒤 이어서 한 번 더 보낸다.
 */
const 바란상태 = new Map<string, boolean>();

/** 이미 보내는 중이면(먼저 누른 쪽이 이어서 보낸다) false, 끝까지 보냈으면 true */
async function 마지막상태까지(이름: string, 켜기: boolean, 보내기: (켜기: boolean) => Promise<void>): Promise<boolean> {
  const 보내는중 = 바란상태.has(이름);
  바란상태.set(이름, 켜기);
  if (보내는중) return false;
  try {
    for (;;) {
      const 보낸것 = 바란상태.get(이름)!;
      await 보내기(보낸것);
      if (바란상태.get(이름) === 보낸것) return true;
    }
  } finally {
    바란상태.delete(이름);
  }
}

/** 단추 하나를 누른다. 실패하면 서버가 마지막으로 답한 값(없으면 누르기 전)으로 되돌린 뒤 까닭을 던진다. */
export async function 켜고끄기<V>(이름: string, 켜기: boolean, { 앞, 뒤, 보내기, 두기 }: {
  /** 누르기 전의 값 */
  앞: V;
  /** 누른 즉시 보일 값 — 내가 알던 값으로 한 어림이다 */
  뒤: V;
  /** 바란 상태를 보내고 서버가 답한 값을 준다(읽을 수 없는 답이면 null) */
  보내기: (켜기: boolean) => Promise<V | null>;
  /** 화면에 값을 둔다 */
  두기: (값: V) => void;
}): Promise<void> {
  let 답: V | null = null;
  두기(뒤);
  try {
    const 끝냈다 = await 마지막상태까지(이름, 켜기, async (보낼것) => { 답 = await 보내기(보낼것); });
    if (끝냈다 && 답 !== null) 두기(답);
  } catch (e) {
    두기(답 ?? 앞);
    throw e;
  }
}
