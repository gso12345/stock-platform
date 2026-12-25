/** 종목 상세 '종목 토론' 의 글쓰기 칸 — 제목·의견·사진·투표·종목 태그. */
import { useEffect, useState, type RefObject } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, LogIn, Send } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { BODY_MAX, TITLE_MAX } from "@/constants/community";
import { use사진들 } from "@/hooks/community/usePhotos";
import { use투표 } from "@/hooks/community/usePoll";
import { use종목태그 } from "@/hooks/community/useStockTags";
import { useMyProfile } from "@/hooks/useMyProfile";
import { useAuthStore } from "@/store/authStore";
import { 요청실패말 } from "@/utils/errors";
import Avatar from "../Avatar";
import { 붙인사진 } from "./PhotoFields";
import { 투표칸 } from "./PollFields";
import { 태그상자 } from "./TagFields";
import { 깨워서올리기, 서버깨우기 } from "./wakeServer";
import { 글도구들 } from "./WriteToolbar";

export function 종목글쓰기({ market, symbol, 글칸, 올렸다 }: {
  market: string;
  symbol: string;
  /** 글이 하나도 없을 때 '첫 의견 남기기' 가 여기로 초점을 옮긴다 */
  글칸: RefObject<HTMLTextAreaElement>;
  올렸다: () => void;
}) {
  const { isLoggedIn, userId } = useAuthStore();
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [postError, setPostError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState(false);
  const 사진 = use사진들();
  const 투표 = use투표();
  const [태그열림, set태그열림] = useState(false);
  const 태그 = use종목태그([{ symbol, market }]);
  const { displayName: myName, avatarColor: myAvatarColor, avatarUrl: myAvatarUrl } = useMyProfile();

  /* 다른 종목으로 옮기면 태그도 그 종목으로 */
  const { set태그들, set찾는말 } = 태그;
  useEffect(() => { set태그들([{ symbol, market }]); }, [symbol, market, set태그들]);

  const autoResize = () => {
    const el = 글칸.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  };

  const resetForm = () => {
    setTitle("");
    setBody("");
    사진.비우기();
    투표.비우기();
    set태그열림(false);
    set찾는말("");
    set태그들([{ symbol, market }]);
    if (글칸.current) 글칸.current.style.height = "auto";
  };

  const handleSubmit = async () => {
    const b = body.trim();
    if (!b || submitting) return;
    setPostError(null);
    setSubmitting(true);
    try {
      await 깨워서올리기(
        () => communityApi.createPost(market, symbol, title.trim(), b, 사진.사진들, 투표.보낼것, 태그.태그들),
        setPostError,
      );
      resetForm();
      올렸다();
      setSuccessMsg(true);
      setTimeout(() => setSuccessMsg(false), 2500);
    } catch (e) {
      setPostError(요청실패말(e, "글을 올리지 못했어요. 잠시 뒤 다시 해 주세요"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="bg-bg-card border border-border rounded-2xl overflow-hidden">
      {isLoggedIn ? (
        <div className="p-4 flex flex-col gap-2.5">
          <div className="flex gap-3">
            <Avatar username={myName} colorIndex={myAvatarColor} avatarUrl={myAvatarUrl} size="md" userId={userId ?? undefined} isMine />
            <div className="flex-1 flex flex-col gap-2">
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="제목 (선택)"
                maxLength={TITLE_MAX}
                className="w-full px-0 py-0 bg-transparent border-none text-sm font-semibold text-text-primary placeholder:text-text-dim focus:outline-none"
              />
              <div className="h-px bg-border/50" />
              <textarea
                ref={글칸}
                value={body}
                onChange={(e) => {
                  setBody(e.target.value);
                  autoResize();
                  setPostError(null);
                }}
                onFocus={서버깨우기}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) handleSubmit();
                }}
                placeholder="이 종목에 대한 의견을 자유롭게 남겨보세요"
                maxLength={BODY_MAX}
                rows={2}
                className="w-full px-0 py-0 bg-transparent border-none text-sm text-text-primary placeholder:text-text-dim resize-none focus:outline-none leading-relaxed"
                style={{ minHeight: "2.5rem" }}
              />

              <붙인사진 사진={사진} />

              {투표.열림 && <투표칸 투표={투표} />}

              {태그열림 && <태그상자 태그={태그} 닫기={() => set태그열림(false)} />}

              {postError && (
                <div className="flex items-center gap-1.5 text-xs text-accent-red">
                  <AlertCircle size={13} />
                  {postError}
                </div>
              )}
              {successMsg && (
                <p className="text-xs text-accent-green">의견이 등록됐습니다!</p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 pt-1 border-t border-border/50">
            <글도구들 작게 사진={사진} 사진결과={setPostError} 글자수={body.length}
              투표={{ 켜짐: 투표.열림, 누르면: () => 투표.set열림((v) => !v) }}
              태그={{ 켜짐: 태그열림 || 태그.태그들.length > 0, 누르면: () => set태그열림((v) => !v) }} />
            <button
              onClick={handleSubmit}
              disabled={!body.trim() || submitting || 사진.줄이는중}
              className="shrink-0 flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue/90 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed transition-all"
            >
              <Send size={13} />
              {submitting ? "등록 중..." : "의견 남기기"}
            </button>
          </div>
        </div>
      ) : (
        <button
          onClick={() => navigate("/login")}
          className="w-full flex items-center justify-center gap-2.5 py-5 text-sm text-text-muted hover:text-accent-blue hover:bg-accent-blue/5 transition-all"
        >
          <LogIn size={14} />
          로그인하고 의견 남기기
        </button>
      )}
    </div>
  );
}
