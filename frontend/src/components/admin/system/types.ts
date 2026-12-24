/** /admin/system 이 주는 것의 모양. */

interface HealthItem {
  name: string; ok: number; fail: number;
  /** 연속 실패 횟수. 한 번이라도 성공하면 0으로 돌아간다 —
   *  '지금 고장 나 있는가' 는 누적 fail 이 아니라 이 값으로 봐야 한다 */
  streak: number;
  success_pct: number | null;
  last_ok_sec: number | null; last_fail_sec: number | null;
  last_error: string | null; last_ms: number | null; detail: string | null;
}
export interface Runtime {
  memory: {
    used_mb: number | null; limit_mb: number; percent: number | null;
    cache_mb: number; cache_limit_mb: number; cache_items: number; cache_packed: number;
    /* 만료된 값 보관분 — 이 몫이 보고에서 빠져 있어 누수를 오래 못 찾았다 */
    cache_fresh_mb?: number; cache_stale_mb?: number; cache_stale_items?: number;
  };
  cpu: { quota: number; reported: number; news_workers: number };
  tasks: { name: string; running: boolean; error: string | null }[];
  market: { kr_label: string; us_label: string; price_interval_sec: number };
  watched: { symbols: number; connections: number };
  idle: { seconds: number; paused: boolean; pause_after_sec: number };
  news: {
    kr_feeds: number; us_feeds: number; batch: number;
    kr_cached: number; us_cached: number; kr_sources: string[];
    /** 계속 실패해서 뒤로 물린 곳 — 회차당 몇 칸만 다시 시도한다 */
    resting?: string[]; rest_after?: number; probe?: number;
  };
  health: HealthItem[];
  proc?: {
    rss_mb: number; pss_mb: number; code_shared_mb: number;
    private_dirty_mb: number; private_clean_mb: number;
  } | null;
  objects?: {
    total: number; blocks: number; threads: number;
    gc_counts: number[]; top: { name: string; count: number }[];
  };
  native?: {
    arena_mb: number; mmap_mb: number; in_use_mb: number; freed_kept_mb: number;
    arena_max?: string | null;
  } | null;
  last_trim?: { before_mb: number; after_mb: number; freed_mb: number } | null;
  alloc_growth?: {
    enabled: boolean; ready: boolean; span_min: number;
    items: { where: string; grew_kb: number; now_kb: number; count_diff: number }[];
  };
  mem_trend?: {
    samples: number; points: number[]; first_mb?: number; last_mb?: number;
    min_mb?: number; max_mb?: number; per_hour_mb: number | null; span_min: number;
  };
  libraries: {
    tracked: boolean;
    items: { name: string; mb: number; total_mb: number; purpose: string }[];
    measured_mb: number; other_count: number; other_mb: number;
    baseline_mb: number | null;
    preloaded: { name: string; purpose: string }[];
    stubbed?: { name: string; note: string }[];
    modules: number;
  };
  data_stores: {
    name: string; items: number; mb: number; what: string; movable: boolean;
  }[];
  kr_tickers?: {
    source: string; count: number; age_sec: number | null;
    builtin_count: number; degraded: boolean; prices: number; ttl_sec: number;
    db_rows?: number | null; db_error?: string | null;
  };
  us_tickers?: {
    source: string; count: number; etf_count: number; age_sec: number | null;
    builtin_count: number; degraded: boolean; ttl_sec: number;
    db_rows?: number | null; db_error?: string | null;
  };
  cache_breakdown: { prefix: string; items: number; mb: number }[];
  websocket: { connections: number; limit_per_ip: number };
  uptime_sec: number;
  heavy_prefetch: boolean;
  server_time: string;
}

export type 금리진단 = {
  원천별: Record<string, { 결과: string; 개수: number; 받은것: string[]; 언제: string }>;
  지금_나가는_것: string[];
  쉬는_후보: string[];
  bok_api_key: string;
};

export type 오류목록 = {
  요약: { 종류: number; 전체횟수: number; 한시간_종류: number; 한시간_횟수: number; 가장_잦은: string | null };
  목록: { 어디: string; 무엇: string; 자세히: string; 어디서: string;
          횟수: number; 처음: string; 마지막: string; 지난초: number }[];
};
