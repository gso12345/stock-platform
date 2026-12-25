/** 글에 붙은 포트폴리오의 종목별 비중 — 목록의 색 띠와 글을 연 화면의 원 그래프가 같이 쓴다. 몫은 서버가 셈해서 준다. */
export interface 공유종목 {
  symbol: string;
  market: string;
  name: string;
  /** 0~1 */
  weight?: number | null;
}

export interface 종목비중 {
  symbol: string;
  market: string;
  name: string;
  /** 0~1 — 모두 더하면 1 */
  비중: number;
}

/** 같은 종목이 여러 줄이면 합치고, 몫이 없는 것은 뺀다. 큰 것부터 */
export function 종목별비중(items: readonly 공유종목[] | null | undefined): 종목비중[] {
  const 모음 = new Map<string, 종목비중>();
  for (const { symbol, market, name, weight } of items ?? []) {
    if (!symbol || !weight || !(weight > 0)) continue;
    const 앞 = 모음.get(symbol);
    모음.set(symbol, { symbol, market, name: 앞?.name || name || symbol, 비중: (앞?.비중 ?? 0) + weight });
  }
  const 줄 = [...모음.values()].sort((a, b) => b.비중 - a.비중);
  const 합 = 줄.reduce((s, x) => s + x.비중, 0);
  return 줄.map((x) => ({ ...x, 비중: x.비중 / 합 }));
}
