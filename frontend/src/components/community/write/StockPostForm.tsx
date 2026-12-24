/** 종목 상세 '종목 토론' 의 글쓰기 칸 — 제목·의견·사진·투표·종목 태그. */
import { useEffect, useRef, useState, type RefObject } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle, BarChart2, Hash, Image as ImageIcon, LogIn, Send, X } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { BODY_MAX, TITLE_MAX } from "@/constants/community";
import { use투표 } from "@/hooks/community/usePoll";
import { use종목태그 } from "@/hooks/community/useStockTags";
import { useMyProfile } from "@/hooks/useMyProfile";
import { useAuthStore } from "@/store/authStore";
import { compressImage } from "@/utils/image";
import { Avatar } from "../PostCard";
import { 투표칸 } from "./PollFields";
import { 태그상자 } from "./TagFields";
import { 깨워서올리기, 서버깨우기 } from "./wakeServer";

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
  const fileInputRef = useRef<HTMLInputElement>(null);

  // 사진/투표/태그 상태
  const [image, setImage] = useState("");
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

  const handleImagePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setImage(await compressImage(file));
      setPostError(null);
    } catch (err) {
      // 예전에는 조용히 무시해서, 잘못된 파일을 골라도 아무 반응이 없었다
      setPostError(err instanceof Error ? err.message : "이미지를 첨부할 수 없습니다");
    }
    e.target.value = "";
  };

  const resetForm = () => {
    setTitle("");
    setBody("");
    setImage("");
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
        () => communityApi.createPost(market, symbol, title.trim(), b, image, 투표.보낼것, 태그.태그들),
        setPostError,
      );
      resetForm();
      올렸다();
      setSuccessMsg(true);
      setTimeout(() => setSuccessMsg(false), 2500);
    } catch (e: any) {
      console.error("[community post error]", e?.response?.status, e?.response?.data, e?.message, e);
      const status = e?.response?.status;
      const detail = e?.response?.data?.detail;
      if (status === 401) {
        setPostError("로그인이 필요합니다. 다시 로그인해 주세요.");
      } else if (status === 422) {
        const txt = Array.isArray(detail) ? detail[0]?.msg : detail;
        setPostError(typeof txt === "string" ? txt : "내용을 입력해 주세요.");
      } else if (status === 429) {
        setPostError("잠시 후 다시 시도해 주세요. (요청 제한)");
      } else if (status && detail) {
        setPostError(typeof detail === "string" ? detail : `오류 ${status}: 잠시 후 다시 시도해 주세요.`);
      } else if (status) {
        setPostError(`서버 오류 (${status}). 잠시 후 다시 시도해 주세요.`);
      } else {
        setPostError(`서버에 연결할 수 없습니다. (${e?.message || "네트워크 오류"}) — 잠시 후 다시 시도해 주세요.`);
      }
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

              {/* 사진 미리보기 */}
              {image && (
                <div className="relative w-full">
                  <img src={image} alt="미리보기" className="w-full max-h-40 object-cover rounded-xl" />
                  <button aria-label="첨부 이미지 지우기"
                    onClick={() => setImage("")}
                    className="absolute top-1 right-1 p-1 rounded-full bg-black/50 text-white hover:bg-black/70 transition-colors"
                  >
                    <X size={13} />
                  </button>
                </div>
              )}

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

          {/* 툴바 + 제출 */}
          <div className="flex items-center justify-between pt-1 border-t border-border/50">
            <div className="flex items-center gap-1">
              {/* 사진 버튼 */}
              <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={handleImagePick} />
              <button
                onClick={() => fileInputRef.current?.click()}
                title="사진 첨부"
                className={`p-1.5 rounded-lg transition-all ${image ? "text-accent-blue bg-accent-blue/10" : "text-text-dim hover:text-text-primary hover:bg-bg-elevated"}`}
              >
                <ImageIcon size={14} />
              </button>
              {/* 투표 버튼 */}
              <button
                onClick={() => 투표.set열림((v) => !v)}
                title="투표 만들기"
                className={`p-1.5 rounded-lg transition-all ${투표.열림 ? "text-accent-blue bg-accent-blue/10" : "text-text-dim hover:text-text-primary hover:bg-bg-elevated"}`}
              >
                <BarChart2 size={14} />
              </button>
              {/* 태그 버튼 */}
              <button
                onClick={() => set태그열림((v) => !v)}
                title="종목 태그"
                className={`p-1.5 rounded-lg transition-all ${(태그열림 || 태그.태그들.length > 0) ? "text-accent-blue bg-accent-blue/10" : "text-text-dim hover:text-text-primary hover:bg-bg-elevated"}`}
              >
                <Hash size={14} />
              </button>
              <span className="text-2xs text-text-dim ml-1">{body.length}/{BODY_MAX}</span>
            </div>
            <button
              onClick={handleSubmit}
              disabled={!body.trim() || submitting}
              className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-accent-blue text-white text-xs font-semibold hover:bg-accent-blue/90 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed transition-all"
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
