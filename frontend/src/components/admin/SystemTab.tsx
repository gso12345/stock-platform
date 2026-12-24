/**
 * 시스템 탭 — 서버 자원, 백그라운드 작업, 외부 데이터 소스, DB 용량.
 *
 * 이 화면이 없어서 문제를 매번 뒤늦게 알았다. 메모리 한도 초과는 Render 알림
 * 메일로, 뉴스가 한 언론사만 나오는 것은 사용자 제보로, 백그라운드 스케줄러가
 * 아예 안 돌던 것은 몇 주가 지나서야 알았다. 셋 다 서버는 '정상'으로 보였다.
 *
 * 그래서 여기서는 '동작 중'이라는 말만 하지 않는다. 마지막으로 성공한 게
 * 언제인지, 몇 번 실패했는지, 왜 실패했는지까지 보여준다.
 */
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import api from "@/api/client";
import type { Runtime, 금리진단, 오류목록 } from "@/components/admin/system/types";
import { 금리진단표 } from "@/components/admin/system/RateDiagnosis";
import { 오류표 } from "@/components/admin/system/ErrorTable";
import { 문제알림 } from "@/components/admin/system/ProblemAlert";
import { 서버자원 } from "@/components/admin/system/ServerResources";
import { 데이터베이스 } from "@/components/admin/system/DatabaseCard";
import { 라이브러리메모리, 데이터메모리 } from "@/components/admin/system/MemoryCards";
import { 뒤에서도는일, 데이터수집 } from "@/components/admin/system/CollectionCards";
import { 실시간과캐시 } from "@/components/admin/system/LiveCards";
import { 뉴스수집 } from "@/components/admin/system/NewsCard";

export default function SystemTab() {
  const rt = useQuery<Runtime>({
    queryKey: ["admin-runtime"],
    queryFn: () => api.get("/admin/runtime").then((r) => r.data),
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
    retry: 1,
  });
  const db = useQuery({
    queryKey: ["admin-db-stats"],
    queryFn: () => api.get("/admin/db-stats").then((r) => r.data),
    staleTime: 60_000,
  });
  /* 국내 금리가 원천별로 뭘 받아 왔는지. "콜금리 회사채 안뜸" 을 두 번
     들었는데 두 번 다 원인을 볼 방법이 없었다 — 화면에는 '안 나온다' 만
     보이고 서버가 뭘 시도했는지는 로그에만 있었다. */
  const 오류 = useQuery<오류목록>({
    queryKey: ["admin-errors"],
    queryFn: () => api.get("/admin/errors").then((r) => r.data),
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
    retry: 1,
  });
  const 금리 = useQuery<금리진단>({
    queryKey: ["admin-rates-diagnosis"],
    queryFn: () => api.get("/admin/rates-diagnosis").then((r) => r.data),
    refetchInterval: 60_000,
    refetchIntervalInBackground: false,
    retry: 1,
  });

  if (rt.isError) {
    const 없음 = (rt.error as any)?.response?.status === 404;
    return (
      <div className="rounded-xl border border-border bg-bg-card p-4 flex items-center gap-2">
        <AlertTriangle size={14} className="text-accent-amber shrink-0" />
        <p className="flex-1 text-xs text-text-muted break-keep">
          {없음 ? "서버가 아직 이 기능을 모릅니다. 백엔드 배포가 끝나면 표시됩니다."
                : "서버 상태를 불러오지 못했습니다."}
        </p>
        <button onClick={() => rt.refetch()}
          className="px-2.5 py-1.5 rounded-lg border border-border text-2xs text-text-muted hover:text-accent-blue transition-all">
          다시 시도
        </button>
      </div>
    );
  }
  if (rt.isLoading || !rt.data) {
    return <div className="rounded-xl border border-border bg-bg-card p-4">
      <p className="text-xs text-text-dim">서버 상태 불러오는 중…</p></div>;
  }

  const d = rt.data;

  return (
    <div className="flex flex-col gap-4">

      {/* ── 문제가 있으면 맨 위에 크게 ── */}
      <문제알림 d={d} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">

        {/* ── 자원 ── */}
        <서버자원 rt={rt} d={d} />

        {/* ── DB ── */}
        <데이터베이스 db={db} />
      </div>

      {/* ── 메모리를 쓰는 것들 ──
          '나머지 411MB' 가 무엇인지 몰라 무엇을 줄여야 할지 판단할 수 없었다.
          라이브러리는 처음 로드될 때 실제로 잰 값이고, 데이터는 지금 올라와
          있는 건수를 그대로 보여준다. */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <라이브러리메모리 d={d} />

        <데이터메모리 d={d} />
      </div>

      {/* ── 백그라운드 작업 ── */}
      <뒤에서도는일 d={d} />

      {/* ── 데이터 수집 상태 (핵심) ── */}
      <데이터수집 d={d} />

      <실시간과캐시 d={d} />

      {/* ── 뉴스 ── */}
      <뉴스수집 d={d} />

      <오류표 d={오류.data} 비우기={async () => {
        await api.delete("/admin/errors").catch(() => {});
        오류.refetch();
      }} />

      <금리진단표 d={금리.data} />

      <p className="text-2xs text-text-dim text-center">
        15초마다 자동 갱신 · 서버 시각 {d.server_time.slice(11, 19)} UTC
      </p>
    </div>
  );
}
