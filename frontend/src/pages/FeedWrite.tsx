/**
 * 피드 글쓰기 화면.
 *
 * 예전에는 피드 목록 맨 위에 접힌 패널이 얹혀 있었다. 한 줄짜리 의견은
 * 그걸로 충분했지만, 종목을 고르고 태그를 붙이고 사진과 투표까지 넣으려면
 * 목록 위에서 패널이 계속 자라면서 아래 글들을 밀어냈다. 게다가 태그칸은
 * # 버튼 뒤에 숨어 있어서 있는 줄도 모르는 사람이 많았다.
 *
 * 그래서 화면을 따로 냈다. 여기서는 종목검색·제목·내용·태그가 처음부터
 * 다 보이고, 사진과 투표는 도구줄에서 켠다.
 *
 * 앱의 글쓰기 화면처럼 다시 짰다(사용자가 고른 12번) — 상자 안 서식(종목·제목·내용·태그 칸이 위에서부터
 * 늘어선 것) 대신, 아바타 옆에 종목 칩과 큰 입력칸이 먼저 오고, 사진·투표·태그 단추는 화면 아래(자판 위)에
 * 붙는다. 쓰는 동안 아래 탭은 숨긴다(Layout).
 */
import { useState, useEffect, useRef, useMemo } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Hash, BarChart2, X, Send, ArrowLeft, Loader2 } from "lucide-react";
import { communityApi } from "@/api/stocks";
import { useAuthStore } from "@/store/authStore";
import { compressImage } from "@/utils/image";
import { useMyProfile } from "@/hooks/useMyProfile";
import Avatar from "@/components/community/Avatar";
import { BODY_MAX, TITLE_MAX } from "@/constants/community";
import { use확인 } from "@/hooks/useDialogs";
import { 고른칩 } from "@/components/ui";
import { use임시저장, use임시본알림, 임시저장지우기 } from "@/hooks/useDraft";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { use투표 } from "@/hooks/community/usePoll";
import { use종목태그 } from "@/hooks/community/useStockTags";
import { use공유포트폴리오 } from "@/hooks/community/useSharedPortfolio";
import { 임시본알림 } from "@/components/community/write/DraftNotice";
import { 종목고르기, type 고른종목 } from "@/components/community/write/StockPicker";
import { 포트폴리오고르기, 포트폴리오미리보기 } from "@/components/community/write/PortfolioFields";
import { 투표칸 } from "@/components/community/write/PollFields";
import { 태그줄 } from "@/components/community/write/TagFields";
import { 글도구줄 } from "@/components/community/write/WriteToolbar";

/** 브라우저에 담아 두는 자리 이름 */
const 임시본열쇠 = "feed-write-draft";

