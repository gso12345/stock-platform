import { useState, useCallback, useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Tabs } from "@/components/ui";
import LiveBadge from "@/components/ui/LiveBadge";
import { marketSession, SESSION_LABEL } from "@/hooks/useLivePrices";
import { useIndicesStream } from "@/hooks/useWebSocket";
import { Globe, Flag } from "lucide-react";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { 검색화면 } from "@/constants/searchPages";
import { KRTab } from "@/components/dashboard/KoreaTab";
import { USTab } from "@/components/dashboard/UsTab";

/* ── 메인 ────────────────────────────────────────────────── */
/** 실시간 연결이 이만큼 끊겨 있으면 받아 둔 값을 버린다 — 내 자산·관심종목과 같은 값(useLivePrices). 예전엔 끊긴
 *  뒤에도 마지막 실시간 값이 새로 받은 값을 계속 덮어, 머리에 '오프라인' 이 떠 있는데 지수가 그대로 멈춰 있었다(점검) */
export const 실시간_버림_ms = 45_000;

export default function Dashboard() {
  use문서제목(검색화면.home.이름);
  const navigate = useNavigate();
  /* 국내·해외는 주소에 둔다 — 종목을 열었다 '뒤로' 오면 국내로 돌아가 있었다(점검) */
  const [주소, set주소] = useSearchParams();
  const tab: "kr" | "us" = 주소.get("m") === "us" ? "us" : "kr";
  const setTab = useCallback((t: "kr" | "us") => {
    set주소((이전) => {
      const 새 = new URLSearchParams(이전);
      if (t === "us") 새.set("m", "us"); else 새.delete("m");
      새.delete("rank");                       // 시장을 바꾸면 순위 기준은 처음(시가총액)부터
      return 새;
    }, { replace: true });
  }, [set주소]);
  const [liveIndices, setLiveIndices] = useState<any>(null);
  const [실시간때, set실시간때] = useState<number | null>(null);

  const { status: wsStatus } = useIndicesStream(
    useCallback((data: any) => { setLiveIndices(data); set실시간때(Date.now()); }, []),
    30,
  );
  useEffect(() => {
    if (wsStatus === "connected") return;
    const t = setTimeout(() => { setLiveIndices(null); set실시간때(null); }, 실시간_버림_ms);
    return () => clearTimeout(t);
  }, [wsStatus]);
  const 세션 = marketSession(tab === "kr" ? "KR" : "US");

  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        {/* 제목을 되돌렸다.
            하단 탭이 있으니 없어도 된다고 봤는데, 막상 지우니 화면이
            어디인지 알려 주는 것이 없어 어색했다. 하단 탭은 작고 화면
            맨 아래에 있어서 제목을 대신하지 못한다. */}
        <div>
          <h1 className="text-2xl font-bold text-text-primary">대시보드</h1>
        </div>
        <div className="flex items-center gap-3">
          {/* 다른 화면과 같은 실시간 표시 — 연결 중(노랑)·끊김(빨강)·휴장(회색)을 가른다. 예전엔 둘뿐이라 연결 중에도
              '오프라인'(빨강), 주말에도 '실시간' 이 깜빡였다(점검) */}
          <LiveBadge status={wsStatus} updatedAt={실시간때} session={세션} sessionLabel={SESSION_LABEL[세션]} />
          <Tabs
            fill={false}
            ariaLabel="시장 선택"
            idPrefix="dash"
            tabs={[
              { id: "kr", label: "국내", icon: Flag },
              { id: "us", label: "해외", icon: Globe },
            ]}
            active={tab}
            onChange={(id) => setTab(id as "kr" | "us")}
          />
        </div>
      </div>

      <div key={tab} className="tab-fade" id="dash-panel" role="tabpanel" aria-labelledby={`dash-tab-${tab}`}>
        {tab === "kr"
          ? <KRTab liveIndices={liveIndices} navigate={navigate} />
          : <USTab liveIndices={liveIndices} navigate={navigate} />
        }
      </div>
    </div>
  );
}
