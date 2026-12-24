/**
 * 계정 보안 — 비밀번호 변경, 다른 기기 로그아웃. 내 프로필 아래쪽.
 *
 * 둘 다 서버가 토큰의 판을 올려(User.token_version) 그 전에 나간 토큰을 모두 못 쓰게 한다. 이 기기는 새 토큰을 받아
 * 그대로 쓴다 — 같은 사람이므로 토큰만 바꾸고 받아 둔 데이터는 버리지 않는다.
 *
 * 소셜 로그인 계정은 비밀번호를 정한 적이 없어 비밀번호 칸이 없다(서버가 알려 주는 oauth_provider 로 가른다).
 */
import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import api, { 토큰교체 } from "@/api/client";
import { useAuthStore } from "@/store/authStore";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import { Toast } from "@/components/ui/Toast";
import { 비밀번호규칙말, 비밀번호맞나 } from "@/utils/passwordRule";
import { 요청실패말 } from "@/utils/errors";

type 내정보 = { id: number; username: string; oauth_provider?: string | null };
type 새토큰 = { access_token: string };

const 칸모양 = "bg-bg-primary border border-border rounded-lg px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent-blue";
const 단추모양 = "flex-1 py-2 text-sm rounded-lg border border-border text-text-secondary hover:text-text-primary hover:border-accent-blue/50 disabled:opacity-40";

function 토큰만바꾸기(받은것: 새토큰) {
  useAuthStore.setState({ token: 받은것.access_token });
}

export default function 계정보안() {
  const [열림, set열림] = useState(false);
  const [묻기, set묻기] = useState(false);
  const [지금, set지금] = useState("");
  const [새것, set새것] = useState("");
  const [한번더, set한번더] = useState("");
  const [틀림, set틀림] = useState("");
  const [알림, set알림] = useState("");

  const { data: 나 } = useQuery({
    queryKey: ["auth-me"],
    queryFn: () => api.get<내정보>("/auth/me").then((r) => r.data),
    staleTime: 60_000,
  });

  const 닫기 = () => { set열림(false); set지금(""); set새것(""); set한번더(""); set틀림(""); };

  const 바꾸기 = useMutation({
    mutationFn: () => 토큰교체(() => api
      .post<새토큰>("/auth/password", { current_password: 지금, new_password: 새것 }).then((r) => {
        토큰만바꾸기(r.data);
      })),
    onSuccess: () => { 닫기(); set알림("비밀번호를 바꿨어요. 다른 기기는 로그아웃됐어요"); },
    onError: (e) => set틀림(요청실패말(e, "바꾸지 못했어요. 잠시 후 다시 시도해 주세요")),
  });

  const 끊기 = useMutation({
    mutationFn: () => 토큰교체(() => api.post<새토큰>("/auth/logout-others").then((r) => { 토큰만바꾸기(r.data); })),
    onSuccess: () => { set묻기(false); set알림("다른 기기에서 모두 로그아웃했어요"); },
  });

  const 보내기 = (e: FormEvent) => {
    e.preventDefault();
    if (!비밀번호맞나(새것)) return set틀림(비밀번호규칙말);
    if (새것 !== 한번더) return set틀림("새 비밀번호가 서로 달라요");
    set틀림("");
    바꾸기.mutate();
  };

  return (
    <div className="bg-bg-card border border-border rounded-2xl p-5 flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <ShieldCheck size={14} className="text-accent-blue" />
        <h2 className="text-sm font-bold text-text-primary">계정 보안</h2>
      </div>

      {!열림 ? (
        <div className="flex gap-2">
          {나 && !나.oauth_provider && (
            <button type="button" className={단추모양} onClick={() => set열림(true)}>비밀번호 변경</button>
          )}
          <button type="button" className={단추모양} onClick={() => { 끊기.reset(); set묻기(true); }}>
            다른 기기 로그아웃
          </button>
        </div>
      ) : (
        <form onSubmit={보내기} className="flex flex-col gap-3">
          {/* 비밀번호 관리자가 어느 계정의 것인지 알게 한다 */}
          <input type="text" autoComplete="username" value={나?.username ?? ""} readOnly hidden />
          {([
            { 이름: "지금 비밀번호", 값: 지금, 쓰기: set지금, 채움: "current-password" },
            { 이름: "새 비밀번호", 값: 새것, 쓰기: set새것, 채움: "new-password" },
            { 이름: "새 비밀번호 확인", 값: 한번더, 쓰기: set한번더, 채움: "new-password" },
          ] as const).map(({ 이름, 값, 쓰기, 채움 }) => (
            <label key={이름} className="flex flex-col gap-1">
              <span className="text-2xs font-semibold text-text-muted">{이름}</span>
              <input type="password" autoComplete={채움} maxLength={100} value={값}
                     onChange={(e) => 쓰기(e.target.value)} className={칸모양} />
            </label>
          ))}
          {틀림 && <p role="alert" className="text-xs text-accent-red break-keep">{틀림}</p>}
          <div className="flex gap-2">
            <button type="button" className={단추모양} onClick={닫기}>취소</button>
            <button type="submit" disabled={!지금 || !새것 || !한번더 || 바꾸기.isPending}
                    className="flex-1 py-2 text-sm font-semibold rounded-lg bg-accent-blue text-white disabled:opacity-40">
              {바꾸기.isPending ? "바꾸는 중…" : "바꾸기"}
            </button>
          </div>
        </form>
      )}

      {끊기.isError && (
        <p role="alert" className="text-xs text-accent-red break-keep">
          {요청실패말(끊기.error, "로그아웃하지 못했어요. 잠시 후 다시 시도해 주세요")}
        </p>
      )}

      {묻기 && (
        <ConfirmDialog
          title="다른 기기에서 로그아웃할까요?"
          message="이 기기만 로그인된 채로 남아요. 다른 기기에서는 다시 로그인하면 돼요."
          위험={false}
          확인글="로그아웃"
          진행중={끊기.isPending}
          onConfirm={() => 끊기.mutate(undefined, { onError: () => set묻기(false) })}
          onClose={() => set묻기(false)}
        />
      )}
      <Toast kind="success" message={알림} onClose={() => set알림("")} />
    </div>
  );
}