export default function FeedWrite() {
  use문서제목("글쓰기");
  const { 묻기, 화면: 확인화면 } = use확인();
  const { isLoggedIn } = useAuthStore();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [mode, setMode] = useState<"stock" | "portfolio">("stock");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const tagInputRef = useRef<HTMLInputElement>(null);
  const [selectedStock, setSelectedStock] = useState<고른종목 | null>(null);

  // common
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  // 사진/투표/태그
  const [image, setImage] = useState("");
  const 투표 = use투표();
  const 태그 = use종목태그();

  const 포트폴리오모드 = mode === "portfolio";
  const 공유 = use공유포트폴리오(포트폴리오모드);
  const { pfItems, selectedPfId, setSelectedPfId } = 공유;

  /* ── 쓰던 글 지키기 ──────────────────────────────────
     저장이 실패해도 내용은 남고(화면을 안 떠난다), 뒤로 갈 때도 한 번
     물어본다. 그 사이에 구멍이 있었다 — 새로고침, 탭 닫기, 휴대폰이
     배경에서 앱을 정리하는 경우다.

     긴 글을 쓰다가 전화가 오거나 다른 앱을 잠깐 보고 오면 브라우저가
     화면을 버리는 일이 흔하다. 돌아오면 빈 칸이고 되돌릴 방법이 없다.

     이미지는 담지 않는다 — 압축해도 수백 KB 라 localStorage 한도(보통
     5MB)를 금방 먹고, 그러면 정작 글자가 안 담긴다. */
  const 쓴것 = useMemo(() => ({
    mode, title, body, showPoll: 투표.열림, pollQuestion: 투표.질문, pollOptions: 투표.선택지, customTags: 태그.태그들,
    selectedStock, selectedPfId,
  }), [mode, title, body, 투표.열림, 투표.질문, 투표.선택지, 태그.태그들, selectedStock, selectedPfId]);
  const 담을만한가 = !!(title.trim() || body.trim() || 태그.태그들.length > 0
                       || 투표.선택지.some((o) => o.trim()));
  use임시저장(임시본열쇠, 쓴것, 담을만한가);
  const { 임시본, 닫기: 임시본닫기, 버리기: 임시본버리기 } = use임시본알림<typeof 쓴것>(임시본열쇠);

  const 임시본이어쓰기 = () => {
    if (!임시본) return;
    setMode(임시본.mode);
    setTitle(임시본.title ?? "");
    setBody(임시본.body ?? "");
    투표.set열림(!!임시본.showPoll);
    투표.set질문(임시본.pollQuestion ?? "");
    투표.set선택지(임시본.pollOptions ?? ["", ""]);
    태그.set태그들(임시본.customTags ?? []);
    setSelectedStock(임시본.selectedStock ?? null);
    setSelectedPfId(임시본.selectedPfId ?? null);
    임시본닫기();
  };

  /* 로그인 없이 들어오면 쓸 수 있는 것이 하나도 없다. 빈 폼을 보여주고
     제출에서 막는 것보다 바로 보내는 편이 낫다 */
  useEffect(() => {
    if (!isLoggedIn) navigate("/login", { replace: true });
  }, [isLoggedIn, navigate]);

  const autoResize = () => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 480)}px`;
  };

  const handleImagePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setImage(await compressImage(file));
      setError("");
    } catch (err) {
      // 예전에는 조용히 무시해서, 잘못된 파일을 골라도 아무 반응이 없었다
      setError(err instanceof Error ? err.message : "이미지를 첨부할 수 없습니다");
    }
    e.target.value = "";
  };

  const { displayName: myName, avatarColor: myAvatarColor, avatarUrl: myAvatarUrl } = useMyProfile();

  const handleSubmit = async () => {
    if (submitting) return;
    setError("");

    let market: string, symbol: string, allTags: { symbol: string; market: string }[], bodyToSubmit: string;

    if (mode === "stock") {
      if (!selectedStock) { setError("종목을 선택해주세요"); return; }
      const bodyTrim = body.trim();
      if (!bodyTrim) { setError("본문을 입력해주세요"); return; }
      market = selectedStock.market;
      symbol = selectedStock.symbol;
      allTags = 태그.태그들;
      bodyToSubmit = bodyTrim;
    } else {
      if (pfItems.length === 0) { setError("포트폴리오에 종목이 없습니다"); return; }
      // 글이 걸릴 종목은 실제 종목코드여야 한다. 현금 항목은 코드가 "현금"이라
      // 첫 항목이 현금이면 주소 자체가 거부돼 공유가 통째로 실패했다.
      const anchor = pfItems.find((i: any) => i.assetClass !== "현금");
      if (!anchor) { setError("현금만 있는 포트폴리오는 공유할 수 없습니다"); return; }
      market = anchor.market;
      symbol = anchor.symbol;
      allTags = [
        ...pfItems.map((i: any) => ({ symbol: i.symbol, market: i.market })),
        ...태그.태그들.filter((ct) => !pfItems.find((i: any) => i.symbol === ct.symbol)),
      ];
      bodyToSubmit = body.trim() || "📊 포트폴리오 공유";
    }

    setSubmitting(true);
    try {
      await communityApi.createPost(market, symbol, title.trim(), bodyToSubmit, image, 투표.보낼것, allTags,
        포트폴리오모드 ? 공유.사본() : null);
      qc.invalidateQueries({ queryKey: ["feed"] });
      임시저장지우기(임시본열쇠);           // 올렸으니 더 들고 있을 이유가 없다
      navigate("/feed", { replace: true });
    } catch {
      setError("게시글 작성에 실패했습니다. 다시 시도해주세요.");
      setSubmitting(false);
    }
  };

  /* 뒤로 갈 때 쓰던 글이 있으면 한 번 물어본다. 실수로 뒤로 눌러
     다 날리는 것이 글쓰기 화면에서 제일 아픈 실수다 */
  const 나가기 = () => {
    const 쓴것 = title.trim() || body.trim() || image || 태그.태그들.length > 0;
    if (!쓴것) { navigate("/feed"); return; }
    묻기({
      title: "쓰던 글을 버릴까요?",
      message: "작성 중인 내용이 사라집니다. 되돌릴 수 없습니다.",
      대상: (title.trim() || body.trim() || "(첨부만 있음)").slice(0, 40),
      확인글: "나가기",
      onConfirm: () => { 임시저장지우기(임시본열쇠); navigate("/feed"); },
    });
  };

  const 쓰기바꾸기 = (m: "stock" | "portfolio") => {
    if (m === mode) return;
    setMode(m); setBody(""); setSelectedStock(null);
  };

  /* 고른 종목은 태그에도 넣고, 바로 쓸 수 있게 글 칸으로 */
  const 종목고름 = (s: 고른종목) => {
    setSelectedStock(s);
    태그.set태그들((prev) => prev.some((t) => t.symbol === s.symbol && t.market === s.market) ? prev : [s, ...prev]);
    textareaRef.current?.focus();
  };

  const canSubmit = mode === "stock" ? !!(selectedStock && body.trim()) : pfItems.length > 0;

  return (
    <>
    <div className="max-w-2xl mx-auto flex flex-col">
      {/* 머리 — 나가기 / 글쓰기 / 등록. 스크롤해도 위에 붙어 있다 */}
      <div className="sticky top-0 z-20 -mx-3 md:mx-0 px-3 md:px-0 h-12 flex items-center gap-2 bg-bg-primary/95 backdrop-blur-md border-b border-border">
        <button
          onClick={나가기}
          aria-label="뒤로"
          className="p-1.5 -ml-1.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-bg-elevated transition-colors"
        >
          <ArrowLeft size={20} />
        </button>
        <h1 className="text-base font-bold text-text-primary flex-1">글쓰기</h1>
        <button
          onClick={handleSubmit}
          disabled={!canSubmit || submitting}
          className="flex items-center gap-1.5 px-4 py-2 rounded-full bg-accent-blue text-white text-sm font-semibold hover:bg-accent-blue/90 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed transition-all"
        >
          {submitting ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
          {submitting ? "등록 중..." : "등록"}
        </button>
      </div>

      {임시본 && <임시본알림 임시본={임시본} 이어쓰기={임시본이어쓰기} 버리기={임시본버리기} />}

      {/* 무엇을 쓸까 */}
      <div className="flex gap-1.5 pt-3">
        <고른칩 고름={mode === "stock"} onClick={() => 쓰기바꾸기("stock")} 작게 className="flex items-center gap-1">
          <Hash size={11} />종목 의견
        </고른칩>
        <고른칩 고름={포트폴리오모드} onClick={() => 쓰기바꾸기("portfolio")} 작게 className="flex items-center gap-1">
          <BarChart2 size={11} />포트폴리오 공유
        </고른칩>
      </div>

      {/* 아바타 옆에 — 종목, 제목, 큰 내용칸 */}
      <div className="flex gap-3 pt-4">
        <div className="shrink-0">
          <Avatar username={myName} colorIndex={myAvatarColor} avatarUrl={myAvatarUrl} size="lg" />
        </div>
        <div className="flex-1 min-w-0 flex flex-col gap-2.5">
          <span className="text-sm font-semibold text-text-primary leading-10 -mb-1.5">{myName}</span>

          {mode === "stock" && (
            <종목고르기 고른것={selectedStock} 고르기={종목고름} 지우기={() => setSelectedStock(null)} />
          )}

          {포트폴리오모드 && <포트폴리오고르기 공유={공유} />}

          {/* 제목 — 선택. 칸 테두리 없이 글자만 */}
          <label htmlFor="글제목" className="sr-only">제목 (선택)</label>
          <input
            id="글제목"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="제목 (선택)"
            maxLength={TITLE_MAX}
            className="w-full bg-transparent text-base font-semibold text-text-primary placeholder:text-text-dim focus:outline-none"
          />

          {/* 내용 — 크게 */}
          <label htmlFor="글내용" className="sr-only">내용</label>
          <textarea
            id="글내용"
            ref={textareaRef}
            value={body}
            onChange={(e) => { setBody(e.target.value); autoResize(); }}
            placeholder={포트폴리오모드 ? "포트폴리오를 소개해 주세요 (선택)" : "이 종목, 어떻게 보세요?"}
            maxLength={BODY_MAX}
            className="w-full bg-transparent text-md text-text-primary placeholder:text-text-dim resize-none focus:outline-none leading-relaxed"
            style={{ minHeight: "9rem" }}
          />

          {포트폴리오모드 && <포트폴리오미리보기 공유={공유} />}

          {/* 사진 미리보기 */}
          {image && (
            <div className="relative w-full">
              <img src={image} alt="미리보기" className="w-full max-h-72 object-cover rounded-xl border border-border/60" />
              <button onClick={() => setImage("")} aria-label="사진 빼기" className="absolute top-1.5 right-1.5 p-1.5 rounded-full bg-black/60 text-white hover:bg-black/80 transition-colors">
                <X size={13} />
              </button>
            </div>
          )}

          {투표.열림 && <투표칸 투표={투표} />}

          <태그줄 태그={태그} 입력칸={tagInputRef} />

          {error && <p role="alert" className="text-xs text-accent-red">{error}</p>}
        </div>
      </div>

      <글도구줄 사진있음={!!image} 투표열림={투표.열림} 태그있음={태그.태그들.length > 0} 글자수={body.length}
        사진고름={handleImagePick} 투표누름={() => 투표.set열림((v) => !v)} 태그누름={() => tagInputRef.current?.focus()} />
    </div>
    {확인화면}
    </>
  );
}
