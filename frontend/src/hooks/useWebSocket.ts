import { useEffect, useRef, useState, useMemo } from "react";
import { useWSStore } from "@/store/wsStore";
import { 서버주소, 실시간주소 } from "@/utils/serverUrl";

type WSStatus = "connecting" | "connected" | "disconnected";

/**
 * 탭이 오래(기본 1분) 숨겨져 있었나 — 그동안은 실시간 연결을 닫는다.
 *
 * 종목 상세를 열어 둔 채 다른 탭으로 가면, 아무도 안 보는데 연결이 계속 열려 시세를 받았다(서버는 연결 수 상한이
 * 있다 — 점검). 잠깐 다녀오는 것(1분 안)은 그대로 두고, 오래 숨기면 닫았다가 돌아오면 다시 붙는다.
 */
export function use오래숨김(ms = 60_000): boolean {
  const [숨김, set숨김] = useState(false);
  useEffect(() => {
    if (typeof document === "undefined") return;
    let 타이머: ReturnType<typeof setTimeout> | null = null;
    const 바뀜 = () => {
      if (타이머) { clearTimeout(타이머); 타이머 = null; }
      if (document.visibilityState === "hidden") 타이머 = setTimeout(() => set숨김(true), ms);
      else set숨김(false);
    };
    바뀜();
    document.addEventListener("visibilitychange", 바뀜);
    return () => {
      document.removeEventListener("visibilitychange", 바뀜);
      if (타이머) clearTimeout(타이머);
    };
  }, [ms]);
  return 숨김;
}

export function useWebSocket<T>(
  url: string,
  onMessage: (data: T) => void,
  options?: { enabled?: boolean; reconnectDelay?: number }
) {
  const { enabled: 원래켬 = true, reconnectDelay = 3000 } = options ?? {};
  /* 오래 숨긴 탭이면 닫는다(use오래숨김) — 돌아오면 다시 붙는다 */
  const 오래숨김 = use오래숨김();
  const enabled = 원래켬 && !오래숨김;
  const [status, setStatus] = useState<WSStatus>("disconnected");

  // onMessage를 ref로 저장 — deps 변경 없이 항상 최신 콜백 사용
  const onMessageRef = useRef(onMessage);
  useEffect(() => { onMessageRef.current = onMessage; }, [onMessage]);

  useEffect(() => {
    if (!enabled) {
      setStatus("disconnected");
      return;
    }

    // disposed는 이 effect 실행분에만 속한 플래그다.
    // url이 바뀌어 정리(cleanup)된 뒤에는 예전 소켓의 onclose가 재연결을 예약하지
    // 못하게 막아, 새 소켓과 옛 소켓이 동시에 열리는 중복 연결을 방지한다.
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let sock: WebSocket | null = null;
    /* 몇 번째 다시 붙는 중인가 — 붙으면 0 으로. 예전엔 끊기면 3초마다 영원히 다시 붙었다. 서버가 깨는 중이거나
       연결 수 상한(1008)으로 막았을 때, 열린 화면이 모두 같은 박자로 두드렸다(점검) */
    let 다시붙은수 = 0;

    const open = () => {
      if (disposed) return;
      let ws: WebSocket;
      try {
        ws = new WebSocket(url);
      } catch {
        // 브라우저가 이 주소를 받지 않는다. 실시간 시세만 없을 뿐이니 화면은 그대로 둔다
        setStatus("disconnected");
        return;
      }
      sock = ws;
      setStatus("connecting");

      ws.onopen = () => {
        if (disposed) return;
        다시붙은수 = 0;
        setStatus("connected");
      };

      ws.onmessage = (e) => {
        if (disposed) return;
        try {
          onMessageRef.current(JSON.parse(e.data) as T);
        } catch {}
      };

      ws.onclose = (e) => {
        if (disposed) return;
        setStatus("disconnected");
        timer = setTimeout(open, 다시붙을때(reconnectDelay, 다시붙은수++, e?.code));
      };

      ws.onerror = () => ws.close();
    };

    open();

    return () => {
      disposed = true;
      if (timer) clearTimeout(timer);
      if (sock) {
        // 핸들러를 먼저 떼어내야 close()로 발생하는 onclose가 재연결을 예약하지 않는다
        sock.onopen = null;
        sock.onmessage = null;
        sock.onclose = null;
        sock.onerror = null;
        sock.close();
      }
    };
  }, [url, enabled, reconnectDelay]);

  return { status };
}

