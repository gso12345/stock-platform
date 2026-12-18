/**
 * SEC 연락 이메일 — 시스템 탭 맨 위.
 *
 * SEC 는 자료를 받아 가는 앱에 '이름 + 연락받을 이메일' 을 요구하고, 없으면 막는다. 투자 대가 메뉴(13F)와
 * 미국 종목 재무가 그래서 비어 있었다. 예전엔 Render 환경변수로만 넣을 수 있어 대시보드를 찾아 들어가야
 * 했다(사용자: "다른 방법 없어"). 저장소가 공개라 코드에는 못 넣는다 — 여기서 넣으면 서버 DB 에만 둔다.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Mail } from "lucide-react";
import { Button, INPUT_CLASS, InlineSpinner } from "@/components/ui";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import { 바꾸기실패말 } from "@/api/queryError";
import { adminApi, type SEC연락처 } from "@/components/admin/adminApi";

export default function SecContactCard() {
  const qc = useQueryClient();
  const [이메일, set이메일] = useState("");
  const [바꾸는중, set바꾸는중] = useState(false);
  const [지울까, set지울까] = useState(false);
  /* 좋음 = SEC 가 받아 줌 · 주의 = 저장은 했는데 SEC 확인을 못 함 · 나쁨 = 저장 못 함 */
  const [알림, set알림] = useState<{ 색: "좋음" | "주의" | "나쁨"; 글: string } | null>(null);

  const { data, isLoading, isError, refetch } = useQuery<SEC연락처>({
    queryKey: ["admin-sec-contact"],
    queryFn: adminApi.getSecContact,
    // 받는 중이면 몇 명 받았는지 따라 보여 준다
    refetchInterval: (q) => (q.state.data?.gurus?.refreshing ? 5_000 : false),
    refetchIntervalInBackground: false,
    retry: 1,
  });

  const 새로고침 = (값: SEC연락처) => {
    qc.setQueryData(["admin-sec-contact"], 값);
    // 투자 대가 화면이 '못 받았어요' 를 들고 있지 않게
    qc.invalidateQueries({ queryKey: ["gurus"] });
    qc.invalidateQueries({ queryKey: ["guru"] });
  };

  const 저장 = useMutation({
    mutationFn: (email: string) => adminApi.setSecContact(email),
    onSuccess: (값) => {
      새로고침(값);
      set이메일("");
      set바꾸는중(false);
      set알림(값.checked
        ? { 색: "좋음", 글: "SEC 가 받아 줬어요. 투자 대가 자료를 지금 받고 있어요 — 1분쯤 걸려요." }
        : { 색: "주의", 글: `저장했어요. SEC 확인은 못 했어요(${값.check_reason || "응답 없음"}) — 다음에 받을 때 다시 해 봐요.` });
      // 받기 시작했으니 진행을 따라간다
      setTimeout(() => refetch(), 3_000);
    },
    onError: (e) => set알림({ 색: "나쁨", 글: 바꾸기실패말(e, "저장하지 못했어요. 잠시 뒤 다시 해 주세요") }),
  });

  const 지우기 = useMutation({
    mutationFn: () => adminApi.clearSecContact(),
    onSuccess: (값) => { 새로고침(값); set지울까(false); set알림(null); },
    onError: (e) => { set지울까(false); set알림({ 색: "나쁨", 글: 바꾸기실패말(e) }); },
  });

  const 대가 = data?.gurus;
  const 입력보임 = data && data.source !== "env" && (data.source === "none" || 바꾸는중);

  return (
    <section aria-labelledby="sec-연락처-제목"
             className="rounded-xl border border-border bg-bg-card p-4 flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <Mail size={16} className="text-accent-blue shrink-0" aria-hidden="true" />
        <h2 id="sec-연락처-제목" className="text-sm font-bold text-text-primary">SEC 연락 이메일</h2>
      </div>
      <p className="text-xs text-text-muted break-keep leading-relaxed">
        투자 대가 메뉴와 미국 종목 재무를 미국 SEC 에서 받을 때 써요. SEC 는 연락받을 이메일이 없는 앱을 막아요.
        이메일은 서버 DB 에만 저장되고, 여기에도 가려서 보여요.
      </p>

      {isLoading ? (
        <p className="text-xs text-text-dim">불러오는 중…</p>
      ) : isError || !data ? (
        <div className="flex items-center gap-2">
          <p className="flex-1 text-xs text-text-muted">상태를 불러오지 못했어요.</p>
          <Button size="sm" variant="secondary" onClick={() => refetch()}>다시 시도</Button>
        </div>
      ) : (
        <>
          {data.source === "env" ? (
            <p className="flex items-start gap-1.5 text-xs text-text-secondary break-keep">
              <CheckCircle2 size={14} className="text-accent-green shrink-0 mt-px" aria-hidden="true" />
              Render 환경변수(SEC_USER_AGENT)로 들어가 있어요. 그 값이 이겨요 — 여기서 바꾸려면 Render 에서 지워 주세요.
            </p>
          ) : data.source === "admin" ? (
            <div className="flex items-center gap-2 flex-wrap">
              <p className="flex items-center gap-1.5 text-xs text-text-secondary">
                <CheckCircle2 size={14} className="text-accent-green shrink-0" aria-hidden="true" />
                <span><b className="font-mono text-text-primary">{data.masked}</b> 로 받고 있어요</span>
              </p>
              {!바꾸는중 && (
                <span className="flex items-center gap-1 ml-auto">
                  <Button size="sm" variant="ghost" onClick={() => { set바꾸는중(true); set알림(null); }}>바꾸기</Button>
                  <Button size="sm" variant="ghost" onClick={() => set지울까(true)}>지우기</Button>
                </span>
              )}
            </div>
          ) : (
            <p className="flex items-start gap-1.5 text-xs text-accent-amber break-keep">
              <AlertTriangle size={14} className="shrink-0 mt-px" aria-hidden="true" />
              아직 없어요 — 그래서 투자 대가 메뉴가 비어 있어요. 실제로 메일을 받을 수 있는 이메일을 넣어 주세요.
            </p>
          )}

          {입력보임 && (
            <form className="flex flex-col sm:flex-row gap-2"
                  onSubmit={(e) => { e.preventDefault(); if (이메일.trim()) 저장.mutate(이메일.trim()); }}>
              <label htmlFor="sec-연락처" className="sr-only">SEC 연락 이메일 주소</label>
              <input id="sec-연락처" type="email" inputMode="email" autoComplete="email" maxLength={100}
                     placeholder="name@gmail.com" value={이메일} onChange={(e) => set이메일(e.target.value)}
                     className={INPUT_CLASS} disabled={저장.isPending} />
              <div className="flex gap-2 shrink-0">
                <Button type="submit" size="sm" disabled={!이메일.trim() || 저장.isPending} className="flex-1 sm:flex-none">
                  {저장.isPending ? <><InlineSpinner /> SEC 에 확인하는 중</> : "저장"}
                </Button>
                {바꾸는중 && (
                  <Button type="button" size="sm" variant="ghost" disabled={저장.isPending}
                          onClick={() => { set바꾸는중(false); set이메일(""); set알림(null); }}>
                    취소
                  </Button>
                )}
              </div>
            </form>
          )}

          {알림 && (
            <p role="status"
               className={`text-xs break-keep ${{ 좋음: "text-accent-green", 주의: "text-accent-amber", 나쁨: "text-accent-red" }[알림.색]}`}>
              {알림.글}
            </p>
          )}

          {대가 && (
            <p className="text-2xs text-text-dim break-keep">
              투자 대가 {대가.total}명 중 {대가.loaded}명 받음
              {대가.refreshing ? " · 지금 받는 중" : ""}
              {!대가.refreshing && 대가.failed && 대가.reason ? ` · 마지막 실패: ${대가.reason}` : ""}
            </p>
          )}
        </>
      )}

      {지울까 && (
        <ConfirmDialog
          title="SEC 연락 이메일을 지울까요?"
          message="새 공시를 받지 못하게 돼요. 이미 받아 둔 자료는 남아요."
          대상={data?.masked ?? undefined}
          확인글="지우기"
          진행중={지우기.isPending}
          onConfirm={() => 지우기.mutate()}
          onClose={() => set지울까(false)}
        />
      )}
    </section>
  );
}