/** 다시 붙기까지 기다릴 시간 — 두 배씩 늘려 30초까지, 박자가 겹치지 않게 ±25% 흔든다. 서버가 연결 수 상한으로
 *  막았으면(1008) 1분은 쉰다 */
export function 다시붙을때(기본: number, 몇번째: number, 닫힌까닭?: number, 흔들기: number = Math.random()): number {
  const 기다림 = Math.min(30_000, 기본 * 2 ** Math.min(몇번째, 10));
  const 흔든것 = Math.round(기다림 * (0.75 + 흔들기 * 0.5));
  return 닫힌까닭 === 1008 ? Math.max(60_000, 흔든것) : 흔든것;
}


export function useIndicesStream(
  onUpdate: (data: { kr: any[]; us: any[] }) => void,
  interval = 10
) {
  const setIndicesStatus = useWSStore((s) => s.setIndicesStatus);
  const wsUrl = `${실시간주소(서버주소)}/ws/indices?interval=${interval}`;
  const result = useWebSocket<{ type: string; data: any }>(wsUrl, (msg) => {
    if (msg.type === "indices") onUpdate(msg.data);
  });
  useEffect(() => {
    setIndicesStatus(result.status);
  }, [result.status, setIndicesStatus]);
  /* 대시보드를 떠나면 소켓을 닫는다 — 표시도 되돌린다. 예전엔 다른 화면으로 가도 사이드바가 '실시간 연결됨' 을
     계속 띄웠다(소켓은 0개, 점검) */
  useEffect(() => () => setIndicesStatus("disconnected"), [setIndicesStatus]);
  return result;
}


export function usePricesStream(
  symbols: string[],
  markets: string[],
  onUpdate: (prices: any[]) => void,
  // 서버가 허용하는 범위는 5~60초. 15초는 '숫자가 움직인다'고 느끼는 하한이면서
  // 외부 시세 API를 차단당하지 않는 선이다(서버도 같은 주기로 값을 갱신한다).
  interval = 15
) {
  const rawSymbols = symbols.join(",");
  const rawMarkets = markets.join(",");

  const wsUrl = useMemo(() => {
    // 심볼과 마켓을 쌍으로 묶어 심볼 기준 정렬 — 서버가 같은 종목 집합을 다른
    // 순서로 내려줘도 URL이 동일하게 유지되므로 불필요한 재연결이 생기지 않는다.
    // 서버는 zip(symbols, markets)로 짝을 맞추므로 쌍을 유지한 채 정렬해야 한다.
    //
    // 중복도 여기서 제거한다. 같은 종목을 여러 포트폴리오에 담으면 그만큼
    // 구독 슬롯과 주소 길이를 낭비해, 실제 보유 종목이 적은데도 상한에 걸렸다.
    const syms = rawSymbols ? rawSymbols.split(",") : [];
    const mkts = rawMarkets ? rawMarkets.split(",") : [];
    const seen = new Set<string>();
    const pairs: [string, string][] = [];
    syms.forEach((sym, i) => {
      if (!sym || seen.has(sym)) return;
      seen.add(sym);
      pairs.push([sym, mkts[i] ?? "US"]);
    });
    pairs.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
    const symbolsKey = pairs.map((p) => p[0]).join(",");
    const marketsKey = pairs.map((p) => p[1]).join(",");
    return `${실시간주소(서버주소)}/ws/prices?symbols=${symbolsKey}&markets=${marketsKey}&interval=${interval}`;
  }, [rawSymbols, rawMarkets, interval]);

  const enabled = symbols.length > 0;

  return useWebSocket<{ type: string; data: any[]; sent_at?: number }>(
    wsUrl,
    (msg) => {
      if (msg.type === "prices") onUpdate(msg.data);
    },
    { enabled }
  );
}
